"""Shared UI building blocks."""
import os
import subprocess
import sys

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSlider, QVBoxLayout, QWidget,
                             QGraphicsDropShadowEffect)

from engine.file_generator import human_size  # noqa: F401  (re-export)


def open_path(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - user-initiated open
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def reveal(path):
    p = str(path)
    if sys.platform.startswith("win") and os.path.isfile(p):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
    else:
        open_path(p if os.path.isdir(p) else os.path.dirname(p))


def button(text, primary=False, danger=False, flat=False, callback=None, tip=None):
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        b.setObjectName("Primary")
    elif danger:
        b.setObjectName("Danger")
    elif flat:
        b.setObjectName("Flat")
    if callback:
        b.clicked.connect(callback)
    if tip:
        b.setToolTip(tip)
    return b


def label(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


class Card(QFrame):
    def __init__(self, parent=None, margins=(18, 16, 18, 16), spacing=10):
        super().__init__(parent)
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(*margins)
        self.lay.setSpacing(spacing)


class Page(QWidget):
    """Base page: title + subtitle header, content layout in self.body."""

    def __init__(self, ctx, title, subtitle=""):
        super().__init__()
        self.ctx = ctx
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        root.setSpacing(14)
        if title:
            root.addWidget(label(title, "H1"))
        if subtitle:
            root.addWidget(label(subtitle, "Muted", True))
        self.body = QVBoxLayout()
        self.body.setSpacing(14)
        root.addLayout(self.body, 1)

    def on_show(self):
        pass


class Spinner(QWidget):
    """Animated loading indicator (arc)."""

    def __init__(self, size=22, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.hide()

    def start(self):
        self.show()
        self.timer.start()

    def stop(self):
        self.timer.stop()
        self.hide()

    def _tick(self):
        self.angle = (self.angle + 7) % 360
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#e8eef8"), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6)
        p.drawArc(r, -self.angle * 16, 100 * 16)


class AnimatedBar(QProgressBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRange(0, 100)
        self.setValue(0)
        self.setFormat("%p%")
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(350)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_target(self, v):
        self._anim.stop()
        self._anim.setStartValue(self.value())
        self._anim.setEndValue(int(max(0, min(100, v))))
        self._anim.start()

    def reset_now(self):
        self._anim.stop()
        self.setValue(0)


def glow(widget, color="#5ec8ff", radius=22):
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(radius)
    eff.setOffset(0, 0)
    eff.setColor(QColor(color))
    widget.setGraphicsEffect(eff)


def fmt_eta(sec):
    if sec is None:
        return ""
    sec = int(sec)
    return f"~{sec // 3600}h {sec % 3600 // 60}m left" if sec >= 3600 else (f"~{sec // 60}m {sec % 60}s left" if sec >= 60 else f"~{sec}s left")


class VideoPreview(QWidget):
    """QtMultimedia player with play/pause + seek; degrades gracefully if unavailable."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.player = None
        try:
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PyQt6.QtMultimediaWidgets import QVideoWidget
            self.view = QVideoWidget()
            self.view.setMinimumHeight(220)
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.view)
            lay.addWidget(self.view, 1)
            row = QHBoxLayout()
            self.btn = button("Play", callback=self.toggle)
            self.slider = QSlider(Qt.Orientation.Horizontal)
            self.slider.sliderMoved.connect(self.player.setPosition)
            self.player.positionChanged.connect(self._pos)
            self.player.durationChanged.connect(lambda d: self.slider.setRange(0, d))
            row.addWidget(self.btn)
            row.addWidget(self.slider, 1)
            lay.addLayout(row)
        except Exception:
            self.note = label("In-app preview is unavailable (QtMultimedia not found). Use Open Video.", "Muted", True)
            lay.addWidget(self.note)

    def _pos(self, p):
        if not self.slider.isSliderDown():
            self.slider.setValue(p)

    def load(self, path):
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.btn.setText("Play")
            self.player.pause()

    def toggle(self):
        if not self.player:
            return
        from PyQt6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.btn.setText("Play")
        else:
            self.player.play()
            self.btn.setText("Pause")

    def stop(self):
        if self.player:
            self.player.stop()
