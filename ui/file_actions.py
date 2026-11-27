"""Open / Save As / Run-with-permission helpers for generated files."""
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QMessageBox

from engine.file_generator import RUNNABLE
from .widgets import open_path


def save_as(parent, src):
    src = Path(src)
    dest, _ = QFileDialog.getSaveFileName(parent, "Save a copy", str(Path.home() / src.name))
    if not dest:
        return None
    dest = Path(dest)
    if dest.resolve() == src.resolve():
        return None
    try:
        shutil.copy2(src, dest)  # the file dialog already asked before overwriting
        return dest
    except OSError as exc:
        QMessageBox.warning(parent, "Save As", f"Could not save the file:\n{exc}")
        return None


def open_file(parent, path):
    try:
        open_path(path)
    except Exception as exc:
        QMessageBox.warning(parent, "Open file", f"Could not open the file:\n{exc}")


def run_with_permission(parent, path):
    """Generated scripts are NEVER run automatically; this asks first and shows the path."""
    path = Path(path)
    if path.suffix.lower().lstrip(".") not in RUNNABLE:
        return
    ans = QMessageBox.warning(
        parent, "Run script?",
        f"AI-generated code can be unsafe. Review it first.\n\nRun this file now?\n{path}",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
    if ans != QMessageBox.StandardButton.Yes:
        return
    try:
        if path.suffix.lower() == ".py":
            cmd = [sys.executable if not getattr(sys, "frozen", False) else "python", str(path)]
        else:
            cmd = ["cmd", "/k", str(path)]
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        subprocess.Popen(cmd, cwd=str(path.parent), creationflags=flags)
    except Exception as exc:
        QMessageBox.warning(parent, "Run script", f"Could not start the script:\n{exc}")
