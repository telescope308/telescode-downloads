"""
현재 포커스된(활성) 프로그램의 실행 파일 이름 / 창 제목만 확인하는 아주 작은 모듈
(기획서 7장 "현재 앱 인식" 대응).

Windows API(리눅스는 X11 창 속성)로 지금 화면 맨 앞에 있는 창이 어떤 프로그램인지, 그리고 창
제목이 무엇인지만 확인합니다. 창 "제목 표시줄" 문자열 외에 문서 내용, 코드 내용,
채팅 내용 등은 전혀 읽지 않습니다 — 기획서 7장의 "무엇을 수집하는지 명확하게
보여준다" 원칙을 지키기 위해서예요.
"""

import os
import platform

_IS_WINDOWS = platform.system() == "Windows"
_IS_LINUX = platform.system() == "Linux"

if _IS_LINUX:
    import linux_desktop  # 리눅스(X11)에서는 같은 일을 X11 창 속성으로 처리

if _IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def get_foreground_process_name():
    """지금 활성화된 창의 실행 파일 이름(소문자, 예: 'powerpnt.exe')을 반환.
    리눅스에서는 프로그램 이름(예: 'code', 'firefox')을 돌려줘요.
    확인할 수 없으면 None을 반환합니다."""
    if _IS_LINUX:
        return linux_desktop.get_foreground_process_name()
    if not _IS_WINDOWS:
        return None

    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return None

        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None

        h_process = _kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value
        )
        if not h_process:
            return None

        try:
            buf_len = wintypes.DWORD(260)
            buf = ctypes.create_unicode_buffer(buf_len.value)
            ok = _kernel32.QueryFullProcessImageNameW(
                h_process, 0, buf, ctypes.byref(buf_len)
            )
            if not ok:
                return None
            return os.path.basename(buf.value).lower()
        finally:
            _kernel32.CloseHandle(h_process)
    except Exception:
        return None


def get_foreground_window_title():
    """지금 활성화된 창의 제목 표시줄 문자열을 반환.
    확인할 수 없으면 None을 반환합니다."""
    if _IS_LINUX:
        return linux_desktop.get_foreground_window_title()
    if not _IS_WINDOWS:
        return None

    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return None

        length = _user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return None

        buf = ctypes.create_unicode_buffer(length + 1)
        _user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return None
