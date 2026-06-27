#!/usr/bin/env python3
"""
KDE QuickView  —  macOS-style Quick Look for KDE Plasma
Usage:  quickview <file> [file2 ...]
Keys:   Space / Esc = close   ← / → = navigate   Enter = open in default app
"""

import sys
import os
import subprocess
import mimetypes
import tempfile
from pathlib import Path

# ── Core Qt ─────────────────────────────────────────────────────────────────
try:
    from PyQt5.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QScrollArea, QTextBrowser, QFrame,
        QShortcut, QStackedWidget,
    )
    from PyQt5.QtCore import Qt, QUrl, QTimer, QPoint, QSize
    from PyQt5.QtGui import QPixmap, QKeySequence, QMovie, QColor
except ImportError:
    print(
        "Error: PyQt5 is required.\n"
        "  Ubuntu/Kubuntu:  sudo apt install python3-pyqt5\n"
        "  pip:             pip3 install PyQt5",
        file=sys.stderr,
    )
    sys.exit(1)

# ── Optional modules ─────────────────────────────────────────────────────────
HAS_PDF = HAS_MEDIA = HAS_PYGMENTS = False

try:
    import fitz  # PyMuPDF — pip install pymupdf
    HAS_PDF = True
except ImportError:
    pass

try:
    from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent
    from PyQt5.QtMultimediaWidgets import QVideoWidget
    HAS_MEDIA = True
except ImportError:
    pass

try:
    from pygments import highlight as _pyx_highlight
    from pygments.lexers import get_lexer_for_filename, guess_lexer, TextLexer
    from pygments.formatters import HtmlFormatter
    from pygments.util import ClassNotFound
    HAS_PYGMENTS = True
except ImportError:
    pass

# ── File-type constants ───────────────────────────────────────────────────────
TEXT_EXTS = {
    ".txt", ".md", ".rst", ".log", ".csv", ".tsv",
    ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env",
    ".sh", ".bash", ".zsh", ".fish", ".ps1",
    ".py", ".pyw", ".js", ".mjs", ".ts", ".jsx", ".tsx", ".coffee", ".vue", ".svelte",
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".c", ".cpp", ".cc", ".h", ".hpp", ".cs", ".java", ".go", ".rs",
    ".rb", ".php", ".pl", ".lua", ".r", ".R", ".swift", ".kt", ".dart",
    ".sql", ".graphql", ".proto", ".tf",
    ".dockerfile", ".gitignore", ".gitattributes", ".editorconfig",
    ".makefile", ".cmake", ".license", ".readme",
}

ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".zst"}

EXT_EMOJI = {
    ".pdf": "📄",
    ".doc": "📝", ".docx": "📝", ".odt": "📝",
    ".xls": "📊", ".xlsx": "📊", ".ods": "📊",
    ".ppt": "📊", ".pptx": "📊", ".odp": "📊",
    ".zip": "📦", ".tar": "📦", ".gz": "📦", ".bz2": "📦",
    ".7z": "📦", ".rar": "📦", ".xz": "📦",
    ".mp4": "🎬", ".mkv": "🎬", ".avi": "🎬", ".mov": "🎬", ".webm": "🎬",
    ".mp3": "🎵", ".wav": "🎵", ".flac": "🎵", ".ogg": "🎵", ".opus": "🎵", ".m4a": "🎵",
    ".py": "🐍",
    ".js": "📜", ".ts": "📜", ".jsx": "📜", ".tsx": "📜",
    ".html": "🌐", ".htm": "🌐",
    ".sh": "💻", ".bash": "💻",
    ".exe": "⚙️", ".deb": "📦", ".rpm": "📦", ".appimage": "📦",
}

# ── Shared stylesheet ─────────────────────────────────────────────────────────
STYLESHEET = """
QMainWindow          { background: transparent; }
#panel {
    background:   rgba(15, 15, 20, 220);
    border-radius: 14px;
    border:        1px solid rgba(255, 255, 255, 26);
}
QScrollArea,
QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical {
    background: rgba(255,255,255,10); width: 5px;
    border-radius: 3px; margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: rgba(255,255,255,55); border-radius: 3px; min-height: 24px;
}
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical  { height: 0; border: none; }
QScrollBar:horizontal {
    background: rgba(255,255,255,10); height: 5px;
    border-radius: 3px; margin: 0 2px;
}
QScrollBar::handle:horizontal {
    background: rgba(255,255,255,55); border-radius: 3px; min-width: 24px;
}
QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal { width: 0; border: none; }
QTextBrowser {
    background: rgba(0, 0, 0, 140);
    color: #e0e0e8;
    border: none;
    padding: 4px;
    font-family: "JetBrains Mono", "Fira Code", "Consolas", "Courier New", monospace;
    font-size: 13px;
    line-height: 1.5;
}
"""


class QuickView(QMainWindow):
    """Main QuickView window — frameless, translucent, KDE-friendly."""

    # Layout constants
    _TITLEBAR_H = 56
    _BOTTOM_H   = 44
    _WIN_W_PCT  = 0.76
    _WIN_H_PCT  = 0.80

    def __init__(self, paths: list):
        super().__init__()

        self.files: list[Path] = [Path(p).resolve() for p in paths if Path(p).exists()]
        if not self.files:
            print("quickview: no valid files to open.", file=sys.stderr)
            sys.exit(1)

        self.idx: int = 0
        self._orig_pixmap: QPixmap | None = None
        self._media_player = None
        self._drag_origin = QPoint()

        # Debounce timer for image rescaling on window resize
        self._resize_timer = QTimer(self, singleShot=True, interval=90)
        self._resize_timer.timeout.connect(self._rescale_image)

        self._build_window()
        self._build_ui()
        self._setup_keys()
        self._load(0)

    # ── window setup ─────────────────────────────────────────────────────────

    def _build_window(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Quick View")
        self.setStyleSheet(STYLESHEET)

        screen = QApplication.primaryScreen().availableGeometry()
        w = int(screen.width()  * self._WIN_W_PCT)
        h = int(screen.height() * self._WIN_H_PCT)
        self.setMinimumSize(380, 260)
        self.resize(w, h)
        self.move(
            screen.x() + (screen.width()  - w) // 2,
            screen.y() + (screen.height() - h) // 2,
        )

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        root = QWidget()
        root.setStyleSheet("background: transparent;")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        panel = QWidget(objectName="panel")
        outer.addWidget(panel)

        vbox = QVBoxLayout(panel)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        # Title bar
        vbox.addWidget(self._mk_titlebar())

        # Thin divider
        divider = QFrame(frameShape=QFrame.HLine)
        divider.setStyleSheet(
            "background: rgba(255,255,255,18); max-height: 1px; border: none;"
        )
        vbox.addWidget(divider)

        # Preview stack
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        vbox.addWidget(self.stack, 1)

        # ── stack slot 0: image viewer ──────────────────────────────────────
        self.img_scroll = QScrollArea(widgetResizable=False)
        self.img_scroll.setAlignment(Qt.AlignCenter)
        self.img_label = QLabel(alignment=Qt.AlignCenter)
        self.img_label.setStyleSheet("background: transparent;")
        self.img_scroll.setWidget(self.img_label)
        self.stack.addWidget(self.img_scroll)          # slot 0

        # ── stack slot 1: text / code ───────────────────────────────────────
        self.txt_view = QTextBrowser(openExternalLinks=False)
        self.txt_view.setOpenLinks(False)   # prevent file:// navigation from rendered HTML
        self.txt_view.setLineWrapMode(QTextBrowser.NoWrap)
        self.stack.addWidget(self.txt_view)            # slot 1

        # ── stack slot 2: video / audio ─────────────────────────────────────
        self.stack.addWidget(self._mk_media_widget())  # slot 2

        # ── stack slot 3: fallback (file info) ──────────────────────────────
        self.stack.addWidget(self._mk_fallback_widget())  # slot 3

        # Bottom navigation bar (only when viewing multiple files)
        if len(self.files) > 1:
            vbox.addWidget(self._mk_bottom_bar())

    def _mk_titlebar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(self._TITLEBAR_H)
        bar.setStyleSheet("background: transparent;")

        hbox = QHBoxLayout(bar)
        hbox.setContentsMargins(16, 0, 16, 0)
        hbox.setSpacing(10)

        # File-type emoji icon
        self.hdr_icon = QLabel()
        self.hdr_icon.setFixedWidth(30)
        self.hdr_icon.setStyleSheet("font-size: 22px;")
        self.hdr_icon.setAlignment(Qt.AlignCenter)
        hbox.addWidget(self.hdr_icon)

        # File name + metadata
        meta = QVBoxLayout()
        meta.setSpacing(2)
        self.hdr_name = QLabel()
        self.hdr_name.setStyleSheet(
            "color: rgba(255,255,255,230); font-size: 14px; font-weight: 600;"
        )
        self.hdr_meta = QLabel()
        self.hdr_meta.setStyleSheet(
            "color: rgba(200,200,215,150); font-size: 11px;"
        )
        meta.addWidget(self.hdr_name)
        meta.addWidget(self.hdr_meta)
        hbox.addLayout(meta, 1)

        # "N / M" counter for multi-file mode
        if len(self.files) > 1:
            self.hdr_counter = QLabel()
            self.hdr_counter.setStyleSheet(
                "color: rgba(255,255,255,120); font-size: 12px; padding: 0 4px;"
            )
            hbox.addWidget(self.hdr_counter)

        # "Open" button — launches xdg-open
        open_btn = QPushButton("Open")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.setToolTip("Open in default application  (Enter)")
        open_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255,255,255,14);
                color: rgba(255,255,255,200);
                border: 1px solid rgba(255,255,255,34);
                border-radius: 6px;
                padding: 3px 14px;
                font-size: 12px;
            }
            QPushButton:hover   { background: rgba(255,255,255,26); color: white; }
            QPushButton:pressed { background: rgba(255,255,255,8); }
        """)
        open_btn.clicked.connect(self._xdg_open)
        hbox.addWidget(open_btn)

        hbox.addSpacing(6)

        # macOS-style close dot
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(20, 20)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setToolTip("Close  (Esc / Space)")
        close_btn.setStyleSheet("""
            QPushButton {
                background: #ff5f57;
                color: transparent;
                border-radius: 10px;
                font-size: 10px;
                font-weight: bold;
            }
            QPushButton:hover   { color: rgba(60,0,0,200); }
            QPushButton:pressed { background: #cc3a33; }
        """)
        close_btn.clicked.connect(self.close)
        hbox.addWidget(close_btn)

        # Allow dragging the frameless window by the title bar
        bar.mousePressEvent = self._drag_press
        bar.mouseMoveEvent  = self._drag_move

        return bar

    def _mk_media_widget(self) -> QWidget:
        """Video/audio preview panel."""
        container = QWidget()
        container.setStyleSheet("background: #000;")
        vbox = QVBoxLayout(container)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        if HAS_MEDIA:
            self._video_widget = QVideoWidget()
            self._video_widget.setStyleSheet("background: #000;")
            vbox.addWidget(self._video_widget, 1)
        else:
            warn = QLabel(
                "⚠  Qt Multimedia is not available.\n\n"
                "Install:  sudo apt install python3-pyqt5.qtmultimedia"
            )
            warn.setAlignment(Qt.AlignCenter)
            warn.setStyleSheet("color: rgba(255,255,255,140); font-size: 13px; padding: 24px;")
            vbox.addWidget(warn, 1)
            self._play_btn = None
            return container

        # Playback controls strip
        ctrl = QWidget()
        ctrl.setFixedHeight(self._BOTTOM_H)
        ctrl.setStyleSheet("background: rgba(0,0,0,110);")
        ch = QHBoxLayout(ctrl)
        ch.setContentsMargins(16, 0, 16, 0)

        self._play_btn = QPushButton("▶")
        self._play_btn.setCursor(Qt.PointingHandCursor)
        self._play_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255,255,255,16);
                color: white;
                border: 1px solid rgba(255,255,255,34);
                border-radius: 6px;
                padding: 5px 20px;
                font-size: 15px;
            }
            QPushButton:hover   { background: rgba(255,255,255,28); }
            QPushButton:pressed { background: rgba(255,255,255,8); }
        """)
        self._play_btn.clicked.connect(self._toggle_play)
        ch.addStretch()
        ch.addWidget(self._play_btn)
        ch.addStretch()
        vbox.addWidget(ctrl)
        return container

    def _mk_fallback_widget(self) -> QWidget:
        """Generic 'cannot preview' widget showing file info."""
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        vbox = QVBoxLayout(w)
        vbox.setAlignment(Qt.AlignCenter)
        vbox.setSpacing(0)

        self.fb_icon = QLabel()
        self.fb_icon.setAlignment(Qt.AlignCenter)
        self.fb_icon.setStyleSheet("font-size: 72px; background: transparent;")

        self.fb_info = QLabel()
        self.fb_info.setAlignment(Qt.AlignCenter)
        self.fb_info.setWordWrap(True)
        self.fb_info.setTextFormat(Qt.RichText)
        self.fb_info.setStyleSheet(
            "color: rgba(215,215,225,185); font-size: 13px; "
            "background: transparent; padding: 0 40px;"
        )

        vbox.addStretch()
        vbox.addWidget(self.fb_icon)
        vbox.addSpacing(14)
        vbox.addWidget(self.fb_info)
        vbox.addStretch()
        return w

    def _mk_bottom_bar(self) -> QWidget:
        """← Previous / Next → navigation strip."""
        bar = QWidget()
        bar.setFixedHeight(self._BOTTOM_H)
        bar.setStyleSheet("""
            background: rgba(0,0,0,55);
            border-top: 1px solid rgba(255,255,255,14);
            border-bottom-left-radius:  14px;
            border-bottom-right-radius: 14px;
        """)
        hbox = QHBoxLayout(bar)
        hbox.setContentsMargins(16, 0, 16, 0)

        btn_css = """
            QPushButton {
                background: transparent;
                color: rgba(255,255,255,155);
                border: none;
                font-size: 12px;
                padding: 4px 10px;
            }
            QPushButton:hover    { color: white; }
            QPushButton:disabled { color: rgba(255,255,255,45); }
        """
        self._prev_btn = QPushButton("← Previous")
        self._prev_btn.setStyleSheet(btn_css)
        self._prev_btn.setCursor(Qt.PointingHandCursor)
        self._prev_btn.clicked.connect(self._go_prev)

        self._next_btn = QPushButton("Next →")
        self._next_btn.setStyleSheet(btn_css)
        self._next_btn.setCursor(Qt.PointingHandCursor)
        self._next_btn.clicked.connect(self._go_next)

        hbox.addWidget(self._prev_btn)
        hbox.addStretch()
        hbox.addWidget(self._next_btn)
        return bar

    # ── file routing ──────────────────────────────────────────────────────────

    def _load(self, idx: int):
        """Load and display the file at position *idx* in self.files."""
        self.idx = idx
        path = self.files[idx]

        # Stop any active media
        if self._media_player:
            self._media_player.stop()
        self._orig_pixmap = None

        # Detect MIME type
        mime, _ = mimetypes.guess_type(str(path))
        ext = path.suffix.lower()

        # Populate header
        self.hdr_icon.setText(self._file_emoji(path, mime))
        # Elide very long filenames
        self.hdr_name.setText(path.name)
        try:
            sz = self._human_size(path.stat().st_size)
        except OSError:
            sz = "—"
        self.hdr_meta.setText(f"{sz}  ·  {mime or (ext.lstrip('.').upper() + ' file') or 'Unknown'}")

        if len(self.files) > 1:
            self.hdr_counter.setText(f"{idx + 1} / {len(self.files)}")
            if hasattr(self, "_prev_btn"):
                self._prev_btn.setEnabled(idx > 0)
                self._next_btn.setEnabled(idx < len(self.files) - 1)

        # Route to the right viewer
        if mime and mime.startswith("image/") or ext in {".svg", ".webp", ".avif", ".heic"}:
            self._show_image(path)
        elif mime == "application/pdf" or ext == ".pdf":
            self._show_pdf(path)
        elif (mime and (mime.startswith("video/") or mime.startswith("audio/"))) \
                or ext in {".mkv", ".webm", ".m4v", ".flac", ".opus", ".m4a", ".aac"}:
            self._show_media(path)
        elif ext in TEXT_EXTS or (mime and mime.startswith("text/")) or self._sniff_text(path):
            self._show_text(path)
        elif ext in ARCHIVE_EXTS:
            self._show_archive(path)
        else:
            self._show_fallback(path, mime)

    # ── viewer implementations ────────────────────────────────────────────────

    def _show_image(self, path: Path):
        """Display a raster image, or start an animated GIF."""
        # Animated GIF
        if path.suffix.lower() == ".gif":
            movie = QMovie(str(path))
            if movie.isValid():
                self.img_label.setMovie(movie)
                self.img_label.adjustSize()
                movie.start()
                self.stack.setCurrentIndex(0)
                return

        pix = QPixmap(str(path))
        if pix.isNull():
            self._show_fallback(path, error="Cannot decode image")
            return

        self._orig_pixmap = pix
        self._rescale_image()

    def _rescale_image(self):
        """Scale the stored original pixmap to fit the current window size."""
        if self._orig_pixmap is None:
            return

        avail = self.stack.size()
        w = max(avail.width()  - 8, 1)
        h = max(avail.height() - 8, 1)
        nat = self._orig_pixmap.size()

        # Never upscale beyond the image's natural resolution
        target_w = min(nat.width(),  w)
        target_h = min(nat.height(), h)

        scaled = self._orig_pixmap.scaled(
            target_w, target_h,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.img_label.setPixmap(scaled)
        self.img_label.adjustSize()
        self.stack.setCurrentIndex(0)

    def _show_pdf(self, path: Path):
        """Render the first page of a PDF.  Tries PyMuPDF then pdftoppm."""
        # --- PyMuPDF (fast, no subprocess) ---
        if HAS_PDF:
            try:
                doc = fitz.open(str(path))
                page_count = doc.page_count
                page = doc[0]
                mat = fitz.Matrix(2.0, 2.0)    # 2× for sharpness
                pix = page.get_pixmap(matrix=mat)
                png_bytes = pix.tobytes("png")
                doc.close()

                qpix = QPixmap()
                qpix.loadFromData(png_bytes, "PNG")
                if not qpix.isNull():
                    extra = f"  ·  {page_count} page{'s' if page_count != 1 else ''}"
                    self.hdr_meta.setText(self.hdr_meta.text() + extra)
                    self._orig_pixmap = qpix
                    self._rescale_image()
                    return
            except Exception:
                pass

        # --- pdftoppm fallback ---
        try:
            with tempfile.TemporaryDirectory() as td:
                out_prefix = os.path.join(td, "page")
                result = subprocess.run(
                    ["pdftoppm", "-r", "150", "-l", "1", "-png", str(path), out_prefix],
                    capture_output=True, timeout=12,
                )
                if result.returncode == 0:
                    pngs = sorted(Path(td).glob("*.png"))
                    if pngs:
                        qpix = QPixmap(str(pngs[0]))
                        if not qpix.isNull():
                            self._orig_pixmap = qpix
                            self._rescale_image()
                            return
        except Exception:
            pass

        self._show_fallback(path, error="Install python3-fitz (PyMuPDF) or poppler-utils for PDF preview")

    def _show_text(self, path: Path):
        """Display text / source-code with optional Pygments highlighting."""
        LIMIT = 120_000  # bytes
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                raw = fh.read(LIMIT)
            truncated = os.path.getsize(path) > LIMIT
        except OSError as exc:
            self._show_fallback(path, error=str(exc))
            return

        if HAS_PYGMENTS:
            try:
                try:
                    lexer = get_lexer_for_filename(str(path))
                except ClassNotFound:
                    try:
                        lexer = guess_lexer(raw)
                    except Exception:
                        lexer = TextLexer()

                fmt = HtmlFormatter(
                    style="monokai",
                    full=True,
                    noclasses=True,       # inline styles → works in QTextBrowser
                    linenos=False,
                    prestyles=(
                        'background: transparent; color: #f8f8f2; '
                        'margin: 0; padding: 16px 20px; '
                        'font-family: "JetBrains Mono","Fira Code","Consolas",monospace; '
                        'font-size: 13px; line-height: 1.5;'
                    ),
                )
                html = _pyx_highlight(raw, lexer, fmt)

                # Make body transparent so the panel background shows through
                html = html.replace(
                    "background: #272822",
                    "background: transparent",
                ).replace(
                    "<body>",
                    '<body style="background: transparent; margin: 0; padding: 0;">',
                )
                if truncated:
                    html = html.replace(
                        "</body>",
                        '<p style="color:#888; padding: 8px 20px; font-size: 11px;">'
                        "— file truncated at 120 KB —</p></body>",
                    )
                self.txt_view.setHtml(html)
            except Exception:
                self.txt_view.setPlainText(raw)
        else:
            if truncated:
                raw += "\n\n— file truncated at 120 KB —"
            self.txt_view.setPlainText(raw)

        self.stack.setCurrentIndex(1)

    def _show_media(self, path: Path):
        """Play video or audio via Qt Multimedia."""
        if not HAS_MEDIA:
            self._show_fallback(path, error="Qt Multimedia not available")
            return

        if self._media_player is None:
            self._media_player = QMediaPlayer(None, QMediaPlayer.VideoSurface)
            self._media_player.setVideoOutput(self._video_widget)
            self._media_player.stateChanged.connect(self._on_media_state)

        self._media_player.setMedia(QMediaContent(QUrl.fromLocalFile(str(path))))
        self.stack.setCurrentIndex(2)
        # Small delay lets the widget settle before playback starts
        QTimer.singleShot(150, self._media_player.play)

    def _show_archive(self, path: Path):
        """List archive contents in the text viewer."""
        listing = None
        ext = path.suffix.lower()
        try:
            if ext == ".zip":
                r = subprocess.run(
                    ["unzip", "-l", str(path)],
                    capture_output=True, text=True, timeout=8,
                )
                if r.returncode == 0:
                    listing = r.stdout
            elif ext in {".tar", ".gz", ".bz2", ".xz", ".zst"}:
                r = subprocess.run(
                    ["tar", "-tvf", str(path)],
                    capture_output=True, text=True, timeout=8,
                )
                if r.returncode == 0:
                    listing = r.stdout
            elif ext == ".7z":
                r = subprocess.run(
                    ["7z", "l", str(path)],
                    capture_output=True, text=True, timeout=8,
                )
                if r.returncode == 0:
                    listing = r.stdout
            elif ext == ".rar":
                r = subprocess.run(
                    ["unrar", "l", str(path)],
                    capture_output=True, text=True, timeout=8,
                )
                if r.returncode == 0:
                    listing = r.stdout
        except Exception:
            pass

        if listing:
            self.txt_view.setPlainText(listing)
            self.stack.setCurrentIndex(1)
        else:
            self._show_fallback(path, error="Install unzip / tar / 7z for archive listing")

    def _show_fallback(self, path: Path, mime: str = None, error: str = None):
        """Generic file-info card when no specific preview is available."""
        ext = path.suffix.lower()
        mime_str = mime or ""

        # Pick an emoji
        emoji = EXT_EMOJI.get(ext)
        if not emoji:
            if "image"  in mime_str: emoji = "🖼"
            elif "video"  in mime_str: emoji = "🎬"
            elif "audio"  in mime_str: emoji = "🎵"
            elif "text"   in mime_str: emoji = "📝"
            else: emoji = "📄"
        self.fb_icon.setText(emoji)

        lines = [
            f'<span style="font-size:14px;font-weight:600;">{path.name}</span>',
        ]
        try:
            st = path.stat()
            lines.append(self._human_size(st.st_size))
        except OSError:
            pass
        if mime:
            lines.append(f'<span style="color:rgba(180,180,195,150);">{mime}</span>')
        if error:
            lines.append(
                f'<br><span style="color:#e06c75; font-size:12px;">⚠  {error}</span>'
            )
        self.fb_info.setText("<br>".join(lines))
        self.stack.setCurrentIndex(3)

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _file_emoji(path: Path, mime: str | None) -> str:
        ext = path.suffix.lower()
        if ext in EXT_EMOJI:
            return EXT_EMOJI[ext]
        if mime:
            if mime.startswith("image/"): return "🖼"
            if mime.startswith("video/"): return "🎬"
            if mime.startswith("audio/"): return "🎵"
            if mime.startswith("text/"):  return "📝"
        if ext in {".py", ".js", ".ts", ".c", ".cpp", ".rs", ".go", ".java"}:
            return "💻"
        if ext in ARCHIVE_EXTS:
            return "📦"
        return "📄"

    @staticmethod
    def _human_size(n: int) -> str:
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024:
                return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
            n /= 1024
        return f"{n:.1f} PB"

    @staticmethod
    def _sniff_text(path: Path, sample: int = 4096) -> bool:
        """Heuristic: treat a file as text if it has no null bytes and decodes as UTF-8."""
        try:
            with open(path, "rb") as fh:
                chunk = fh.read(sample)
            if b"\x00" in chunk:
                return False
            chunk.decode("utf-8")
            return True
        except Exception:
            return False

    # ── navigation ────────────────────────────────────────────────────────────

    def _go_prev(self):
        if self.idx > 0:
            self._load(self.idx - 1)

    def _go_next(self):
        if self.idx < len(self.files) - 1:
            self._load(self.idx + 1)

    # ── keyboard ──────────────────────────────────────────────────────────────

    def _setup_keys(self):
        bindings = (
            (Qt.Key_Escape, self.close),
            (Qt.Key_Space,  self.close),
            (Qt.Key_Return, self._xdg_open),
            (Qt.Key_Left,   self._go_prev),
            (Qt.Key_Right,  self._go_next),
        )
        for key, slot in bindings:
            QShortcut(QKeySequence(key), self).activated.connect(slot)

    def keyPressEvent(self, event):
        k = event.key()
        if   k in (Qt.Key_Escape, Qt.Key_Space): self.close()
        elif k == Qt.Key_Return:  self._xdg_open()
        elif k == Qt.Key_Left:    self._go_prev()
        elif k == Qt.Key_Right:   self._go_next()
        else: super().keyPressEvent(event)

    # ── media helpers ─────────────────────────────────────────────────────────

    def _toggle_play(self):
        if not self._media_player:
            return
        if self._media_player.state() == QMediaPlayer.PlayingState:
            self._media_player.pause()
        else:
            self._media_player.play()

    def _on_media_state(self, state):
        if self._play_btn:
            self._play_btn.setText(
                "⏸" if state == QMediaPlayer.PlayingState else "▶"
            )

    # ── misc ──────────────────────────────────────────────────────────────────

    def _xdg_open(self):
        """Open the current file with its default application, then close."""
        if self.files:
            subprocess.Popen(["xdg-open", str(self.files[self.idx])])
            self.close()

    # ── frameless window drag ─────────────────────────────────────────────────

    def _drag_press(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_origin = event.globalPos() - self.frameGeometry().topLeft()

    def _drag_move(self, event):
        if event.buttons() == Qt.LeftButton and not self._drag_origin.isNull():
            self.move(event.globalPos() - self._drag_origin)

    # ── Qt event overrides ────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._orig_pixmap is not None:
            self._resize_timer.start()   # debounced rescale

    def closeEvent(self, event):
        if self._media_player:
            self._media_player.stop()
        super().closeEvent(event)


# ── KWin blur (X11 only) ──────────────────────────────────────────────────────

def _try_kwin_blur(win: QMainWindow):
    """
    Ask KWin to blur the area behind the window.
    Works on X11/KDE 5+.  Silently skips on Wayland.
    """
    try:
        platform = QApplication.platformName()
        if platform != "xcb":
            return   # Wayland — skip

        win_id = int(win.winId())
        subprocess.run(
            [
                "xprop", "-id", str(win_id),
                "-format", "_KDE_NET_WM_BLUR_BEHIND_REGION", "32c",
                "-set",    "_KDE_NET_WM_BLUR_BEHIND_REGION", "0",
            ],
            capture_output=True, timeout=2,
        )
    except Exception:
        pass


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if "--help" in sys.argv else 1)

    app = QApplication(sys.argv)
    app.setApplicationName("KDE QuickView")
    app.setOrganizationName("kde-quickview")
    app.setStyle("Fusion")   # consistent look across themes

    win = QuickView(sys.argv[1:])
    win.show()

    # Enable KWin blur after the window is realised on screen
    QTimer.singleShot(250, lambda: _try_kwin_blur(win))

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
