from PyQt6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QRadioButton, QPlainTextEdit

from config.settings import RAM_OPTIONS, VRAM_OPTIONS
from engine import hardware_optimizer
from workers.base import launch
from workers.hardware_worker import HardwareWorker
from .widgets import Card, Page, Spinner, button, label


class HardwareSettingsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Hardware Settings", "Rain AI tunes memory use for your GPU. Manual choices really change the video engine configuration.")
        top = QHBoxLayout()
        self.detect_btn = button("🔍  AUTO-DETECT HARDWARE", primary=True, callback=self.detect)
        self.spin = Spinner()
        top.addWidget(self.detect_btn)
        top.addWidget(self.spin)
        top.addStretch(1)
        self.body.addLayout(top)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.vals = {}
        keys = ["GPU", "Manufacturer", "VRAM", "CUDA available", "CUDA version", "PyTorch", "RAM total", "RAM available",
                "CPU", "CPU cores", "Disk free", "FFmpeg"]
        for i, k in enumerate(keys):
            c = Card(margins=(14, 10, 14, 10), spacing=2)
            c.lay.addWidget(label(k, "Muted"))
            v = label("-", "Accent", True)
            c.lay.addWidget(v)
            self.vals[k] = v
            grid.addWidget(c, i // 4, i % 4)
        self.body.addLayout(grid)

        prof = Card()
        prof.lay.addWidget(label("Hardware profile", "H2"))
        r = QHBoxLayout()
        self.auto = QRadioButton("Automatic hardware profile")
        self.manual = QRadioButton("Manual hardware profile")
        r.addWidget(self.auto)
        r.addWidget(self.manual)
        r.addStretch(1)
        prof.lay.addLayout(r)
        d = QHBoxLayout()
        self.vram = QComboBox()
        self.vram.addItems(VRAM_OPTIONS)
        self.ram = QComboBox()
        self.ram.addItems(RAM_OPTIONS)
        d.addWidget(label("GPU VRAM"))
        d.addWidget(self.vram)
        d.addWidget(label("System RAM"))
        d.addWidget(self.ram)
        d.addStretch(1)
        d.addWidget(button("Apply Settings", primary=True, callback=self.apply))
        d.addWidget(button("Restore Defaults", callback=self.restore))
        prof.lay.addLayout(d)
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setFixedHeight(150)
        prof.lay.addWidget(self.summary)
        self.notes = label("", "Muted", True)
        prof.lay.addWidget(self.notes)
        self.body.addWidget(prof)
        self.body.addStretch(1)
        self.auto.toggled.connect(self._toggle)
        ctx.hardware_changed.connect(self.refresh)
        self.load_from_settings()
        self.refresh()

    def load_from_settings(self):
        s = self.ctx.settings
        (self.manual if s.get("hw_mode") == "manual" else self.auto).setChecked(True)
        self.vram.setCurrentText(s.get("manual_vram"))
        self.ram.setCurrentText(s.get("manual_ram"))
        self._toggle()

    def _toggle(self):
        m = self.manual.isChecked()
        self.vram.setEnabled(m)
        self.ram.setEnabled(m)

    def on_show(self):
        self.refresh()

    def detect(self):
        self.detect_btn.setEnabled(False)
        self.spin.start()
        launch(HardwareWorker(str(self.ctx.settings.model_dir())), finished=self.on_detected, failed=self.on_fail)

    def on_fail(self, msg):
        self.detect_btn.setEnabled(True)
        self.spin.stop()
        self.notes.setText("Detection failed: " + msg)

    def on_detected(self, info):
        self.detect_btn.setEnabled(True)
        self.spin.stop()
        self.ctx.set_hardware(info)

    def apply(self):
        self.ctx.settings.update({"hw_mode": "manual" if self.manual.isChecked() else "auto",
                                  "manual_vram": self.vram.currentText(), "manual_ram": self.ram.currentText()})
        self.ctx.recompute_hw()
        self.ctx.settings_changed.emit()

    def restore(self):
        self.ctx.settings.reset(["hw_mode", "manual_vram", "manual_ram"])
        self.load_from_settings()
        self.ctx.recompute_hw()

    def refresh(self):
        h = self.ctx.hw
        if h:
            v = self.vals
            v["GPU"].setText(h["gpu_name"])
            v["Manufacturer"].setText(h["gpu_vendor"])
            v["VRAM"].setText(f"{h['vram_gb']:.1f} GB")
            v["CUDA available"].setText("Yes" if h["cuda_available"] else "No")
            v["CUDA version"].setText(h["cuda_version"])
            v["PyTorch"].setText(h["torch_version"])
            v["RAM total"].setText(f"{h['ram_total_gb']:.1f} GB")
            v["RAM available"].setText(f"{h['ram_avail_gb']:.1f} GB")
            v["CPU"].setText(h["cpu_model"])
            v["CPU cores"].setText(f"{h['cpu_cores']} cores / {h['cpu_threads']} threads")
            v["Disk free"].setText(f"{h['disk_free_gb']:.0f} GB")
            v["FFmpeg"].setText("Found" if h["ffmpeg"] != "not found" else "Not found - see README")
            self.notes.setText("\n".join(h.get("notes", [])))
        self.summary.setPlainText(hardware_optimizer.describe(self.ctx.hw_config))
