from engine import video_stitcher as vs
from .base import BaseWorker


class StitchingWorker(BaseWorker):
    def __init__(self, clips, out, fps, width, height, crf=18, preset="medium", seconds=None):
        super().__init__()
        self.args = (clips, out, fps, width, height, crf, preset)
        self.seconds = seconds

    def work(self):
        clips, out, fps, w, h, crf, preset = self.args
        self.progress.emit({"message": "Stitching Video", "percent": 0})
        vs.stitch(clips, out, fps, w, h, crf, preset, self.seconds,
                  lambda f: self.progress.emit({"message": "Encoding MP4", "percent": f * 100}), self.cancel_event)
        return {"output": str(out)}
