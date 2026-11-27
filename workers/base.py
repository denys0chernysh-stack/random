"""Worker base class + thread launcher (QThread + QObject workers, signals/slots)."""
import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot

from engine.errors import Cancelled, RainError
from engine.logger import get_logger

log = get_logger("worker")


class BaseWorker(QObject):
    progress = pyqtSignal(dict)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def work(self):
        raise NotImplementedError

    @pyqtSlot()
    def run(self):
        try:
            result = self.work()
        except Cancelled:
            self.finished.emit({"cancelled": True})
        except RainError as exc:
            log.error("%s: %s", type(self).__name__, exc)
            self.failed.emit(str(exc))
        except Exception as exc:  # never let a worker crash the app
            log.exception("%s crashed", type(self).__name__)
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        else:
            self.finished.emit(result)


class _Keeper(QObject):
    """Keeps (thread, worker) pairs alive until the thread ends."""

    def __init__(self):
        super().__init__()
        self.items = {}

    def add(self, th, worker):
        self.items[th] = worker
        th.finished.connect(self.reap)

    @pyqtSlot()
    def reap(self):
        self.items.pop(self.sender(), None)


_keeper = None


def launch(worker, finished=None, failed=None, progress=None):
    """Move worker to its own QThread and start it. Pass bound methods of QObjects as callbacks
    so they are delivered on the GUI thread."""
    global _keeper
    if _keeper is None:
        _keeper = _Keeper()
    th = QThread()
    worker.moveToThread(th)
    th.started.connect(worker.run)
    if progress:
        worker.progress.connect(progress)
    if finished:
        worker.finished.connect(finished)
    if failed:
        worker.failed.connect(failed)
    worker.finished.connect(th.quit)
    worker.failed.connect(th.quit)
    _keeper.add(th, worker)
    th.start()
    return worker


def shutdown_all(timeout_ms=4000):
    if _keeper is None:
        return
    for th, w in list(_keeper.items.items()):
        w.cancel()
    for th in list(_keeper.items):
        th.quit()
        th.wait(timeout_ms)
