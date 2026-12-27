#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
크리스마스 눈 — 리눅스판

윈도우판(christmas_snow.pyw)의 그림·움직임 코드를 그대로 쓰고,
리눅스에서 안 되는 부분(투명 창, 마우스 통과, 아이콘 메뉴, 단축키, 자동 실행)만
GTK로 바꿔 끼워서 실행한다.

  christmas-snow             켜기
  christmas-snow --quit      끄기
  christmas-snow --uninstall 지우기
"""
import os
import sys
import json
import time
import types
import fcntl
import shutil
import importlib.util
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
APP_NAME = "크리스마스 눈"

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "christmas-snow")
SHARE_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "christmas-snow")
AUTOSTART_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                              "autostart", "christmas-snow.desktop")
APPS_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "applications")
LAUNCHER = os.path.expanduser("~/.local/bin/christmas-snow")
ICON_PATH = os.path.join(SHARE_DIR, "snow.png")


def config_dir():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    return CONFIG_DIR


def quit_flag():
    return os.path.join(config_dir(), "quit.flag")


# ───────────────────────── 명령줄 (GTK 없이 되는 것들) ─────────────────────────
def cmd_quit():
    open(quit_flag(), "w").close()
    print("크리스마스 눈에 끄라고 알렸어요. 몇 초 안에 꺼져요.")


def cmd_uninstall():
    try:
        open(quit_flag(), "w").close()
        time.sleep(1.5)
    except Exception:
        pass
    for p in (AUTOSTART_FILE, LAUNCHER,
              os.path.join(APPS_DIR, "christmas-snow.desktop"),
              os.path.join(APPS_DIR, "christmas-snow-quit.desktop")):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
    for d in (SHARE_DIR, CONFIG_DIR):
        shutil.rmtree(d, ignore_errors=True)
    print("크리스마스 눈을 지웠어요.")


def make_icon(path=ICON_PATH, size=128):
    """눈송이 아이콘 그림 만들기"""
    import math
    import cairo
    os.makedirs(os.path.dirname(path), exist_ok=True)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(s)
    c = size / 2
    cr.arc(c, c, c - 3, 0, 2 * math.pi)
    cr.set_source_rgb(20 / 255, 40 / 255, 90 / 255)
    cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(6):
        a = math.pi / 3 * k
        cr.set_line_width(size / 16)
        cr.move_to(c, c)
        cr.line_to(c + math.cos(a) * size * 0.34, c + math.sin(a) * size * 0.34)
        cr.stroke()
        cr.set_line_width(size / 22)
        for side in (-1, 1):
            bx, by = c + math.cos(a) * size * 0.2, c + math.sin(a) * size * 0.2
            b = a + side * 0.7
            cr.move_to(bx, by)
            cr.line_to(bx + math.cos(b) * size * 0.12, by + math.sin(b) * size * 0.12)
            cr.stroke()
    s.write_to_png(path)
    return path


if __name__ == "__main__" and len(sys.argv) > 1:
    a = sys.argv[1]
    if a == "--quit":
        cmd_quit()
        sys.exit(0)
    if a == "--uninstall":
        cmd_uninstall()
        sys.exit(0)
    if a == "--make-icon":
        print(make_icon())
        sys.exit(0)

# ───────────────────────── GTK 준비 ─────────────────────────
# 웨이랜드 화면에서도 X11 호환층(XWayland)을 거치면 투명·마우스 통과 창을 만들 수 있다
if os.environ.get("DISPLAY") and os.environ.get("CS_KEEP_BACKEND") != "1":
    os.environ["GDK_BACKEND"] = "x11"

import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo  # noqa: E402
import cairo  # noqa: E402

IS_WAYLAND = (os.environ.get("XDG_SESSION_TYPE") == "wayland") or bool(os.environ.get("WAYLAND_DISPLAY"))


def monitor_info():
    """(모니터 x, y, 너비, 높이, 작업 영역 아래 y) — 주 모니터 기준"""
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    g = mon.get_geometry()
    wa = mon.get_workarea()
    return g.x, g.y, g.width, g.height, wa.y + wa.height


_MON = None


def _mon():
    global _MON
    if _MON is None:
        _MON = monitor_info()
    return _MON


def _pointer():
    disp = Gdk.Display.get_default()
    seat = disp.get_default_seat()
    _, x, y = seat.get_pointer().get_position()
    return x, y


# ───────────────────────── 글꼴 ─────────────────────────
_PCTX = None


def pango_ctx():
    global _PCTX
    if _PCTX is None:
        _PCTX = PangoCairo.FontMap.get_default().create_context()
        scr = Gdk.Screen.get_default()
        dpi = scr.get_resolution() if scr else -1
        PangoCairo.context_set_resolution(_PCTX, dpi if dpi and dpi > 0 else 96)
        fo = cairo.FontOptions()
        fo.set_antialias(cairo.ANTIALIAS_GRAY)
        PangoCairo.context_set_font_options(_PCTX, fo)
    return _PCTX


class Font:
    """tkinter.font.Font 흉내"""
    _n = 0

    def __init__(self, family="DejaVu Sans", size=10, weight="normal", **kw):
        Font._n += 1
        self.key = Font._n
        self.desc = Pango.FontDescription()
        self.desc.set_family(f"{family},Noto Sans CJK KR,NanumGothic,DejaVu Sans,Noto Sans Symbols2,sans")
        self.desc.set_size(int(abs(size) * Pango.SCALE))
        self.desc.set_weight(Pango.Weight.BOLD if weight == "bold" else Pango.Weight.NORMAL)
        self._m = {}

    def measure(self, text):
        lay = Pango.Layout.new(pango_ctx())
        lay.set_font_description(self.desc)
        lay.set_text(text, -1)
        return lay.get_pixel_size()[0]

    def metrics(self, what=None):
        if not self._m:
            fm = pango_ctx().get_metrics(self.desc, None)
            asc = fm.get_ascent() / Pango.SCALE
            desc = fm.get_descent() / Pango.SCALE
            lay = Pango.Layout.new(pango_ctx())
            lay.set_font_description(self.desc)
            lay.set_text("Mg", -1)
            line = lay.get_pixel_size()[1]
            self._m = {"ascent": int(asc), "descent": int(desc), "linespace": max(int(asc + desc), line)}
        return self._m[what] if what else dict(self._m)


def _font_from(f):
    if isinstance(f, Font):
        return f
    if isinstance(f, tuple):
        fam = f[0]
        size = f[1] if len(f) > 1 else 10
        weight = "bold" if "bold" in f[2:] else "normal"
        return Font(family=fam, size=size, weight=weight)
    return Font()


_DEFAULT_FONT = None


# ───────────────────────── 캔버스 ─────────────────────────
def _rgb(hexc, cache={}):
    v = cache.get(hexc)
    if v is None:
        h = hexc.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        try:
            v = (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)
        except Exception:
            v = (1, 1, 1)
        cache[hexc] = v
    return v


# 바뀐 곳만 골라 그리는 것보다 화면 전체를 한 번에 다시 그리는 쪽이 더 가벼웠음 (눈송이가 화면 곳곳에 흩어져 있어서)
FULL_REDRAW = True


class _Item:
    __slots__ = ("x", "y", "text", "fill", "font", "anchor", "state", "tags", "justify")


class Canvas:
    """tkinter.Canvas의 글자 그리기 부분만 흉내 (원래 코드는 글자만 씀)"""

    def __init__(self, master, **kw):
        self.root = master
        self.items = {}
        self.order = {}
        self._next = 1
        self._lay = {}
        self.dirty = True
        self.damage = []      # 바뀐 곳만 다시 그리려고 모아 두는 사각형들
        self.full = True
        self.area = Gtk.DrawingArea()
        self.area.set_app_paintable(True)
        self.area.connect("draw", self._draw)
        master._attach(self)

    def _bbox(self, it):
        if it.state == "hidden" or not it.text:
            return None
        _, w, h = self._layout(it)
        a = it.anchor
        if a == "w":
            x, y = it.x, it.y - h / 2
        elif a == "nw":
            x, y = it.x, it.y
        elif a == "e":
            x, y = it.x - w, it.y - h / 2
        elif a == "n":
            x, y = it.x - w / 2, it.y
        elif a == "s":
            x, y = it.x - w / 2, it.y - h
        else:
            x, y = it.x - w / 2, it.y - h / 2
        return (int(x) - 3, int(y) - 3, w + 6, h + 6)

    def _dmg(self, it):
        if self.full or FULL_REDRAW:
            return
        b = self._bbox(it)
        if b is not None:
            self.damage.append(b)
            if len(self.damage) > 3000:
                self.full = True
                self.damage = []

    def flush(self):
        """모아 둔 바뀐 곳만 다시 그리기 요청"""
        if self.full or FULL_REDRAW:
            self.area.queue_draw()
        elif self.damage:
            reg = cairo.Region([cairo.RectangleInt(*r) for r in self.damage])
            self.area.queue_draw_region(reg)
        self.damage = []
        self.full = False
        self.dirty = False

    # 원래 코드가 부르는 것들
    def pack(self, **kw):
        pass

    def _ids(self, what):
        if isinstance(what, int):
            return [what] if what in self.items else []
        if what == "all":
            return list(self.order)
        return [i for i in self.order if what in self.items[i].tags]

    def create_text(self, x, y, **kw):
        it = _Item()
        it.x, it.y = float(x), float(y)
        it.text = str(kw.get("text", ""))
        it.fill = kw.get("fill", "#000000")
        it.font = _font_from(kw.get("font")) if kw.get("font") is not None else _default_font()
        it.anchor = kw.get("anchor", "center")
        it.state = kw.get("state", "normal")
        t = kw.get("tags", ())
        it.tags = (t,) if isinstance(t, str) else tuple(t)
        it.justify = kw.get("justify", "left")
        iid = self._next
        self._next += 1
        self.items[iid] = it
        self.order[iid] = None
        self.dirty = True
        self._dmg(it)
        return iid

    def coords(self, what, *xy):
        if len(xy) == 1:
            xy = xy[0]
        nx, ny = float(xy[0]), float(xy[1])
        for i in self._ids(what):
            it = self.items[i]
            if it.x == nx and it.y == ny:
                continue
            self._dmg(it)
            it.x, it.y = nx, ny
            self._dmg(it)
            self.dirty = True

    def itemconfigure(self, what, **kw):
        if "font" in kw and kw["font"] is not None:
            kw["font"] = _font_from(kw["font"])
        if "tags" in kw:
            t = kw["tags"]
            kw["tags"] = (t,) if isinstance(t, str) else tuple(t)
        if "text" in kw:
            kw["text"] = str(kw["text"])
        for i in self._ids(what):
            it = self.items[i]
            if all(getattr(it, k) == v for k, v in kw.items()):
                continue
            self._dmg(it)
            for k, v in kw.items():
                setattr(it, k, v)
            self._dmg(it)
            self.dirty = True

    itemconfig = itemconfigure

    def delete(self, *whats):
        for what in whats:
            for i in self._ids(what):
                it = self.items.pop(i, None)
                if it is not None:
                    self._dmg(it)
                self.order.pop(i, None)
        self.dirty = True

    def tag_raise(self, what, above=None):
        for i in self._ids(what):
            self.order.pop(i)
            self.order[i] = None
            self._dmg(self.items[i])
        self.dirty = True

    def tag_lower(self, what, below=None):
        move = self._ids(what)
        if not move:
            return
        mv = set(move)
        rest = [i for i in self.order if i not in mv]
        pos = 0
        if below is not None:
            targets = set(self._ids(below))
            for k, i in enumerate(rest):
                if i in targets:
                    pos = k
                    break
            else:
                pos = len(rest)
        new = rest[:pos] + move + rest[pos:]
        self.order = dict.fromkeys(new)
        for i in move:
            self._dmg(self.items[i])
        self.dirty = True

    # 그리기
    def _layout(self, it):
        key = (it.text, it.font.key, it.justify)
        v = self._lay.get(key)
        if v is None:
            if len(self._lay) > 6000:
                self._lay.clear()
            lay = Pango.Layout.new(pango_ctx())
            lay.set_font_description(it.font.desc)
            lay.set_text(it.text, -1)
            if it.justify == "center":
                lay.set_alignment(Pango.Alignment.CENTER)
            w, h = lay.get_pixel_size()
            v = (lay, w, h)
            self._lay[key] = v
        return v

    def _draw(self, widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        items = self.items
        try:
            rects = [(r.x, r.y, r.x + r.width, r.y + r.height) for r in cr.copy_clip_rectangle_list()]
        except Exception:
            rects = None
        if rects and len(rects) > 400:
            x1, y1, x2, y2 = cr.clip_extents()
            rects = [(x1, y1, x2, y2)]
        for i in self.order:
            it = items[i]
            if it.state == "hidden" or not it.text:
                continue
            lay, w, h = self._layout(it)
            a = it.anchor
            if a == "w":
                x, y = it.x, it.y - h / 2
            elif a == "nw":
                x, y = it.x, it.y
            elif a == "e":
                x, y = it.x - w, it.y - h / 2
            elif a == "n":
                x, y = it.x - w / 2, it.y
            elif a == "s":
                x, y = it.x - w / 2, it.y - h
            else:
                x, y = it.x - w / 2, it.y - h / 2
            if rects is not None:
                x2, y2 = x + w, y + h
                for r in rects:
                    if x < r[2] and x2 > r[0] and y < r[3] and y2 > r[1]:
                        break
                else:
                    continue
            cr.move_to(round(x), round(y))
            cr.set_source_rgb(*_rgb(it.fill))
            PangoCairo.show_layout(cr, lay)
        self.dirty = False
        return True


def _default_font():
    global _DEFAULT_FONT
    if _DEFAULT_FONT is None:
        _DEFAULT_FONT = Font(size=10)
    return _DEFAULT_FONT


# ───────────────────────── 창 ─────────────────────────
class Tk:
    """tkinter.Tk 흉내: 투명하고 마우스가 지나가는 창"""
    _live = 0

    def __init__(self, *a, **kw):
        self.win = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.win.set_app_paintable(True)
        scr = self.win.get_screen()
        vis = scr.get_rgba_visual()
        if vis is not None:
            self.win.set_visual(vis)
        self.win.set_accept_focus(False)
        self.win.set_keep_above(True)
        self.win.set_title(APP_NAME)
        self.canvas = None
        self.shown = False
        Tk._live += 1
        self._alive = True

    def _attach(self, cv):
        self.canvas = cv
        self.win.add(cv.area)

        def frame():
            if not self._alive:
                return False
            if self.shown and cv.dirty:
                cv.flush()
            return True
        GLib.timeout_add(33, frame)  # 화면은 1초에 30번까지만 다시 그림

    def _click_through(self):
        try:
            self.win.input_shape_combine_region(cairo.Region())
        except Exception:
            pass

    def withdraw(self):
        if self.shown:
            self.win.hide()
            self.shown = False

    def deiconify(self):
        if self.canvas is not None:
            self.canvas.full = True
        self.win.show_all()
        self.shown = True
        self._click_through()
        gw = self.win.get_window()
        if gw:
            gw.raise_()

    def overrideredirect(self, flag=True):
        pass

    def geometry(self, spec):
        mx, my, mw, mh, _ = _mon()
        try:
            size = spec.split("+")[0]
            w, h = (int(v) for v in size.split("x"))
            self.win.set_default_size(w, h)
            self.win.resize(w, h)
        except Exception:
            pass
        self.win.move(mx, my)

    def configure(self, **kw):
        pass

    config = configure

    def attributes(self, *a):
        if len(a) >= 2 and a[0] == "-topmost":
            self.win.set_keep_above(bool(a[1]))

    def title(self, *a):
        pass

    def resizable(self, *a):
        pass

    def update_idletasks(self):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)

    update = update_idletasks

    def winfo_screenwidth(self):
        return _mon()[2]

    def winfo_screenheight(self):
        return _mon()[3]

    def winfo_pointerxy(self):
        x, y = _pointer()
        return x - _mon()[0], y - _mon()[1]

    def winfo_id(self):
        return 0

    def winfo_width(self):
        return self.win.get_allocated_width()

    def winfo_height(self):
        return self.win.get_allocated_height()

    def after(self, ms, fn, *args):
        def run():
            if not self._alive:
                return False
            fn(*args)
            return False
        return GLib.timeout_add(max(1, int(ms)), run)

    def after_cancel(self, tid):
        try:
            GLib.source_remove(tid)
        except Exception:
            pass

    def mainloop(self):
        if self._alive:
            Gtk.main()

    def destroy(self):
        if not self._alive:
            return
        self._alive = False
        self.win.destroy()
        if Gtk.main_level() > 0:
            Gtk.main_quit()


class Label:
    def __init__(self, *a, **kw):
        pass

    def pack(self, **kw):
        pass


def _dialog(kind, title, message, yesno=False):
    d = Gtk.MessageDialog(message_type=kind, buttons=Gtk.ButtonsType.NONE, text=title)
    d.format_secondary_text(message)
    d.set_keep_above(True)
    d.set_position(Gtk.WindowPosition.CENTER)
    if yesno:
        d.add_button("아니요", Gtk.ResponseType.NO)
        d.add_button("예", Gtk.ResponseType.YES)
        d.set_default_response(Gtk.ResponseType.YES)
    else:
        d.add_button("확인", Gtk.ResponseType.OK)
    r = d.run()
    d.destroy()
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    return r == Gtk.ResponseType.YES


def _askyesno(title, message, **kw):
    return _dialog(Gtk.MessageType.QUESTION, title, message, yesno=True)


def _showerror(title, message, **kw):
    _dialog(Gtk.MessageType.ERROR, title, message)


def _showinfo(title, message, **kw):
    _dialog(Gtk.MessageType.INFO, title, message)


def install_fake_tkinter():
    tkmod = types.ModuleType("tkinter")
    tkmod.Tk = Tk
    tkmod.Canvas = Canvas
    tkmod.Label = Label
    fontmod = types.ModuleType("tkinter.font")
    fontmod.Font = Font
    mb = types.ModuleType("tkinter.messagebox")
    mb.askyesno = _askyesno
    mb.showerror = _showerror
    mb.showinfo = _showinfo
    tkmod.font = fontmod
    tkmod.messagebox = mb
    sys.modules["tkinter"] = tkmod
    sys.modules["tkinter.font"] = fontmod
    sys.modules["tkinter.messagebox"] = mb


# ───────────────────────── 아이콘 메뉴 ─────────────────────────
def _indicator_module():
    for name in ("AyatanaAppIndicator3", "AppIndicator3"):
        try:
            gi.require_version(name, "0.1")
            return getattr(__import__("gi.repository", fromlist=[name]), name)
        except Exception:
            continue
    return None


class LinuxTray:
    """시계 옆(알림 영역) 눈송이 아이콘과 메뉴. 윈도우판 메뉴와 같은 항목"""

    def __init__(self, app, M):
        self.app, self.M = app, M
        self.ind = None
        self.status = None
        self.menu = None
        if not os.path.exists(ICON_PATH):
            try:
                make_icon()
            except Exception:
                pass
        AI = _indicator_module()
        if AI is not None:
            self.ind = AI.Indicator.new("christmas-snow", ICON_PATH, AI.IndicatorCategory.APPLICATION_STATUS)
            self.ind.set_status(AI.IndicatorStatus.ACTIVE)
            self.ind.set_title(APP_NAME)
            self._AI = AI
        else:
            try:
                self.status = Gtk.StatusIcon.new_from_file(ICON_PATH)
                self.status.set_tooltip_text(APP_NAME)
                self.status.connect("popup-menu", self._popup)
                self.status.connect("activate", lambda *_: self.app.q.put(("santa", None)))
            except Exception:
                self.status = None
        self.update_menu()

    @property
    def ok(self):
        return self.ind is not None or self.status is not None

    def _popup(self, icon, button, t):
        self.menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, t)

    def update_menu(self):
        M, app = self.M, self.app
        s = app.settings
        menu = Gtk.Menu()

        def send(cmd, val=None):
            return lambda *_: app.q.put((cmd, val))

        def item(label, cb, parent=menu):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", cb)
            parent.append(mi)
            return mi

        def check(label, active, cb, parent=menu, radio=False):
            mi = Gtk.CheckMenuItem(label=label)
            mi.set_draw_as_radio(radio)
            mi.set_active(bool(active))
            mi.connect("activate", cb)  # 상태를 정한 뒤에 연결해야 메뉴를 만들 때 실행되지 않음
            parent.append(mi)
            return mi

        def sub(label):
            mi = Gtk.MenuItem(label=label)
            m = Gtk.Menu()
            mi.set_submenu(m)
            menu.append(mi)
            return m

        m = sub("눈 양")
        for i in range(5):
            check(M.SNOW_NAMES[i], s["snow_level"] == i + 1, send("snow", i + 1), m, True)
        m = sub("전구 모드")
        for n in M.LIGHT_MODES:
            check(n, s["lights"] == n, send("lights", n), m, True)
        m = sub("반짝임 세기")
        for n in M.SPARKLE:
            check(n, s["sparkle"] == n, send("sparkle", n), m, True)
        m = sub("트리 크기")
        for n in M.TREE_TIERS:
            check(n, s["tree_size"] == n, send("tree_size", n), m, True)
        m = sub("트리 위치")
        for n in M.TREE_SIDES:
            check(n, s["tree_side"] == n, send("tree_side", n), m, True)
        m = sub("보이기")
        for label, key in (("트리", "tree"), ("걸어다니는 친구들", "friends"), ("오두막", "cabin"), ("별똥별", "meteors")):
            check(label, s[key], send("toggle", key), m)
        menu.append(Gtk.SeparatorMenuItem())
        santa = item("산타 썰매 부르기", send("santa"))
        item("산타 걸어오게 하기", send("santa_walk"))
        item("메리 크리스마스 글씨 보기", send("banner"))
        item("단축키 안내", send("help"))
        menu.append(Gtk.SeparatorMenuItem())
        check("잠깐 멈추기", app.paused, send("pause"))
        check("컴퓨터 켤 때 자동 실행", autostart_enabled(), send("autostart"))
        menu.append(Gtk.SeparatorMenuItem())
        item("종료", send("quit"))
        menu.show_all()
        self.menu = menu
        if self.ind is not None:
            self.ind.set_menu(menu)
            self.ind.set_secondary_activate_target(santa)

    def stop(self):
        if self.ind is not None:
            self.ind.set_status(self._AI.IndicatorStatus.PASSIVE)
        if self.status is not None:
            self.status.set_visible(False)


# ───────────────────────── 자동 실행·한 개만 켜기 ─────────────────────────
def _exec_line():
    if os.path.exists(LAUNCHER):
        return f'"{LAUNCHER}"'
    return f'"{sys.executable}" "{os.path.abspath(__file__)}"'


def autostart_enabled():
    return os.path.exists(AUTOSTART_FILE)


def set_autostart(on):
    if on:
        os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
        with open(AUTOSTART_FILE, "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\nType=Application\n"
                    f"Name={APP_NAME}\nName[ko]={APP_NAME}\nComment=바탕화면 위로 아스키 눈과 트리가 덮이는 겨울 오버레이\n"
                    f"Exec={_exec_line()}\nIcon={ICON_PATH}\nTerminal=false\n"
                    "X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=5\n")
    else:
        try:
            os.remove(AUTOSTART_FILE)
        except FileNotFoundError:
            pass


def ask_autostart():
    return _askyesno(APP_NAME, "컴퓨터를 켤 때마다 눈이 자동으로 내리게 할까요?\n\n"
                               "나중에 눈송이 아이콘 메뉴의\n'컴퓨터 켤 때 자동 실행'에서 바꿀 수 있어요.")


_lock_fd = [None]


def _try_lock():
    fd = os.open(os.path.join(config_dir(), "running.lock"), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _lock_fd[0] = fd
        return True
    except OSError:
        os.close(fd)
        return False


def take_over():
    """이미 켜진 눈이 있으면 그걸 끄고 새로 켠다"""
    if _try_lock():
        try:
            os.remove(quit_flag())  # 꺼져 있을 때 남은 '끄기' 표시는 지움
        except FileNotFoundError:
            pass
        return True
    open(quit_flag(), "w").close()
    for _ in range(40):
        time.sleep(0.2)
        if _try_lock():
            try:
                os.remove(quit_flag())
            except FileNotFoundError:
                pass
            return True
    return False


# ───────────────────────── 단축키 (X11에서만) ─────────────────────────
KEYS = [("Up", "snow_up"), ("Down", "snow_down"), ("Left", "wind_left"), ("Right", "wind_right"),
        ("s", "santa"), ("p", "pause"), ("q", "quit")]


def start_hotkeys(app):
    app.hotkeys_on = False
    if IS_WAYLAND:
        return  # 웨이랜드 화면은 다른 앱이 단축키를 가로채지 못하게 막혀 있음
    try:
        gi.require_version("Keybinder", "3.0")
        from gi.repository import Keybinder
        Keybinder.init()
    except Exception:
        return
    any_ok = False
    for key, name in KEYS:
        cb = (lambda keystr, n=name: app.q.put(("hotkey", n)))
        if Keybinder.bind(f"<Ctrl><Alt>{key}", cb):
            any_ok = True
        elif Keybinder.bind(f"<Ctrl><Alt><Shift>{key}", cb):
            app.hotkey_shift.add(name)
            any_ok = True
    app.hotkeys_on = any_ok


def hotkey_help(app):
    if getattr(app, "hotkeys_on", False):
        def k(name, key):
            return ("Ctrl+Alt+Shift+" if name in app.hotkey_shift else "Ctrl+Alt+") + key
        lines = [
            "단축키 안내", "",
            f"{k('snow_up', '↑')} / {k('snow_down', '↓')}   눈 양",
            f"{k('wind_left', '←')} / {k('wind_right', '→')}   바람",
            f"{k('santa', 'S')}   산타 썰매",
            f"{k('pause', 'P')}   잠깐 멈추기",
            f"{k('quit', 'Q')}   끄기",
        ]
    else:
        lines = ["조작 안내", "",
                 "이 화면 방식에서는 단축키를 쓸 수 없어요."]
        if app.tray is not None:
            lines.append("시계 옆 눈송이 아이콘 메뉴로 조절해 주세요.")
        lines += ["", "끄기: 프로그램 메뉴의 '크리스마스 눈 끄기'", "또는 터미널에서  christmas-snow --quit"]
    app.show_osd("\n".join(lines), secs=8, font=app.f_text)


# ───────────────────────── 실행 ─────────────────────────
def load_main_module():
    for p in (os.path.join(HERE, "christmas_snow.pyw"),
              os.path.join(HERE, "..", "christmas-snow", "christmas_snow.pyw")):
        if os.path.exists(p):
            loader = SourceFileLoader("christmas_snow", p)
            spec = importlib.util.spec_from_loader("christmas_snow", loader)
            mod = importlib.util.module_from_spec(spec)
            loader.exec_module(mod)
            return mod
    raise SystemExit("christmas_snow.pyw 파일을 찾지 못했어요.")


def patch(M):
    M.data_dir = config_dir
    M.autostart_enabled = autostart_enabled
    M.set_autostart = set_autostart
    M.ask_autostart = ask_autostart
    M.take_over = take_over

    def install_self(settings):
        if not settings.get("autostart_done"):
            if ask_autostart():
                set_autostart(True)
            settings["autostart_done"] = True
            M.save_settings(settings)
        elif autostart_enabled():
            set_autostart(True)  # 실행 위치가 바뀌었을 수 있으니 새로 고침
    M.install_self = install_self

    def screen_info(root):
        mx, my, mw, mh, wa_bottom = _mon()
        return mw, mh, wa_bottom - my
    M.screen_info = screen_info
    M.cursor_pos = lambda root: root.winfo_pointerxy()
    M.install_with_notice = lambda: True  # 리눅스판은 따로 내려받을 부품이 없음

    def start_tray(self):
        t = LinuxTray(self, M)
        self.tray = t if t.ok else None
    M.SnowApp.start_tray = start_tray
    M.SnowApp.start_hotkeys = lambda self: start_hotkeys(self)
    M.SnowApp.hotkey_help = lambda self: hotkey_help(self)


def main():
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        print("화면이 있는 데스크톱에서 실행해 주세요.")
        return 1
    install_fake_tkinter()
    scr = Gdk.Screen.get_default()
    if scr is None:
        print("화면에 연결하지 못했어요.")
        return 1
    if not scr.is_composited() and os.environ.get("CS_SKIP_COMPOSITE_CHECK") != "1":
        _showerror(APP_NAME, "지금 화면에서는 투명한 창을 만들 수 없어요.\n\n"
                             "데스크톱의 '화면 효과(컴포지터)'를 켠 다음 다시 실행해 주세요.\n"
                             "(우분투·민트·KDE는 보통 켜져 있어요. XFCE는 '창 관리자 조정 → 화면 합성'에서 켤 수 있어요.)")
        return 1
    M = load_main_module()
    patch(M)
    M.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
