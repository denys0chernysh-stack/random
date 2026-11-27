"""Dark translucent glass theme."""
THEMES = {  # name: (accent, accent2, overlay alpha)
    "Rain Dark": ("#f2f5fa", "#aeb7c6", 85),
    "Midnight Violet": ("#b197fc", "#f783ac", 120),
    "Emerald Storm": ("#38d9a9", "#4dabf7", 105),
}
_QSS = """
* { font-family: "Segoe UI", "Inter", "Helvetica Neue", sans-serif; font-size: 13px; color: #e8eef8; }
QMainWindow, QWidget#Root, QStackedWidget { background: transparent; }
QWidget { selection-background-color: @A@; selection-color: #04111c; }
QLabel { background: transparent; }
QLabel#Muted { color: #8fa0b8; }
QLabel#H1 { font-size: 28px; font-weight: 700; }
QLabel#H2 { font-size: 17px; font-weight: 600; }
QLabel#Accent { color: @A@; font-weight: 600; }
QLabel#Error { color: #ff8a8a; }
QFrame#Sidebar { background: rgba(8,9,12,205); border-right: 1px solid rgba(255,255,255,16); }
QFrame#Card { background: rgba(16,18,24,150); border: 1px solid rgba(255,255,255,42); border-radius: 18px; }
QFrame#BubbleUser { background: rgba(94,140,255,70); border: 1px solid rgba(120,170,255,90); border-radius: 14px; }
QFrame#BubbleAI { background: rgba(10,14,24,200); border: 1px solid rgba(255,255,255,30); border-radius: 14px; }
QFrame#BubbleErr { background: rgba(120,30,30,150); border: 1px solid rgba(255,120,120,120); border-radius: 14px; }
QFrame#Indicator { background: @A@; border-radius: 2px; }
QPushButton { background: rgba(255,255,255,18); border: 1px solid rgba(255,255,255,34); border-radius: 10px; padding: 8px 16px; }
QPushButton:hover { background: rgba(255,255,255,34); border-color: @A@; }
QPushButton:pressed { background: rgba(255,255,255,12); }
QPushButton:disabled { color: #6b7686; background: rgba(255,255,255,8); border-color: rgba(255,255,255,14); }
QPushButton#Primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @A@, stop:1 @B@); color: #04111c; font-weight: 700; border: none; }
QPushButton#Primary:hover { background: @A@; }
QPushButton#Primary:disabled { background: rgba(255,255,255,20); color: #6b7686; }
QPushButton#Danger { background: rgba(220,70,70,150); border: 1px solid rgba(255,120,120,120); }
QPushButton#Danger:hover { background: rgba(240,80,80,210); }
QPushButton#Flat { background: transparent; border: none; padding: 3px 8px; color: #8fa0b8; }
QPushButton#Flat:hover { color: @A@; }
QPushButton#Nav { text-align: left; padding: 12px 16px; border: none; border-radius: 12px; background: transparent; font-size: 14px; }
QPushButton#Nav:hover { background: rgba(255,255,255,22); }
QPushButton#Nav:checked { background: rgba(255,255,255,40); font-weight: 600; }
QPushButton#Shortcut { border-radius: 18px; background: rgba(16,18,24,150); border: 1px solid rgba(255,255,255,42); }
QPushButton#Shortcut:hover { border-color: rgba(255,255,255,130); background: rgba(40,44,54,170); }
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox { background: rgba(5,8,14,175); border: 1px solid rgba(255,255,255,32); border-radius: 8px; padding: 6px 10px; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border-color: @A@; }
QTextBrowser#Bare { background: transparent; border: none; padding: 0; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: #0c121c; border: 1px solid rgba(255,255,255,40); selection-background-color: rgba(94,200,255,60); padding: 4px; }
QListWidget, QTreeWidget, QTableWidget { background: rgba(5,8,14,160); border: 1px solid rgba(255,255,255,28); border-radius: 10px; outline: 0; alternate-background-color: rgba(255,255,255,6); }
QListWidget::item { padding: 9px; border-radius: 8px; }
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected { background: rgba(94,200,255,55); color: white; }
QListWidget::item:hover { background: rgba(255,255,255,18); }
QHeaderView::section { background: rgba(255,255,255,14); border: none; padding: 6px 8px; font-weight: 600; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,55); border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,95); }
QScrollBar:horizontal { background: transparent; height: 10px; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,55); border-radius: 4px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QProgressBar { background: rgba(255,255,255,20); border-radius: 8px; text-align: center; min-height: 16px; max-height: 16px; border: none; color: white; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @A@, stop:1 @B@); border-radius: 8px; }
QSlider::groove:horizontal { height: 6px; background: rgba(255,255,255,34); border-radius: 3px; }
QSlider::sub-page:horizontal { background: @A@; border-radius: 3px; }
QSlider::handle:horizontal { background: white; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }
QTabWidget::pane { border: 1px solid rgba(255,255,255,28); border-radius: 12px; background: rgba(12,16,26,160); top: -1px; }
QTabBar::tab { padding: 9px 18px; background: transparent; color: #8fa0b8; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: white; border-bottom: 2px solid @A@; }
QTabBar::tab:hover { color: white; }
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid rgba(255,255,255,60); background: rgba(5,8,14,175); }
QCheckBox::indicator:checked { background: @A@; }
QRadioButton::indicator { width: 14px; height: 14px; border-radius: 8px; border: 1px solid rgba(255,255,255,60); background: rgba(5,8,14,175); }
QRadioButton::indicator:checked { background: @A@; }
QDialog, QMessageBox, QInputDialog, QFileDialog { background: #0c121c; }
QToolTip { background: #0c121c; color: #e8eef8; border: 1px solid @A@; padding: 5px; }
QFrame#TitleBar { background: rgba(8,9,12,190); border-bottom: 1px solid rgba(255,255,255,14); }
QFrame#StatusCard { background: rgba(255,255,255,10); border: 1px solid rgba(255,255,255,42); border-radius: 14px; }
QLabel#Dot { background: #2ee66b; border-radius: 6px; min-width: 12px; max-width: 12px; min-height: 12px; max-height: 12px; }
QLabel#Hero { font-size: 76px; font-weight: 700; }
QLabel#Sub { font-size: 28px; color: #cfd6e4; }
QLabel#CardTitle { font-size: 20px; font-weight: 600; }
QPushButton#WinBtn { background: transparent; border: none; border-radius: 0; padding: 0; min-width: 62px; max-width: 62px; min-height: 40px; }
QPushButton#WinBtn:hover { background: rgba(255,255,255,26); }
QPushButton#WinClose { background: transparent; border: none; border-radius: 0; padding: 0; min-width: 62px; max-width: 62px; min-height: 40px; }
QPushButton#WinClose:hover { background: #e5484d; }
QPushButton#Row { background: transparent; border: none; border-radius: 10px; padding: 0; text-align: left; }
QPushButton#Row:hover { background: rgba(255,255,255,20); }
QPushButton#Send { background: rgba(255,255,255,38); border: 1px solid rgba(255,255,255,50); border-radius: 10px; min-width: 62px; max-width: 62px; min-height: 48px; max-height: 48px; padding: 0; }
QPushButton#Send:hover { background: rgba(255,255,255,70); }
QLineEdit#Ask { background: transparent; border: none; font-size: 19px; padding: 10px 14px; }
QMenu { background: #0c121c; border: 1px solid rgba(255,255,255,40); padding: 4px; }
QMenu::item { padding: 6px 22px; border-radius: 6px; }
QMenu::item:selected { background: rgba(94,200,255,55); }
"""


def accent(theme):
    return THEMES.get(theme, THEMES["Rain Dark"])


def qss(theme="Rain Dark"):
    a, b, _ = accent(theme)
    return _QSS.replace("@A@", a).replace("@B@", b)


def overlay_alpha(theme):
    return accent(theme)[2]
