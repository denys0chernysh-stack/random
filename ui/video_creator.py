"""Create Video page (System B)."""
import shutil
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox,
                             QPlainTextEdit, QScrollArea, QSlider, QSpinBox, QVBoxLayout, QWidget, QFormLayout)

from config.settings import MODES, VALID_DURATIONS
from engine import video_stitcher as vs
from engine.video_extender import clip_count
from engine.video_generator import DEFAULT_NEGATIVE
from workers.base import launch
from workers.generation_worker import GenerationWorker
from .gen_panel import GenerationPanel
from .widgets import Card, Page, VideoPreview, button, human_size, label, open_path, reveal

MODE_KEYS = {"Continuous Extend": "continuous", "Image-to-Video": "i2v", "Extend Existing Video": "extend", "Independent Clips": "independent"}
MODE_HELP = {
    "continuous": "Clip 1 is text-to-video. Each next 5 s clip starts from the previous clip's final usable frame (image-conditioned), "
                  "then all clips are stitched into one MP4. LTX-Video carries the look, lighting and setting - not motion - between clips.",
    "i2v": "Start from your own image and continue it in 5 s clips.",
    "extend": "Pick an existing video; its last usable frame seeds new clips that are appended to the original.",
    "independent": "Separate 5 s text-to-video clips joined with hard cuts (no continuity).",
}


class VideoCreatorPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Create Video", "Local video generation with Lightricks LTX-Video. Works offline once the model is downloaded.")
        self.worker = None
        self.last_output = None
        s = ctx.settings
        row = QHBoxLayout()
        row.setSpacing(12)
        self.body.addLayout(row, 1)

        # ---- left: form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(470)
        host = QWidget()
        host.setStyleSheet("background: transparent;")
        v = QVBoxLayout(host)
        v.setContentsMargins(0, 0, 8, 0)
        card = Card()
        v.addWidget(card)
        v.addStretch(1)
        scroll.setWidget(host)
        row.addWidget(scroll)

        card.lay.addWidget(label("Generation mode"))
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.mode.setCurrentText(s.get("default_mode"))
        self.mode.currentTextChanged.connect(self.mode_changed)
        card.lay.addWidget(self.mode)
        self.help = label("", "Muted", True)
        card.lay.addWidget(self.help)

        card.lay.addWidget(label("Prompt"))
        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("A realistic cinematic video of a person walking through a rainy futuristic city at night.")
        self.prompt.setFixedHeight(96)
        card.lay.addWidget(self.prompt)
        card.lay.addWidget(label("Negative prompt"))
        self.neg = QPlainTextEdit(DEFAULT_NEGATIVE)
        self.neg.setFixedHeight(54)
        card.lay.addWidget(self.neg)

        self.src_row = QWidget()
        sr = QHBoxLayout(self.src_row)
        sr.setContentsMargins(0, 0, 0, 0)
        self.src = QLineEdit()
        self.src.setPlaceholderText("Choose a file...")
        sr.addWidget(self.src, 1)
        sr.addWidget(button("Browse...", callback=self.browse_src))
        self.src_label = label("Start image")
        card.lay.addWidget(self.src_label)
        card.lay.addWidget(self.src_row)

        card.lay.addWidget(label("Duration"))
        dr = QHBoxLayout()
        self.dur = QSlider(Qt.Orientation.Horizontal)
        self.dur.setRange(1, 12)
        self.dur.setValue(max(1, s.get("default_duration") // 5))
        self.dur.valueChanged.connect(self.dur_changed)
        self.dur_label = label("", "Accent")
        dr.addWidget(self.dur, 1)
        dr.addWidget(self.dur_label)
        card.lay.addLayout(dr)

        form = QFormLayout()
        form.setSpacing(8)
        self.res = QComboBox()
        self.fps = QComboBox()
        for f in (12, 16, 20, 24, 25, 30):
            self.fps.addItem(f"{f} FPS", f)
        self.fps.setCurrentIndex(max(0, self.fps.findData(s.get("default_fps"))))
        self.steps = QSpinBox()
        self.steps.setRange(4, 100)
        self.guid = QDoubleSpinBox()
        self.guid.setRange(1.0, 12.0)
        self.guid.setSingleStep(0.5)
        self.guid.setValue(s.get("default_guidance"))
        self.seed = QSpinBox()
        self.seed.setRange(-1, 2_000_000_000)
        self.seed.setValue(-1)
        self.seed.setSpecialValueText("Random")
        form.addRow("Resolution", self.res)
        form.addRow("Frame rate", self.fps)
        form.addRow("Inference steps", self.steps)
        form.addRow("Guidance", self.guid)
        form.addRow("Seed", self.seed)
        card.lay.addLayout(form)
        card.lay.addWidget(label("Output folder"))
        orow = QHBoxLayout()
        self.out = QLineEdit(str(s.output_dir()))
        orow.addWidget(self.out, 1)
        orow.addWidget(button("Browse...", callback=self.browse_out))
        card.lay.addLayout(orow)
        self.hw_note = label("", "Muted", True)
        card.lay.addWidget(self.hw_note)

        br = QHBoxLayout()
        self.go = button("🎬  Generate Video", primary=True, callback=self.start)
        br.addWidget(self.go, 1)
        card.lay.addLayout(br)
        pr = QHBoxLayout()
        pr.addWidget(button("Save Project", callback=self.save_project))
        pr.addWidget(button("Load Project", callback=self.load_project))
        card.lay.addLayout(pr)

        # ---- right: progress + result
        right = QVBoxLayout()
        right.setSpacing(12)
        self.panel = GenerationPanel()
        self.panel.cancel_requested.connect(self.cancel)
        right.addWidget(self.panel)
        res_card = Card()
        res_card.lay.addWidget(label("Result", "H2"))
        self.preview = VideoPreview()
        res_card.lay.addWidget(self.preview, 1)
        self.info = label("No video generated yet.", "Muted", True)
        res_card.lay.addWidget(self.info)
        rb = QHBoxLayout()
        self.b_open = button("Open Video", callback=lambda: self.last_output and open_path(self.last_output))
        self.b_folder = button("Open Output Folder", callback=lambda: self.last_output and reveal(self.last_output))
        self.b_again = button("Generate Another", callback=self.another)
        for b in (self.b_open, self.b_folder, self.b_again):
            rb.addWidget(b)
        res_card.lay.addLayout(rb)
        right.addWidget(res_card, 1)
        row.addLayout(right, 1)

        ctx.hardware_changed.connect(self.apply_hw)
        self.apply_hw()
        self.dur_changed()
        self.mode_changed()

    # ---------------------------------------------------------------- form logic
    def apply_hw(self):
        cfg = self.ctx.hw_config
        cur = self.res.currentText()
        self.res.clear()
        self.res.addItems(cfg["resolutions"])
        self.res.setCurrentText(cur if cur in cfg["resolutions"] else cfg["default_resolution"])
        self.steps.setMaximum(cfg["max_steps"])
        if not self.steps.value() or self.steps.value() == self.steps.minimum() or self._steps_default:
            self.steps.setValue(cfg["default_steps"])
        self._steps_default = True
        self.hw_note.setText(f"Profile {cfg['profile']} · offload: {cfg['offload']} · tip: higher resolutions need more VRAM.")

    _steps_default = False

    def dur_changed(self):
        sec = self.dur.value() * 5
        self.dur_label.setText(f"{sec} s  ({clip_count(sec)} clip{'s' if clip_count(sec) > 1 else ''})")

    def mode_changed(self):
        key = MODE_KEYS[self.mode.currentText()]
        self.help.setText(MODE_HELP[key])
        need = key in ("i2v", "extend")
        self.src_row.setVisible(need)
        self.src_label.setVisible(need)
        self.src_label.setText("Start image" if key == "i2v" else "Source video")

    def browse_src(self):
        key = MODE_KEYS[self.mode.currentText()]
        flt = "Images (*.png *.jpg *.jpeg *.webp)" if key == "i2v" else "Videos (*.mp4 *.mov *.mkv *.webm *.avi)"
        f, _ = QFileDialog.getOpenFileName(self, "Choose file", "", flt)
        if f:
            self.src.setText(f)

    def browse_out(self):
        d = QFileDialog.getExistingDirectory(self, "Output folder", self.out.text())
        if d:
            self.out.setText(d)

    def params(self):
        return {"mode_label": self.mode.currentText(), "prompt": self.prompt.toPlainText(), "negative": self.neg.toPlainText(),
                "duration": self.dur.value() * 5, "resolution": self.res.currentText(), "fps": self.fps.currentData(),
                "steps": self.steps.value(), "guidance": self.guid.value(), "seed": self.seed.value(),
                "out_dir": self.out.text(), "source": self.src.text()}

    def save_project(self):
        name, ok = QInputDialog.getText(self, "Save project", "Project name:", text=self.prompt.toPlainText()[:30] or "Video project")
        if ok and name.strip():
            self.ctx.storage.save_project("video", name.strip(), self.params())
            self.panel.note.setText(f"Project '{name.strip()}' saved.")

    def load_project(self):
        projs = self.ctx.storage.list_projects("video")
        if not projs:
            QMessageBox.information(self, "Load project", "No saved video projects yet.")
            return
        names = [p["name"] for p in projs]
        name, ok = QInputDialog.getItem(self, "Load project", "Project:", names, 0, False)
        if not ok:
            return
        d = self.ctx.storage.get_project(projs[names.index(name)]["id"])["data"]
        self.mode.setCurrentText(d.get("mode_label", self.mode.currentText()))
        self.prompt.setPlainText(d.get("prompt", ""))
        self.neg.setPlainText(d.get("negative", ""))
        self.dur.setValue(max(1, min(12, int(d.get("duration", 5)) // 5)))
        if d.get("resolution") in [self.res.itemText(i) for i in range(self.res.count())]:
            self.res.setCurrentText(d["resolution"])
        self.fps.setCurrentIndex(max(0, self.fps.findData(d.get("fps", 24))))
        self.steps.setValue(int(d.get("steps", self.steps.value())))
        self.guid.setValue(float(d.get("guidance", 3.0)))
        self.out.setText(d.get("out_dir", self.out.text()))
        self.src.setText(d.get("source", ""))

    # ---------------------------------------------------------------- run
    def start(self):
        if self.worker:
            return
        p = self.params()
        key = MODE_KEYS[p["mode_label"]]
        if not p["prompt"].strip():
            QMessageBox.information(self, "Prompt needed", "Please describe the video you want.")
            return
        if key in ("i2v", "extend") and not Path(p["source"]).is_file():
            QMessageBox.information(self, "File needed", "Please choose the start image / source video.")
            return
        if not vs.find_ffmpeg():
            QMessageBox.warning(self, "FFmpeg missing", vs.INSTALL_HELP)
            return
        if not self.ctx.engine.models.is_downloaded():
            if QMessageBox.question(self, "Model not installed",
                                    "The LTX-Video model is not downloaded yet. Open Model Manager to download it?") == QMessageBox.StandardButton.Yes:
                self.ctx.navigate.emit("models")
            return
        out = Path(p["out_dir"] or self.ctx.settings.output_dir())
        try:
            out.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(out).free / 1024 ** 3
        except OSError as exc:
            QMessageBox.warning(self, "Output folder", f"Cannot use the output folder:\n{exc}")
            return
        need = 0.4 * clip_count(p["duration"]) + 0.5
        if free < need:
            QMessageBox.warning(self, "Not enough disk space", f"About {need:.1f} GB is needed, {free:.1f} GB is free.")
            return
        job = {"mode": key, "prompt": p["prompt"].strip(), "negative": p["negative"].strip(), "duration": p["duration"],
               "resolution": p["resolution"], "fps": p["fps"], "steps": p["steps"], "guidance": p["guidance"], "seed": p["seed"],
               "out_dir": str(out), "start_image": p["source"] if key == "i2v" else None,
               "source_video": p["source"] if key == "extend" else None}
        self.job = job
        self.set_busy(True)
        self.panel.begin()
        self.worker = GenerationWorker(self.ctx.engine, job, dict(self.ctx.hw_config))
        launch(self.worker, finished=self.on_done, failed=self.on_fail, progress=self.panel.update_progress)

    def set_busy(self, busy):
        for w in (self.go, self.mode, self.prompt, self.neg, self.dur, self.res, self.fps, self.steps, self.guid, self.seed):
            w.setEnabled(not busy)

    def cancel(self):
        if self.worker:
            self.worker.cancel()
            self.panel.note.setText("Cancelling after the current step... completed clips are kept.")

    def on_fail(self, msg):
        self.worker = None
        self.set_busy(False)
        self.panel.end("Generation failed", msg)
        QMessageBox.warning(self, "Video generation", msg)
        self.ctx.data_changed.emit()

    def on_done(self, res):
        self.worker = None
        self.set_busy(False)
        if res.get("cancelled"):
            n = len(res.get("clips", []))
            self.panel.end("Cancelled", f"{n} finished clip(s) were preserved in {res.get('work_dir')}" if n else "Cancelled before any clip finished.")
            return
        out = res["output"]
        self.panel.end("Generation Complete", "")
        self.panel.bar.set_target(100)
        self.last_output = out
        try:
            meta = vs.probe(out)
        except Exception:
            meta = {"fps": res["fps"], "size": (res["width"], res["height"]), "duration": self.job["duration"]}
        size = Path(out).stat().st_size
        self.info.setText(f"Duration: {meta['duration'] or 0:.1f} s   ·   {meta['size'][0]}x{meta['size'][1]}   ·   {meta['fps']:.0f} FPS   ·   {human_size(size)}\n{out}")
        self.preview.load(out)
        self.ctx.storage.add_video(out, self.job["prompt"], self.job["mode"], meta["duration"] or 0, meta["size"][0], meta["size"][1], meta["fps"] or 0, size)
        self.ctx.data_changed.emit()

    def another(self):
        self.preview.stop()
        self.prompt.clear()
        self.info.setText("No video generated yet.")
        self.panel.end("Idle")
        self.prompt.setFocus()

    def shutdown(self):
        self.cancel()
        self.preview.stop()
