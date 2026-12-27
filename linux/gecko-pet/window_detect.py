"""
화면에 떠 있는 "다른" 프로그램 창들의 위치/크기만 확인하는 작은 모듈
(중력 & "창 위에 올라타기" 기능용, 기획서 7장 원칙 확장).

Windows API(EnumWindows)로 지금 화면에 보이는 다른 창들의 사각형 좌표만 가져옵니다.
창 "안"의 내용(문서, 코드, 채팅 내용 등)은 전혀 읽지 않고, 그 창이 화면의 어디에
떠 있는지(테두리 좌표)만 확인해요 — 게코가 그 창을 발판 삼아 위에 서 있거나,
창이 사라지면 다시 아래로 떨어질 수 있는지 계산하는 용도로만 씁니다.

리눅스(X11/XWayland)에서는 linux_desktop.py가 같은 일을 하고, 그 외 OS나 확인이
안 되는 환경에서는 빈 리스트를 반환해서 펫은 항상 화면 바닥에만 서 있게 됩니다.
"""

import ctypes
import platform

_IS_WINDOWS = platform.system() == "Windows"
_IS_LINUX = platform.system() == "Linux"

if _IS_LINUX:
    import linux_desktop  # 리눅스(X11)에서는 _NET_CLIENT_LIST 로 같은 일을 함

if _IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.windll.user32


def get_other_window_rects(exclude_titles=None):
    """
    지금 화면에 보이는(최소화되지 않은) 다른 프로그램 창들의 사각형 좌표 리스트를 반환.
    각 항목은 화면 기준 (left, top, right, bottom) 튜플이고, 맨 위(앞)에 있는 창이
    먼저 오는 순서예요 — 다른 창에 가려진 창 윗면은 발판으로 안 쓰기 위해 필요해요.

    게코 펫 자신의 창은 제목 표시줄이 없는 프레임리스 위젯이라 제목이 비어있어
    자동으로 제외되고, 채팅창처럼 제목이 있는 우리 쪽 창은 exclude_titles로
    직접 넘겨서 제외합니다.
    """
    if _IS_LINUX:
        return linux_desktop.get_other_window_rects(exclude_titles)
    if not _IS_WINDOWS:
        return []

    exclude = set(exclude_titles or ())
    rects = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd, _lparam):
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            if _user32.IsIconic(hwnd):  # 최소화된 창은 발판에서 제외
                return True

            length = _user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True  # 제목 없는 창(툴바, 우리 펫 자신 등)은 제외

            buf = ctypes.create_unicode_buffer(length + 1)
            _user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if not title or title in exclude:
                return True

            rect = wintypes.RECT()
            if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return True

            rects.append((rect.left, rect.top, rect.right, rect.bottom))
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(WNDENUMPROC(_callback), 0)
    except Exception:
        return []

    return rects
