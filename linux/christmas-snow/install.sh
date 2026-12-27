#!/usr/bin/env bash
# 크리스마스 눈 — 리눅스 설치
#   curl -fsSL https://raw.githubusercontent.com/telescope308/telescode-downloads/main/linux/christmas-snow/install.sh | bash
set -e

BASE="https://raw.githubusercontent.com/telescope308/telescode-downloads/main/linux/christmas-snow"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/christmas-snow"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
BIN_DIR="$HOME/.local/bin"
BIN="$BIN_DIR/christmas-snow"
FILES="christmas_snow.pyw christmas_snow_linux.py"

say()  { printf '\033[1;33m❄\033[0m %s\n' "$*"; }
warn() { printf '\033[1;31m!\033[0m %s\n' "$*"; }

if [ "$(id -u)" = 0 ]; then
  warn "관리자(root) 계정 말고 평소 쓰는 계정으로 실행해 주세요."
  exit 1
fi

SUDO=""
if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi

# ── 1. 필요한 부품 ──
CHECK='import gi; gi.require_version("Gtk","3.0"); gi.require_version("PangoCairo","1.0"); from gi.repository import Gtk, PangoCairo; import cairo'
find_python() {
  for py in python3 /usr/bin/python3 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c "$CHECK" >/dev/null 2>&1; then
      command -v "$py"; return 0
    fi
  done
  return 1
}

install_pkgs() {  # $1 = 꼭 필요한 것, $2 = 있으면 좋은 것
  if command -v apt-get >/dev/null 2>&1; then
    $SUDO apt-get update -qq || true
    $SUDO apt-get install -y $1
    for p in $2; do $SUDO apt-get install -y "$p" >/dev/null 2>&1 || true; done
  elif command -v dnf >/dev/null 2>&1; then
    $SUDO dnf install -y $1
    for p in $2; do $SUDO dnf install -y "$p" >/dev/null 2>&1 || true; done
  elif command -v pacman >/dev/null 2>&1; then
    $SUDO pacman -S --needed --noconfirm $1
    for p in $2; do $SUDO pacman -S --needed --noconfirm "$p" >/dev/null 2>&1 || true; done
  elif command -v zypper >/dev/null 2>&1; then
    $SUDO zypper --non-interactive install $1
    for p in $2; do $SUDO zypper --non-interactive install "$p" >/dev/null 2>&1 || true; done
  else
    return 1
  fi
}

say "필요한 부품을 확인하는 중이에요..."
if command -v apt-get >/dev/null 2>&1; then
  BASIC="python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0"
  EXTRA="gir1.2-ayatanaappindicator3-0.1 gir1.2-keybinder-3.0"
  KFONT="fonts-nanum"
elif command -v dnf >/dev/null 2>&1; then
  BASIC="python3 python3-gobject python3-cairo gtk3"
  EXTRA="libayatana-appindicator-gtk3 keybinder3"
  KFONT="google-noto-sans-cjk-fonts"
elif command -v pacman >/dev/null 2>&1; then
  BASIC="python python-gobject python-cairo gtk3"
  EXTRA="libayatana-appindicator keybinder3"
  KFONT="noto-fonts-cjk"
elif command -v zypper >/dev/null 2>&1; then
  BASIC="python3 python3-gobject python3-gobject-cairo typelib-1_0-Gtk-3_0"
  EXTRA="typelib-1_0-AyatanaAppIndicator3-0_1 typelib-1_0-Keybinder-3_0"
  KFONT="noto-sans-cjk-fonts"
fi

PY="$(find_python || true)"
HAS_EXTRA=0
if [ -n "$PY" ] && "$PY" -c 'import gi
for n in ("AyatanaAppIndicator3","AppIndicator3"):
    try:
        gi.require_version(n,"0.1"); break
    except Exception: pass
else: raise SystemExit(1)' >/dev/null 2>&1; then HAS_EXTRA=1; fi
NEED_FONT=0
if command -v fc-list >/dev/null 2>&1 && [ -z "$(fc-list :lang=ko 2>/dev/null | head -1)" ]; then NEED_FONT=1; fi

if [ -z "$PY" ] || [ "$HAS_EXTRA" = 0 ] || [ "$NEED_FONT" = 1 ]; then
  if [ -n "$BASIC" ]; then
    say "부품을 설치해요. 컴퓨터 비밀번호를 물어볼 수 있어요."
    FONT_PKG=""; [ "$NEED_FONT" = 1 ] && FONT_PKG="$KFONT"
    install_pkgs "$BASIC" "$EXTRA $FONT_PKG" || true
  fi
  PY="$(find_python || true)"
fi
if [ -z "$PY" ]; then
  warn "필요한 부품(파이썬 GTK)을 설치하지 못했어요."
  warn "우분투·민트라면:  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0"
  exit 1
fi

# ── 2. 프로그램 파일 ──
say "프로그램을 내려받는 중이에요..."
mkdir -p "$APP_DIR" "$BIN_DIR" "$APPS"
SRC_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
for f in $FILES; do
  if [ -n "$SRC_DIR" ] && [ -f "$SRC_DIR/$f" ]; then
    cp "$SRC_DIR/$f" "$APP_DIR/$f"
  elif command -v curl >/dev/null 2>&1; then
    curl -fsSL "$BASE/$f" -o "$APP_DIR/$f"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$APP_DIR/$f" "$BASE/$f"
  else
    warn "curl이나 wget이 필요해요."; exit 1
  fi
done

# ── 3. 실행 명령·프로그램 메뉴 ──
cat > "$BIN" <<EOF
#!/bin/sh
exec "$PY" "$APP_DIR/christmas_snow_linux.py" "\$@"
EOF
chmod +x "$BIN"
ICON="$("$PY" "$APP_DIR/christmas_snow_linux.py" --make-icon 2>/dev/null || echo "")"

cat > "$APPS/christmas-snow.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=크리스마스 눈
Comment=바탕화면 위로 아스키 눈과 트리가 덮이는 겨울 오버레이
Exec="$BIN"
Icon=$ICON
Terminal=false
Categories=Utility;Amusement;
EOF
cat > "$APPS/christmas-snow-quit.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=크리스마스 눈 끄기
Comment=내리고 있는 크리스마스 눈을 끕니다
Exec="$BIN" --quit
Icon=$ICON
Terminal=false
Categories=Utility;
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true

# ── 4. 켜기 ──
say "설치가 끝났어요! 눈을 내리게 할게요."
nohup "$BIN" >/dev/null 2>&1 &
echo
echo "  켜기  : 프로그램 메뉴의 '크리스마스 눈'   (또는 christmas-snow)"
echo "  끄기  : 프로그램 메뉴의 '크리스마스 눈 끄기' (또는 christmas-snow --quit)"
echo "  지우기: christmas-snow --uninstall"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo; echo "  ※ 터미널에서 christmas-snow 명령이 안 되면 $BIN 으로 실행해 주세요." ;;
esac
