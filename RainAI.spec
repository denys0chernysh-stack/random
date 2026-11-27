# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller RainAI.spec --noconfirm
# Model weights are NOT bundled: they are downloaded to %LOCALAPPDATA%\RainAI\Models at runtime.
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [("rain_bg.gif", "."), ("config/defaults.json", "config"), ("assets", "assets")]
datas += collect_data_files("imageio_ffmpeg")      # bundled ffmpeg binary
datas += collect_data_files("pygments")
datas += collect_data_files("markdown")
hidden = collect_submodules("pygments") + collect_submodules("markdown") + ["keyring.backends.Windows", "win32timezone"]
# The heavy AI stack is imported lazily at runtime; keep it out of the exe.
excludes = ["torch", "torchvision", "diffusers", "transformers", "accelerate", "tensorflow", "matplotlib", "scipy", "IPython", "notebook"]
icon = "assets/icons/rain_ai.ico" if os.path.exists("assets/icons/rain_ai.ico") else None

a = Analysis(["main.py"], pathex=["."], datas=datas, hiddenimports=hidden, excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="RainAI", debug=False, strip=False, upx=False,
          console=False, icon=icon, disable_windowed_traceback=False)
