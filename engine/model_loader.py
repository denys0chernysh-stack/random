"""LTX-Video model management: location, verification, download helpers, load/unload."""
from __future__ import annotations

import fnmatch
import shutil
import threading
from pathlib import Path

from . import memory_manager as mem
from .errors import ModelError
from .logger import get_logger

log = get_logger("model")
PATTERNS = ["model_index.json", "scheduler/*", "text_encoder/*", "tokenizer/*", "transformer/*", "vae/*"]
REQUIRED_DIRS = ["transformer", "vae", "text_encoder", "tokenizer", "scheduler"]
DEPS_HELP = ("Video generation needs PyTorch, diffusers, transformers, accelerate, safetensors and sentencepiece. "
             "Install them as described in README.md (CUDA build of PyTorch first). NOTE: the lightweight RainAI.exe does not "
             "contain this stack; run Rain AI from source (python main.py) in an environment that has it installed.")


def dir_size(path: Path) -> int:
    total = 0
    if path.exists():
        for p in path.rglob("*"):
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                pass
    return total


class ModelManager:
    def __init__(self, settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.pipe = None
        self.mode = None
        self.offload = None
        self.pipes = {}

    # ---- location & status
    @property
    def repo(self):
        return self.settings.get("model_repo") or "Lightricks/LTX-Video"

    def model_path(self) -> Path:
        return self.settings.model_dir() / self.repo.split("/")[-1]

    def verify(self):
        """Returns (ok, message). Checks the diffusers folder layout and file sizes."""
        p = self.model_path()
        if not (p / "model_index.json").exists():
            return False, f"Model not found at {p}. Download it in Model Manager."
        missing = []
        for d in REQUIRED_DIRS:
            sub = p / d
            files = [f for f in sub.glob("*") if f.is_file() and f.stat().st_size > 0] if sub.exists() else []
            if not files:
                missing.append(d)
        if not any(f.stat().st_size > 1_000_000 for f in (p / "transformer").glob("*.safetensors")) if (p / "transformer").exists() else True:
            missing.append("transformer weights")
        if missing:
            return False, "Incomplete model, missing: " + ", ".join(missing) + ". Re-run the download (it resumes)."
        try:
            import json
            json.loads((p / "model_index.json").read_text(encoding="utf-8"))
        except Exception as exc:
            return False, f"model_index.json is unreadable: {exc}"
        return True, f"Model files look complete ({dir_size(p) / 1024 ** 3:.1f} GB at {p})."

    def is_downloaded(self):
        return self.verify()[0]

    def is_loaded(self):
        return self.pipe is not None

    def status(self):
        ok, msg = self.verify()
        return {"downloaded": ok, "loaded": self.is_loaded(), "message": msg, "path": str(self.model_path()),
                "size_bytes": dir_size(self.model_path()), "mode": self.mode}

    def remote_size(self):
        """Total bytes of the files we download (None if the Hub cannot be reached)."""
        try:
            from huggingface_hub import HfApi
            info = HfApi().model_info(self.repo, files_metadata=True)
            return sum((s.size or 0) for s in info.siblings if any(fnmatch.fnmatch(s.rfilename, pat) for pat in PATTERNS))
        except Exception as exc:
            log.warning("could not query repo size: %s", exc)
            return None

    def clear_cache(self):
        """Remove partial-download cache and free memory (model weights are kept)."""
        removed = 0
        cache = self.model_path() / ".cache"
        if cache.exists():
            removed = dir_size(cache)
            shutil.rmtree(cache, ignore_errors=True)
        mem.cleanup()
        return removed

    def delete_model(self):
        self.unload()
        shutil.rmtree(self.model_path(), ignore_errors=True)

    # ---- load / unload
    @staticmethod
    def _dtype(cfg):
        import torch
        if not torch.cuda.is_available():
            return torch.float32
        if cfg.get("dtype") == "bfloat16" and torch.cuda.is_bf16_supported():
            return torch.bfloat16
        log.warning("bfloat16 not supported; falling back to float16")
        return torch.float16

    def unload(self):
        with self.lock:
            for p in list(self.pipes.values()) + ([self.pipe] if self.pipe is not None else []):
                try:
                    if hasattr(p, "remove_all_hooks"):
                        p.remove_all_hooks()
                except Exception:
                    pass
            self.pipe, self.mode, self.offload, self.pipes = None, None, None, {}
            mem.cleanup()

    def load(self, mode="t2v", cfg=None, force_offload=None, status=None):
        """Ensure a pipeline for mode ('t2v' | 'i2v') is ready. Never stacks conflicting offload methods."""
        cfg = cfg or {}
        offload = force_offload or cfg.get("offload", "model")
        with self.lock:
            if self.pipe is not None and self.mode == mode and self.offload == offload:
                return self.pipe
            if self.pipe is not None and self.offload == offload == "none" and mode in self.pipes:
                self.pipe, self.mode = self.pipes[mode], mode
                return self.pipe
            ok, msg = self.verify()
            if not ok:
                raise ModelError(msg)
            try:
                import torch
                from diffusers import LTXImageToVideoPipeline, LTXPipeline
            except ImportError as exc:
                raise ModelError(f"{DEPS_HELP} ({exc})")
            if self.pipe is not None and not (self.offload == offload == "none"):
                self.unload()
            if status:
                status("Loading AI Model")
            cls = LTXPipeline if mode == "t2v" else LTXImageToVideoPipeline
            if self.pipes and offload == "none":
                pipe = cls.from_pipe(next(iter(self.pipes.values())))  # share weights, no reload
            else:
                pipe = cls.from_pretrained(str(self.model_path()), torch_dtype=self._dtype(cfg), local_files_only=True)
                if status:
                    status("Preparing GPU")
                self._configure(pipe, offload, cfg, torch)
            self.pipe, self.mode, self.offload = pipe, mode, offload
            self.pipes[mode] = pipe
            mem.log_vram("after load")
            return pipe

    @staticmethod
    def _configure(pipe, offload, cfg, torch):
        if torch.cuda.is_available():
            if offload == "sequential" and hasattr(pipe, "enable_sequential_cpu_offload"):
                pipe.enable_sequential_cpu_offload()
            elif offload == "model" and hasattr(pipe, "enable_model_cpu_offload"):
                pipe.enable_model_cpu_offload()
            else:
                if offload != "none":
                    log.warning("offload '%s' unsupported by this pipeline; using full GPU", offload)
                pipe.to("cuda")
        else:
            pipe.to("cpu")
        vae = getattr(pipe, "vae", None)
        if vae is not None:
            if cfg.get("vae_slicing") and hasattr(vae, "enable_slicing"):
                vae.enable_slicing()
            if cfg.get("vae_tiling") and hasattr(vae, "enable_tiling"):
                vae.enable_tiling()
