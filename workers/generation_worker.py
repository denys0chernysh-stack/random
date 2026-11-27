from .base import BaseWorker


class GenerationWorker(BaseWorker):
    def __init__(self, engine, job, hw_cfg):
        super().__init__()
        self.engine, self.job, self.hw_cfg = engine, job, hw_cfg

    def work(self):
        return self.engine.generate(self.job, self.hw_cfg, self.progress.emit, self.cancel_event)


class ModelLoadWorker(BaseWorker):
    def __init__(self, models, cfg):
        super().__init__()
        self.models, self.cfg = models, cfg

    def work(self):
        self.progress.emit({"message": "Loading AI Model", "percent": 0})
        self.models.load("t2v", self.cfg, status=lambda s: self.progress.emit({"message": s, "percent": 0}))
        return {"loaded": True}
