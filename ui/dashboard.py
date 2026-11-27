"""Home dashboard: hero, shortcut cards, recent activity, quick-ask bar."""
import time
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from engine.ai_provider import active_model
from .icons import icon, pixmap
from .widgets import Card, Page, button, human_size, label


def ago(ts):
    d = max(0, time.time() - (ts or 0))
    if d < 60:
        return "just now"
    if d < 3600:
        return f"{int(d // 60)} min ago"
    if d < 86400:
        h = int(d // 3600)
        return f"{h} hour{'s' if h > 1 else ''} ago"
    n = int(d // 86400)
    return f"{n} day{'s' if n > 1 else ''} ago"


def _pm_label(name, size):
    l = QLabel()
    l.setPixmap(pixmap(name, size))
    l.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return l


class ShortcutCard(QPushButton):
    def __init__(self, icon_name, title, sub, cb):
        super().__init__()
        self.setObjectName("Shortcut")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(6)
        lay.addWidget(_pm_label(icon_name, 46), 0, Qt.AlignmentFlag.AlignHCenter)
        t = label(title, "CardTitle")
        s = label(sub, "Muted")
        for w in (t, s):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        self.clicked.connect(cb)


class RowButton(QPushButton):
    def __init__(self, icon_name, text, right, cb):
        super().__init__()
        self.setObjectName("Row")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(46)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 10, 4)
        lay.setSpacing(14)
        ic = _pm_label(icon_name, 24)
        t = QLabel(text)
        t.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        r = QLabel(right)
        r.setObjectName("Muted")
        for w in (t, r):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(ic)
        lay.addWidget(t, 1)
        lay.addWidget(r)
        self.clicked.connect(cb)


class RecentCard(Card):
    def __init__(self, icon_name, title, target, ctx):
        super().__init__(margins=(18, 16, 18, 14), spacing=4)
        head = QHBoxLayout()
        head.addWidget(_pm_label(icon_name, 26))
        head.addWidget(label(title, "H2"))
        head.addStretch(1)
        va = button("View All", flat=True, callback=lambda: ctx.navigate.emit(target))
        va.setIcon(icon("arrow-right", 16))
        va.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        va.setStyleSheet("color:#e8eef8;font-weight:600;")
        head.addWidget(va)
        self.lay.addLayout(head)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        self.lay.addLayout(self.rows)
        self.lay.addStretch(1)
        self.target, self.ctx = target, ctx

    def fill(self, entries):
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not entries:
            self.rows.addWidget(label("Nothing yet", "Muted"))
        for ic, text, right in entries:
            self.rows.addWidget(RowButton(ic, text, right, lambda _=False, t=self.target: self.ctx.navigate.emit(t)))


class DashboardPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "", "")
        self.body.setSpacing(16)
        hero = QHBoxLayout()
        hero.setSpacing(26)
        hero.addSpacing(10)
        hero.addWidget(_pm_label("cloud", 118), 0, Qt.AlignmentFlag.AlignVCenter)
        hero.addWidget(label("Rain AI", "Hero"), 0, Qt.AlignmentFlag.AlignVCenter)
        hero.addStretch(1)
        self.body.addLayout(hero)
        sub = label("Your all-in-one AI workspace", "Sub")
        sub.setContentsMargins(10, 0, 0, 0)
        self.body.addWidget(sub)
        self.status = label("", "Muted", True)
        self.status.setContentsMargins(10, 0, 0, 0)
        self.body.addWidget(self.status)

        cards = QHBoxLayout()
        cards.setSpacing(18)
        for ic, t, s, key in [("chat", "AI Assistant", "Chat with AI", "chat"), ("file", "Create Files", "Generate files", "files"),
                              ("video", "Create Video", "Make videos", "video"), ("clapper", "Storyboard", "Plan scenes", "story")]:
            cards.addWidget(ShortcutCard(ic, t, s, lambda _=False, k=key: ctx.navigate.emit(k)))
        self.body.addLayout(cards)

        recents = QHBoxLayout()
        recents.setSpacing(18)
        self.r_chats = RecentCard("clock", "Recent Chats", "chat", ctx)
        self.r_files = RecentCard("folder", "Recent Files", "workspace", ctx)
        self.r_videos = RecentCard("play-circle", "Recent Videos", "library", ctx)
        recents.addWidget(self.r_chats, 5)
        recents.addWidget(self.r_files, 5)
        recents.addWidget(self.r_videos, 5)
        self.body.addLayout(recents)
        self.body.addStretch(1)

        ask = Card(margins=(10, 8, 10, 8))
        row = QHBoxLayout()
        self.ask = QLineEdit()
        self.ask.setObjectName("Ask")
        self.ask.setPlaceholderText("Ask me anything...")
        self.ask.returnPressed.connect(self.submit)
        send = QPushButton()
        send.setObjectName("Send")
        send.setIcon(icon("send", 26))
        send.setIconSize(QSize(26, 26))
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.clicked.connect(self.submit)
        row.addWidget(self.ask, 1)
        row.addWidget(send)
        ask.lay.addLayout(row)
        self.body.addWidget(ask)

        ctx.hardware_changed.connect(self.refresh)
        ctx.data_changed.connect(self.refresh)
        ctx.settings_changed.connect(self.refresh)
        self.refresh()

    def submit(self):
        text = self.ask.text().strip()
        if text:
            self.ctx.pending_prompt = text
            self.ask.clear()
        self.ctx.navigate.emit("chat")

    def on_show(self):
        self.refresh()

    def refresh(self):
        c, hw = self.ctx, self.ctx.hw
        st = c.engine.models.status()
        video = "loaded" if st["loaded"] else ("installed" if st["downloaded"] else "not downloaded")
        model = active_model(c.settings.data)
        prov = "Ollama" if c.settings.get("provider") == "ollama" else "Online API"
        gpu = f"{hw['gpu_name']} · {hw['vram_gb']:.0f} GB VRAM · {hw['ram_total_gb']:.0f} GB RAM" if hw else "Detecting hardware..."
        self.status.setText(f"{gpu}   |   Video model: {video}   |   Chat: {prov}{' · ' + model if model else ' (no model selected)'}"
                            f"   |   Profile {c.hw_config.get('profile', '?')}")
        self.r_chats.fill([("chat", r["title"], ago(r["updated"])) for r in c.storage.list_conversations(3)])
        self.r_files.fill([("file", r["name"], ago(r["created"])) for r in c.storage.list_files(3)])
        self.r_videos.fill([("play-circle", Path(r["path"]).name, ago(r["created"])) for r in c.storage.list_videos(3)])
