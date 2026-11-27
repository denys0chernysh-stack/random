# Rain AI

All-in-one Windows desktop AI app (PyQt6): a ChatGPT-style assistant, an AI **file creator**, and a local **LTX-Video** generator (5-60 s), on top of your own animated rain GIF (`rain_bg.gif`).

Two independent systems:
- **System A – General AI**: chat + Create Files. Needs only a chat provider (Ollama or an OpenAI-compatible API). Does not need LTX-Video.
- **System B – Video AI**: LTX-Video via Diffusers. Does not need a chat provider.

## What is verified (and what is not)
Tested in a Linux sandbox *without* PyQt6, PyTorch or a GPU:
- all Python files compile; settings load/validate/corruption recovery; SQLite storage
- file creation (TXT/HTML/CSS/DOCX/XLSX/PPTX/PDF/BAT, multi-file projects, path-traversal rejection)
- video orchestration with a **stub pipeline** and **real FFmpeg**: Continuous Extend, Image-to-Video, Extend Existing Video, Independent Clips, Storyboard (incl. scene reuse), cancellation with clips preserved, stitching and MP4 export
- hardware profile selection (A/B/C/D/CPU, manual override), workflow YAML parses

**Not tested** (needs Windows + your hardware): the PyQt6 GUI itself, the GIF background rendering, real LTX-Video inference/downloads, Ollama/online chat, keyring, PyInstaller build, the GitHub Actions run. Expect to fix small issues on first launch; please send me the log (`%LOCALAPPDATA%\RainAI\Logs\rainai.log`).

## Run from source (Windows)
```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt            # app (chat, files, UI)
python main.py
```
### Video generation (optional, large)
1. Install the **CUDA build of PyTorch first** (pick the command for your CUDA version at https://pytorch.org/get-started/locally/), e.g.
   `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124`
   (`pip install torch` alone gives a CPU-only build on Windows.)
2. `pip install -r requirements-video.txt`
3. Open **Model Manager → Download Model** (about 10-15 GB; resumable; stored in `%LOCALAPPDATA%\RainAI\Models`). Afterwards generation works offline.
4. FFmpeg: auto-detected from PATH, or the bundled `imageio-ffmpeg`; or `winget install Gyan.FFmpeg`.

### Chat
- Local: install Ollama (https://ollama.com/download), then Settings → AI Assistant → Test, pick/download a model.
- Online: set endpoint + model + API key (stored in the Windows Credential Manager, never in settings.json). A key is only required by providers that need one; Rain AI opens without any key.

## Build RainAI.exe
```powershell
pip install -r requirements.txt pyinstaller
python generate_background.py          # only creates files that are missing
pyinstaller RainAI.spec --noconfirm    # -> dist\RainAI.exe
```
GitHub: push to `main` → `.github/workflows/build.yml` builds and uploads `RainAI.exe`.
**Important:** the exe is deliberately lightweight (no PyTorch/diffusers/models). It runs the UI, chat, file creation and library. **Video generation requires running from source with the video stack installed** (a frozen exe cannot import packages from your system Python). Bundling PyTorch would create a multi-GB, fragile exe.

## Hardware profiles
| Profile | Hardware | Strategy |
|---|---|---|
| A | 8 GB VRAM + <32 GB RAM | bf16 if supported, model CPU offload, VAE slicing+tiling, 512x320, gc + `cuda.empty_cache()` after every clip |
| B | 8 GB VRAM + ≥32 GB RAM | same, gentler flushing, smoother clip joins, up to 704x480 |
| C | 12 GB+ VRAM | ≥16 GB: whole pipeline on GPU (`pipe.to("cuda")`), up to 1280x704, more steps; 12 GB keeps model offload (the T5 encoder alone is ~9.5 GB); 1080p listed only at 24 GB+ and is experimental |
| D | 4-6 GB VRAM | sequential CPU offload, lowest resolutions, flush every clip |
Extra system RAM never increases VRAM. Offload modes are never stacked; on GPU out-of-memory the engine retries once with sequential offload.

## Continuous Extend – honest explanation
LTX-Video has no native "continue this video" mode in Diffusers. Rain AI generates clip 1 with text-to-video, takes its last non-black frame, and generates the next 5 s with **image-to-video** conditioned on that frame (duplicate first frame dropped, optional short blend on B/C profiles). Look, lighting and setting carry over; motion does not, so expect natural-looking but not frame-perfect continuity. UI animation targets 60 FPS; video generation does not.

## Data locations
Settings `%APPDATA%\RainAI\settings.json` · models, logs, database `%LOCALAPPDATA%\RainAI\` · videos `Videos\Rain AI` · files `Documents\Rain AI\Files`.

## Security
Generated code is never run automatically (Run buttons ask first); files are written only inside your workspace folder, never overwritten (suffix added), paths validated.

## Layout
`main.py`, `config/` (settings), `ui/` (pages), `engine/` (AI, files, hardware, video), `workers/` (QThread workers), `assets/`, `generate_background.py` (fallback GIF + icon), `RainAI.spec`, `.github/workflows/build.yml`.
