import threading
import time
from pathlib import Path

from engine.errors import Cancelled, ModelError, ProviderError
from engine.model_loader import PATTERNS, dir_size
from .base import BaseWorker


class ModelDownloadWorker(BaseWorker):
    """Downloads LTX-Video (diffusers layout) from Hugging Face with percentage progress."""

    def __init__(self, models):
        super().__init__()
        self.models = models

    def work(self):
        import shutil
        try:
            from huggingface_hub import snapshot_download
            from tqdm.auto import tqdm
        except ImportError as exc:
            raise ModelError(f"huggingface_hub is not installed ({exc}). See README.md.")
        target = self.models.model_path()
        target.mkdir(parents=True, exist_ok=True)
        self.progress.emit({"message": "Checking model size...", "percent": 0})
        total = self.models.remote_size()
        free = shutil.disk_usage(target).free
        need = (total or 12 * 1024 ** 3) - dir_size(target)
        if free < need * 1.05:
            raise ModelError(f"Not enough disk space: need about {need / 1024**3:.1f} GB, {free / 1024**3:.1f} GB free on {target.anchor}.")
        cancel, err = self.cancel_event, []

        class _T(tqdm):
            def update(self, n=1):
                if cancel.is_set():
                    raise Cancelled()
                return super().update(n)

        def dl():
            try:
                snapshot_download(repo_id=self.models.repo, local_dir=str(target), allow_patterns=PATTERNS, tqdm_class=_T)
            except BaseException as exc:  # reported from the worker thread below
                err.append(exc)

        t = threading.Thread(target=dl, daemon=True)
        t.start()
        start, base = time.time(), dir_size(target)
        while t.is_alive():
            t.join(0.5)
            if cancel.is_set():
                self.progress.emit({"message": "Cancelling... stops after the current file; partial files resume next time.", "percent": 0})
            done = dir_size(target)
            pct = min(99.0, done / total * 100) if total else 0
            rate = (done - base) / max(1, time.time() - start)
            eta = (total - done) / rate if total and rate > 0 else None
            self.progress.emit({"message": f"Downloading {done / 1024**3:.2f} / {(total or 0) / 1024**3:.2f} GB", "percent": pct,
                                "done": done, "total": total, "eta": eta})
        if err:
            if isinstance(err[0], Cancelled) or cancel.is_set():
                raise Cancelled()
            raise ModelError(f"Download failed: {err[0]}. Check your connection; running the download again resumes it.")
        ok, msg = self.models.verify()
        if not ok:
            raise ModelError(msg)
        self.progress.emit({"message": "Download complete", "percent": 100})
        return {"ok": True, "message": msg}


class OllamaPullWorker(BaseWorker):
    def __init__(self, provider, model):
        super().__init__()
        self.provider, self.model = provider, model

    def work(self):
        def cb(status, done, total):
            pct = done / total * 100 if total else 0
            self.progress.emit({"message": status, "percent": pct})

        if not self.provider.pull(self.model, cb, self.cancel_event):
            raise Cancelled()
        return {"ok": True, "model": self.model}
