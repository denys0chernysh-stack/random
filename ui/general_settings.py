"""General Settings with tabs: General, Background, Hardware, AI Assistant, AI Model, Video."""
import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QMovie
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                             QHBoxLayout, QLabel, QLineEdit, QMessageBox, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from config.settings import MODES, PRESETS, THEME_NAMES, default_bg_path, valid_resolution
from engine import ai_provider
from engine import video_stitcher as vs
from engine.ai_provider import OllamaProvider, find_ollama
from workers.base import launch
from workers.download_worker import OllamaPullWorker
from .widgets import AnimatedBar, Card, Page, Spinner, button, label


def tab(*widgets_or_layouts):
    w = QWidget()
    w.setStyleSheet("background: transparent;")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(10)
    for x in widgets_or_layouts:
        lay.addWidget(x) if isinstance(x, QWidget) else lay.addLayout(x)
    lay.addStretch(1)
    return w


class GifPreviewDialog(QDialog):
    def __init__(self, parent, path):
        super().__init__(parent)
        self.setWindowTitle("Preview background")
        lay = QVBoxLayout(self)
        self.lbl = QLabel()
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.movie = QMovie(path)
        self.movie.setScaledSize(self._fit(path))
        self.lbl.setMovie(self.movie)
        self.movie.start()
        lay.addWidget(self.lbl)
        lay.addWidget(label(path, "Muted", True))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Apply")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _fit(self, path):
        m = QMovie(path)
        m.jumpToFrame(0)
        sz = m.currentPixmap().size()
        if sz.isEmpty():
            sz = m.frameRect().size()
        sz.scale(640, 360, Qt.AspectRatioMode.KeepAspectRatio)
        return sz


class GeneralSettingsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "General Settings", "Everything is saved to %APPDATA%\\RainAI\\settings.json.")
        self.s = ctx.settings
        self.pull = None
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        self.tabs.addTab(self._general(), "General")
        self.tabs.addTab(self._background(), "Background")
        self.tabs.addTab(self._hardware(), "Hardware")
        self.tabs.addTab(self._assistant(), "AI Assistant")
        self.tabs.addTab(self._model(), "AI Model")
        self.tabs.addTab(self._video(), "Video")

    # ------------------------------------------------------------ General
    def _general(self):
        f = QFormLayout()
        self.theme = QComboBox()
        self.theme.addItems(THEME_NAMES)
        self.theme.setCurrentText(self.s.get("theme"))
        self.theme.currentTextChanged.connect(self.set_theme)
        self.startup = QCheckBox("Launch Rain AI when Windows starts")
        self.startup.setChecked(self.s.get("launch_at_startup"))
        self.startup.toggled.connect(self.set_startup)
        self.out = QLineEdit(str(self.s.output_dir()))
        self.ws = QLineEdit(str(self.s.workspace_dir()))
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.mode.setCurrentText(self.s.get("default_mode"))
        self.temp = QCheckBox("Keep temporary clips after a successful render")
        self.temp.setChecked(self.s.get("save_temp_clips"))
        f.addRow("Theme", self.theme)
        f.addRow("Video output folder", self._browse_row(self.out))
        f.addRow("File workspace folder", self._browse_row(self.ws))
        f.addRow("Default generation mode", self.mode)
        wrap = QWidget()
        wrap.setLayout(f)
        save = button("Save", primary=True, callback=self.save_general)
        return tab(wrap, self.startup, self.temp, save)

    def _browse_row(self, edit):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(edit, 1)
        h.addWidget(button("Browse...", callback=lambda: self._pick_dir(edit)))
        return w

    def _pick_dir(self, edit):
        d = QFileDialog.getExistingDirectory(self, "Choose folder", edit.text())
        if d:
            edit.setText(d)

    def set_theme(self, name):
        self.s.set("theme", name)
        self.ctx.theme_changed.emit(name)

    def set_startup(self, on):
        if sys.platform.startswith("win"):
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
                if on:
                    exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" "{Path(sys.argv[0]).resolve()}"'
                    winreg.SetValueEx(key, "RainAI", 0, winreg.REG_SZ, exe if getattr(sys, "frozen", False) else exe)
                else:
                    try:
                        winreg.DeleteValue(key, "RainAI")
                    except FileNotFoundError:
                        pass
                winreg.CloseKey(key)
            except Exception as exc:
                QMessageBox.warning(self, "Startup", f"Could not change the startup entry: {exc}")
                return
        else:
            QMessageBox.information(self, "Startup", "Launch-at-startup is only available on Windows. The setting was saved.")
        self.s.set("launch_at_startup", on)

    def save_general(self):
        self.s.update({"output_dir": self.out.text().strip(), "workspace_dir": self.ws.text().strip(),
                       "default_mode": self.mode.currentText(), "save_temp_clips": self.temp.isChecked()})
        self.ctx.settings_changed.emit()
        QMessageBox.information(self, "Saved", "General settings saved.")

    # ------------------------------------------------------------ Background
    def _background(self):
        self.bg_path = label("", "Muted", True)
        self.refresh_bg()
        return tab(label("Animated rain background", "H2"), self.bg_path,
                   button("Change Rain Background", primary=True, callback=self.change_bg),
                   button("Restore default GIF", callback=self.restore_bg),
                   label("Pick any animated GIF. You get a preview before it is applied, and it is restored on the next launch. "
                         "If the file goes missing, Rain AI falls back to the built-in rain_bg.gif.", "Muted", True))

    def refresh_bg(self):
        p = self.s.get("background_path")
        self.bg_path.setText(f"Current: {p}" if p and os.path.isfile(p) else f"Current: default ({default_bg_path()})")

    def change_bg(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose animated GIF", "", "GIF images (*.gif)")
        if not f:
            return
        if not QMovie(f).isValid():
            QMessageBox.warning(self, "Invalid GIF", "That file is not a valid GIF and was not applied.")
            return
        dlg = GifPreviewDialog(self, f)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.s.set("background_path", f)
            self.ctx.background_changed.emit(f)
            self.refresh_bg()

    def restore_bg(self):
        self.s.set("background_path", "")
        self.ctx.background_changed.emit("")
        self.refresh_bg()

    # ------------------------------------------------------------ Hardware
    def _hardware(self):
        return tab(label("GPU detection, VRAM/RAM profiles and memory optimisation live on the Hardware Settings page.", "Muted", True),
                   button("Open Hardware Settings", callback=lambda: self.ctx.navigate.emit("hardware")))

    # ------------------------------------------------------------ AI assistant
    def _assistant(self):
        s = self.s
        self.prov = QComboBox()
        self.prov.addItem("Local - Ollama", "ollama")
        self.prov.addItem("Online - OpenAI-compatible API", "openai")
        self.prov.setCurrentIndex(0 if s.get("provider") == "ollama" else 1)
        self.prov.currentIndexChanged.connect(self.prov_changed)
        # Ollama
        self.o_url = QLineEdit(s.get("ollama_url"))
        self.o_model = QComboBox()
        self.o_model.setEditable(False)
        self.o_status = label("", "Muted", True)
        self.o_pull_name = QLineEdit()
        self.o_pull_name.setPlaceholderText("model to download, e.g. llama3.2 or qwen2.5-coder:7b")
        self.o_bar = AnimatedBar()
        self.o_pull_msg = label("", "Muted")
        orow = QHBoxLayout()
        orow.addWidget(button("Detect Ollama", callback=self.detect_ollama))
        orow.addWidget(button("Test connection / refresh models", callback=self.test_ollama))
        orow.addStretch(1)
        prow = QHBoxLayout()
        prow.addWidget(self.o_pull_name, 1)
        self.pull_btn = button("Download model", callback=self.pull_model)
        self.pull_cancel = button("Cancel", danger=True, callback=self.cancel_pull)
        self.pull_cancel.setEnabled(False)
        prow.addWidget(self.pull_btn)
        prow.addWidget(self.pull_cancel)
        of = QFormLayout()
        of.addRow("Ollama URL", self.o_url)
        of.addRow("Installed model", self.o_model)
        ow = QWidget()
        ow.setLayout(of)
        self.ollama_box = Card()
        self.ollama_box.lay.addWidget(label("Local AI (Ollama)", "H2"))
        for x in (ow, self.o_status):
            self.ollama_box.lay.addWidget(x)
        self.ollama_box.lay.addLayout(orow)
        self.ollama_box.lay.addLayout(prow)
        self.ollama_box.lay.addWidget(self.o_bar)
        self.ollama_box.lay.addWidget(self.o_pull_msg)
        # Online
        self.a_end = QLineEdit(s.get("openai_endpoint"))
        self.a_key = QLineEdit()
        self.a_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.a_key.setPlaceholderText("API key saved" if ai_provider.get_api_key() else "Paste API key (stored in Windows Credential Manager)")
        self.a_model = QComboBox()
        self.a_model.setEditable(True)
        self.a_model.setCurrentText(s.get("openai_model"))
        self.a_status = label("", "Muted", True)
        af = QFormLayout()
        af.addRow("API endpoint", self.a_end)
        af.addRow("API key", self.a_key)
        af.addRow("Model", self.a_model)
        aw = QWidget()
        aw.setLayout(af)
        arow = QHBoxLayout()
        arow.addWidget(button("Fetch models", callback=self.fetch_online))
        arow.addWidget(button("Test connection", callback=self.test_online))
        arow.addWidget(button("Clear saved key", callback=self.clear_key))
        arow.addStretch(1)
        self.online_box = Card()
        self.online_box.lay.addWidget(label("Online AI (OpenAI-compatible)", "H2"))
        self.online_box.lay.addWidget(label("Online providers such as OpenAI need an API key. Local OpenAI-compatible servers (LM Studio, "
                                            "llama.cpp, vLLM...) usually do not. Rain AI itself never requires a key to open.", "Muted", True))
        self.online_box.lay.addWidget(aw)
        self.online_box.lay.addWidget(self.a_status)
        self.online_box.lay.addLayout(arow)
        self.instr = QLineEdit(s.get("custom_instructions"))
        self.instr.setPlaceholderText("Optional custom instructions added to every chat")
        save = button("Save AI settings", primary=True, callback=self.save_ai)
        self.prov_changed()
        QTimer_single(self, self.test_ollama_silent)
        return tab(label("Provider"), self.prov, self.ollama_box, self.online_box, label("Custom instructions"), self.instr, save)

    def prov_changed(self):
        local = self.prov.currentData() == "ollama"
        self.ollama_box.setVisible(local)
        self.online_box.setVisible(not local)

    def _ollama(self):
        return OllamaProvider(self.o_url.text().strip())

    def detect_ollama(self):
        p = find_ollama()
        self.o_status.setText(f"Ollama found: {p}" if p else "Ollama was not found on this PC. Install it from https://ollama.com/download, then press Test.")

    def test_ollama_silent(self):
        try:
            self.fill_ollama(self._ollama().list_models())
        except Exception:
            self.o_status.setText("Ollama is not reachable yet. Install/start it and press Test.")

    def fill_ollama(self, models):
        cur = self.s.get("ollama_model")
        self.o_model.clear()
        self.o_model.addItems(models)
        if cur in models:
            self.o_model.setCurrentText(cur)
        self.o_status.setText(f"Connected. {len(models)} model(s) installed." if models else "Connected, but no models are installed. Download one below.")

    def test_ollama(self):
        try:
            self.fill_ollama(self._ollama().list_models())
        except Exception as exc:
            self.o_status.setText(f"Connection failed: {exc}")

    def pull_model(self):
        name = self.o_pull_name.text().strip()
        if not name or self.pull:
            return
        self.pull = OllamaPullWorker(self._ollama(), name)
        self.pull_btn.setEnabled(False)
        self.pull_cancel.setEnabled(True)
        self.o_bar.reset_now()
        launch(self.pull, finished=self.pull_done, failed=self.pull_fail, progress=self.pull_progress)

    def pull_progress(self, d):
        self.o_bar.set_target(d.get("percent", 0))
        self.o_pull_msg.setText(d.get("message", ""))

    def _pull_end(self):
        self.pull = None
        self.pull_btn.setEnabled(True)
        self.pull_cancel.setEnabled(False)

    def pull_done(self, res):
        self._pull_end()
        if res.get("cancelled"):
            self.o_pull_msg.setText("Download cancelled.")
            return
        self.o_bar.set_target(100)
        self.o_pull_msg.setText(f"'{res['model']}' downloaded.")
        self.test_ollama()

    def pull_fail(self, msg):
        self._pull_end()
        self.o_pull_msg.setText("Download failed.")
        QMessageBox.warning(self, "Ollama", msg)

    def cancel_pull(self):
        if self.pull:
            self.pull.cancel()

    def _online(self):
        return ai_provider.OpenAIProvider(self.a_end.text().strip(), self.a_key.text().strip() or ai_provider.get_api_key())

    def fetch_online(self):
        try:
            models = self._online().list_models()
            cur = self.a_model.currentText()
            self.a_model.clear()
            self.a_model.addItems(models)
            self.a_model.setCurrentText(cur)
            self.a_status.setText(f"{len(models)} model(s) available.")
        except Exception as exc:
            self.a_status.setText(f"Error: {exc}")

    def test_online(self):
        try:
            self.a_status.setText(self._online().test())
        except Exception as exc:
            self.a_status.setText(f"Error: {exc}")

    def clear_key(self):
        ok, msg = ai_provider.set_api_key("")
        self.a_key.clear()
        self.a_key.setPlaceholderText("Paste API key (stored in Windows Credential Manager)")
        self.a_status.setText("Saved API key removed.")

    def save_ai(self):
        vals = {"provider": self.prov.currentData(), "ollama_url": self.o_url.text().strip() or "http://localhost:11434",
                "ollama_model": self.o_model.currentText(), "openai_endpoint": self.a_end.text().strip(),
                "openai_model": self.a_model.currentText().strip(), "custom_instructions": self.instr.text().strip()}
        self.s.update(vals)
        key = self.a_key.text().strip()
        msg = "AI settings saved."
        if key:
            ok, m = ai_provider.set_api_key(key)
            msg += " " + m
            self.a_key.clear()
            self.a_key.setPlaceholderText("API key saved")
        self.ctx.settings_changed.emit()
        QMessageBox.information(self, "Saved", msg)

    # ------------------------------------------------------------ AI model
    def _model(self):
        return tab(label("Video model (LTX-Video)", "H2"),
                   label("Download, verify, load/unload, change the model directory and clear the cache in Model Manager.", "Muted", True),
                   button("Open Model Manager", callback=lambda: self.ctx.navigate.emit("models")))

    # ------------------------------------------------------------ Video
    def _video(self):
        s = self.s
        f = QFormLayout()
        self.v_res = QLineEdit(s.get("default_resolution"))
        self.v_res.setPlaceholderText("blank = hardware profile default, e.g. 512x320 (multiples of 32)")
        self.v_dur = QComboBox()
        for d in range(5, 65, 5):
            self.v_dur.addItem(f"{d} s", d)
        self.v_dur.setCurrentIndex(max(0, self.v_dur.findData(s.get("default_duration"))))
        self.v_fps = QSpinBox()
        self.v_fps.setRange(4, 60)
        self.v_fps.setValue(s.get("default_fps"))
        self.v_steps = QSpinBox()
        self.v_steps.setRange(0, 100)
        self.v_steps.setSpecialValueText("Profile default")
        self.v_steps.setValue(s.get("default_steps"))
        self.v_guid = QDoubleSpinBox()
        self.v_guid.setRange(1, 12)
        self.v_guid.setSingleStep(0.5)
        self.v_guid.setValue(s.get("default_guidance"))
        self.v_crf = QSpinBox()
        self.v_crf.setRange(10, 35)
        self.v_crf.setValue(s.get("crf"))
        self.v_preset = QComboBox()
        self.v_preset.addItems(PRESETS)
        self.v_preset.setCurrentText(s.get("preset"))
        self.v_ff = QLineEdit(s.get("ffmpeg_path"))
        self.v_ff.setPlaceholderText("blank = auto-detect (PATH or bundled imageio-ffmpeg)")
        self.ff_status = label("", "Muted", True)
        for k, w in [("Default resolution", self.v_res), ("Default duration", self.v_dur), ("Default FPS", self.v_fps),
                     ("Default inference steps", self.v_steps), ("Default guidance", self.v_guid),
                     ("H.264 quality (CRF, lower = better)", self.v_crf), ("Encoder preset", self.v_preset), ("FFmpeg path", self.v_ff)]:
            f.addRow(k, w)
        wrap = QWidget()
        wrap.setLayout(f)
        self.check_ffmpeg()
        return tab(wrap, self.ff_status, button("Save video settings", primary=True, callback=self.save_video))

    def check_ffmpeg(self):
        p = vs.find_ffmpeg()
        self.ff_status.setText(f"FFmpeg: {p}" if p else vs.INSTALL_HELP)

    def save_video(self):
        res = self.v_res.text().strip()
        if res and not valid_resolution(res):
            QMessageBox.warning(self, "Resolution", "Resolution must look like 512x320, with both numbers divisible by 32.")
            return
        self.s.update({"default_resolution": res, "default_duration": self.v_dur.currentData(), "default_fps": self.v_fps.value(),
                       "default_steps": self.v_steps.value(), "default_guidance": self.v_guid.value(), "crf": self.v_crf.value(),
                       "preset": self.v_preset.currentText(), "ffmpeg_path": self.v_ff.text().strip()})
        vs.configure(self.s.get("ffmpeg_path"))
        self.check_ffmpeg()
        self.ctx.recompute_hw()
        self.ctx.settings_changed.emit()
        QMessageBox.information(self, "Saved", "Video settings saved.")

    def shutdown(self):
        self.cancel_pull()


def QTimer_single(owner, fn):
    from PyQt6.QtCore import QTimer
    QTimer.singleShot(600, fn)
