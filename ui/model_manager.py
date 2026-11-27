"""Model Manager: download / verify / load / unload / clear cache for LTX-Video."""
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox

from engine.model_loader import dir_size
from workers.base import launch
from workers.download_worker import ModelDownloadWorker
from workers.generation_worker import ModelLoadWorker
from .widgets import AnimatedBar, Card, Page, Spinner, button, fmt_eta, human_size, label


class ModelManagerPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Model Manager",
                         "Video model weights live outside the app. After the download, generation works fully offline.")
        self.mm = ctx.engine.models
        self.dl = None
        self.loader = None
        c = Card()
        c.lay.addWidget(label("Lightricks LTX-Video", "H2"))
        self.repo = label("", "Muted")
        self.loc = label("", "Muted", True)
        self.status = label("", "Accent", True)
        self.size = label("", "Muted")
        for w in (self.repo, self.loc, self.status, self.size):
            c.lay.addWidget(w)
        r = QHBoxLayout()
        r.addWidget(button("Change Location...", callback=self.change_dir))
        r.addStretch(1)
        c.lay.addLayout(r)
        self.body.addWidget(c)

        d = Card()
        d.lay.addWidget(label("Download", "H2"))
        self.bar = AnimatedBar()
        d.lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.msg = label("", "Muted")
        self.spin = Spinner()
        row.addWidget(self.spin)
        row.addWidget(self.msg, 1)
        d.lay.addLayout(row)
        b = QHBoxLayout()
        self.b_dl = button("⬇  Download Model", primary=True, callback=self.download)
        self.b_cancel = button("Cancel Download", danger=True, callback=self.cancel)
        self.b_cancel.setEnabled(False)
        b.addWidget(self.b_dl)
        b.addWidget(self.b_cancel)
        d.lay.addLayout(b)
        self.body.addWidget(d)

        m = Card()
        m.lay.addWidget(label("Model actions", "H2"))
        row2 = QHBoxLayout()
        self.b_verify = button("Verify Model", callback=self.verify)
        self.b_load = button("Load Model", callback=self.load)
        self.b_unload = button("Unload Model", callback=self.unload)
        self.b_cache = button("Clear Model Cache", callback=self.clear_cache)
        self.b_del = button("Delete Model Files", danger=True, callback=self.delete)
        for x in (self.b_verify, self.b_load, self.b_unload, self.b_cache, self.b_del):
            row2.addWidget(x)
        m.lay.addLayout(row2)
        m.lay.addWidget(label("Loading applies your current hardware profile (precision, offloading, VAE slicing/tiling). "
                              "'Clear Model Cache' removes partial-download leftovers and frees RAM/VRAM; it keeps the weights.", "Muted", True))
        self.body.addWidget(m)
        self.body.addStretch(1)
        self.refresh()

    def on_show(self):
        self.refresh()

    def refresh(self):
        st = self.mm.status()
        self.repo.setText(f"Repository: {self.mm.repo}   ·   Download includes the Diffusers pipeline (transformer, VAE, T5 text encoder)")
        self.loc.setText(f"Installation location: {st['path']}")
        self.size.setText(f"Size on disk: {human_size(st['size_bytes'])}")
        state = "Loaded in memory" if st["loaded"] else ("Installed" if st["downloaded"] else "Not downloaded")
        self.status.setText(f"Status: {state}\n{st['message']}")
        busy = self.dl is not None or self.loader is not None
        self.b_dl.setEnabled(not busy)
        self.b_load.setEnabled(st["downloaded"] and not st["loaded"] and not busy)
        self.b_unload.setEnabled(st["loaded"] and not busy)
        self.b_verify.setEnabled(not busy)
        self.b_del.setEnabled(not busy)
        self.ctx.data_changed.emit()

    def change_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Model directory", str(self.ctx.settings.model_dir()))
        if d:
            self.ctx.settings.set("model_dir", d)
            self.refresh()

    # ---- download
    def download(self):
        if self.mm.is_downloaded() and QMessageBox.question(self, "Model installed",
                "The model is already installed. Re-check for missing files anyway? (Existing files are not downloaded again.)") != QMessageBox.StandardButton.Yes:
            return
        self.dl = ModelDownloadWorker(self.mm)
        self.b_cancel.setEnabled(True)
        self.spin.start()
        self.bar.reset_now()
        self.refresh()
        launch(self.dl, finished=self.dl_done, failed=self.dl_fail, progress=self.dl_progress)

    def dl_progress(self, d):
        self.bar.set_target(d.get("percent", 0))
        self.msg.setText(d.get("message", "") + ("   " + fmt_eta(d.get("eta")) if d.get("eta") else ""))

    def _dl_end(self):
        self.dl = None
        self.b_cancel.setEnabled(False)
        self.spin.stop()

    def dl_done(self, res):
        self._dl_end()
        if res.get("cancelled"):
            self.msg.setText("Download cancelled. Partial files are kept and will resume.")
        else:
            self.bar.set_target(100)
            self.msg.setText("Download complete.")
        self.refresh()

    def dl_fail(self, msg):
        self._dl_end()
        self.msg.setText("Download failed.")
        QMessageBox.warning(self, "Download", msg)
        self.refresh()

    def cancel(self):
        if self.dl:
            self.dl.cancel()

    # ---- actions
    def verify(self):
        ok, msg = self.mm.verify()
        (QMessageBox.information if ok else QMessageBox.warning)(self, "Verify model", msg)
        self.refresh()

    def load(self):
        self.loader = ModelLoadWorker(self.mm, dict(self.ctx.hw_config))
        self.spin.start()
        self.b_load.setEnabled(False)
        launch(self.loader, finished=self.load_done, failed=self.load_fail, progress=self.dl_progress)

    def load_done(self, _):
        self.loader = None
        self.spin.stop()
        self.msg.setText("Model loaded.")
        self.refresh()

    def load_fail(self, msg):
        self.loader = None
        self.spin.stop()
        self.msg.setText("Loading failed.")
        QMessageBox.warning(self, "Load model", msg)
        self.refresh()

    def unload(self):
        self.mm.unload()
        self.msg.setText("Model unloaded; memory released.")
        self.refresh()

    def clear_cache(self):
        freed = self.mm.clear_cache()
        self.msg.setText(f"Cache cleared ({human_size(freed)} of partial-download data removed; memory freed).")
        self.refresh()

    def delete(self):
        if QMessageBox.question(self, "Delete model", "Delete all downloaded model files? You will need to download them again.") \
                == QMessageBox.StandardButton.Yes:
            self.mm.delete_model()
            self.refresh()

    def shutdown(self):
        self.cancel()
