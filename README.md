# KDE QuickView

A macOS-style Quick Look clone for KDE Plasma.  
Select a file, press **Space**, get an instant preview — then press **Space** or **Esc** to dismiss.

---

## Features

| File type | Preview method |
|-----------|---------------|
| Images (PNG, JPG, GIF, WebP, BMP, SVG…) | Native Qt renderer; animated GIFs play automatically |
| PDF | First-page render via PyMuPDF; falls back to `pdftoppm` |
| Text & source code | Syntax-highlighted HTML via Pygments (50+ languages) |
| Video (MP4, MKV, WebM, MOV…) | Qt Multimedia player with play/pause |
| Audio (MP3, FLAC, OGG, Opus, AAC…) | Qt Multimedia |
| Archives (ZIP, TAR, GZ, 7Z, RAR) | File listing via `unzip`/`tar`/`7z` |
| Everything else | File info card (name, size, MIME type) |

The window is **frameless and translucent**, draggable by its title bar, and requests KWin's background-blur effect automatically on X11.

---

## Requirements

| Package | Purpose | Install |
|---------|---------|---------|
| `python3-pyqt5` | **Required** — core UI | `sudo apt install python3-pyqt5` |
| `python3-pyqt5.qtmultimedia` | Video / audio | `sudo apt install python3-pyqt5.qtmultimedia` |
| `pygments` | Syntax highlighting | `pip3 install --user pygments` |
| `pymupdf` (fitz) | Fast PDF preview | `pip3 install --user pymupdf` |
| `poppler-utils` | PDF fallback (`pdftoppm`) | `sudo apt install poppler-utils` |

Only PyQt5 is strictly required; all others add optional richer previews.  
For Fedora/Arch, substitute `dnf`/`pacman` equivalents.

---

## Installation

```bash
git clone https://example.com/kde-quickview   # or unzip the archive
cd kde-quickview
chmod +x install.sh
./install.sh
```

The installer will:
1. Check / install Python dependencies
2. Copy `quickview` to `~/.local/bin/`
3. Install the Dolphin service menu (KDE 5 + KDE 6)
4. Rebuild the KDE service cache

---

## Usage

### Command line

```bash
quickview photo.jpg
quickview *.png          # navigate with ← → arrow keys
quickview report.pdf
quickview archive.zip
```

### Dolphin (right-click)

After installation, right-clicking any file in Dolphin shows **"Quick View"** in the context menu.

### Spacebar shortcut (like macOS Finder)

KDE doesn't have a built-in space-to-preview hook, but you can add one:

1. Open **Dolphin → Settings → Configure Keyboard Shortcuts**
2. Search for **Quick View**
3. Assign it to the **Space** key

Alternatively, use **KDE System Settings → Shortcuts → Custom Shortcuts** to set a global shortcut if you prefer.

---

## Keyboard shortcuts

| Key | Action |
|-----|--------|
| `Space` or `Esc` | Close preview |
| `←` / `→` | Previous / next file (when multiple files are open) |
| `Enter` | Open file in its default application |

---

## Troubleshooting

**"PyQt5 not found" error**  
Install it via your distro's package manager:  
- Debian/Ubuntu/Kubuntu: `sudo apt install python3-pyqt5`  
- Fedora: `sudo dnf install python3-qt5`  
- Arch: `sudo pacman -S python-pyqt5`  

**PDF shows "Preview unavailable"**  
Install either `pymupdf` (recommended) or `poppler-utils`:  
```bash
pip3 install --user pymupdf
# or
sudo apt install poppler-utils
```

**Video/audio shows a warning**  
Install the Qt Multimedia backend:  
```bash
sudo apt install python3-pyqt5.qtmultimedia gstreamer1.0-plugins-good
```

**Service menu doesn't appear in Dolphin**  
Restart Dolphin, or run `kbuildsycoca6` / `kbuildsycoca5` manually.  
Make sure `~/.local/bin` is in your `$PATH`.

**Window has no blur effect**  
Blur requires KWin with Desktop Effects enabled and the "Background contrast" or "Blur" effect active.  
Go to **System Settings → Workspace Behavior → Desktop Effects** and enable **Blur**.

---

## Uninstalling

```bash
rm ~/.local/bin/quickview
rm ~/.local/share/kservices5/ServiceMenus/quickview.desktop
rm ~/.local/share/kio/servicemenus/quickview.desktop
rm ~/.local/share/applications/quickview.desktop
kbuildsycoca6 --noincremental 2>/dev/null || kbuildsycoca5 --noincremental
```

---

## PySide6 / Qt 6 users

The script is written for PyQt5 but is trivially portable to PySide6 (used on KDE Plasma 6 systems):

1. Replace all `from PyQt5.X import ...` with `from PySide6.X import ...`
2. Replace `exec_()` with `exec()` in `main()`
3. Replace `pyqtSignal` / `pyqtSlot` with `Signal` / `Slot` if applicable

Then install: `pip3 install --user PySide6`

---

## License

MIT — do whatever you like with it.
