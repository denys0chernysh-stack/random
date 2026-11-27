"""Main window: animated GIF background, sidebar navigation, stacked pages."""
import os

from PyQt6.QtCore import QAbstractAnimation, QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QMovie, QPainter
from PyQt6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                             QPushButton, QSizeGrip, QStackedWidget, QVBoxLayout, QWidget)
from PyQt6.QtCore import QSize

from config.settings import default_bg_path, resource_path
from engine.logger import get_logger
from workers import hardware_worker
from workers.base import launch, shutdown_all
from . import styles
from .icons import icon, pixmap

log = get_logger("ui")


class BackgroundWidget(QWidget):
    """Paints the user's animated GIF behind everything ("cover" scaling) + a dark veil for readable text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Root")
        self.movie = None
        self.path = ""
        self.veil = 120
        self.error = ""

    def set_veil(self, alpha):
        self.veil = alpha
        self.update()

    def load(self, path):
        """Returns True if `path` is a valid animated/static GIF and is now playing."""
        m = QMovie(path)
        if not path or not os.path.isfile(path) or not m.isValid():
            return False
        m.setCacheMode(QMovie.CacheMode.CacheAll)  # decode once, loop smoothly
        if self.movie is not None:
            self.movie.stop()
            self.movie.deleteLater()
        self.movie, self.path = m, path
        m.setParent(self)
        m.frameChanged.connect(self.update)
        m.finished.connect(m.start)  # guarantee endless looping even if the GIF has loop=1
        m.start()
        self.update()
        return True

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(6, 9, 15))
        if self.movie is not None:
            pm = self.movie.currentPixmap()
            if not pm.isNull():
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                scale = max(self.width() / pm.width(), self.height() / pm.height())  # cover, no distortion
                sw, sh = self.width() / scale, self.height() / scale
                src = QRectF((pm.width() - sw) / 2, (pm.height() - sh) / 2, sw, sh)
                p.drawPixmap(QRectF(self.rect()), pm, src)
        p.fillRect(self.rect(), QColor(4, 7, 13, self.veil))


class TitleBar(QFrame):
    """Custom frameless title bar: brand, drag-to-move, minimize / maximize / close."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("TitleBar")
        self.setFixedHeight(66)
        row = QHBoxLayout(self)
        row.setContentsMargins(22, 0, 0, 0)
        row.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(pixmap("cloud", 40))
        name = QLabel("Rain AI")
        name.setStyleSheet("font-size:19px;font-weight:600;")
        row.addWidget(ic)
        row.addWidget(name)
        row.addStretch(1)
        for nm, obj, cb in (("minimize", "WinBtn", win.showMinimized), ("maximize", "WinBtn", self.toggle), ("close", "WinClose", win.close)):
            b = QPushButton()
            b.setObjectName(obj)
            b.setIcon(icon(nm, 22))
            b.setIconSize(QSize(22, 22))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(cb)
            row.addWidget(b)

    def toggle(self):
        self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        self.toggle()


class Sidebar(QFrame):
    def __init__(self, items, on_select):
        super().__init__()
        self.setObjectName("Sidebar")
        self.setFixedWidth(256)
        self.buttons = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 22, 14, 16)
        lay.setSpacing(4)
        for key, text, ic in items:
            b = QPushButton("   " + text)
            b.setObjectName("Nav")
            b.setIcon(icon(ic, 24))
            b.setIconSize(QSize(24, 24))
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: on_select(k))
            lay.addWidget(b)
            self.buttons[key] = b
        lay.addStretch(1)
        card = QFrame()
        card.setObjectName("StatusCard")
        cr = QHBoxLayout(card)
        cr.setContentsMargins(14, 12, 14, 12)
        cr.setSpacing(12)
        dot = QLabel()
        dot.setObjectName("Dot")
        col = QVBoxLayout()
        col.setSpacing(0)
        self.status_title = QLabel("Starting...")
        self.status_title.setStyleSheet("font-size:15px;font-weight:600;")
        self.status_sub = QLabel("Detecting hardware")
        self.status_sub.setObjectName("Muted")
        col.addWidget(self.status_title)
        col.addWidget(self.status_sub)
        cr.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        cr.addLayout(col, 1)
        lay.addWidget(card)

    def set_status(self, title, sub):
        self.status_title.setText(title)
        self.status_sub.setText(sub)

    def select(self, key, animate=True):
        for k, b in self.buttons.items():
            b.setChecked(k == key)


class MainWindow(QMainWindow):
    def __init__(self, ctx, app):
        super().__init__()
        self.ctx, self.app = ctx, app
        self.setWindowTitle("Rain AI")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.resize(1400, 880)
        self.setMinimumSize(1120, 720)
        icon = resource_path("assets/icons/rain_ai.ico")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))

        self.bg = BackgroundWidget()
        self.setCentralWidget(self.bg)
        outer = QVBoxLayout(self.bg)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.titlebar = TitleBar(self)
        outer.addWidget(self.titlebar)
        row = QHBoxLayout()
        row.setSpacing(0)
        outer.addLayout(row, 1)
        self.grip = QSizeGrip(self.bg)

        from .about import AboutPage
        from .ai_assistant import AIAssistantPage
        from .create_files import CreateFilesPage
        from .dashboard import DashboardPage
        from .file_workspace import FileWorkspacePage
        from .general_settings import GeneralSettingsPage
        from .hardware_settings import HardwareSettingsPage
        from .model_manager import ModelManagerPage
        from .storyboard import StoryboardPage
        from .video_creator import VideoCreatorPage
        from .video_library import VideoLibraryPage

        self.spec = [
            ("home", "Home", "home", DashboardPage), ("chat", "AI Assistant", "chat", AIAssistantPage),
            ("files", "Create Files", "file", CreateFilesPage), ("video", "Create Video", "video", VideoCreatorPage),
            ("story", "Storyboard", "clapper", StoryboardPage), ("library", "Video Library", "library", VideoLibraryPage),
            ("workspace", "File Workspace", "folder", FileWorkspacePage), ("hardware", "Hardware Settings", "chip", HardwareSettingsPage),
            ("models", "Model Manager", "cube", ModelManagerPage), ("settings", "General Settings", "settings", GeneralSettingsPage),
            ("about", "About Rain AI", "info", AboutPage)]
        self.sidebar = Sidebar([(k, t, i) for k, t, i, _ in self.spec], self.go)
        row.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        row.addWidget(self.stack, 1)
        self.pages, self.index = {}, {}
        for k, _t, _i, cls in self.spec:
            page = cls(ctx)
            self.pages[k] = page
            self.index[k] = self.stack.addWidget(page)

        ctx.navigate.connect(self.go)
        ctx.background_changed.connect(self.apply_background)
        ctx.theme_changed.connect(self.apply_theme)
        self.apply_theme(ctx.settings.get("theme"))
        self.load_background(startup=True)
        self.current = None
        QTimer.singleShot(0, lambda: self.go("home", animate=False))
        QTimer.singleShot(400, self.detect_hardware)
        if ctx.settings.warning:
            QTimer.singleShot(800, lambda: QMessageBox.information(self, "Settings restored", ctx.settings.warning))

    # ---- background
    def load_background(self, startup=False):
        custom = self.ctx.settings.get("background_path")
        if custom and self.bg.load(custom):
            return
        if custom and startup:
            log.warning("Saved background %s is missing/invalid; using the default GIF", custom)
        if not self.bg.load(default_bg_path()):
            self.bg.error = "Default rain_bg.gif could not be loaded. Run generate_background.py to create a fallback."
            log.error(self.bg.error)

    def apply_background(self, _path=""):
        self.load_background()

    def apply_theme(self, name):
        self.app.setStyleSheet(styles.qss(name))
        self.bg.set_veil(styles.overlay_alpha(name))

    # ---- navigation
    def go(self, key, animate=True):
        if key not in self.index or key == self.current:
            return
        self.current = key
        self.sidebar.select(key, animate)
        page = self.pages[key]
        self.stack.setCurrentIndex(self.index[key])
        page.on_show()
        if animate:
            eff = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(eff)
            a = QPropertyAnimation(eff, b"opacity", page)
            a.setDuration(240)
            a.setStartValue(0.0)
            a.setEndValue(1.0)
            a.finished.connect(lambda p=page: p.setGraphicsEffect(None))
            a.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)

    # ---- hardware at startup
    def detect_hardware(self):
        w = hardware_worker.HardwareWorker(str(self.ctx.settings.model_dir()))
        launch(w, finished=self.on_hardware, failed=self.on_hardware_failed)

    def on_hardware(self, info):
        if isinstance(info, dict) and "gpu_name" in info:
            self.ctx.set_hardware(info)
            self.sidebar.set_status("Ready", f"{info['gpu_name']} · {info['vram_gb']:.0f} GB")

    def on_hardware_failed(self, msg):
        log.error("hardware detection failed: %s", msg)
        self.sidebar.set_status("Ready", "Hardware detection failed")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grip.move(self.bg.width() - self.grip.width(), self.bg.height() - self.grip.height())
        self.grip.raise_()

    def closeEvent(self, e):
        for p in self.pages.values():
            if hasattr(p, "shutdown"):
                p.shutdown()
        shutdown_all()
        e.accept()
