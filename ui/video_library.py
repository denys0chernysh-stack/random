import time
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox

from .widgets import Card, Page, VideoPreview, button, human_size, label, open_path, reveal


class VideoLibraryPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Video Library", "Every video Rain AI generated.")
        row = QHBoxLayout()
        row.setSpacing(12)
        self.body.addLayout(row, 1)
        left = Card()
        self.list = QListWidget()
        self.list.itemSelectionChanged.connect(self.select)
        left.lay.addWidget(self.list, 1)
        left.setFixedWidth(380)
        row.addWidget(left)
        right = Card()
        self.preview = VideoPreview()
        right.lay.addWidget(self.preview, 1)
        self.info = label("Select a video.", "Muted", True)
        right.lay.addWidget(self.info)
        b = QHBoxLayout()
        b.addWidget(button("Open Video", callback=self.open_video))
        b.addWidget(button("Open Folder", callback=self.open_folder))
        b.addWidget(button("Remove from Library", callback=lambda: self.delete(False)))
        b.addWidget(button("Delete File", danger=True, callback=lambda: self.delete(True)))
        right.lay.addLayout(b)
        row.addWidget(right, 1)
        ctx.data_changed.connect(self.refresh)
        self.refresh()

    def on_show(self):
        self.refresh()

    def refresh(self):
        self.list.clear()
        for v in self.ctx.storage.list_videos():
            ok = Path(v["path"]).exists()
            it = QListWidgetItem(f"{Path(v['path']).name}{'' if ok else '  (missing)'}\n{time.strftime('%b %d, %H:%M', time.localtime(v['created']))} · {v['duration'] or 0:.0f}s · {v['width']}x{v['height']}")
            it.setData(Qt.ItemDataRole.UserRole, v)
            self.list.addItem(it)

    def cur(self):
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def select(self):
        v = self.cur()
        if not v:
            return
        p = Path(v["path"])
        if p.exists():
            self.preview.load(p)
            self.info.setText(f"{v['prompt'] or ''}\n\n{v['duration'] or 0:.1f} s · {v['width']}x{v['height']} · {v['fps'] or 0:.0f} FPS · {human_size(p.stat().st_size)}\n{p}")
        else:
            self.preview.stop()
            self.info.setText("This file no longer exists on disk.")

    def open_video(self):
        v = self.cur()
        if v and Path(v["path"]).exists():
            open_path(v["path"])

    def open_folder(self):
        v = self.cur()
        if v:
            reveal(v["path"])

    def delete(self, with_file):
        v = self.cur()
        if not v:
            return
        msg = "Delete this video file from disk AND the library?" if with_file else "Remove this video from the library (the file stays on disk)?"
        if QMessageBox.question(self, "Confirm", msg) != QMessageBox.StandardButton.Yes:
            return
        self.preview.stop()
        if with_file:
            try:
                Path(v["path"]).unlink(missing_ok=True)
            except OSError as exc:
                QMessageBox.warning(self, "Delete", str(exc))
                return
        self.ctx.storage.delete_video(v["id"])
        self.ctx.data_changed.emit()

    def shutdown(self):
        self.preview.stop()
