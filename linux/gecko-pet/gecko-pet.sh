#!/usr/bin/env bash
# 도마뱀 펫 — 켜기 · 끄기 · 자동 실행 · 지우기
#   gecko-pet                  켜기 (터미널을 닫아도 계속 떠 있어요)
#   gecko-pet --quit           끄기
#   gecko-pet --autostart on   로그인할 때 자동으로 켜기 (끄려면 off)
#   gecko-pet --uninstall      지우기
APP_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PY="$APP_DIR/.venv/bin/python"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/gecko-pet"
ME="$(id -u)"

running() { pgrep -u "$ME" -f -- "$APP_DIR/main.py" >/dev/null 2>&1; }

quit_pet() {
  running || return 1
  pkill -u "$ME" -f -- "$APP_DIR/main.py" || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do running || return 0; sleep 0.2; done
  pkill -9 -u "$ME" -f -- "$APP_DIR/main.py" || true
}

case "${1:-}" in
  "")
    if running; then echo "도마뱀 펫이 이미 켜져 있어요."; exit 0; fi
    if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then echo "바탕화면이 있는 환경에서 켜 주세요."; exit 1; fi
    mkdir -p "$LOG_DIR"
    cd "$APP_DIR" || exit 1
    nohup setsid "$PY" "$APP_DIR/main.py" >"$LOG_DIR/gecko-pet.log" 2>&1 </dev/null &
    sleep 2
    if running; then echo "도마뱀 펫을 켰어요."
    else echo "켜지 못했어요. 이유는 이 파일에 있어요: $LOG_DIR/gecko-pet.log"; exit 1; fi
    ;;
  --quit)
    if quit_pet; then echo "도마뱀 펫을 껐어요."; else echo "켜져 있는 도마뱀 펫이 없어요."; fi
    ;;
  --autostart)
    case "${2:-}" in
      on)  mkdir -p "$AUTO" && cp "$APPS/gecko-pet.desktop" "$AUTO/gecko-pet.desktop" && echo "로그인할 때 자동으로 켜져요." ;;
      off) rm -f "$AUTO/gecko-pet.desktop"; echo "자동 실행을 껐어요." ;;
      *)   echo "사용법: gecko-pet --autostart on  또는  gecko-pet --autostart off"; exit 1 ;;
    esac
    ;;
  --uninstall)
    quit_pet || true
    rm -f "$APPS/gecko-pet.desktop" "$APPS/gecko-pet-quit.desktop" "$AUTO/gecko-pet.desktop"
    [ "$(readlink -f "$HOME/.local/bin/gecko-pet" 2>/dev/null)" = "$APP_DIR/gecko-pet.sh" ] && rm -f "$HOME/.local/bin/gecko-pet"
    rm -rf "$LOG_DIR"
    # 설치 스크립트가 만든 폴더일 때만 통째로 지움
    if [ -f "$APP_DIR/.installed" ]; then cd / && rm -rf -- "$APP_DIR"; fi
    echo "도마뱀 펫을 지웠어요. 친밀도 같은 기억도 함께 지워졌어요."
    ;;
  *)
    echo "gecko-pet                      켜기"
    echo "gecko-pet --quit               끄기"
    echo "gecko-pet --autostart on|off   자동 실행 켜기·끄기"
    echo "gecko-pet --uninstall          지우기"
    ;;
esac
