class RainError(Exception):
    """Base class for expected, user-presentable errors."""


class ModelError(RainError):
    pass


class Cancelled(Exception):
    """Raised inside long operations when the user cancels."""


class GenerationError(RainError):
    def __init__(self, msg, clips=None, work_dir=None):
        super().__init__(msg)
        self.clips = clips or []
        self.work_dir = work_dir


class FFmpegError(RainError):
    pass


class ProviderError(RainError):
    pass


class FileCreationError(RainError):
    pass
