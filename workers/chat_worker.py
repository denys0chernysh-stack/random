from .base import BaseWorker, pyqtSignal


class ChatWorker(BaseWorker):
    chunk = pyqtSignal(str)

    def __init__(self, provider, model, messages):
        super().__init__()
        self.provider, self.model, self.messages = provider, model, messages

    def work(self):
        text = []
        for piece in self.provider.chat_stream(self.messages, self.model, self.cancel_event):
            text.append(piece)
            self.chunk.emit(piece)
        return {"text": "".join(text), "stopped": self.cancel_event.is_set()}
