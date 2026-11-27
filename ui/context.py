"""Shared application context passed to every page."""
from PyQt6.QtCore import QObject, pyqtSignal

from config.settings import Settings, data_dir, ensure_dirs
from engine import hardware_optimizer, video_stitcher
from engine.ai_assistant_engine import AssistantEngine
from engine.ai_engine import AIEngine
from engine.ai_provider import active_model, build_provider, get_api_key
from engine.storage import Storage


class AppContext(QObject):
    data_changed = pyqtSignal()
    hardware_changed = pyqtSignal()
    settings_changed = pyqtSignal()
    background_changed = pyqtSignal(str)
    theme_changed = pyqtSignal(str)
    navigate = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        ensure_dirs()
        self.settings = Settings()
        self.storage = Storage(data_dir() / "rainai.db")
        self.engine = AIEngine(self.settings)
        self.assistant = AssistantEngine(self.settings)
        video_stitcher.configure(self.settings.get("ffmpeg_path"))
        self.hw = {}
        self.pending_prompt = ""
        self.hw_config = hardware_optimizer.build_config({}, self.settings.data)

    def set_hardware(self, hw):
        self.hw = hw
        self.recompute_hw()

    def recompute_hw(self):
        self.hw_config = hardware_optimizer.build_config(self.hw, self.settings.data)
        self.hardware_changed.emit()

    def provider(self):
        return build_provider(self.settings.data, get_api_key())

    def model_name(self):
        return active_model(self.settings.data)
