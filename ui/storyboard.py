"""Storyboard mode: multi-scene videos with timeline, reorder, preview and per-scene regeneration."""
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt, QSize
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (QComboBox, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem, QMessageBox,
                             QPlainTextEdit, QSpinBox, QWidget, QDoubleSpinBox, QLineEdit, QFileDialog)

from engine import video_stitcher as vs
from engine.storyboard_engine import Storyboard
from workers.base import launch
from workers.generation_worker import GenerationWorker
from .gen_panel import GenerationPanel
from .widgets import Card, Page, VideoPreview, button, human_size, label, open_path, reveal

PALETTE = ["#5ec8ff", "#b197fc", "#38d9a9", "#ffa94d", "#f783ac", "#74c0fc", "#ffd43b", "#69db7c"]


class Timeline(QWidget):
    """Visual scene timeline: block width is proportional to scene length."""

    def __init__(self, sb, on_pick):
        super().__init__()
        self.sb, self.on_pick, self.sel = sb, on_pick, -1
        self.setMinimumHeight(64)
        self.setMaximumHeight(64)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        total = max(1, self.sb.total())
        x = 0.0
        for i, s in enumerate(self.sb.scenes):
            w = self.width() * s.seconds / total
            r = QRectF(x + 2, 6, max(4, w - 4), self.height() - 12)
            c = QColor(PALETTE[i % len(PALETTE)])
            c.setAlpha(230 if i == self.sel else 140)
            p.setBrush(c)
            p.setPen(QColor("white") if i == self.sel else Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor("#04111c"))
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, f"{i + 1}  ·  {s.seconds}s" + ("  ✓" if s.file else ""))
            x += w
        p.end()

    def mousePressEvent(self, e):
        total = max(1, self.sb.total())
        x = 0.0
        for i, s in enumerate(self.sb.scenes):
            w = self.width() * s.seconds / total
            if x <= e.position().x() <= x + w:
                self.on_pick(i)
                return
            x += w


class StoryboardPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Storyboard", "Write separate scenes, reorder them, and render each one in sequence (low memory). ✓ = already rendered and reusable.")
        self.sb = Storyboard()
        self.sb.add("A person walks through a dark forest.", 5)
        self.sb.add("The person discovers an abandoned cabin.", 5)
        self.sb.add("The person enters the cabin and finds a glowing object.", 5)
        self.sb.add("The camera zooms in on the object.", 5)
        self.worker = None
        self.work_dir = ""
        self.last_output = None
        self._loading = False

        top = QHBoxLayout()
        top.addWidget(label("Target total length:"))
        self.target = QComboBox()
        for s in range(5, 65, 5):
            self.target.addItem(f"{s} s", s)
        self.target.setCurrentIndex(3)
        top.addWidget(self.target)
        top.addWidget(button("Auto-balance durations", callback=self.balance))
        self.total_label = label("", "Accent")
        top.addWidget(self.total_label)
        top.addStretch(1)
        top.addWidget(button("Save Project", callback=self.save))
        top.addWidget(button("Load Project", callback=self.load))
        self.body.addLayout(top)

        self.timeline = Timeline(self.sb, self.pick)
        self.body.addWidget(self.timeline)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.body.addLayout(row, 1)
        left = Card()
        left.lay.addWidget(label("Scenes", "H2"))
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.row_changed)
        left.lay.addWidget(self.list, 1)
        r1 = QHBoxLayout()
        r1.addWidget(button("Add Scene", callback=self.add))
        r1.addWidget(button("Remove", callback=self.remove))
        r1.addWidget(button("▲", callback=lambda: self.move(-1)))
        r1.addWidget(button("▼", callback=lambda: self.move(1)))
        left.lay.addLayout(r1)
        left.setFixedWidth(360)
        row.addWidget(left)

        mid = Card()
        mid.lay.addWidget(label("Edit scene", "H2"))
        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("Describe this scene...")
        self.prompt.textChanged.connect(self.prompt_changed)
        mid.lay.addWidget(self.prompt, 1)
        dr = QHBoxLayout()
        dr.addWidget(label("Scene duration"))
        self.dur = QComboBox()
        for s in range(5, 65, 5):
            self.dur.addItem(f"{s} s", s)
        self.dur.currentIndexChanged.connect(self.dur_changed)
        dr.addWidget(self.dur)
        dr.addStretch(1)
        mid.lay.addLayout(dr)
        pr = QHBoxLayout()
        self.res = QComboBox()
        self.fps = QComboBox()
        for f in (12, 16, 20, 24, 25, 30):
            self.fps.addItem(f"{f} FPS", f)
        self.fps.setCurrentIndex(max(0, self.fps.findData(ctx.settings.get("default_fps"))))
        self.steps = QSpinBox()
        self.steps.setRange(4, 100)
        pr.addWidget(self.res)
        pr.addWidget(self.fps)
        pr.addWidget(label("Steps"))
        pr.addWidget(self.steps)
        mid.lay.addLayout(pr)
        orow = QHBoxLayout()
        self.out = QLineEdit(str(ctx.settings.output_dir()))
        orow.addWidget(self.out, 1)
        orow.addWidget(button("Browse...", callback=self.browse))
        mid.lay.addLayout(orow)
        ar = QHBoxLayout()
        self.go = button("🎞  Generate Storyboard", primary=True, callback=self.generate_all)
        self.prev_btn = button("Preview Scene", callback=lambda: self.run_scenes(preview=True))
        self.regen_btn = button("Regenerate Scene", callback=self.regen)
        for b in (self.go, self.prev_btn, self.regen_btn):
            ar.addWidget(b)
        mid.lay.addLayout(ar)
        row.addWidget(mid, 1)

        right = Card()
        self.panel = GenerationPanel()
        self.panel.cancel_requested.connect(self.cancel)
        right.lay.addWidget(self.panel)
        self.preview = VideoPreview()
        right.lay.addWidget(self.preview, 1)
        self.info = label("", "Muted", True)
        right.lay.addWidget(self.info)
        rb = QHBoxLayout()
        rb.addWidget(button("Open Video", callback=lambda: self.last_output and open_path(self.last_output)))
        rb.addWidget(button("Open Folder", callback=lambda: self.last_output and reveal(self.last_output)))
        right.lay.addLayout(rb)
        right.setFixedWidth(420)
        row.addWidget(right)

        ctx.hardware_changed.connect(self.apply_hw)
        self.apply_hw()
        self.rebuild(0)

    # ---------------------------------------------------------------- model/view
    def apply_hw(self):
        cfg = self.ctx.hw_config
        cur = self.res.currentText()
        self.res.clear()
        self.res.addItems(cfg["resolutions"])
        self.res.setCurrentText(cur if cur in cfg["resolutions"] else cfg["default_resolution"])
        self.steps.setMaximum(cfg["max_steps"])
        if self.steps.value() <= 4:
            self.steps.setValue(cfg["default_steps"])

    def rebuild(self, select=None):
        self._loading = True
        cur = self.list.currentRow() if select is None else select
        self.list.clear()
        for i, s in enumerate(self.sb.scenes):
            it = QListWidgetItem(f"Scene {i + 1} · {s.seconds}s{' ✓' if s.file else ''}\n{s.prompt[:70]}")
            self.list.addItem(it)
        self._loading = False
        if self.sb.scenes:
            self.list.setCurrentRow(max(0, min(cur, len(self.sb.scenes) - 1)))
        self.refresh_total()
        self.timeline.sel = self.list.currentRow()
        self.timeline.update()

    def refresh_total(self):
        t, tgt = self.sb.total(), self.target.currentData()
        self.total_label.setText(f"Total: {t} s" + ("" if t == tgt else f"  (target {tgt} s)"))

    def pick(self, i):
        self.list.setCurrentRow(i)

    def row_changed(self, i):
        if self._loading or i < 0 or i >= len(self.sb.scenes):
            return
        s = self.sb.scenes[i]
        self._loading = True
        self.prompt.setPlainText(s.prompt)
        self.dur.setCurrentIndex(self.dur.findData(s.seconds))
        self._loading = False
        self.timeline.sel = i
        self.timeline.update()

    def prompt_changed(self):
        i = self.list.currentRow()
        if self._loading or i < 0:
            return
        self.sb.edit(i, prompt=self.prompt.toPlainText())
        self.list.item(i).setText(f"Scene {i + 1} · {self.sb.scenes[i].seconds}s\n{self.sb.scenes[i].prompt[:70]}")

    def dur_changed(self):
        i = self.list.currentRow()
        if self._loading or i < 0:
            return
        self.sb.edit(i, seconds=self.dur.currentData())
        self.rebuild(i)

    def add(self):
        self.sb.add("", 5)
        self.rebuild(len(self.sb.scenes) - 1)
        self.prompt.setFocus()

    def remove(self):
        i = self.list.currentRow()
        if i >= 0:
            self.sb.remove(i)
            self.rebuild(i)
            if not self.sb.scenes:
                self.prompt.clear()

    def move(self, d):
        i = self.list.currentRow()
        if i >= 0:
            self.rebuild(self.sb.move(i, d))

    def balance(self):
        try:
            self.sb.auto_balance(self.target.currentData())
        except ValueError as exc:
            QMessageBox.information(self, "Auto-balance", str(exc))
            return
        self.rebuild()

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Output folder", self.out.text())
        if d:
            self.out.setText(d)

    def save(self):
        name, ok = QInputDialog.getText(self, "Save storyboard", "Project name:", text="Storyboard")
        if ok and name.strip():
            data = self.sb.to_dict()
            data["target"] = self.target.currentData()
            self.ctx.storage.save_project("storyboard", name.strip(), data)
            self.panel.note.setText(f"Storyboard '{name.strip()}' saved.")

    def load(self):
        projs = self.ctx.storage.list_projects("storyboard")
        if not projs:
            QMessageBox.information(self, "Load storyboard", "No saved storyboards yet.")
            return
        names = [p["name"] for p in projs]
        name, ok = QInputDialog.getItem(self, "Load storyboard", "Project:", names, 0, False)
        if ok:
            d = self.ctx.storage.get_project(projs[names.index(name)]["id"])["data"]
            self.sb.scenes = Storyboard.from_dict(d).scenes
            self.target.setCurrentIndex(max(0, self.target.findData(d.get("target", 20))))
            self.rebuild(0)

    # ---------------------------------------------------------------- generation
    def generate_all(self):
        errs = self.sb.validate(self.target.currentData())
        if errs:
            QMessageBox.information(self, "Storyboard", "\n".join(errs))
            return
        self.run_scenes()

    def regen(self):
        i = self.list.currentRow()
        if i < 0:
            return
        self.sb.scenes[i].file = ""
        self.rebuild(i)
        errs = [e for e in self.sb.validate() if "target" not in e]
        if errs:
            QMessageBox.information(self, "Storyboard", "\n".join(errs))
            return
        self.run_scenes()  # other scenes keep their cached clips

    def run_scenes(self, preview=False):
        if self.worker:
            return
        if not vs.find_ffmpeg():
            QMessageBox.warning(self, "FFmpeg missing", vs.INSTALL_HELP)
            return
        if not self.ctx.engine.models.is_downloaded():
            if QMessageBox.question(self, "Model not installed", "Download the LTX-Video model in Model Manager first?") == QMessageBox.StandardButton.Yes:
                self.ctx.navigate.emit("models")
            return
        if preview:
            i = self.list.currentRow()
            if i < 0 or not self.sb.scenes[i].prompt.strip():
                QMessageBox.information(self, "Preview", "Select a scene with a prompt first.")
                return
            scenes = [{"id": self.sb.scenes[i].id, "prompt": self.sb.scenes[i].prompt, "seconds": 5}]
        else:
            scenes = [{"id": s.id, "prompt": s.prompt, "seconds": s.seconds,
                       "reuse": s.file if s.file and Path(s.file).exists() else None} for s in self.sb.scenes]
        steps = self.steps.value() if not preview else max(8, self.steps.value() // 2)
        job = {"mode": "storyboard", "prompt": "", "scenes": scenes, "duration": sum(s["seconds"] for s in scenes),
               "resolution": self.res.currentText(), "fps": self.fps.currentData(), "steps": steps,
               "guidance": self.ctx.settings.get("default_guidance"), "seed": -1, "negative": "",
               "out_dir": self.out.text() or str(self.ctx.settings.output_dir())}
        if self.work_dir and not preview:
            job["work_dir"] = self.work_dir
        if preview:
            job["out_dir"] = str(Path(job["out_dir"]) / "previews")
        self.job, self.preview_run = job, preview
        self.worker = GenerationWorker(self.ctx.engine, job, dict(self.ctx.hw_config))
        for w in (self.go, self.prev_btn, self.regen_btn):
            w.setEnabled(False)
        self.panel.begin()
        launch(self.worker, finished=self.on_done, failed=self.on_fail, progress=self.panel.update_progress)

    def _idle(self):
        self.worker = None
        for w in (self.go, self.prev_btn, self.regen_btn):
            w.setEnabled(True)

    def cancel(self):
        if self.worker:
            self.worker.cancel()
            self.panel.note.setText("Cancelling... finished scenes are kept.")

    def on_fail(self, msg):
        self._idle()
        self.panel.end("Generation failed", msg)
        QMessageBox.warning(self, "Storyboard", msg)

    def on_done(self, res):
        self._idle()
        files = res.get("scene_files", {})
        if not self.preview_run:
            self.work_dir = res.get("work_dir", "") or self.work_dir
            for s in self.sb.scenes:  # cache every finished scene (even if the run was cancelled)
                if s.id in files:
                    s.file = files[s.id]
            self.rebuild()
        if res.get("cancelled"):
            self.panel.end("Cancelled", f"{len(files)} scene(s) preserved and reusable.")
            return
        out = res["output"]
        self.last_output = out
        self.panel.end("Generation Complete")
        self.panel.bar.set_target(100)
        self.preview.load(out)
        try:
            m = vs.probe(out)
            self.info.setText(f"{m['duration'] or 0:.1f} s · {m['size'][0]}x{m['size'][1]} · {m['fps']:.0f} FPS · {human_size(Path(out).stat().st_size)}\n{out}")
            if not self.preview_run:
                self.ctx.storage.add_video(out, " | ".join(s.prompt for s in self.sb.scenes)[:500], "storyboard",
                                           m["duration"] or 0, m["size"][0], m["size"][1], m["fps"] or 0, Path(out).stat().st_size)
                self.ctx.data_changed.emit()
        except Exception:
            self.info.setText(out)

    def shutdown(self):
        self.cancel()
        self.preview.stop()
