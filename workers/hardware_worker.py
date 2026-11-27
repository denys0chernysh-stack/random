from engine import hardware_detector
from .base import BaseWorker


class HardwareWorker(BaseWorker):
    def __init__(self, disk_path=None):
        super().__init__()
        self.disk_path = disk_path

    def work(self):
        return hardware_detector.detect(self.disk_path)
