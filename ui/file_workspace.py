"""File Workspace: browse, preview, open, save-as, delete and organise generated files."""
import time
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QHBoxLayout, QInputDialog, QMessageBox, QPlainTextEdit, QTreeWidget, QTreeWidgetItem, QHeaderView)

from engine import file_generator as fg
from . import file_actions
from .widgets import Card, Page, button, human_size, label, open_path


class FileWorkspacePage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "File Workspace", "Everything Rain AI created. Rain AI only touches files inside your workspace folder.")
        self.path_label = label("", "Muted")
        self.body.addWidget(self.path_label)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.body.addLayout(row, 1)
        left = Card()
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Name", "Type", "Created", "Size"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self.show_preview)
        self.tree.itemDoubleClicked.connect(lambda *_: self.open_sel())
        left.lay.addWidget(self.tree, 1)
        b = QHBoxLayout()
        for text, cb, kw in [("Open", self.open_sel, {}), ("Save As...", self.save_sel, {}), ("New Folder", self.new_folder, {}),
                             ("Refresh", self.refresh, {}), ("Delete", self.delete_sel, {"danger": True})]:
            b.addWidget(button(text, callback=cb, **kw))
        left.lay.addLayout(b)
        row.addWidget(left, 5)
        right = Card()
        right.lay.addWidget(label("Preview", "H2"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        right.lay.addWidget(self.preview, 1)
        right.lay.addWidget(button("Open Workspace Folder", callback=lambda: open_path(self.root())))
        self.run_btn = button("Run... (asks first)", callback=self.run_sel)
        right.lay.addWidget(self.run_btn)
        row.addWidget(right, 4)
        ctx.data_changed.connect(self.refresh)
        self.refresh()

    def root(self):
        r = self.ctx.settings.workspace_dir()
        r.mkdir(parents=True, exist_ok=True)
        return r

    def on_show(self):
        self.refresh()

    def refresh(self):
        root = self.root()
        self.path_label.setText(f"Workspace: {root}")
        self.tree.clear()
        self._fill(self.tree.invisibleRootItem(), root, 0)
        self.tree.expandToDepth(0)

    def _fill(self, parent, folder, depth):
        if depth > 6:
            return
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        for p in entries:
            if p.name.startswith("."):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            it = QTreeWidgetItem(parent, [("📁 " if p.is_dir() else "") + p.name, "Folder" if p.is_dir() else p.suffix.lstrip(".").upper(),
                                          time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_ctime)), "" if p.is_dir() else human_size(st.st_size)])
            it.setData(0, Qt.ItemDataRole.UserRole, str(p))
            if p.is_dir():
                self._fill(it, p, depth + 1)

    def _sel(self):
        it = self.tree.currentItem()
        return Path(it.data(0, Qt.ItemDataRole.UserRole)) if it else None

    def show_preview(self):
        p = self._sel()
        if p and p.is_file():
            self.preview.setPlainText(fg.preview(p))
            self.run_btn.setEnabled(p.suffix.lower().lstrip(".") in fg.RUNNABLE)
        else:
            self.preview.clear()

    def open_sel(self):
        p = self._sel()
        if p:
            file_actions.open_file(self, p)

    def run_sel(self):
        p = self._sel()
        if p and p.is_file() and fg.inside(self.root(), p):
            file_actions.run_with_permission(self, p)

    def save_sel(self):
        p = self._sel()
        if p and p.is_file():
            file_actions.save_as(self, p)

    def new_folder(self):
        base = self._sel()
        base = base if base and base.is_dir() else (base.parent if base else self.root())
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if not ok or not name.strip():
            return
        try:
            target = fg.safe_join(self.root(), str(base.relative_to(self.root()) / name.strip()) if base != self.root() else name.strip())
            if target.exists():
                QMessageBox.information(self, "New folder", "That folder already exists.")
                return
            target.mkdir(parents=True)
        except Exception as exc:
            QMessageBox.warning(self, "New folder", str(exc))
        self.refresh()

    def delete_sel(self):
        p = self._sel()
        if not p or not fg.inside(self.root(), p) or p.resolve() == self.root().resolve():
            return
        if QMessageBox.question(self, "Delete", f"Permanently delete '{p.name}'?" + ("\nThis removes the folder and everything inside it." if p.is_dir() else "")) \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            if p.is_dir():
                import shutil
                shutil.rmtree(p)
            else:
                p.unlink()
                self.ctx.storage.delete_file_record(p)
        except OSError as exc:
            QMessageBox.warning(self, "Delete", str(exc))
        self.ctx.data_changed.emit()
        self.refresh()
