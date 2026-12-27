#!/usr/bin/env bash
# 도마뱀 펫 — 리눅스 설치
#   curl -fsSL https://raw.githubusercontent.com/telescope308/telescode-downloads/main/linux/gecko-pet/install.sh | bash
set -e

BASE="https://raw.githubusercontent.com/telescope308/telescode-downloads/main/linux/gecko-pet"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/gecko-pet"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
BIN_DIR="$HOME/.local/bin"
BIN="$BIN_DIR/gecko-pet"
FILES="main.py chat_window.py app_detect.py window_detect.py linux_desktop.py memory.py pc_status.py ollama_client.py openai_client.py requirements.txt gecko-pet.sh assets.tar.gz"

say()  { printf '\033[1;33m●\033[0m %s\n' "$*"; }
warn() { printf '\033[1;31m!\033[0m %s\n' "$*"; }

find_python() {  # 3.10 이상이고 가상환경을 만들 수 있는 파이썬
  for py in python3 /usr/bin/python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
      command -v "$py"; return 0
    fi
  done
  return 1
}

has_lib()  { { ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null; } | grep -q "$1"; }
has_font() { ! command -v fc-list >/dev/null 2>&1 || [ -n "$(fc-list "$1" 2>/dev/null | head -n 1)" ]; }

install_pkgs() {  # $1 = 꼭 필요한 것, $2 = 있으면 좋은 것
  if command -v apt-get >/dev/null 2>&1; then
    $SUDO apt-get update -qq </dev/null || true
    $SUDO apt-get install -y $1 </dev/null
    for p in $2; do $SUDO apt-get install -y "$p" </dev/null >/dev/null 2>&1 || true; done
  elif command -v dnf >/dev/null 2>&1; then
    $SUDO dnf install -y $1 </dev/null
    for p in $2; do $SUDO dnf install -y "$p" </dev/null >/dev/null 2>&1 || true; done
  elif command -v pacman >/dev/null 2>&1; then
    $SUDO pacman -S --needed --noconfirm $1 </dev/null
    for p in $2; do $SUDO pacman -S --needed --noconfirm "$p" </dev/null >/dev/null 2>&1 || true; done
  elif command -v zypper >/dev/null 2>&1; then
    $SUDO zypper --non-interactive install $1 </dev/null
    for p in $2; do $SUDO zypper --non-interactive install "$p" </dev/null >/dev/null 2>&1 || true; done
  else
    return 1
  fi
}

main() {
  if [ "$(id -u)" = 0 ]; then
    warn "관리자(root) 계정 말고 평소 쓰는 계정으로 실행해 주세요."; exit 1
  fi
  SUDO=""; command -v sudo >/dev/null 2>&1 && SUDO="sudo"

  # ── 1. 컴퓨터에 필요한 부품 ──
  say "필요한 부품을 확인하는 중이에요..."
  if command -v apt-get >/dev/null 2>&1; then
    BASIC="python3 python3-venv libxcb-cursor0"
    EXTRA="libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-image0 libxcb-render-util0 libxcb-xinerama0 libegl1 libgl1"
    KFONT="fonts-nanum"; EFONT="fonts-noto-color-emoji"
  elif command -v dnf >/dev/null 2>&1; then
    BASIC="python3 xcb-util-cursor"; EXTRA="libxkbcommon-x11 xcb-util-wm xcb-util-keysyms xcb-util-image xcb-util-renderutil libglvnd-egl"
    KFONT="google-noto-sans-cjk-fonts"; EFONT="google-noto-color-emoji-fonts"
  elif command -v pacman >/dev/null 2>&1; then
    BASIC="python xcb-util-cursor"; EXTRA="libxkbcommon-x11 xcb-util-wm xcb-util-keysyms xcb-util-image xcb-util-renderutil libglvnd"
    KFONT="noto-fonts-cjk"; EFONT="noto-fonts-emoji"
  elif command -v zypper >/dev/null 2>&1; then
    BASIC="python3 libxcb-cursor0"; EXTRA="libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-image0 libxcb-render-util0"
    KFONT="noto-sans-cjk-fonts"; EFONT="noto-coloremoji-fonts"
  fi

  PY="$(find_python || true)"
  FONTS=""
  has_font ":lang=ko" || FONTS="$KFONT"
  has_font ":color=true" || FONTS="$FONTS $EFONT"
  if [ -z "$PY" ] || ! has_lib "libxcb-cursor.so.0" || [ -n "${FONTS// /}" ]; then
    if [ -n "${BASIC:-}" ]; then
      say "부품을 설치해요. 컴퓨터 비밀번호를 물어볼 수 있어요."
      install_pkgs "$BASIC" "$EXTRA $FONTS" || warn "일부 부품을 설치하지 못했어요. 그대로 이어서 해 볼게요."
    fi
    PY="$(find_python || true)"
  fi
  if [ -z "$PY" ]; then
    warn "파이썬 3.10 이상과 가상환경(venv)이 필요해요."
    warn "우분투·민트라면:  sudo apt install python3 python3-venv"
    exit 1
  fi

  # ── 2. 프로그램 파일 (다 받은 다음에 한꺼번에 옮김) ──
  say "프로그램을 내려받는 중이에요..."
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  SRC_DIR=""
  if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
    SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  for f in $FILES; do
    if [ -n "$SRC_DIR" ] && [ -f "$SRC_DIR/$f" ]; then
      cp "$SRC_DIR/$f" "$TMP/$f"
    elif command -v curl >/dev/null 2>&1; then
      curl -fsSL "$BASE/$f" -o "$TMP/$f" </dev/null || { warn "$f 파일을 받지 못했어요. 인터넷 연결을 확인해 주세요."; exit 1; }
    elif command -v wget >/dev/null 2>&1; then
      wget -qO "$TMP/$f" "$BASE/$f" </dev/null || { warn "$f 파일을 받지 못했어요. 인터넷 연결을 확인해 주세요."; exit 1; }
    else
      warn "curl이나 wget이 필요해요."; exit 1
    fi
  done

  # 예전 버전이 켜져 있으면 끄고 바꿔 끼움 (기억 파일은 그대로 둠)
  [ -x "$APP_DIR/gecko-pet.sh" ] && "$APP_DIR/gecko-pet.sh" --quit >/dev/null 2>&1 || true
  mkdir -p "$APP_DIR" "$BIN_DIR" "$APPS"
  rm -rf "$APP_DIR/assets"
  tar -xzf "$TMP/assets.tar.gz" -C "$APP_DIR"
  rm -f "$TMP/assets.tar.gz"
  cp "$TMP"/* "$APP_DIR/"
  chmod +x "$APP_DIR/gecko-pet.sh"
  touch "$APP_DIR/.installed"

  # ── 3. 화면을 그리는 부품 (이 폴더 안에만 설치) ──
  say "화면을 그리는 부품을 받는 중이에요. 처음에는 몇 분 걸릴 수 있어요..."
  if ! "$APP_DIR/.venv/bin/python" -c 'pass' >/dev/null 2>&1; then
    rm -rf "$APP_DIR/.venv"; "$PY" -m venv "$APP_DIR/.venv"
  fi
  if ! "$APP_DIR/.venv/bin/python" -m pip install -q --disable-pip-version-check -r "$APP_DIR/requirements.txt" </dev/null; then
    warn "부품을 받지 못했어요. 인터넷 연결을 확인하고 같은 명령을 다시 실행해 주세요."; exit 1
  fi

  # ── 4. 실행 명령·프로그램 메뉴 ──
  ln -sf "$APP_DIR/gecko-pet.sh" "$BIN"
  cat > "$APPS/gecko-pet.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=도마뱀 펫
Comment=쓰는 앱과 컴퓨터 상태에 맞춰 반응하는 바탕화면 펫
Exec="$APP_DIR/gecko-pet.sh"
Icon=$APP_DIR/assets/icon.png
Terminal=false
Categories=Utility;Amusement;
StartupNotify=false
DESK
  cat > "$APPS/gecko-pet-quit.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=도마뱀 펫 끄기
Comment=떠 있는 도마뱀 펫을 끕니다
Exec="$APP_DIR/gecko-pet.sh" --quit
Icon=$APP_DIR/assets/icon.png
Terminal=false
Categories=Utility;
StartupNotify=false
DESK
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true

  # ── 5. 자동 실행 묻기 ──
  if [ ! -f "$AUTO/gecko-pet.desktop" ] && { : </dev/tty; } 2>/dev/null; then
    printf '컴퓨터를 켤 때마다 도마뱀 펫을 자동으로 켤까요? [y/N] ' >/dev/tty
    read -r ANSWER </dev/tty || ANSWER=""
    case "$ANSWER" in [yY]*|ㅇ*|네*|응*) "$APP_DIR/gecko-pet.sh" --autostart on ;; esac
  fi

  # ── 6. 켜기 ──
  say "설치가 끝났어요!"
  "$APP_DIR/gecko-pet.sh" || true
  echo
  echo "  켜기     : 프로그램 메뉴의 '도마뱀 펫'      (또는 gecko-pet)"
  echo "  끄기     : 프로그램 메뉴의 '도마뱀 펫 끄기' (또는 gecko-pet --quit)"
  echo "  자동 실행: gecko-pet --autostart on / off"
  echo "  지우기   : gecko-pet --uninstall"
  case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) echo; echo "  ※ 터미널에서 gecko-pet 명령이 안 되면 $BIN 으로 실행해 주세요." ;;
  esac
}

main "$@"
