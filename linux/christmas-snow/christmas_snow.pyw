# -*- coding: utf-8 -*-
"""
노트북 화면 전체에 눈이 내리는 크리스마스 오버레이 (아스키 아트 버전) — 2탄

- 투명한 창이 화면 맨 위에 깔리고, 마우스는 그대로 통과합니다.
- 작업표시줄 시계 옆 눈송이 아이콘 우클릭 → 메뉴
- 단축키: Ctrl+Alt+↑/↓ 눈 양, Ctrl+Alt+←/→ 바람, Ctrl+Alt+S 산타 썰매,
          Ctrl+Alt+P 잠깐 멈추기, Ctrl+Alt+Q 종료
"""
import sys
import os
import json
import math
import time
import queue
import shutil
import random
import datetime
import threading
import subprocess
import ctypes
import tkinter as tk
import tkinter.font as tkfont

IS_WIN = sys.platform == "win32"
if IS_WIN:
    from ctypes import wintypes

APP_NAME = "크리스마스 눈"
KEY = "#010203"  # 투명 처리되는 색 (그림에 절대 쓰지 말 것)
FPS = 30

SNOW_DENSITY = [0.02, 0.045, 0.075, 0.11, 0.17]  # 1~5단계, 화면 너비 1픽셀당 눈송이 수
SNOW_NAMES = ["1단계 (살짝)", "2단계 (조금)", "3단계 (보통)", "4단계 (많이)", "5단계 (폭설)"]
LIGHT_MODES = ["알록달록", "따뜻한 노랑", "물결"]
SPARKLE = {  # 반짝임 세기
    "은은하게": dict(light_p=0.26, blink=0.6, spark=0.4, big=0.0, dust=0, wave=False, edge=False, glow=False, fall=0.0),
    "반짝반짝": dict(light_p=0.36, blink=1.0, spark=1.2, big=0.03, dust=12, wave=True, edge=True, glow=True, fall=0.25),
    "화려하게": dict(light_p=0.44, blink=1.5, spark=2.4, big=0.08, dust=24, wave=True, edge=True, glow=True, fall=0.6),
}
PALETTE = ["#ff4b4b", "#ffd23f", "#3fa7ff", "#5cff7a", "#ff7bd5", "#ff9a3c"]


# ───────────────────────── 경로 ─────────────────────────
def data_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "ChristmasSnow")
    os.makedirs(d, exist_ok=True)
    return d


def settings_path():
    return os.path.join(data_dir(), "settings.json")


def quit_flag_path():
    return os.path.join(data_dir(), "quit.flag")


FROZEN = getattr(sys, "frozen", False)


def installed_script():
    if FROZEN:
        return os.path.join(data_dir(), "ChristmasSnow.exe")
    return os.path.join(data_dir(), "크리스마스_눈.pyw")


# ───────────────────────── 설정 ─────────────────────────
DEFAULTS = {
    "snow_level": 3, "lights": "알록달록", "tree_size": "보통", "wind_bias": 0,
    "tree": True, "friends": True, "cabin": True, "meteors": True,
    "autostart_done": False, "gifts": 2, "sparkle": "반짝반짝", "tree_side": "왼쪽 구석",
}


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(settings_path(), encoding="utf-8") as f:
            old = json.load(f)
        s.update(old)
        if "snow" in old and "snow_level" not in old:  # 1탄 설정 옮기기
            s["snow_level"] = {"조금": 2, "보통": 3, "폭설": 5}.get(old["snow"], 3)
    except Exception:
        pass
    s["snow_level"] = max(1, min(5, int(s.get("snow_level", 3))))
    s["wind_bias"] = max(-3, min(3, int(s.get("wind_bias", 0))))
    if s["lights"] not in LIGHT_MODES:
        s["lights"] = "알록달록"
    if s.get("tree_side") not in TREE_SIDES:
        s["tree_side"] = "왼쪽 구석"
    if s.get("sparkle") not in SPARKLE:
        s["sparkle"] = "반짝반짝"
    if s["tree_size"] not in TREE_TIERS:
        s["tree_size"] = "보통"
    return s


def save_settings(s):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)
    except Exception:
        pass


# ───────────────────────── 설치·자동 실행 ─────────────────────────
def startup_file():
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup", "크리스마스_눈.vbs")


def pythonw_path():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.exists(cand) else exe


def autostart_enabled():
    return IS_WIN and os.path.exists(startup_file())


def set_autostart(on):
    if not IS_WIN:
        return
    path = startup_file()
    if on:
        if FROZEN:
            vbs = 'CreateObject("Wscript.Shell").Run """{}""", 0, False\r\n'.format(installed_script())
        else:
            vbs = 'CreateObject("Wscript.Shell").Run """{}"" ""{}""", 0, False\r\n'.format(
                pythonw_path(), installed_script())
        with open(path, "w", encoding="utf-16") as f:
            f.write(vbs)
    else:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass


def ask_autostart():
    """처음 한 번만, 컴퓨터를 켤 때 자동으로 실행할지 물어본다"""
    try:
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        ok = messagebox.askyesno(
            APP_NAME,
            "컴퓨터를 켤 때마다 눈이 자동으로 내리게 할까요?\n\n"
            "나중에 시계 옆 눈송이 아이콘 우클릭 →\n'컴퓨터 켤 때 자동 실행'에서 바꿀 수 있어요.",
            parent=r)
        r.destroy()
        return bool(ok)
    except Exception:
        return False


def install_self(settings):
    """다운로드 폴더에서 실행해도 안전하게, 내 컴퓨터 안쪽(AppData)에 복사해 두고 거기서 자동 실행"""
    if not IS_WIN:
        return
    try:
        me = sys.executable if FROZEN else os.path.abspath(__file__)
        dst = installed_script()
        if os.path.normcase(me) != os.path.normcase(dst):
            shutil.copy2(me, dst)
        if not settings.get("autostart_done"):
            if ask_autostart():
                set_autostart(True)
            settings["autostart_done"] = True
            save_settings(settings)
        elif autostart_enabled():
            set_autostart(True)  # 예전 위치를 가리키고 있을 수 있으니 새로 고침
    except Exception:
        pass


# ───────────────────────── 윈도우 기능 ─────────────────────────
def set_dpi_aware():
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


_mutex = [None]


def _try_mutex():
    """이미 실행 중이면 True"""
    if not IS_WIN:
        return False
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = wintypes.HANDLE
    if _mutex[0]:
        k.CloseHandle(_mutex[0])
    _mutex[0] = k.CreateMutexW(None, False, "ChristmasSnowOverlayMutex")
    return k.GetLastError() == 183


def take_over():
    """이미 켜진 눈이 있으면 그걸 끄고 새 버전으로 바꾼다. 성공하면 True"""
    if not _try_mutex():
        return True
    try:
        open(quit_flag_path(), "w").close()
    except Exception:
        return False
    for _ in range(30):
        time.sleep(0.2)
        if not _try_mutex():
            return True
    try:
        os.remove(quit_flag_path())
    except Exception:
        pass
    return False


def screen_info(root):
    if IS_WIN:
        u = ctypes.windll.user32
        w, h = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        r = wintypes.RECT()
        u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
        return w, h, r.bottom
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    return w, h, h - 40


def get_hwnd(root):
    u = ctypes.windll.user32
    u.GetParent.restype = wintypes.HWND
    u.GetParent.argtypes = [wintypes.HWND]
    return u.GetParent(root.winfo_id())


def make_click_through(hwnd):
    u = ctypes.windll.user32
    style = u.GetWindowLongW(hwnd, -20)
    style |= 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000
    u.SetWindowLongW(hwnd, -20, style)


def keep_on_top(hwnd):
    ctypes.windll.user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


def other_app_fullscreen(w, h, my_hwnd):
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    fg = u.GetForegroundWindow()
    if not fg or fg == my_hwnd:
        return False
    buf = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(fg, buf, 256)
    if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False
    r = wintypes.RECT()
    u.GetWindowRect(fg, ctypes.byref(r))
    return r.left <= 0 and r.top <= 0 and r.right >= w and r.bottom >= h


def cursor_pos(root):
    if IS_WIN:
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    return root.winfo_pointerxy()


# ───────────────────────── 단축키 ─────────────────────────
HOTKEYS = {
    1: (0x26, "snow_up"), 2: (0x28, "snow_down"),
    3: (0x25, "wind_left"), 4: (0x27, "wind_right"),
    5: (0x53, "santa"), 6: (0x50, "pause"), 7: (0x51, "quit"),
}


def hotkey_loop(q, used_shift):
    u = ctypes.windll.user32
    MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 1, 2, 4, 0x4000
    for hid, (vk, name) in HOTKEYS.items():
        if not u.RegisterHotKey(None, hid, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
            # 노트북에 따라 Ctrl+Alt+화살표를 화면 회전에 쓰는 경우가 있어서 Shift를 더한 조합으로 대신
            if u.RegisterHotKey(None, hid, MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, vk):
                used_shift.add(name)
    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312:
            item = HOTKEYS.get(msg.wParam)
            if item:
                q.put(("hotkey", item[1]))


# ───────────────────────── 트레이 아이콘 ─────────────────────────
def ensure_tray_packages():
    try:
        import pystray  # noqa: F401
        import PIL  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        flags = 0x08000000 if IS_WIN else 0
        subprocess.run([sys.executable, "-m", "pip", "install", "--user", "pystray", "pillow"],
                       creationflags=flags, check=True, timeout=300)
        import site
        import importlib
        p = site.getusersitepackages()
        if p not in sys.path:
            sys.path.append(p)
        importlib.invalidate_caches()
        import pystray  # noqa: F401
        import PIL  # noqa: F401
        return True
    except Exception:
        return False


def make_tray_image():
    from PIL import Image, ImageDraw
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, s - 2, s - 2), fill=(20, 40, 90, 255))
    c = s / 2
    for k in range(6):
        a = math.pi / 3 * k
        d.line((c, c, c + math.cos(a) * 22, c + math.sin(a) * 22), fill="white", width=4)
        for side in (-1, 1):
            bx, by = c + math.cos(a) * 13, c + math.sin(a) * 13
            b = a + side * 0.7
            d.line((bx, by, bx + math.cos(b) * 8, by + math.sin(b) * 8), fill="white", width=3)
    return img


# ───────────────────────── 아스키 그림 ─────────────────────────
MIRROR = str.maketrans("()<>/\\{}[]`'", ")(><\\/}{]['`")


def pad(lines):
    w = max(len(t) for t, _ in lines)
    return [(t.ljust(w), c) for t, c in lines]


def mirror(s):
    return s[::-1].translate(MIRROR)


RED, WHITE, SKIN, BOOT, BROWN = "#ff4545", "#f4f8ff", "#ffd5b0", "#8a5a3a", "#c88a52"

SANTA_FRAMES = [pad(f) for f in [
    [("    _.-*", RED), ("   /__\\", WHITE), ("   (o o)", SKIN), ("   {www}", WHITE),
     (" @/[##]\\", RED), ("(@) |  \\", BOOT)],
    [("    _.-*", RED), ("   /__\\", WHITE), ("   (o o)", SKIN), ("   {www}", WHITE),
     (" @/[##]\\", RED), ("(@)  \\ |", BOOT)],
]]
SANTA_SACK_COLOR = "#c49a5a"

DEER_FRAMES = [pad(f) for f in [
    [("      \\|/", "#d8a46a"), ("     _(o)>", "#c08050"), (" ~/____)", "#c08050"), ("  /\\  /\\", "#a06a40")],
    [("      \\|/", "#d8a46a"), ("     _(o)>", "#c08050"), (" ~/____)", "#c08050"), ("  ||  ||", "#a06a40")],
]]
DEER_NOSE = (1, 10)  # (줄, 칸) — 오른쪽을 볼 때 코 위치

SNOWMAN = pad([("  _===_", "#6a7a90"), ("  (o o)", WHITE), (" <( : )>", WHITE), (" (  :  )", WHITE)])

CABIN = pad([
    ("           __          ", "#9a5a3a"),
    ("     ______||______    ", WHITE),
    ("    /~~~~~~~~~~~~~~\\   ", WHITE),
    ("   /~~~~~~~~~~~~~~~~\\  ", WHITE),
    ("  /__________________\\ ", BROWN),
    ("   | [##]  ___  [##] | ", BROWN),
    ("   |       | |       | ", BROWN),
    ("   |_______|.|_______| ", BROWN),
])

SLEIGH = [
    ("                     \\_/       \\_/  ", "#c8935a"),
    ("  _________          ~(o)>     ~(o)>  ", "#e0b080"),
    ("  \\ HO HO /=======   /\\\\ ===== /\\\\  ", "#ff5555"),
    ("   `------'                           ", "#ff5555"),
]

BIG_FONT = {
    "M": ["#   #", "## ##", "# # #", "#   #", "#   #"],
    "E": ["#####", "#    ", "#### ", "#    ", "#####"],
    "R": ["#### ", "#   #", "#### ", "#  # ", "#   #"],
    "Y": ["#   #", " # # ", "  #  ", "  #  ", "  #  "],
    "C": [" ####", "#    ", "#    ", "#    ", " ####"],
    "H": ["#   #", "#   #", "#####", "#   #", "#   #"],
    "I": ["#####", "  #  ", "  #  ", "  #  ", "#####"],
    "S": [" ####", "#    ", " ### ", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  "],
    "A": [" ### ", "#   #", "#####", "#   #", "#   #"],
}


TREE_TIERS = {"아주 작게": ([3, 3, 4], 9), "작게": ([3, 3, 4, 4], 10), "보통": ([3, 4, 5, 5], 11), "크게": ([3, 4, 5, 6], 12)}
TREE_SIDES = ["왼쪽 구석", "오른쪽 구석"]  # (층별 줄 수, 글자 크기)

# 트리 칠하기: 빛이 오른쪽 위에서 온다고 치고 (왼쪽=그늘, 오른쪽=밝음, 층 아래쪽=더 어둡게)
TREE_SHADES = {
    "dark": "#1d7d36", "mid": "#35c552", "light": "#7fe68e",
    "sdark": "#145a26", "smid": "#219140", "slight": "#4fbf61",
    "edgeL": "#18692d", "edgeR": "#9ef5a8", "droop": "#2a9a46",
}


def shade(hexc, f):
    """f<1 어둡게, f>1 밝게"""
    r, g, b = int(hexc[1:3], 16), int(hexc[3:5], 16), int(hexc[5:7], 16)
    if f <= 1:
        r, g, b = r * f, g * f, b * f
    else:
        k = f - 1
        r, g, b = r + (255 - r) * k, g + (255 - g) * k, b + (255 - b) * k
    r, g, b = (max(4, min(255, int(v))) for v in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def build_tree(tiers, light_p=0.26, seed=25):
    """층층이 겹친 전나무. 칸마다 (글자, 색 이름)을 담은 격자와 전구·장식줄 위치를 만든다"""
    rng = random.Random(seed)
    hws = []
    start = 0
    for ti, h in enumerate(tiers):
        for j in range(h):
            hws.append((start + j, j == h - 1))
        start = max(1, hws[-1][0] - 2)  # 다음 층은 확 좁게 시작해서 층층이 겹쳐 보이게
    maxhw = max(hw for hw, _ in hws)
    width = 2 * (maxhw + 4) + 1
    c = maxhw + 4
    grid, lights, garland, edges, inner = [], [], [], [], []
    for i, (hw, is_bottom) in enumerate(hws):
        row = i + 1
        cells = [(" ", None)] * width
        cells[c - hw - 1] = ("/", "edgeL")
        cells[c + hw + 1] = ("\\", "edgeR")
        if is_bottom:  # 가지 끝이 살짝 처짐
            cells[c - hw - 2] = ("_", "droop")
            cells[c + hw + 2] = ("_", "droop")
        edges.append((row, c - hw - 1, "/"))
        edges.append((row, c + hw + 1, "\\"))
        last_light = -5
        for col in range(c - hw, c + hw + 1):
            t = (col - c) / (hw + 0.5)
            tone = "dark" if t < -0.5 else "light" if t > 0.45 else "mid"
            if is_bottom:
                tone = "s" + tone
            inner.append((row, col, abs(t)))
            if i >= 2 and (col + row) % 7 == 3:
                garland.append((row, col))
                cells[col] = (" ", None)
            elif col - last_light > 1 and rng.random() < light_p:
                lights.append((row, col, rng.choice("o@0"), abs(t) > 0.62))
                last_light = col
            else:
                cells[col] = (rng.choice("**^*"), tone)
        grid.append(cells)
    garland.sort(key=lambda p: ((p[0] + p[1]) // 7, p[0]))
    return grid, lights, garland, edges, inner, width, c, hws[-1][0]


def make_box(w, h):
    """앞면·윗면·옆면이 보이는 선물상자. (글자, 면 이름) 격자"""
    rows = []
    r = 1 + w // 2  # 리본 칸
    top = [(" ", None)] + [("_", "top")] * (w + 1)
    top[r] = ("\\", "bow")
    top[r + 1] = ("/", "bow")
    rows.append(top)
    rows.append([("/", "top")] + [("▒", "top")] * w + [("/", "top"), ("|", "side")])
    rows[-1][r] = ("|", "rib")
    for k in range(h):
        mid_band = h >= 2 and k == h // 2
        line = [("|", "edge")]
        for col in range(1, w + 1):
            if col == r:
                line.append(("║" if not mid_band else "╬", "rib"))
            else:
                line.append(("═", "rib") if mid_band else ("█", "front"))
        line += [("|", "edge"), ("▓", "side")]
        rows.append(line)
    rows.append([("|", "edge")] + [("_", "edge")] * w + [("|", "edge"), ("/", "side")])
    return rows


BOX_SIZES = [(5, 2), (3, 1), (7, 1), (4, 3), (3, 2), (6, 2), (4, 1), (5, 3)]


# ───────────────────────── 걸어다니는 친구 ─────────────────────────
class Walker:
    def __init__(self, app, kind, frames, x, direction, speed):
        self.app, self.kind, self.frames = app, kind, frames
        self.cv = app.cv
        self.font = app.f_sprite
        self.cw, self.lh = app.sp_cw, app.sp_lh
        self.w = len(frames[0][0][0]) * self.cw
        self.x, self.dir, self.speed = x, direction, speed
        self.frame, self.dist, self.yoff, self.vy = 0, 0.0, 0.0, 0.0
        self.state, self.timer = "walk", 0.0
        self.gave_gift = False
        self.scared, self.cool = 0.0, 0.0
        self.ids = [self.cv.create_text(0, 0, anchor="w", text="", fill=c, font=self.font, tags="friend")
                    for _, c in frames[0]]
        self.extra = None
        if kind == "deer":
            self.extra = self.cv.create_text(0, 0, text="•", fill="#ff2020", font=self.font, tags="friend")
            self.bang = self.cv.create_text(0, 0, text="", fill="#ffe066", font=app.f_text, tags="friend")
        self._last_key = None
        self.cv.tag_raise("friend")

    @property
    def cx(self):
        return self.x + self.w / 2

    def ground_y(self):
        return self.app.ground - self.app._pile_height_px(self.cx) - 1

    def draw(self):
        lines = self.frames[self.frame]
        key = (self.frame, self.dir)
        n = len(lines)
        gy = self.ground_y() + self.yoff
        for i, (t, c) in enumerate(lines):
            y = gy - (n - 1 - i) * self.lh - self.lh / 2
            self.cv.coords(self.ids[i], self.x, y)
            if key != self._last_key:
                self.cv.itemconfigure(self.ids[i], text=t if self.dir > 0 else mirror(t))
        self._last_key = key
        if self.kind == "deer":
            r, col = DEER_NOSE
            if self.dir < 0:
                col = len(lines[0][0]) - 1 - col
            ny = gy - (n - 1 - r) * self.lh - self.lh / 2
            self.cv.coords(self.extra, self.x + col * self.cw + self.cw / 2, ny)
            on = int(self.app.t * 3) % 2 == 0
            self.cv.itemconfigure(self.extra, fill="#ff2020" if on else "#8a1010")
            self.cv.coords(self.bang, self.cx, gy - n * self.lh - 12)
            self.cv.itemconfigure(self.bang, text="!" if self.scared > 0 else "")

    def step(self, dt):
        """True를 돌려주면 화면 밖으로 나간 것"""
        app = self.app
        if self.state == "pause":
            self.timer -= dt
            if self.timer <= 0:
                if self.kind == "santa" and not self.gave_gift:
                    self.gave_gift = True
                    app.add_gift()
                self.state = "walk"
            self.frame = 0
            self.draw()
            return False

        sp = self.speed
        if self.kind == "deer":
            self.cool = max(0, self.cool - dt)
            mx, my = app.mouse
            gy = self.ground_y()
            if self.cool <= 0 and abs(mx - self.cx) < 120 and gy - 110 < my < gy + 30:
                self.scared, self.cool = 45, 60
                self.vy = -9
                self.dir = 1 if self.cx > mx else -1
            if self.scared > 0:
                self.scared -= dt
                sp *= 2.8
            if random.random() < 0.003 * dt:
                self.dir *= -1
            if random.random() < 0.002 * dt:
                self.state, self.timer = "pause", random.uniform(40, 120)
            if self.x < 5:
                self.dir = 1
            elif self.x + self.w > app.W - 5:
                self.dir = -1

        if self.kind == "santa" and not self.gave_gift and app.settings["tree"] \
                and app.settings["gifts"] < 8 \
                and abs(self.cx - self._gift_spot()) < sp * dt + 1:
            self.state, self.timer = "pause", 70
            self.draw()
            return False

        self.x += self.dir * sp * dt
        self.dist += sp * dt
        if self.dist > 9:
            self.dist = 0
            self.frame = 1 - self.frame
            app.add_footprint(self.cx - self.dir * self.w * 0.15)

        # 점프·통통 튀기
        if self.vy != 0 or self.yoff < 0:
            self.vy += 0.6 * dt
            self.yoff += self.vy * dt
            if self.yoff >= 0:
                self.yoff, self.vy = 0, 0
        elif self.kind == "deer":
            self.yoff = -abs(math.sin(self.x * 0.06)) * 4

        self.draw()
        return self.x > app.W + 40 or self.x + self.w < -40

    def _gift_spot(self):
        """트리 바로 옆, 선물을 놓을 자리"""
        if self.app.settings["tree_side"] == "왼쪽 구석":
            return self.app.tree_right + self.w / 2 + 6
        return self.app.tree_left - self.w / 2 - 6

    def delete(self):
        for i in self.ids:
            self.cv.delete(i)
        if self.extra:
            self.cv.delete(self.extra)
            self.cv.delete(self.bang)


# ───────────────────────── 메인 앱 ─────────────────────────
class SnowApp:
    def __init__(self, settings):
        self.settings = settings
        self.q = queue.Queue()
        self.paused = False
        self.fs_hidden = False
        self.tray = None
        self.hotkey_shift = set()
        self.mouse = (-999, -999)
        self.banner_until = 0.0

        r = self.root = tk.Tk()
        r.withdraw()
        self.W, self.H, self.ground = screen_info(r)
        r.overrideredirect(True)
        r.geometry(f"{self.W}x{self.H}+0+0")
        r.configure(bg=KEY)
        r.attributes("-topmost", True)
        if IS_WIN:
            r.attributes("-transparentcolor", KEY)
        self.cv = tk.Canvas(r, width=self.W, height=self.H, bg=KEY, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        r.deiconify()
        r.update_idletasks()
        self.hwnd = None
        if IS_WIN:
            self.hwnd = get_hwnd(r)
            make_click_through(self.hwnd)

        self.sym = "Segoe UI Symbol" if IS_WIN else "DejaVu Sans"
        self.mono = "Consolas" if IS_WIN else "DejaVu Sans Mono"
        kor = "맑은 고딕" if IS_WIN else "DejaVu Sans"
        self.layers = [
            dict(font=tkfont.Font(family=self.mono, size=8), speed=(0.6, 1.1), chars=".'", color="#cfdcec", w=0.45),
            dict(font=tkfont.Font(family=self.mono, size=12, weight="bold"), speed=(1.2, 2.0), chars="*+*", color="#e9f2fc", w=0.40),
            dict(font=tkfont.Font(family=self.sym, size=15), speed=(2.0, 3.0), chars="❄❅❆*", color="#ffffff", w=0.15),
        ]
        self.f_pile = tkfont.Font(family=self.mono, size=10, weight="bold")
        self.f_text = tkfont.Font(family=kor, size=12, weight="bold")
        self.f_osd = tkfont.Font(family=kor, size=22, weight="bold")
        self.f_sleigh = tkfont.Font(family=self.mono, size=11, weight="bold")
        self.f_sprite = tkfont.Font(family=self.mono, size=11, weight="bold")
        self.f_small = tkfont.Font(family=self.mono, size=9, weight="bold")
        self.f_banner = tkfont.Font(family=self.mono, size=9, weight="bold")
        self.sp_cw = self.f_sprite.measure("M")
        self.sp_lh = self.f_sprite.metrics("linespace") * 0.92

        self.flakes = []
        self.t = 0.0
        self.last = time.perf_counter()
        self.wind = 0.0
        self.footprints = []
        self.smoke = []
        self.meteors = []
        self.walkers = []
        self.snowman = None
        now = time.time()
        self.next_santa_walk = now + random.uniform(40, 90)
        self.next_snowman = now + random.uniform(60, 180)
        self.next_meteor = now + random.uniform(20, 60)

        self._init_pile()
        self._init_cabin()
        self._init_tree()
        self._init_santa()
        self._init_osd()
        self._init_banner()
        self._adjust_flakes(initial=True)
        self._sync_friends()

        self.root.after(1000 // FPS, self.tick)
        self.root.after(80, self.light_tick)
        self.root.after(1000, self.slow_tick)

    # ── 특별한 날 ──
    def is_xmas_days(self):
        d = datetime.date.today()
        return d.month == 12 and d.day in (24, 25)

    def snow_level(self):
        lv = self.settings["snow_level"]
        return min(5, lv + 1) if self.is_xmas_days() else lv

    # ── 눈송이 ──
    def _target_count(self):
        return int(self.W * SNOW_DENSITY[self.snow_level() - 1])

    def _new_flake(self, anywhere=False):
        r, acc, li = random.random(), 0, 0
        for i, L in enumerate(self.layers):
            acc += L["w"]
            if r <= acc:
                li = i
                break
        L = self.layers[li]
        x = random.uniform(0, self.W)
        y = random.uniform(-20, self.ground) if anywhere else random.uniform(-60, -10)
        fid = self.cv.create_text(x, y, text=random.choice(L["chars"]), fill=L["color"], font=L["font"], tags="snow")
        self.cv.tag_lower(fid, "pile")
        return dict(id=fid, x=x, y=y, vy=random.uniform(*L["speed"]), layer=li,
                    ph=random.uniform(0, 6.28), fr=random.uniform(0.5, 1.5), amp=random.uniform(0.2, 0.8))

    def _adjust_flakes(self, initial=False):
        target = self._target_count()
        added = 0
        while len(self.flakes) < target and (initial or added < 12):
            self.flakes.append(self._new_flake(anywhere=initial))
            added += 1
        removed = 0
        while len(self.flakes) > target and removed < 20:
            self.cv.delete(self.flakes.pop()["id"])
            removed += 1

    # ── 쌓인 눈 ──
    def _init_pile(self):
        self.pcw = max(4, self.f_pile.measure("#"))
        self.plh = self.f_pile.metrics("linespace") * 0.75
        self.ncols = self.W // self.pcw + 2
        self.pile = [0.0] * self.ncols
        self.pile_rows = 3
        self.melting = False
        self.pile_ids = []
        for r in range(self.pile_rows):
            y = self.ground - (r + 0.5) * self.plh
            self.pile_ids.append(self.cv.create_text(0, y, anchor="w", text="", fill="#f4f8ff",
                                                     font=self.f_pile, tags="pile"))

    def _pile_height_px(self, x):
        c = int(x / self.pcw)
        if 0 <= c < self.ncols:
            return self.pile[c] * self.plh
        return 0

    def _land(self, x, layer):
        c = int(x / self.pcw)
        if not (0 <= c < self.ncols) or self.melting:
            return
        add = 0.05 * layer
        self.pile[c] = min(self.pile_rows, self.pile[c] + add)
        for n in (c - 1, c + 1):
            if 0 <= n < self.ncols:
                self.pile[n] = min(self.pile_rows, self.pile[n] + add * 0.45)

    def _draw_pile(self):
        for r, iid in enumerate(self.pile_ids):
            chars = []
            for h in self.pile:
                v = h - r
                chars.append(" " if v <= 0.15 else "." if v < 0.4 else "░" if v < 0.65 else "▒" if v < 0.9 else "▓")
            self.cv.itemconfigure(iid, text="".join(chars))

    def _update_pile_slow(self):
        p = self.pile
        self.pile = [(p[max(0, i - 1)] + p[i] * 2 + p[min(self.ncols - 1, i + 1)]) / 4 for i in range(self.ncols)]
        mean = sum(self.pile) / self.ncols
        if not self.melting and mean > self.pile_rows * 0.72:
            self.melting = True
        if self.melting:
            self.pile = [h * 0.93 for h in self.pile]
            if mean < 0.35:
                self.melting = False

    def add_footprint(self, x):
        if len(self.footprints) > 90 or self._pile_height_px(x) < self.plh * 0.3:
            return
        y = self.ground - self._pile_height_px(x) + 3
        iid = self.cv.create_text(x, y, text=random.choice(":."), fill="#8d9db5", font=self.f_small, tags="foot")
        self.footprints.append(dict(id=iid, life=25 * FPS))

    # ── 오두막 ──
    def _init_cabin(self):
        self.cv.delete("cabin")
        self.smoke = []
        cw = self.f_sprite.measure("M")
        lh = self.sp_lh
        n = len(CABIN)
        cabin_w = len(CABIN[0][0]) * cw
        self.cabin_x = 20 if self.settings["tree_side"] == "오른쪽 구석" else self.W - cabin_w - 20
        bottom = self.ground - self.plh * 1.0
        self.cabin_items, self.cabin_windows = [], []
        for i, (t, c) in enumerate(CABIN):
            y = bottom - (n - 1 - i) * lh - lh / 2
            base = t.replace("#", " ")
            self.cabin_items.append(self.cv.create_text(self.cabin_x, y, anchor="w", text=base, fill=c,
                                                        font=self.f_sprite, tags="cabin"))
            for col, ch in enumerate(t):
                if ch == "#":
                    self.cabin_windows.append(self.cv.create_text(self.cabin_x + col * cw + cw / 2, y, text="#",
                                                                  fill="#ffcf6b", font=self.f_sprite, tags="cabin"))
        self.chimney = (self.cabin_x + 12 * cw, bottom - n * lh)
        self.cabin_right = self.cabin_x + len(CABIN[0][0]) * cw
        self._apply_cabin_visibility()

    def _apply_cabin_visibility(self):
        self.cv.itemconfigure("cabin", state="normal" if self.settings["cabin"] else "hidden")
        if not self.settings["cabin"]:
            for s in self.smoke:
                self.cv.delete(s["id"])
            self.smoke = []

    def _update_cabin(self, dt):
        if not self.settings["cabin"]:
            return
        if random.random() < 0.12 * dt and len(self.smoke) < 16:
            x, y = self.chimney
            iid = self.cv.create_text(x, y, text=random.choice("()o°"), fill="#c5ccd8", font=self.f_small, tags="cabin")
            self.smoke.append(dict(id=iid, x=x, y=y, life=110.0, ph=random.uniform(0, 6)))
        for s in self.smoke[:]:
            s["life"] -= dt
            s["y"] -= 0.55 * dt
            s["x"] += (self.wind * 0.35 + math.sin(s["ph"] + self.t * 1.5) * 0.3) * dt
            self.cv.coords(s["id"], s["x"], s["y"])
            if s["life"] < 40:
                self.cv.itemconfigure(s["id"], fill="#7d8594")
            if s["life"] <= 0:
                self.cv.delete(s["id"])
                self.smoke.remove(s)

    def _cabin_lights(self):
        h = datetime.datetime.now().hour
        evening = h >= 17 or h < 7
        for iid in self.cabin_windows:
            if evening:
                self.cv.itemconfigure(iid, fill=random.choice(["#ffcf6b", "#ffb347", "#ffe08a", "#ffc24d"]))
            else:
                self.cv.itemconfigure(iid, fill="#7f93a8")

    # ── 트리 ──
    def _runs(self, cells, x0, y, cw, colors, tags, font, base_list=None):
        """같은 색이 이어진 칸을 한 덩어리 글자로 그린다"""
        col = 0
        n = len(cells)
        while col < n:
            ch, tone = cells[col]
            if tone is None:
                col += 1
                continue
            start = col
            text = []
            while col < n and cells[col][1] == tone:
                text.append(cells[col][0])
                col += 1
            color = colors[tone]
            iid = self.cv.create_text(x0 + start * cw, y, anchor="w", text="".join(text), fill=color,
                                      font=font, tags=tags)
            if base_list is not None:
                base_list.append((iid, color))

    def _init_tree(self):
        self.cv.delete("tree")
        tiers, size = TREE_TIERS[self.settings["tree_size"]]
        P = SPARKLE[self.settings["sparkle"]]
        self.sp = P
        self.f_tree = tkfont.Font(family=self.mono, size=size, weight="bold")
        self.f_back = tkfont.Font(family=self.mono, size=max(7, size - 3), weight="bold")
        self.f_star = tkfont.Font(family=self.sym, size=size + 12, weight="bold")
        self.f_big_spark = tkfont.Font(family=self.sym, size=size + 9, weight="bold")
        self.f_glow = tkfont.Font(family=self.mono, size=max(7, size - 4), weight="bold")
        grid, lights, garland, edges, inner, width, c, bottom_hw = build_tree(tiers, P["light_p"])
        nbody = len(grid)
        cw = self.f_tree.measure("M")
        lh = self.f_tree.metrics("linespace")
        rows_total = nbody + 3
        layout, gmin, gmax = self._gift_layout(c)
        self.gift_layout = layout
        lo_col = min(c - bottom_hw - 4, gmin)
        hi_col = max(c + bottom_hw + 4, gmax)
        if self.settings["tree_side"] == "왼쪽 구석":
            x0 = 12 - lo_col * cw
        else:
            x0 = self.W - 12 - (hi_col + 1) * cw
        top = self.ground - rows_total * lh - self.plh * 1.3
        self.tree_geom = (x0, top, cw, lh, nbody, c)
        self.tree_cx = x0 + c * cw + cw / 2
        self.tree_left0 = self.tree_left = x0 + (c - bottom_hw - 3) * cw
        self.tree_right0 = self.tree_right = x0 + (c + bottom_hw + 4) * cw
        self.lights, self.garland, self.row_items, self.edges = [], [], [], []

        # 선물상자가 가리는 칸은 트리를 그리지 않음 (상자가 진짜 앞에 있는 것처럼)
        occ = set()
        base_row = nbody + 2
        n_g = min(8, self.settings["gifts"])
        for k in range(n_g):
            box, col, lift = layout[k]
            covered = k < 4 and k + 4 < n_g
            rows = len(box)
            for j, cells in enumerate(box):
                if covered and j == 0:
                    continue
                row = base_row - lift - (rows - 1 - j)
                for ci, (ch, tone) in enumerate(cells):
                    if tone:
                        occ.add((row, col + ci))
        grid = [[(" ", None) if (i + 1, ci) in occ else cell for ci, cell in enumerate(cells)]
                for i, cells in enumerate(grid)]
        depth_grid = [[(" ", None) if (i + 1, ci + 1) in occ else cell for ci, cell in enumerate(cells)]
                      for i, cells in enumerate(grid)]
        lights = [L for L in lights if (L[0], L[1]) not in occ]
        garland = [g for g in garland if g not in occ]
        inner = [t for t in inner if (t[0], t[1]) not in occ]

        def pos(row, col):
            return x0 + col * cw + cw / 2, top + row * lh + lh / 2

        # 바닥 그림자
        sh_w = bottom_hw * 2 + 9
        x, y = pos(nbody + 2, c - sh_w // 2)
        self.cv.create_text(x - cw / 2, y + lh * 0.45, anchor="w", text="▁" * sh_w, fill="#3a4a68",
                            font=self.f_tree, tags="tree")
        # 뒤쪽 두께 (왼쪽 아래로 한 칸 어긋난 어두운 층)
        depth = {k: "#0e3d1b" for k in TREE_SHADES}
        for i, cells in enumerate(depth_grid):
            x, y = pos(i + 1, 0)
            self._runs(cells, x - cw / 2 - cw * 0.45, y + lh * 0.28, cw, depth, "tree", self.f_tree)
        # 기둥 (왼쪽 어둡게, 오른쪽 밝게)
        trunk = [("|", "a"), ("|", "b"), ("|", "c")]
        tcol = {"a": "#7a4a22", "b": "#b5713a", "c": "#e0a466"}
        for k in range(2):
            row = nbody + 1 + k
            x, y = pos(row, c - 1)
            cells = [(" ", None) if (row, c - 1 + i) in occ else t for i, t in enumerate(trunk)]
            self._runs(cells, x - cw / 2, y, cw, tcol, "tree", self.f_tree)
        # 앞쪽 몸통
        for i, cells in enumerate(grid):
            x, y = pos(i + 1, 0)
            items = []
            self._runs(cells, x - cw / 2, y, cw, TREE_SHADES, "tree", self.f_tree, items)
            self.row_items.append(items)
        # 테두리 금빛
        for row, col, ch in edges:
            x, y = pos(row, col)
            if (row, col) in occ:
                ch = ""
            self.edges.append(self.cv.create_text(x, y, text=ch, fill="#ffe27a", font=self.f_tree,
                                                  tags=("tree", "tflip"), state="hidden"))
        for row, col in garland:
            x, y = pos(row, col)
            self.garland.append(self.cv.create_text(x, y, text="~", fill="#d4a017", font=self.f_tree, tags="tree"))
        # 전구 (가장자리 전구는 뒤쪽이라 작고 흐리게)
        for row, col, ch, back in lights:
            x, y = pos(row, col)
            color = random.choice(PALETTE)
            glows = []
            if P["glow"] and not back:
                for gx in (-0.55, 0.55):
                    glows.append(self.cv.create_text(x + gx * cw, y, text="·", fill=color, font=self.f_glow,
                                                     tags=("tree", "tflip")))
            iid = self.cv.create_text(x, y, text=ch, fill=shade(color, 0.6) if back else color,
                                      font=self.f_back if back else self.f_tree, tags="tree")
            self.lights.append(dict(id=iid, glows=glows, row=row, col=col, on=True, color=color, flash=0, back=back))
        self.tree_inner = [(r, cc) for r, cc, t in inner if t < 0.8 and r >= 2]
        self.tree_sparkles = []
        self.wave = -99.0
        self.next_wave = time.time() + 2
        # 별과 빛줄기
        sx, sy = pos(0, c)
        sy += 2
        self.star_pos = (sx, sy)
        self.rays = []
        dirs = [(1, 0, "-"), (0.75, -0.75, "/"), (0, -1, "|"), (-0.75, -0.75, "\\")]
        for g, (ux, uy, ch) in enumerate(dirs):
            for sgn in (1, -1):
                for dist, glyph in ((1.5, ch), (2.5, ch), (3.5, "·")):
                    if sgn == -1 and uy != 0 and dist > 1.5:
                        continue
                    ix = sx + ux * sgn * dist * cw
                    iy = sy + uy * sgn * dist * lh * 0.8
                    iid = self.cv.create_text(ix, iy, text=glyph, fill="#fff2a8", font=self.f_tree,
                                              tags=("tree", "tflip"), state="hidden")
                    self.rays.append((iid, g, dist))
        self.star = self.cv.create_text(sx, sy, text="★", fill="#ffe066", font=self.f_star, tags="tree")
        # 금가루
        self.dust = []
        for _ in range(P["dust"]):
            dx = random.uniform(self.tree_left0 + cw, self.tree_right0 - cw)
            dy = random.uniform(top - lh, top + (nbody + 1) * lh)
            iid = self.cv.create_text(dx, dy, text=random.choice("·.*"), fill="#ffe27a", font=self.f_glow,
                                      tags=("tree", "tflip"))
            self.dust.append(dict(id=iid, x=dx, y=dy, ph=random.uniform(0, 6.28), sp=random.uniform(0.3, 0.9)))
        self.star_dust = []
        # 카운트다운
        self.count_shadow = self.cv.create_text(sx + 1, top - lh * 2.4 + 1, text="", fill="#1a1a1a", font=self.f_text, tags="tree")
        self.count_text = self.cv.create_text(sx, top - lh * 2.4, text="", fill="#ffe7a0", font=self.f_text, tags="tree")
        self._draw_gifts()
        self._update_countdown()
        self._apply_tree_visibility()

    GIFT_COLORS = ["#e83a3a", "#3f8fe8", "#e8b82a", "#a85be0", "#3cc95a", "#ff8a2a", "#ff6bc4", "#4fd0e8"]
    RIBBONS = ["#ffe27a", "#ffffff", "#ff5a5a", "#ffe27a", "#ffffff", "#ffe27a", "#ffffff", "#ffe27a"]

    GIFT_BOTTOM = [(4, 1), (3, 2), (3, 1), (2, 1)]
    GIFT_TOP = [(3, 1), (2, 1), (2, 1), (2, 1)]

    def _gift_layout(self, c):
        """선물 8개 자리: 0~3은 기둥 양옆 바닥, 4~7은 그 위에 하나씩 쌓기"""
        items = {}
        right, left = c + 2, c - 1
        for k in range(4):
            box = make_box(*self.GIFT_BOTTOM[k])
            bw = len(box[1])
            if k % 2 == 0:
                col = right
                right += bw
            else:
                left -= bw
                col = left
            items[k] = (box, col, 0)
        for k in range(4, 8):
            below, bcol, blift = items[k - 4]
            items[k] = (make_box(*self.GIFT_TOP[k - 4]), bcol + 1, blift + len(below) - 1)
        cols = [col for _, col, _ in items.values()] + [col + len(box[1]) for box, col, _ in items.values()]
        return items, min(cols), max(cols)

    def _draw_gifts(self):
        self.cv.delete("gift")
        x0, top, cw, lh, nbody, c = self.tree_geom
        base_row = nbody + 2  # 기둥 맨 아랫줄
        n = min(8, self.settings["gifts"])
        for k in range(n):
            box, col, lift = self.gift_layout[k]
            base = self.GIFT_COLORS[k]
            colors = {
                "top": shade(base, 1.45), "front": base, "side": shade(base, 0.5),
                "edge": shade(base, 0.72), "rib": self.RIBBONS[k], "bow": self.RIBBONS[k],
            }
            covered = k < 4 and k + 4 < n  # 위에 상자가 올라가면 매듭 줄은 가려짐
            rows = len(box)
            for j, cells in enumerate(box):
                if covered and j == 0:
                    continue
                row = base_row - lift - (rows - 1 - j)
                y = top + row * lh + lh / 2
                self._runs(cells, x0 + col * cw, y, cw, colors, ("tree", "gift"), self.f_tree)
        # 산타가 선물을 놓을 자리는 선물 더미 바깥쪽
        lefts = [x0 + col * cw for _, col, _ in self.gift_layout.values()]
        rights = [x0 + (col + len(box[1])) * cw for box, col, _ in self.gift_layout.values()]
        self.tree_left = min(self.tree_left0, min(lefts))
        self.tree_right = max(self.tree_right0, max(rights))
        self._apply_tree_visibility()

    def add_gift(self):
        if self.settings["gifts"] < 8:
            self.settings["gifts"] += 1
            save_settings(self.settings)
            self._init_tree()
            x0, top, cw, lh, nbody, c = self.tree_geom
            for _ in range(8):
                self._spawn_tree_sparkle(self.tree_cx + random.uniform(-6, 6) * cw,
                                         top + (nbody + 1) * lh + random.uniform(-1, 1) * lh)

    def _apply_tree_visibility(self):
        on = self.settings["tree"]
        self.cv.itemconfigure("tree", state="normal" if on else "hidden")
        if on:  # 잠깐씩만 보이는 것들은 다음 반짝 때 다시 정해짐
            self.cv.itemconfigure("tflip", state="hidden")

    def _update_countdown(self):
        now = datetime.datetime.now()
        if now.month == 12 and now.day == 25:
            msg = "★ 메리 크리스마스! ★"
        elif now.month == 12 and now.day == 24:
            msg = "★ 오늘은 크리스마스 이브! ★"
        else:
            xmas = datetime.datetime(now.year, 12, 25)
            if now > xmas:
                xmas = datetime.datetime(now.year + 1, 12, 25)
            msg = f"크리스마스까지 D-{(xmas.date() - now.date()).days}"
        self.cv.itemconfigure(self.count_text, text=msg)
        self.cv.itemconfigure(self.count_shadow, text=msg)

    def _spawn_tree_sparkle(self, x=None, y=None, big=False):
        if x is None:
            x0, top, cw, lh, nbody, c = self.tree_geom
            r, cc = random.choice(self.tree_inner)
            x, y = x0 + cc * cw + cw / 2, top + r * lh + lh / 2
        if big:
            iid = self.cv.create_text(x, y, text="✦", fill="#ffffff", font=self.f_big_spark, tags="tree")
            seq = ["#ffffff", "#ffffff", "#fff3a0", "#ffe066", "#b0a060"]
        else:
            iid = self.cv.create_text(x, y, text=random.choice("✦✧+*"),
                                      fill=random.choice(["#ffffff", "#fff3a0", "#ffe066"]), font=self.f_tree, tags="tree")
            seq = [None] * random.randint(2, 5) + ["#b0a060"]
        if not self.settings["tree"]:
            self.cv.itemconfigure(iid, state="hidden")
        self.tree_sparkles.append([iid, seq])

    @staticmethod
    def _lc(L):
        return shade(L["color"], 0.6) if L["back"] else L["color"]

    def light_tick(self):
        """0.08초마다: 전구·빛 번짐·장식줄·빛 파도·별·반짝이·금가루"""
        if not (self.paused or self.fs_hidden) and self.settings["tree"]:
            P = self.sp
            mode = self.settings["lights"]
            k = int(self.t * 12)
            blink = P["blink"]
            for L in self.lights:
                if L["flash"]:
                    L["flash"] -= 1
                    if not L["flash"]:
                        self.cv.itemconfigure(L["id"], fill=self._lc(L))
                    continue
                if mode == "물결":
                    L["on"] = True
                    L["color"] = PALETTE[(k // 3 - L["row"]) % len(PALETTE)]
                    self.cv.itemconfigure(L["id"], fill=self._lc(L))
                elif random.random() < 0.09 * blink:
                    L["on"] = not L["on"]
                    if L["on"]:
                        L["color"] = random.choice(PALETTE) if mode == "알록달록" else \
                            random.choice(["#ffd56b", "#ffe9a8", "#ffc14d"])
                        if P["glow"]:  # 켜질 때 하얗게 '팟'
                            L["flash"] = 2
                            self.cv.itemconfigure(L["id"], fill="#b8b8b8" if L["back"] else "#ffffff")
                        else:
                            self.cv.itemconfigure(L["id"], fill=self._lc(L))
                    else:
                        off = "#5a4a3a" if mode == "알록달록" else "#8a6a2a"
                        self.cv.itemconfigure(L["id"], fill=shade(off, 0.7) if L["back"] else off)
                for g in L["glows"]:
                    self.cv.itemconfigure(g, state="normal" if L["on"] else "hidden", fill=L["color"])
            # 장식줄 위로 흐르는 빛
            n = len(self.garland)
            if n:
                head = (k // 2) % (n + 6)
                for i, iid in enumerate(self.garland):
                    d = abs(i - head)
                    self.cv.itemconfigure(iid, fill="#fffbe0" if d == 0 else "#ffe27a" if d <= 2 else "#c9961a")
            # 테두리 금빛 흐름 (위에서 아래로)
            if P["edge"]:
                nrows = len(self.edges) // 2
                head = (k // 2) % (nrows + 4)
                for i, iid in enumerate(self.edges):
                    row = i // 2
                    d = head - row
                    vis = 0 <= d <= 1
                    self.cv.itemconfigure(iid, state="normal" if vis else "hidden",
                                          fill="#ffffff" if d == 0 else "#ffe27a")
            # 빛 파도 (아래에서 위로 훑기 — 명암은 살린 채로 밝아짐)
            if P["wave"]:
                nb = len(self.row_items)
                if self.wave < -3 and time.time() > self.next_wave:
                    self.wave = nb + 1.0
                if self.wave >= -3:
                    self.wave -= 0.55
                    for r, items in enumerate(self.row_items):
                        d = abs(r - self.wave)
                        if d > 3.5:
                            continue
                        for iid, base in items:
                            self.cv.itemconfigure(iid, fill="#ffffff" if d < 0.6 else shade(base, 1.55) if d < 1.6
                                                  else shade(base, 1.25) if d < 2.6 else base)
                    if self.wave < -3:
                        self.next_wave = time.time() + random.uniform(3, 6) / P["blink"]
            # 별과 빛줄기
            sx, sy = self.star_pos
            g_on = (k // 2) % 4
            g_half = (g_on + 3) % 4
            for iid, g, dist in self.rays:
                if g == g_on:
                    self.cv.itemconfigure(iid, state="normal", fill="#ffffff" if dist < 2 else "#fff2a8")
                elif g == g_half and dist < 2:
                    self.cv.itemconfigure(iid, state="normal", fill="#bfa64a")
                else:
                    self.cv.itemconfigure(iid, state="hidden")
            pulse = ["#ffe066", "#fff4b0", "#ffffff", "#fff4b0"][k % 4]
            self.cv.itemconfigure(self.star, fill=pulse, text="★" if k % 8 else "✦")
            # 별가루가 사르르
            if random.random() < P["fall"]:
                x0, top, cw, lh, nbody, c = self.tree_geom
                iid = self.cv.create_text(sx + random.uniform(-1, 1) * cw, sy + lh * 0.5, text=random.choice("·*."),
                                          fill="#fff2a8", font=self.f_glow, tags="tree")
                self.star_dust.append(dict(id=iid, x=sx, y=sy + lh * 0.5, vx=random.uniform(-1.6, 1.6),
                                           life=random.randint(15, 40)))
            for d in self.star_dust[:]:
                d["life"] -= 1
                d["x"] += d["vx"]
                d["y"] += 2.2
                self.cv.coords(d["id"], d["x"], d["y"])
                if d["life"] < 6:
                    self.cv.itemconfigure(d["id"], fill="#9a8a4a")
                if d["life"] <= 0:
                    self.cv.delete(d["id"])
                    self.star_dust.remove(d)
            # 반짝이
            cnt = int(P["spark"]) + (1 if random.random() < P["spark"] % 1 else 0)
            for _ in range(cnt):
                self._spawn_tree_sparkle()
            if random.random() < P["big"]:
                self._spawn_tree_sparkle(big=True)
            for sp in self.tree_sparkles[:]:
                seq = sp[1]
                c0 = seq.pop(0)
                if c0:
                    self.cv.itemconfigure(sp[0], fill=c0)
                if not seq:
                    self.cv.delete(sp[0])
                    self.tree_sparkles.remove(sp)
            # 금가루
            for d in self.dust:
                d["y"] += math.sin(self.t * d["sp"] + d["ph"]) * 0.6
                d["x"] += math.cos(self.t * d["sp"] * 0.7 + d["ph"]) * 0.4
                self.cv.coords(d["id"], d["x"], d["y"])
                r = random.random()
                self.cv.itemconfigure(d["id"], state="normal" if r > 0.25 else "hidden",
                                      fill="#ffffff" if r > 0.9 else "#ffe27a")
        if not (self.paused or self.fs_hidden):
            self._update_banner_colors(int(self.t * 8))
        self.root.after(80, self.light_tick)

    # ── 산타 썰매 ──
    def _init_santa(self):
        self.santa = None
        self.sparkles = []
        self.next_santa = time.time() + random.uniform(60, 150)

    def call_santa(self):
        if self.santa:
            return
        cw = self.f_sleigh.measure("M")
        lh = self.f_sleigh.metrics("linespace")
        width = len(SLEIGH[0][0]) * cw
        base_y = random.uniform(self.H * 0.08, self.H * 0.25)
        ids = [self.cv.create_text(-width, base_y + i * lh, anchor="w", text=line, fill=color,
                                   font=self.f_sleigh, tags="santa") for i, (line, color) in enumerate(SLEIGH)]
        nose = self.cv.create_text(-width, base_y + lh, text="•", fill="#ff2020", font=self.f_sleigh, tags="santa")
        self.santa = dict(ids=ids, nose=nose, x=-width, y=base_y, cw=cw, lh=lh)

    def _update_santa(self, dt):
        s = self.santa
        if s:
            s["x"] += 3.2 * dt
            bob = math.sin(self.t * 3) * 6
            for i, iid in enumerate(s["ids"]):
                self.cv.coords(iid, s["x"], s["y"] + i * s["lh"] + bob)
            self.cv.coords(s["nose"], s["x"] + 36.5 * s["cw"], s["y"] + s["lh"] + bob)
            self.cv.itemconfigure(s["nose"], text="•" if int(self.t * 4) % 2 == 0 else "")
            if random.random() < 0.6 * dt:
                sx = s["x"] + s["cw"] + random.uniform(-6, 6)
                sy = s["y"] + 2.5 * s["lh"] + bob + random.uniform(-4, 4)
                iid = self.cv.create_text(sx, sy, text=random.choice("*+.✦"), fill="#ffe680",
                                          font=self.layers[1]["font"], tags="santa")
                self.sparkles.append(dict(id=iid, life=40.0, y=sy, x=sx))
            if s["x"] > self.W + 20:
                for iid in s["ids"] + [s["nose"]]:
                    self.cv.delete(iid)
                self.santa = None
                lo, hi = (60, 120) if self.is_xmas_days() else (180, 360)
                self.next_santa = time.time() + random.uniform(lo, hi)
        for p in self.sparkles[:]:
            p["life"] -= dt
            p["y"] += 0.6 * dt
            self.cv.coords(p["id"], p["x"], p["y"])
            if p["life"] < 15:
                self.cv.itemconfigure(p["id"], fill="#a08a50")
            if p["life"] <= 0:
                self.cv.delete(p["id"])
                self.sparkles.remove(p)

    # ── 걸어다니는 친구들 ──
    def _sync_friends(self):
        on = self.settings["friends"]
        has_deer = any(w.kind == "deer" for w in self.walkers)
        if on and not has_deer:
            x = random.uniform(self.W * 0.3, self.W * 0.6)
            self.walkers.append(Walker(self, "deer", DEER_FRAMES, x, random.choice([-1, 1]), 1.5))
        if not on:
            for w in self.walkers:
                w.delete()
            self.walkers = []
            self._remove_snowman()

    def spawn_santa_walker(self):
        if any(w.kind == "santa" for w in self.walkers):
            return
        w_px = len(SANTA_FRAMES[0][0][0]) * self.sp_cw
        if random.random() < 0.5:
            x, d = -w_px - 10, 1
        else:
            x, d = self.W + 10, -1
        self.walkers.append(Walker(self, "santa", SANTA_FRAMES, x, d, 1.1))

    def _update_walkers(self, dt):
        for w in self.walkers[:]:
            if w.step(dt):
                w.delete()
                self.walkers.remove(w)
                if w.kind == "santa":
                    lo, hi = (60, 120) if self.is_xmas_days() else (150, 300)
                    self.next_santa_walk = time.time() + random.uniform(lo, hi)
        self.cv.tag_raise("friend")

    def _spawn_snowman(self):
        cw = self.sp_cw
        width = len(SNOWMAN[0][0]) * cw
        lo, hi = 40, self.W - 60
        for on, a, b in ((self.settings["cabin"], self.cabin_x, self.cabin_right),
                         (self.settings["tree"], self.tree_left, self.tree_right)):
            if on:
                if a < self.W / 2:
                    lo = max(lo, b + 60)
                else:
                    hi = min(hi, a - 60)
        if hi - lo < width:
            return
        x = random.uniform(lo, hi - width)
        ids = [self.cv.create_text(x, 0, anchor="w", text=t, fill=c, font=self.f_sprite, tags="friend")
               for t, c in SNOWMAN]
        self.snowman = dict(ids=ids, x=x, age=0.0, life=random.uniform(150, 240) * FPS)

    def _remove_snowman(self):
        if self.snowman:
            for i in self.snowman["ids"]:
                self.cv.delete(i)
            self.snowman = None
            self.next_snowman = time.time() + random.uniform(360, 720)

    def _update_snowman(self, dt):
        s = self.snowman
        if not s:
            return
        s["age"] += dt
        frac = s["age"] / s["life"]
        n = len(SNOWMAN)
        gy = self.ground - self._pile_height_px(s["x"] + 3 * self.sp_cw) - 1
        if frac < 0.6:
            visible = n
        else:  # 위에서부터 녹기
            visible = max(0, n - int((frac - 0.6) / 0.4 * (n + 1)))
        for i, iid in enumerate(s["ids"]):
            show_i = i - (n - visible)
            if show_i < 0:
                if i == n - 1 and visible == 0:
                    self.cv.itemconfigure(iid, text="  ~~~~~", fill="#9ec4ff", state="normal")
                    self.cv.coords(iid, s["x"], gy - self.sp_lh / 2)
                else:
                    self.cv.itemconfigure(iid, state="hidden")
                continue
            self.cv.coords(iid, s["x"], gy - (n - 1 - i) * self.sp_lh - self.sp_lh / 2)
        if frac >= 1.08:
            self._remove_snowman()

    # ── 별똥별 ──
    def _spawn_meteor(self):
        x = random.uniform(self.W * 0.25, self.W * 0.95)
        y = random.uniform(self.H * 0.03, self.H * 0.2)
        vx, vy = -random.uniform(12, 16), random.uniform(4, 6)
        ids = [self.cv.create_text(x, y, text="*" if i == 0 else "·",
                                   fill=["#ffffff", "#e8f0ff", "#c0d0f0", "#90a4c8", "#6a7a98", "#4c5870"][i],
                                   font=self.layers[1]["font"], tags="meteor") for i in range(6)]
        self.meteors.append(dict(ids=ids, x=x, y=y, vx=vx, vy=vy, life=28.0))

    def _update_meteors(self, dt):
        for m in self.meteors[:]:
            m["x"] += m["vx"] * dt
            m["y"] += m["vy"] * dt
            m["life"] -= dt
            for i, iid in enumerate(m["ids"]):
                self.cv.coords(iid, m["x"] - m["vx"] * i * 0.45, m["y"] - m["vy"] * i * 0.45)
            if m["life"] <= 0:
                for iid in m["ids"]:
                    self.cv.delete(iid)
                self.meteors.remove(m)

    # ── 화면 안내 글씨 ──
    def _init_osd(self):
        cx, cy = self.W / 2, self.H * 0.42
        self.osd_shadow = self.cv.create_text(cx + 2, cy + 2, text="", fill="#141414", font=self.f_osd, justify="center")
        self.osd = self.cv.create_text(cx, cy, text="", fill="#ffffff", font=self.f_osd, justify="center")
        self.osd_until = 0.0

    def show_osd(self, text, secs=1.6, font=None):
        f = font or self.f_osd
        for iid in (self.osd_shadow, self.osd):
            self.cv.itemconfigure(iid, text=text, font=f)
            self.cv.tag_raise(iid)
        self.osd_until = time.time() + secs

    def _init_banner(self):
        cw = self.f_banner.measure("M")
        lh = self.f_banner.metrics("linespace")
        self.banner_letters = []
        for li, word in enumerate(["MERRY", "CHRISTMAS"]):
            total = len(word) * 6 * cw
            x = (self.W - total) / 2
            y = self.H * 0.06 + li * 6 * lh
            for j, ch in enumerate(word):
                art = "\n".join(row.replace("#", "█") for row in BIG_FONT[ch])
                iid = self.cv.create_text(x + j * 6 * cw, y, anchor="nw", text=art, fill="#ff4545",
                                          font=self.f_banner, tags="banner", state="hidden")
                self.banner_letters.append(iid)

    def _banner_visible(self):
        return self.is_xmas_days() or time.time() < self.banner_until

    def _update_banner_colors(self, k):
        vis = self._banner_visible()
        colors = ["#ff4545", "#35c552", "#ffd23f"]
        for i, iid in enumerate(self.banner_letters):
            if vis:
                c = colors[(i + k // 4) % 3] if random.random() > 0.04 else "#ffffff"
                self.cv.itemconfigure(iid, state="normal", fill=c)
            else:
                self.cv.itemconfigure(iid, state="hidden")

    # ── 매 프레임 ──
    def tick(self):
        now = time.perf_counter()
        dt = min(3.0, (now - self.last) * FPS)
        self.last = now
        self.t += dt / FPS

        if not (self.paused or self.fs_hidden):
            self.mouse = cursor_pos(self.root)
            mx, my = self.mouse
            bias = self.settings["wind_bias"] * 0.6
            self.wind = bias + 0.7 * math.sin(self.t * 0.13) + 0.45 * math.sin(self.t * 0.041 + 1.3)
            for f in self.flakes:
                f["y"] += f["vy"] * dt
                f["x"] += (self.wind * (0.4 + f["layer"] * 0.35)
                           + math.sin(f["ph"] + self.t * f["fr"]) * f["amp"]) * dt
                # 마우스 피하기
                dx, dy = f["x"] - mx, f["y"] - my
                if -70 < dx < 70 and -70 < dy < 70:
                    d = math.sqrt(dx * dx + dy * dy) + 1
                    if d < 70:
                        push = (70 - d) / 70 * 3.5 * dt
                        f["x"] += dx / d * push
                        f["y"] += dy / d * push * 0.4
                if f["x"] < -10:
                    f["x"] += self.W + 20
                elif f["x"] > self.W + 10:
                    f["x"] -= self.W + 20
                if f["y"] >= self.ground - self._pile_height_px(f["x"]):
                    if f["layer"] >= 1:
                        self._land(f["x"], f["layer"])
                    f["x"] = random.uniform(0, self.W)
                    f["y"] = random.uniform(-40, -8)
                self.cv.coords(f["id"], f["x"], f["y"])
            self._update_santa(dt)
            self._update_cabin(dt)
            self._update_meteors(dt)
            if self.settings["friends"]:
                self._update_walkers(dt)
                self._update_snowman(dt)
            for fp in self.footprints[:]:
                fp["life"] -= dt
                if fp["life"] <= 0 or self.melting:
                    self.cv.delete(fp["id"])
                    self.footprints.remove(fp)
            tnow = time.time()
            if not self.santa and tnow > self.next_santa:
                self.call_santa()
            if self.settings["friends"]:
                if tnow > self.next_santa_walk:
                    self.spawn_santa_walker()
                    self.next_santa_walk = tnow + 9999
                if not self.snowman and tnow > self.next_snowman:
                    self._spawn_snowman()
                    self.next_snowman = tnow + 9999
            if self.settings["meteors"] and tnow > self.next_meteor:
                self._spawn_meteor()
                self.next_meteor = tnow + random.uniform(40, 120)
            if self.osd_until and tnow > self.osd_until:
                self.osd_until = 0
                self.cv.itemconfigure(self.osd, text="")
                self.cv.itemconfigure(self.osd_shadow, text="")

        self._handle_queue()
        delay = max(1, int(1000 / FPS - (time.perf_counter() - now) * 1000))
        self.root.after(delay, self.tick)

    def slow_tick(self):
        if not (self.paused or self.fs_hidden):
            self._update_pile_slow()
            self._draw_pile()
            self._adjust_flakes()
            self._cabin_lights()
        if int(self.t) % 30 == 0:
            self._update_countdown()
        if os.path.exists(quit_flag_path()):
            try:
                os.remove(quit_flag_path())
            except Exception:
                pass
            self.quit()
            return
        if IS_WIN and self.hwnd:
            fs = other_app_fullscreen(self.W, self.H, self.hwnd)
            if fs != self.fs_hidden:
                self.fs_hidden = fs
                self._refresh_visibility()
            if not (self.paused or self.fs_hidden):
                keep_on_top(self.hwnd)
        self.root.after(1000, self.slow_tick)

    def _refresh_visibility(self):
        if self.paused or self.fs_hidden:
            self.root.withdraw()
        else:
            self.root.deiconify()
            if IS_WIN:
                make_click_through(self.hwnd)
                keep_on_top(self.hwnd)
            self.last = time.perf_counter()

    # ── 명령 처리 (메뉴·단축키) ──
    def _snow_osd(self):
        lv = self.settings["snow_level"]
        self.show_osd("눈   " + "❄" * lv + "○" * (5 - lv))

    def _wind_osd(self):
        b = self.settings["wind_bias"]
        if b == 0:
            self.show_osd("바람   잔잔하게")
        else:
            arrow = "←" if b < 0 else "→"
            self.show_osd("바람   " + arrow * abs(b))

    def hotkey_help(self):
        def k(name, key):
            return ("Ctrl+Alt+Shift+" if name in self.hotkey_shift else "Ctrl+Alt+") + key
        text = "\n".join([
            "단축키 안내",
            "",
            f"{k('snow_up', '↑')} / {k('snow_down', '↓')}   눈 양",
            f"{k('wind_left', '←')} / {k('wind_right', '→')}   바람",
            f"{k('santa', 'S')}   산타 썰매",
            f"{k('pause', 'P')}   잠깐 멈추기",
            f"{k('quit', 'Q')}   끄기",
        ])
        self.show_osd(text, secs=7, font=self.f_text)

    def _handle_queue(self):
        changed = False
        while True:
            try:
                cmd, val = self.q.get_nowait()
            except queue.Empty:
                break
            changed = True
            if cmd == "hotkey":
                cmd, val = {
                    "snow_up": ("snow_step", 1), "snow_down": ("snow_step", -1),
                    "wind_left": ("wind_step", -1), "wind_right": ("wind_step", 1),
                    "santa": ("santa", None), "pause": ("pause", None), "quit": ("quit", None),
                }[val]
            if cmd == "snow":
                self.settings["snow_level"] = val
                self._snow_osd()
            elif cmd == "snow_step":
                self.settings["snow_level"] = max(1, min(5, self.settings["snow_level"] + val))
                self._snow_osd()
            elif cmd == "wind_step":
                self.settings["wind_bias"] = max(-3, min(3, self.settings["wind_bias"] + val))
                self._wind_osd()
            elif cmd == "lights":
                self.settings["lights"] = val
            elif cmd == "tree_size":
                self.settings["tree_size"] = val
                self._init_tree()
            elif cmd == "tree_side":
                self.settings["tree_side"] = val
                self._init_cabin()
                self._init_tree()
            elif cmd == "sparkle":
                self.settings["sparkle"] = val
                self._init_tree()
            elif cmd == "toggle":
                self.settings[val] = not self.settings[val]
                if val == "tree":
                    self._apply_tree_visibility()
                elif val == "cabin":
                    self._apply_cabin_visibility()
                elif val == "friends":
                    self._sync_friends()
                elif val == "meteors" and not self.settings["meteors"]:
                    for m in self.meteors:
                        for iid in m["ids"]:
                            self.cv.delete(iid)
                    self.meteors = []
            elif cmd == "santa":
                if self.paused:
                    self.paused = False
                    self._refresh_visibility()
                self.call_santa()
            elif cmd == "santa_walk":
                if not self.settings["friends"]:
                    self.settings["friends"] = True
                    self._sync_friends()
                self.spawn_santa_walker()
            elif cmd == "banner":
                self.banner_until = time.time() + 12
            elif cmd == "help":
                self.hotkey_help()
            elif cmd == "pause":
                self.paused = not self.paused
                self._refresh_visibility()
            elif cmd == "autostart":
                set_autostart(not autostart_enabled())
            elif cmd == "quit":
                self.quit()
                return
        if changed:
            save_settings(self.settings)
            if self.tray:
                try:
                    self.tray.update_menu()
                except Exception:
                    pass

    def start_hotkeys(self):
        if IS_WIN:
            threading.Thread(target=hotkey_loop, args=(self.q, self.hotkey_shift), daemon=True).start()

    def start_tray(self):
        import pystray
        from pystray import MenuItem as Item, Menu

        def send(cmd, val=None):
            return lambda icon, item: self.q.put((cmd, val))

        def radio(cmd, key, value, label=None):
            return Item(label or value, send(cmd, value),
                        checked=lambda item: self.settings[key] == value, radio=True)

        def toggle(label, key):
            return Item(label, send("toggle", key), checked=lambda item: self.settings[key])

        menu = Menu(
            Item("눈 양", Menu(*[radio("snow", "snow_level", i + 1, SNOW_NAMES[i]) for i in range(5)])),
            Item("전구 모드", Menu(*[radio("lights", "lights", n) for n in LIGHT_MODES])),
            Item("반짝임 세기", Menu(*[radio("sparkle", "sparkle", n) for n in SPARKLE])),
            Item("트리 크기", Menu(*[radio("tree_size", "tree_size", n) for n in TREE_TIERS])),
            Item("트리 위치", Menu(*[radio("tree_side", "tree_side", n) for n in TREE_SIDES])),
            Item("보이기", Menu(
                toggle("트리", "tree"),
                toggle("걸어다니는 친구들", "friends"),
                toggle("오두막", "cabin"),
                toggle("별똥별", "meteors"),
            )),
            Menu.SEPARATOR,
            Item("산타 썰매 부르기", send("santa"), default=True),
            Item("산타 걸어오게 하기", send("santa_walk")),
            Item("메리 크리스마스 글씨 보기", send("banner")),
            Item("단축키 안내", send("help")),
            Menu.SEPARATOR,
            Item("잠깐 멈추기", send("pause"), checked=lambda item: self.paused),
            Item("컴퓨터 켤 때 자동 실행", send("autostart"), checked=lambda item: autostart_enabled()),
            Menu.SEPARATOR,
            Item("종료", send("quit")),
        )
        self.tray = pystray.Icon("christmas_snow", make_tray_image(), "크리스마스 눈 ❄", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def quit(self):
        save_settings(self.settings)
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ───────────────────────── 시작 ─────────────────────────
def install_with_notice():
    """처음 실행할 때 부품을 설치하는 동안 작은 안내 창을 띄운다"""
    try:
        import pystray  # noqa: F401
        import PIL  # noqa: F401
        return True
    except ImportError:
        pass
    result = {}
    w = tk.Tk()
    w.title(APP_NAME)
    w.configure(bg="#0f1d3a")
    w.attributes("-topmost", True)
    w.resizable(False, False)
    tk.Label(w, text="❄  처음 한 번만 준비하고 있어요...\n\n30초 정도 걸려요. 끝나면 눈이 내리기 시작해요!",
             bg="#0f1d3a", fg="white", font=("맑은 고딕", 12), padx=30, pady=25).pack()
    w.update_idletasks()
    w.geometry(f"+{(w.winfo_screenwidth() - w.winfo_width()) // 2}+{(w.winfo_screenheight() - w.winfo_height()) // 2}")
    th = threading.Thread(target=lambda: result.update(ok=ensure_tray_packages()), daemon=True)
    th.start()

    def check():
        if th.is_alive():
            w.after(300, check)
        else:
            w.destroy()

    w.after(300, check)
    w.mainloop()
    return result.get("ok", False)


def show_error(msg):
    from tkinter import messagebox
    r = tk.Tk()
    r.withdraw()
    messagebox.showerror(APP_NAME, msg)
    r.destroy()


def main():
    set_dpi_aware()
    if not take_over():
        show_error("이미 켜져 있는 눈이 있어요.\n시계 옆 눈송이 아이콘 우클릭 → '종료'로 먼저 끈 다음 다시 실행해 주세요.")
        return
    settings = load_settings()
    install_self(settings)
    has_tray = install_with_notice()
    app = SnowApp(settings)
    app.start_hotkeys()
    if has_tray:
        app.start_tray()
    first = not settings.get("welcomed")
    if first:
        settings["welcomed"] = True
        save_settings(settings)
        app.root.after(1500, app.hotkey_help)
    app.run()


if __name__ == "__main__":
    main()
