"""Facade for the video AI system (System B). Independent of the chat provider."""
from __future__ import annotations

from .model_loader import ModelManager
from .video_generator import VideoGenerator


class AIEngine:
    def __init__(self, settings):
        self.settings = settings
        self.models = ModelManager(settings)

    def generate(self, job, hw_cfg, progress, cancel):
        return VideoGenerator(self.models, hw_cfg, self.settings).run(job, progress, cancel)
