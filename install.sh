#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# KDE QuickView  —  installer
# Run from the directory that contains quickview.py
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

BOLD="\033[1m"; GREEN="\033[32m"; YELLOW="\033[33m"; RED="\033[31m"; RESET="\033[0m"
info()  { echo -e "${GREEN}[✓]${RESET} $*"; }
warn()  { echo -e "${YELLOW}[!]${RESET} $*"; }
error() { echo -e "${RED}[✗]${RESET} $*" >&2; exit 1; }
step()  { echo -e "\n${BOLD}━━ $* ${RESET}"; }

# ── Pre-flight checks ─────────────────────────────────────────────────────────
step "Checking requirements"

[[ -f quickview.py ]] || error "quickview.py not found — run this script from its directory."

command -v python3 &>/dev/null || error "python3 is not installed."
PY=$(command -v python3)
info "Python: $($PY --version)"

# ── Python package checks ─────────────────────────────────────────────────────
step "Python dependencies"

install_pip_pkg() {
    local pkg="$1" import_name="${2:-$1}"
    if $PY -c "import $import_name" 2>/dev/null; then
        info "$pkg already installed"
    else
        warn "$pkg not found — installing…"
        $PY -m pip install --user --quiet "$pkg" || warn "Could not install $pkg (non-fatal)"
    fi
}

# Core requirement
if ! $PY -c "from PyQt5 import QtWidgets" 2>/dev/null; then
    warn "PyQt5 not found.  Attempting system install…"
    if command -v apt-get &>/dev/null; then
        sudo apt-get install -y python3-pyqt5 python3-pyqt5.qtmultimedia \
            || warn "apt-get failed — try: pip3 install PyQt5"
    elif command -v dnf &>/dev/null; then
        sudo dnf install -y python3-qt5 python3-qt5-webengine \
            || warn "dnf failed — try: pip3 install PyQt5"
    elif command -v pacman &>/dev/null; then
        sudo pacman -S --noconfirm python-pyqt5 \
            || warn "pacman failed — try: pip3 install PyQt5"
    else
        warn "Unknown package manager.  Install PyQt5 manually: pip3 install PyQt5"
    fi
fi
$PY -c "from PyQt5 import QtWidgets" 2>/dev/null \
    && info "PyQt5 OK" \
    || error "PyQt5 still missing — cannot continue."

# Optional: syntax highlighting
install_pip_pkg "pygments" "pygments"

# Optional: PDF (PyMuPDF)
if $PY -c "import fitz" 2>/dev/null; then
    info "PyMuPDF (fitz) already installed"
else
    warn "PyMuPDF not found (PDF preview will fall back to pdftoppm)."
    read -r -p "    Install PyMuPDF now? [y/N] " yn
    [[ "$yn" =~ ^[Yy]$ ]] && install_pip_pkg "pymupdf" "fitz"
fi

# ── Install the script ────────────────────────────────────────────────────────
step "Installing quickview script"

BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
cp quickview.py "$BIN_DIR/quickview"
chmod +x "$BIN_DIR/quickview"
info "Installed to $BIN_DIR/quickview"

# Make sure ~/.local/bin is in PATH
if ! echo "$PATH" | grep -q "$BIN_DIR"; then
    warn "$BIN_DIR is not in your PATH."
    echo "    Add this line to your ~/.bashrc or ~/.zshrc:"
    echo '    export PATH="$HOME/.local/bin:$PATH"'
fi

# ── Detect KDE Plasma version ─────────────────────────────────────────────────
step "Detecting KDE Plasma version"

PLASMA_VER=""
if command -v plasmashell &>/dev/null; then
    PLASMA_VER=$(plasmashell --version 2>/dev/null | grep -oP '\d+' | head -1 || true)
fi
[[ -n "$PLASMA_VER" ]] && info "KDE Plasma $PLASMA_VER detected" || warn "Could not detect Plasma version — installing for both 5 and 6"

# ── Dolphin service menu ──────────────────────────────────────────────────────
step "Installing Dolphin service menu"

SERVICE_CONTENT='[Desktop Entry]
Type=Service
X-KDE-ServiceTypes=KonqPopupMenu/Plugin
MimeType=all/all;
Actions=quickview;
X-KDE-Priority=TopLevel

[Desktop Action quickview]
Name=Quick View
Name[de]=Schnellansicht
Name[fr]=Aperçu rapide
Name[es]=Vista rápida
Name[pt]=Visualização rápida
Name[zh]=快速查看
Icon=view-preview
Exec=quickview %F
'

# KDE 5
SM5="$HOME/.local/share/kservices5/ServiceMenus"
mkdir -p "$SM5"
echo "$SERVICE_CONTENT" > "$SM5/quickview.desktop"
chmod +x "$SM5/quickview.desktop"   # KDE refuses to run non-executable .desktop files
info "Service menu → $SM5/quickview.desktop"

# KDE 6
SM6="$HOME/.local/share/kio/servicemenus"
mkdir -p "$SM6"
echo "$SERVICE_CONTENT" > "$SM6/quickview.desktop"
chmod +x "$SM6/quickview.desktop"   # same requirement for Plasma 6
info "Service menu → $SM6/quickview.desktop"

# ── Rebuild KDE caches ────────────────────────────────────────────────────────
step "Rebuilding KDE service cache"

if command -v kbuildsycoca6 &>/dev/null; then
    kbuildsycoca6 --noincremental 2>/dev/null && info "kbuildsycoca6 OK" || warn "kbuildsycoca6 failed (non-fatal)"
elif command -v kbuildsycoca5 &>/dev/null; then
    kbuildsycoca5 --noincremental 2>/dev/null && info "kbuildsycoca5 OK" || warn "kbuildsycoca5 failed (non-fatal)"
else
    warn "kbuildsycoca not found — restart Dolphin to pick up the service menu."
fi

# ── Optional: app .desktop entry ─────────────────────────────────────────────
step "Installing application entry"

APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
cat > "$APP_DIR/quickview.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Quick View
Comment=macOS-style file preview for KDE Plasma
Exec=quickview %F
Icon=view-preview
Terminal=false
MimeType=image/*;video/*;audio/*;application/pdf;text/*;application/zip;
Categories=Utility;FileManager;
NoDisplay=true
EOF
info "Application entry → $APP_DIR/quickview.desktop"
update-desktop-database "$APP_DIR" 2>/dev/null || true

# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}━━ Installation complete! ━━${RESET}"
echo ""
echo "  Usage:"
echo "    quickview image.png"
echo "    quickview *.jpg          # navigate with ← →"
echo "    quickview document.pdf"
echo ""
echo "  In Dolphin:"
echo "    Right-click a file → 'Quick View'"
echo ""
echo "  Spacebar shortcut (like macOS Finder):"
echo "    Dolphin → Settings → Configure Keyboard Shortcuts"
echo "    Search for 'Quick View' and assign the Space key."
echo ""
echo "  Optional system packages for richer previews:"
echo "    sudo apt install poppler-utils   # PDF fallback (pdftoppm)"
echo "    sudo apt install python3-pyqt5.qtmultimedia  # video/audio"
echo ""