"""Progress panel shared by Create Video and Storyboard."""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout

from .widgets import AnimatedBar, Card, Spinner, button, fmt_eta, label


class GenerationPanel(Card):
    cancel_requested = pyqtSignal()

    def __init__(self):
        super().__init__(spacing=8)
        top = QHBoxLayout()
        self.stage = label("Idle", "H2")
        self.spin = Spinner(24)
        top.addWidget(self.stage)
        top.addWidget(self.spin)
        top.addStretch(1)
        self.cancel_btn = button("Cancel", danger=True, callback=self.cancel_requested.emit)
        self.cancel_btn.setEnabled(False)
        top.addWidget(self.cancel_btn)
        self.lay.addLayout(top)
        self.bar = AnimatedBar()
        self.lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.clip = label("", "Accent")
        self.eta = label("", "Muted")
        row.addWidget(self.clip)
        row.addStretch(1)
        row.addWidget(self.eta)
        self.lay.addLayout(row)
        self.note = label("", "Muted", True)
        self.lay.addWidget(self.note)

    def begin(self):
        self.bar.reset_now()
        self.stage.setText("Loading AI Model")
        self.clip.setText("")
        self.eta.setText("")
        self.note.setText("")
        self.spin.start()
        self.cancel_btn.setEnabled(True)

    def update_progress(self, d):
        if "stage" in d:
            self.stage.setText(d["stage"])
        elif "message" in d:
            self.stage.setText(d["message"])
        if "percent" in d:
            self.bar.set_target(d["percent"])
        if d.get("total_clips"):
            self.clip.setText(d.get("message") if d.get("stage") == "Generating Clip" else f"Clip {d.get('clip', 0)} of {d['total_clips']}")
        self.eta.setText(fmt_eta(d.get("eta")))

    def end(self, stage, note=""):
        self.spin.stop()
        self.cancel_btn.setEnabled(False)
        self.stage.setText(stage)
        self.eta.setText("")
        self.note.setText(note)
