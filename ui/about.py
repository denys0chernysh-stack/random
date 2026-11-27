from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel

from .widgets import Card, Page, label

VERSION = "1.0.0"


class AboutPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "About Rain AI", "One desktop app, two independent AI systems.")
        c = Card()
        c.lay.addWidget(label(f"Rain AI {VERSION}", "H2"))
        txt = QLabel(
            "<b>System A - General AI.</b> A ChatGPT-style assistant that talks to a local Ollama model or any "
            "OpenAI-compatible provider, and a file creator that writes real TXT/PY/HTML/DOCX/XLSX/PPTX/PDF files and "
            "multi-file projects.<br><br><b>System B - Video AI.</b> Local video generation with Lightricks LTX-Video "
            "through Hugging Face Diffusers: text-to-video, image-to-video, image-conditioned Continuous Extend, "
            "Storyboard mode, FFmpeg stitching and MP4 export.<br><br>The two systems are independent: chat never needs the "
            "video model and video never needs a chat provider.<br><br><b>Honest limits.</b> LTX-Video conditions each new clip "
            "on the previous clip's final frame; it does not carry motion across clips, so continuity is visual (look, light, "
            "setting), not a true temporal continuation. Smooth 60 FPS applies to the UI animation, not to video generation.<br><br>"
            "Data: settings in %APPDATA%\\RainAI · models and logs in %LOCALAPPDATA%\\RainAI.")
        txt.setWordWrap(True)
        txt.setTextFormat(Qt.TextFormat.RichText)
        c.lay.addWidget(txt)
        self.body.addWidget(c)
        self.body.addStretch(1)
