"""
리눅스(X11) 전용: 활성 창 / 다른 창 위치 / 유휴 시간 확인.

Windows에서 app_detect.py, window_detect.py, main.py가 Windows API로 하던 일을
리눅스에서는 X11 표준 속성(EWMH: _NET_ACTIVE_WINDOW, _NET_CLIENT_LIST_STACKING 등)과
XScreenSaver 확장으로 똑같이 해요. 여기서도 창 "안의 내용"은 전혀 읽지 않고,
창 제목 / 어떤 프로그램인지 / 화면 어디에 떠 있는지만 봅니다.

- X11 세션(또는 Wayland 위의 XWayland)에서 동작해요.
- python-xlib이 없거나 DISPLAY가 없으면 모든 함수가 조용히 None / [] / 0 을 돌려줘서
  펫 자체는 그대로 실행돼요(해당 기능만 꺼진 상태).
- GNOME Wayland 세션에서는 유휴 시간을 GNOME의 IdleMonitor(D-Bus)로 대신 확인해요.
"""

import os
import shutil
import subprocess
import threading

try:
    import psutil
except Exception:  # psutil은 requirements에 있지만, 혹시 없어도 죽지 않게
    psutil = None

try:
    from Xlib import X, display as xdisplay
    from Xlib.error import XError

    _HAS_XLIB = True
except Exception:
    _HAS_XLIB = False

_lock = threading.Lock()
_display = None
_atoms = {}

# 발판으로 치지 않을 창 종류 (바탕화면, 독/패널, 메뉴, 툴팁, 알림 등)
_SKIP_WINDOW_TYPES = (
    "_NET_WM_WINDOW_TYPE_DESKTOP",
    "_NET_WM_WINDOW_TYPE_DOCK",
    "_NET_WM_WINDOW_TYPE_SPLASH",
    "_NET_WM_WINDOW_TYPE_MENU",
    "_NET_WM_WINDOW_TYPE_DROPDOWN_MENU",
    "_NET_WM_WINDOW_TYPE_POPUP_MENU",
    "_NET_WM_WINDOW_TYPE_TOOLTIP",
    "_NET_WM_WINDOW_TYPE_NOTIFICATION",
    "_NET_WM_WINDOW_TYPE_DND",
)


def is_wayland_session():
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get(
        "XDG_SESSION_TYPE", ""
    ).lower() == "wayland"


def _get_display():
    """X 서버 연결을 한 번만 만들어서 재사용. 실패하면 None."""
    global _display
    if not _HAS_XLIB or not os.environ.get("DISPLAY"):
        return None
    if _display is None:
        try:
            _display = xdisplay.Display()
        except Exception:
            _display = None
    return _display


def _atom(d, name):
    a = _atoms.get(name)
    if a is None:
        a = d.intern_atom(name)
        _atoms[name] = a
    return a


def _prop(d, win, name, prop_type=X.AnyPropertyType if _HAS_XLIB else 0):
    try:
        p = win.get_full_property(_atom(d, name), prop_type)
    except Exception:
        return None
    return p.value if p is not None else None


def _first(value):
    try:
        return value[0] if value is not None and len(value) else None
    except TypeError:
        return None


def _active_window(d):
    root = d.screen().root
    wid = _first(_prop(d, root, "_NET_ACTIVE_WINDOW"))
    if not wid:
        return None
    try:
        return d.create_resource_object("window", wid)
    except Exception:
        return None


def _window_title(d, win):
    title = _prop(d, win, "_NET_WM_NAME", _atom(d, "UTF8_STRING"))
    if title is None:
        title = _prop(d, win, "WM_NAME")
    if title is None:
        return None
    if isinstance(title, bytes):
        title = title.decode("utf-8", "replace")
    return str(title)


def _window_pid(d, win):
    return _first(_prop(d, win, "_NET_WM_PID"))


# ---------------------------------------------------------------------------
# 활성 창 (app_detect.py 리눅스 버전)
# ---------------------------------------------------------------------------


def get_foreground_process_name():
    """활성 창 프로그램 이름(소문자, 예: 'code', 'firefox'). 모르면 None."""
    with _lock:
        d = _get_display()
        if d is None:
            return None
        try:
            win = _active_window(d)
            pid = _window_pid(d, win) if win is not None else None
        except Exception:
            return None
    if not pid or psutil is None:
        return None
    try:
        return psutil.Process(int(pid)).name().lower()
    except Exception:
        return None


def get_foreground_window_title():
    """활성 창 제목 표시줄 문자열. 모르면 None."""
    with _lock:
        d = _get_display()
        if d is None:
            return None
        try:
            win = _active_window(d)
            return _window_title(d, win) if win is not None else None
        except Exception:
            return None


# ---------------------------------------------------------------------------
# 다른 창 위치 (window_detect.py 리눅스 버전)
# ---------------------------------------------------------------------------


def _visible_rect(d, win, root):
    """창이 화면에 실제로 보이는 사각형 (left, top, right, bottom). 제목 표시줄 포함,
    GTK 앱의 투명 그림자 여백은 제외."""
    geom = win.get_geometry()
    pos = root.translate_coords(win, 0, 0)  # 창 안쪽(클라이언트 영역)의 화면 좌표
    left, top = pos.x, pos.y
    right, bottom = left + geom.width, top + geom.height

    # 창 관리자가 그린 테두리/제목 표시줄 (서버 쪽 장식)
    frame = _prop(d, win, "_NET_FRAME_EXTENTS")
    if frame is not None and len(frame) == 4:
        fl, fr, ft, fb = (int(v) for v in frame)
        left, right, top, bottom = left - fl, right + fr, top - ft, bottom + fb

    # GTK 클라이언트 장식(CSD) 앱은 창 바깥에 투명한 그림자 여백이 있음 -> 빼줌
    gtk = _prop(d, win, "_GTK_FRAME_EXTENTS")
    if gtk is not None and len(gtk) == 4:
        gl, gr, gt, gb = (int(v) for v in gtk)
        left, right, top, bottom = left + gl, right - gr, top + gt, bottom - gb

    return left, top, right, bottom


def get_other_window_rects(exclude_titles=None):
    """지금 화면(현재 작업공간)에 보이는 다른 프로그램 창들의 (left, top, right, bottom)."""
    exclude = set(exclude_titles or ())
    my_pid = os.getpid()
    rects = []
    with _lock:
        d = _get_display()
        if d is None:
            return []
        try:
            root = d.screen().root
            ids = _prop(d, root, "_NET_CLIENT_LIST_STACKING") or _prop(
                d, root, "_NET_CLIENT_LIST"
            )
            if not ids:
                return []
            current_desktop = _first(_prop(d, root, "_NET_CURRENT_DESKTOP"))
            skip_types = {_atom(d, n) for n in _SKIP_WINDOW_TYPES}
            hidden = _atom(d, "_NET_WM_STATE_HIDDEN")

            for wid in ids:
                try:
                    win = d.create_resource_object("window", wid)
                    if _window_pid(d, win) == my_pid:
                        continue  # 게코 펫 자신(펫 창, 채팅창)은 발판이 아님

                    attrs = win.get_attributes()
                    if attrs.map_state != X.IsViewable:
                        continue

                    states = _prop(d, win, "_NET_WM_STATE") or []
                    if hidden in states:
                        continue  # 최소화된 창

                    types = _prop(d, win, "_NET_WM_WINDOW_TYPE") or []
                    if any(t in skip_types for t in types):
                        continue

                    desk = _first(_prop(d, win, "_NET_WM_DESKTOP"))
                    if (
                        current_desktop is not None
                        and desk is not None
                        and desk not in (current_desktop, 0xFFFFFFFF)
                    ):
                        continue  # 다른 작업공간에 있는 창

                    title = _window_title(d, win)
                    if not title or title in exclude:
                        continue

                    rects.append(_visible_rect(d, win, root))
                except XError:
                    continue  # 스캔 도중 창이 닫힌 경우 등
                except Exception:
                    continue
        except Exception:
            return []
    # _NET_CLIENT_LIST_STACKING은 아래->위 순서라, Windows(EnumWindows)처럼
    # "맨 위 창이 먼저" 오도록 뒤집어서 돌려줌
    rects.reverse()
    return rects


# ---------------------------------------------------------------------------
# 유휴 시간 (main.get_system_idle_seconds 리눅스 버전)
# ---------------------------------------------------------------------------


def _gnome_wayland_idle_seconds():
    gdbus = shutil.which("gdbus")
    if not gdbus:
        return None
    try:
        out = subprocess.run(
            [
                gdbus, "call", "--session",
                "--dest", "org.gnome.Mutter.IdleMonitor",
                "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
                "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime",
            ],
            capture_output=True, text=True, timeout=1.5,
        ).stdout
        # 출력 예: "(uint64 12345,)"
        digits = "".join(ch for ch in out.split()[-1] if ch.isdigit()) if out else ""
        return int(digits) / 1000.0 if digits else None
    except Exception:
        return None


def get_idle_seconds():
    """마지막 마우스/키보드 입력 이후 지난 시간(초). 모르면 0."""
    if is_wayland_session():
        # Wayland에서는 XWayland 쪽 입력만 보여서 X11 값이 부정확함 -> GNOME에 직접 물어봄
        sec = _gnome_wayland_idle_seconds()
        if sec is not None:
            return sec
    with _lock:
        d = _get_display()
        if d is None:
            return 0
        try:
            if not d.has_extension("MIT-SCREEN-SAVER"):
                return 0
            info = d.screen().root.screensaver_query_info()
            return info.idle / 1000.0
        except Exception:
            return 0
