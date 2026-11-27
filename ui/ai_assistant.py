"""ChatGPT-style assistant page (System A)."""
import html
import time

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QGuiApplication, QKeyEvent
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                             QScrollArea, QTextBrowser, QVBoxLayout, QWidget, QInputDialog)

from engine.ai_provider import active_model
from workers.base import launch
from workers.chat_worker import ChatWorker
from .widgets import Card, Page, Spinner, button, label

_CSS = ("<style>body{color:#e8eef8;font-size:14px;} a{color:#5ec8ff;} p{margin:4px 0;} "
        "pre{white-space:pre-wrap;margin:6px 0;} code{font-family:Consolas,'Cascadia Mono',monospace;background:#1b2433;} "
        "table{border-collapse:collapse;} td,th{border:1px solid #3a4a63;padding:4px 8px;} h1,h2,h3{margin:8px 0 4px 0;}</style>")


def render_markdown(text):
    try:
        import markdown
        body = markdown.markdown(text, extensions=["fenced_code", "codehilite", "tables", "sane_lists", "nl2br"],
                                 extension_configs={"codehilite": {"noclasses": True, "pygments_style": "monokai", "guess_lang": False}})
    except Exception:
        body = "<pre>" + html.escape(text) + "</pre>"
    return _CSS + body


class AutoText(QTextBrowser):
    """Read-only rich text that grows to fit its content (no inner scrolling)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("Bare")
        self.setOpenExternalLinks(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().documentLayout().documentSizeChanged.connect(lambda s: self.setFixedHeight(int(s.height()) + 8))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.document().setTextWidth(self.viewport().width())


class Bubble(QFrame):
    def __init__(self, role, text, ts, msg_id=None, on_regen=None):
        super().__init__()
        self.role, self.text, self.msg_id = role, text, msg_id
        self.setObjectName({"user": "BubbleUser", "error": "BubbleErr"}.get(role, "BubbleAI"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 8)
        lay.setSpacing(2)
        head = QHBoxLayout()
        head.addWidget(label({"user": "You", "error": "Error"}.get(role, "Rain AI"), "Accent"))
        head.addStretch(1)
        head.addWidget(label(time.strftime("%b %d, %H:%M", time.localtime(ts)), "Muted"))
        lay.addLayout(head)
        self.view = AutoText()
        lay.addWidget(self.view)
        self.footer = None
        if role == "assistant":
            self.footer = QHBoxLayout()
            self.copy_btn = button("Copy", flat=True, callback=self.copy)
            self.regen_btn = button("Regenerate", flat=True, callback=on_regen)
            self.footer.addWidget(self.copy_btn)
            self.footer.addWidget(self.regen_btn)
            self.footer.addStretch(1)
            lay.addLayout(self.footer)
        self.set_text(text)

    def set_text(self, text):
        self.text = text
        if self.role == "assistant":
            self.view.setHtml(render_markdown(text) if text else _CSS + "<p style='color:#8fa0b8'>Thinking...</p>")
        else:
            self.view.setHtml(_CSS + "<p>" + html.escape(text).replace("\n", "<br>") + "</p>")

    def copy(self):
        QGuiApplication.clipboard().setText(self.text)
        self.copy_btn.setText("Copied!")
        QTimer.singleShot(1200, lambda: self.copy_btn.setText("Copy"))


class ChatInput(QPlainTextEdit):
    """Enter sends, Shift+Enter inserts a newline."""

    def __init__(self, on_send):
        super().__init__()
        self.on_send = on_send
        self.setPlaceholderText("Message Rain AI...  (Enter to send, Shift+Enter for a new line)")
        self.setFixedHeight(76)

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.on_send()
        else:
            super().keyPressEvent(e)


class AIAssistantPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "AI Assistant", "")
        self.conv_id = None
        self.worker = None
        self.cur = None
        self.buf = ""
        self.bubbles = []
        row = QHBoxLayout()
        row.setSpacing(12)
        self.body.addLayout(row, 1)

        side = Card(margins=(12, 12, 12, 12))
        side.setFixedWidth(260)
        side.lay.addWidget(button("＋  New Chat", primary=True, callback=self.new_chat))
        self.conv_list = QListWidget()
        self.conv_list.itemClicked.connect(self.open_item)
        side.lay.addWidget(self.conv_list, 1)
        r = QHBoxLayout()
        r.addWidget(button("Rename", callback=self.rename))
        r.addWidget(button("Delete", danger=True, callback=self.delete_conv))
        side.lay.addLayout(r)
        row.addWidget(side)

        main = Card(margins=(14, 12, 14, 12))
        head = QHBoxLayout()
        self.title = label("New chat", "H2")
        head.addWidget(self.title)
        head.addStretch(1)
        self.status = label("", "Muted")
        head.addWidget(self.status)
        head.addWidget(button("Clear Conversation", callback=self.clear))
        main.lay.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.holder = QWidget()
        self.holder.setStyleSheet("background: transparent;")
        self.msgs = QVBoxLayout(self.holder)
        self.msgs.setContentsMargins(4, 4, 8, 4)
        self.msgs.setSpacing(10)
        self.msgs.addStretch(1)
        self.scroll.setWidget(self.holder)
        main.lay.addWidget(self.scroll, 1)
        inp = QHBoxLayout()
        self.input = ChatInput(self.send)
        inp.addWidget(self.input, 1)
        col = QVBoxLayout()
        self.send_btn = button("Send", primary=True, callback=self.send)
        self.stop_btn = button("■ Stop", danger=True, callback=self.stop)
        self.stop_btn.hide()
        self.spin = Spinner()
        col.addWidget(self.send_btn)
        col.addWidget(self.stop_btn)
        col.addWidget(self.spin, 0, Qt.AlignmentFlag.AlignHCenter)
        inp.addLayout(col)
        main.lay.addLayout(inp)
        row.addWidget(main, 1)

        self.timer = QTimer(self)
        self.timer.setInterval(70)
        self.timer.timeout.connect(self.flush)
        self.refresh_list()
        ctx.settings_changed.connect(self.update_status)
        self.update_status()

    # ---------------------------------------------------------------- state
    def on_show(self):
        self.refresh_list()
        self.update_status()
        pending = getattr(self.ctx, "pending_prompt", "")
        if pending and not self.worker:
            self.ctx.pending_prompt = ""
            self.new_chat()
            self.input.setPlainText(pending)
            self.send()

    def update_status(self):
        s = self.ctx.settings
        prov = "Ollama" if s.get("provider") == "ollama" else "Online"
        m = active_model(s.data)
        self.status.setText(f"{prov} · {m}" if m else f"{prov} · no model selected")

    def refresh_list(self):
        self.conv_list.clear()
        for c in self.ctx.storage.list_conversations():
            it = QListWidgetItem(c["title"])
            it.setData(Qt.ItemDataRole.UserRole, c["id"])
            self.conv_list.addItem(it)
            if c["id"] == self.conv_id:
                self.conv_list.setCurrentItem(it)

    def _clear_view(self):
        for b in self.bubbles:
            b.setParent(None)
            b.deleteLater()
        self.bubbles = []

    def new_chat(self):
        if self.worker:
            return
        self.conv_id = None
        self._clear_view()
        self.title.setText("New chat")
        self.conv_list.clearSelection()
        self.input.setFocus()

    def open_item(self, item):
        if self.worker:
            return
        self.load_conversation(item.data(Qt.ItemDataRole.UserRole))

    def load_conversation(self, cid):
        self.conv_id = cid
        self._clear_view()
        for m in self.ctx.storage.messages(cid):
            self._add(m["role"], m["content"], m["ts"], m["id"])
        self._relabel_regen()
        for c in self.ctx.storage.list_conversations():
            if c["id"] == cid:
                self.title.setText(c["title"])
        QTimer.singleShot(50, self.scroll_bottom)

    def rename(self):
        if not self.conv_id:
            return
        text, ok = QInputDialog.getText(self, "Rename chat", "Title:", text=self.title.text())
        if ok and text.strip():
            self.ctx.storage.rename_conversation(self.conv_id, text.strip()[:80])
            self.title.setText(text.strip()[:80])
            self.refresh_list()

    def delete_conv(self):
        it = self.conv_list.currentItem()
        if not it or self.worker:
            return
        cid = it.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, "Delete conversation", "Delete this conversation permanently?") == QMessageBox.StandardButton.Yes:
            self.ctx.storage.delete_conversation(cid)
            if cid == self.conv_id:
                self.new_chat()
            self.refresh_list()
            self.ctx.data_changed.emit()

    def clear(self):
        if self.worker or not self.conv_id:
            return
        if QMessageBox.question(self, "Clear conversation", "Remove all messages from this conversation?") == QMessageBox.StandardButton.Yes:
            self.ctx.storage.clear_conversation(self.conv_id)
            self._clear_view()

    # ---------------------------------------------------------------- messages
    def _add(self, role, text, ts=None, msg_id=None):
        b = Bubble(role, text, ts or time.time(), msg_id, self.regenerate)
        row = QHBoxLayout()
        if role == "user":
            row.addStretch(1)
            row.addWidget(b, 4)
        else:
            row.addWidget(b, 4)
            row.addStretch(1)
        wrapper = QWidget()
        wrapper.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.msgs.insertWidget(self.msgs.count() - 1, wrapper)
        b.wrapper = wrapper
        self.bubbles.append(wrapper)
        wrapper.bubble = b
        QTimer.singleShot(30, self.scroll_bottom)
        return b

    def _relabel_regen(self):
        last = None
        for w in self.bubbles:
            b = w.bubble
            if b.role == "assistant":
                b.regen_btn.hide()
                last = b
        if last:
            last.regen_btn.show()

    def scroll_bottom(self):
        sb = self.scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ---------------------------------------------------------------- send / stream
    def send(self):
        text = self.input.toPlainText().strip()
        if not text or self.worker:
            return
        if not self.ctx.model_name():
            self._add("error", "No AI model is selected for the current provider. Open Settings > AI Assistant to pick or download "
                               "an Ollama model, or configure an online provider.")
            return
        if self.conv_id is None:
            self.conv_id = self.ctx.storage.create_conversation(text.replace("\n", " ")[:48])
            self.title.setText(text.replace("\n", " ")[:48])
        mid = self.ctx.storage.add_message(self.conv_id, "user", text)
        self._add("user", text, msg_id=mid)
        self.input.clear()
        self.refresh_list()
        self.ctx.data_changed.emit()
        self.start_stream()

    def start_stream(self):
        hist = self.ctx.storage.messages(self.conv_id)
        msgs = self.ctx.assistant.build_messages(hist)
        self.buf = ""
        self.cur = self._add("assistant", "")
        self.cur.regen_btn.hide()
        w = ChatWorker(self.ctx.provider(), self.ctx.model_name(), msgs)
        w.chunk.connect(self.on_chunk)
        self.worker = w
        self.send_btn.hide()
        self.stop_btn.show()
        self.spin.start()
        self.timer.start()
        launch(w, finished=self.on_done, failed=self.on_fail)

    def on_chunk(self, piece):
        self.buf += piece

    def flush(self):
        if self.cur and self.buf and self.cur.text != self.buf:
            self.cur.set_text(self.buf)
            sb = self.scroll.verticalScrollBar()
            if sb.maximum() - sb.value() < 160:
                self.scroll_bottom()

    def _finish_ui(self):
        self.timer.stop()
        self.spin.stop()
        self.stop_btn.hide()
        self.send_btn.show()
        self.worker = None

    def on_done(self, res):
        self._finish_ui()
        text = (res or {}).get("text", "") if isinstance(res, dict) else self.buf
        text = text or self.buf
        if self.cur:
            if text.strip():
                self.cur.set_text(text)
                self.cur.msg_id = self.ctx.storage.add_message(self.conv_id, "assistant", text)
            else:
                self._remove_bubble(self.cur)
        self.cur = None
        self._relabel_regen()
        self.refresh_list()
        self.ctx.data_changed.emit()

    def on_fail(self, msg):
        self._finish_ui()
        partial = self.buf
        if self.cur:
            if partial.strip():
                self.cur.set_text(partial)
                self.cur.msg_id = self.ctx.storage.add_message(self.conv_id, "assistant", partial)
            else:
                self._remove_bubble(self.cur)
        self.cur = None
        self._add("error", msg)
        self._relabel_regen()

    def stop(self):
        if self.worker:
            self.worker.cancel()

    def _remove_bubble(self, bubble):
        for w in list(self.bubbles):
            if w.bubble is bubble:
                self.bubbles.remove(w)
                w.setParent(None)
                w.deleteLater()

    def regenerate(self):
        if self.worker or not self.conv_id:
            return
        msgs = self.ctx.storage.messages(self.conv_id)
        if not msgs or msgs[-1]["role"] != "assistant":
            return
        self.ctx.storage.delete_message(msgs[-1]["id"])
        for w in reversed(self.bubbles):
            if w.bubble.role == "assistant":
                self._remove_bubble(w.bubble)
                break
        self.start_stream()

    def shutdown(self):
        self.stop()
