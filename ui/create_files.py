"""Create Files: the AI writes real files and projects."""
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QTableWidget,
                             QTableWidgetItem, QHeaderView, QAbstractItemView)

from engine import file_generator as fg
from engine.ai_assistant_engine import FILE_PROMPT
from workers.base import launch
from workers.chat_worker import ChatWorker
from . import file_actions
from .widgets import Card, Page, Spinner, button, human_size, label, open_path, reveal


class CreateFilesPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Create Files",
                         "Describe what you want. The AI writes the content and Rain AI creates the real files - nothing is run automatically.")
        self.worker = None
        self.project = None
        self.results = []
        row = QHBoxLayout()
        row.setSpacing(12)
        self.body.addLayout(row, 1)

        left = Card()
        left.lay.addWidget(label("What should I create?", "H2"))
        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText('e.g. "Create a Python calculator", "Make an HTML website for a bakery", '
                                       '"Create a Word document explaining logic gates", "Make an Excel budget spreadsheet"')
        left.lay.addWidget(self.prompt, 1)
        r = QHBoxLayout()
        r.addWidget(label("Preferred format"))
        self.fmt = QComboBox()
        self.fmt.addItem("Auto (AI decides)")
        for e in fg.SUPPORTED:
            self.fmt.addItem(e.upper(), e)
        r.addWidget(self.fmt, 1)
        left.lay.addLayout(r)
        r2 = QHBoxLayout()
        self.folder = QLineEdit(str(ctx.settings.workspace_dir()))
        r2.addWidget(self.folder, 1)
        r2.addWidget(button("Browse...", callback=self.browse))
        left.lay.addWidget(label("Workspace folder (files are only written here)", "Muted"))
        left.lay.addLayout(r2)
        r3 = QHBoxLayout()
        self.go = button("✨  Create Files", primary=True, callback=self.start)
        self.stop = button("Cancel", danger=True, callback=self.cancel)
        self.stop.hide()
        self.spin = Spinner()
        r3.addWidget(self.go)
        r3.addWidget(self.stop)
        r3.addWidget(self.spin)
        r3.addStretch(1)
        left.lay.addLayout(r3)
        self.status = label("", "Muted", True)
        left.lay.addWidget(self.status)
        row.addWidget(left, 4)

        right = Card()
        right.lay.addWidget(label("Created files", "H2"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["File", "Type", "Size"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.itemSelectionChanged.connect(self.show_preview)
        right.lay.addWidget(self.table, 2)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("Preview")
        right.lay.addWidget(self.preview, 3)
        b = QHBoxLayout()
        self.b_open = button("Open File", callback=self.open_sel)
        self.b_save = button("Save As...", callback=self.save_sel)
        self.b_run = button("Run... (asks first)", callback=self.run_sel)
        self.b_folder = button("Open Folder", callback=self.open_folder)
        for x in (self.b_open, self.b_save, self.b_run, self.b_folder):
            b.addWidget(x)
        right.lay.addLayout(b)
        row.addWidget(right, 5)

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Workspace folder", self.folder.text())
        if d:
            self.folder.setText(d)
            self.ctx.settings.set("workspace_dir", d)

    def start(self):
        text = self.prompt.toPlainText().strip()
        if not text or self.worker:
            return
        if not self.ctx.model_name():
            QMessageBox.information(self, "No AI model", "Pick or download a chat model first (Settings > AI Assistant).")
            return
        user = text
        sel = self.fmt.currentData()
        if sel:
            user += f"\n\nCreate the main deliverable as a .{sel} file."
        w = ChatWorker(self.ctx.provider(), self.ctx.model_name(),
                       [{"role": "system", "content": FILE_PROMPT}, {"role": "user", "content": user}])
        w.chunk.connect(self.on_chunk)
        self.worker, self.text, self.request = w, "", text
        self.go.setEnabled(False)
        self.stop.show()
        self.spin.start()
        self.status.setText("AI is generating the files...")
        launch(w, finished=self.on_done, failed=self.on_fail)

    def on_chunk(self, piece):
        self.text += piece
        self.status.setText(f"AI is generating the files... ({len(self.text):,} characters)")

    def _idle(self):
        self.worker = None
        self.go.setEnabled(True)
        self.stop.hide()
        self.spin.stop()

    def on_fail(self, msg):
        self._idle()
        self.status.setText("")
        QMessageBox.warning(self, "Could not generate files", msg)

    def cancel(self):
        if self.worker:
            self.worker.cancel()

    def on_done(self, res):
        self._idle()
        if isinstance(res, dict) and res.get("cancelled"):
            self.status.setText("Cancelled.")
            return
        text = (res or {}).get("text") or self.text
        if isinstance(res, dict) and res.get("stopped"):
            self.status.setText("Stopped.")
            return
        summary, files = fg.parse_blocks(text)
        if not files:
            self.status.setText("The model did not return files in the expected format. Try again, or use a larger model.")
            self.preview.setPlainText(text[:6000])
            return
        try:
            root = Path(self.folder.text() or self.ctx.settings.workspace_dir())
            proj, results, errors = fg.create_project(root, self.request, files)
        except Exception as exc:
            QMessageBox.warning(self, "File creation failed", str(exc))
            return
        self.project, self.results = proj, results
        for r in results:
            self.ctx.storage.add_file(r["path"], r["name"], r["kind"], r["size"], proj.name, self.request)
        self.ctx.data_changed.emit()
        self.table.setRowCount(0)
        for r in results:
            i = self.table.rowCount()
            self.table.insertRow(i)
            self.table.setItem(i, 0, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 1, QTableWidgetItem(r["kind"].upper()))
            self.table.setItem(i, 2, QTableWidgetItem(human_size(r["size"])))
        msg = (summary + "\n" if summary else "") + f"Created {len(results)} file(s) in {proj}"
        if errors:
            msg += "\nSkipped: " + "; ".join(errors)
        self.status.setText(msg)
        if results:
            self.table.selectRow(0)

    def _sel(self):
        rows = self.table.selectionModel().selectedRows()
        return self.results[rows[0].row()] if rows else None

    def show_preview(self):
        r = self._sel()
        if r:
            self.preview.setPlainText(fg.preview(r["path"]))
            self.b_run.setEnabled(r["kind"] in fg.RUNNABLE)

    def open_sel(self):
        r = self._sel()
        if r:
            file_actions.open_file(self, r["path"])

    def save_sel(self):
        r = self._sel()
        if r:
            d = file_actions.save_as(self, r["path"])
            if d:
                self.status.setText(f"Saved a copy to {d}")

    def run_sel(self):
        r = self._sel()
        if r:
            file_actions.run_with_permission(self, r["path"])

    def open_folder(self):
        if self.project:
            open_path(self.project)

    def shutdown(self):
        self.cancel()
