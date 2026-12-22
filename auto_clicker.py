
import ctypes
import glob
import json
import os
import sys
import random
import threading
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import font as tkfont
from tkinter import messagebox, ttk

# ---------------------------------------------------------------- Win32 input

user32 = ctypes.WinDLL("user32", use_last_error=True)

try:  # make X/Y pixels match the real screen on scaled displays
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

try:  # 1 ms sleep resolution instead of ~15 ms
    ctypes.windll.winmm.timeBeginPeriod(1)
except Exception:
    pass


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short

BUTTON_FLAGS = {  # (down, up)
    "Left": (0x0002, 0x0004),
    "Right": (0x0008, 0x0010),
    "Middle": (0x0020, 0x0040),
}


def send_mouse(flags):
    inp = INPUT(type=0)
    inp.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


# Keys a macro step can press. Sent as hardware scan codes, which games
# (Roblox included) read more reliably than virtual-key codes.
KEYS = {c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
KEYS.update({"Space": 0x20, "Enter": 0x0D, "Tab": 0x09, "Esc": 0x1B, "Shift": 0x10,
             "Ctrl": 0x11, "Alt": 0x12, "Up": 0x26, "Down": 0x28, "Left": 0x25, "Right": 0x27})
EXTENDED_KEYS = {"Up", "Down", "Left", "Right"}
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT


def send_key(name, up):
    scan = user32.MapVirtualKeyW(KEYS[name], 0)
    flags = 0x0008 | (0x0002 if up else 0) | (0x0001 if name in EXTENDED_KEYS else 0)
    inp = INPUT(type=1)
    inp.ki = KEYBDINPUT(0, scan, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def move_cursor(x, y):
    user32.SetCursorPos(int(x), int(y))
    # a 1px nudge so games notice the cursor arrived (hover), then snap back exactly
    inp = INPUT(type=0)
    inp.mi = MOUSEINPUT(1, 0, 0, 0x0001, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    user32.SetCursorPos(int(x), int(y))


def move_abs(x, y):
    """Move the cursor with a real input event (games see it like a mouse moving)."""
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = max(2, user32.GetSystemMetrics(78)), max(2, user32.GetSystemMetrics(79))
    inp = INPUT(type=0)
    inp.mi = MOUSEINPUT(round((x - vx) * 65535 / (vw - 1)), round((y - vy) * 65535 / (vh - 1)), 0,
                        0x0001 | 0x8000 | 0x4000, 0, 0)  # MOVE | ABSOLUTE | VIRTUALDESK
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def cursor_pos():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


FKEYS = {f"F{i}": 0x6F + i for i in range(1, 13)}  # F1=0x70 ... F12=0x7B
PICK_KEY = "F8"

# ---------------------------------------------------------------- click style


DEFAULT_PROFILE = {  # typical human numbers, used until you record your own
    "hold_ms": [72, 80, 86, 92, 98, 105, 112, 124],
    "dwell_ms": [85, 100, 115, 130, 150, 170],
    "move_a": 120.0, "move_b": 95.0, "target_w": 56, "n": 0,
}


class ClickProfile:
    """Samples click timings from recorded human clicks."""

    def __init__(self, data=None):
        d = data if ClickProfile.valid(data) else DEFAULT_PROFILE
        self.data = d
        self.recorded = d is not DEFAULT_PROFILE and d.get("n", 0) > 0

    @staticmethod
    def valid(d):
        return (isinstance(d, dict) and isinstance(d.get("hold_ms"), list) and d["hold_ms"]
                and isinstance(d.get("dwell_ms"), list) and d["dwell_ms"]
                and all(isinstance(d.get(k), (int, float)) for k in ("move_a", "move_b", "target_w")))

    def hold(self):
        return random.choice(self.data["hold_ms"]) * random.uniform(0.92, 1.08) / 1000

    def dwell(self):
        return random.choice(self.data["dwell_ms"]) * random.uniform(0.9, 1.1) / 1000

    def move(self, dist):
        import math
        ms = self.data["move_a"] + self.data["move_b"] * math.log2(dist / self.data["target_w"] + 1)
        return min(1.2, max(0.06, ms * random.uniform(0.9, 1.1) / 1000))

    @staticmethod
    def fit(samples, target_w):
        """samples: dicts with hold, dwell (ms, may be None), move (ms or None), dist (px)."""
        import math
        clamp = lambda v, lo, hi: max(lo, min(hi, v))
        holds = [round(clamp(x["hold"], 15, 400)) for x in samples if x.get("hold") is not None]
        dwells = [round(clamp(x["dwell"], 0, 600)) for x in samples if x.get("dwell") is not None]
        pts = [(math.log2(x["dist"] / target_w + 1), x["move"]) for x in samples
               if x.get("move") and x.get("dist", 0) > 0]
        a, b = DEFAULT_PROFILE["move_a"], DEFAULT_PROFILE["move_b"]
        if len(pts) >= 4:
            mx = sum(p[0] for p in pts) / len(pts)
            my = sum(p[1] for p in pts) / len(pts)
            var = sum((p[0] - mx) ** 2 for p in pts)
            if var > 1e-9:
                b = sum((p[0] - mx) * (p[1] - my) for p in pts) / var
                a = my - b * mx
            if b <= 0 or a < 0:  # nonsense fit: fall back to "same speed whatever the distance"
                a, b = sorted(p[1] for p in pts)[len(pts) // 2], 0.0
        return {"hold_ms": holds or DEFAULT_PROFILE["hold_ms"], "dwell_ms": dwells or DEFAULT_PROFILE["dwell_ms"],
                "move_a": round(a, 1), "move_b": round(b, 1), "target_w": target_w, "n": len(samples)}


# ---------------------------------------------------------------- click engine


class Clicker:
    """Runs the click loop on a background thread.

    cfg keys: button, mode ('Single'|'Double'|'Hold'), interval_s, hold_s,
    release_ms, limit (0 = unlimited), fixed (None or (x, y)), pre_delay_ms,
    random_ms, human (bool).
    """

    def __init__(self, on_count=None, on_done=None, on_phase=None, send=send_mouse, move=move_cursor,
                 key=send_key, glide_to=move_abs, where=cursor_pos):
        self._stop = threading.Event()
        self._thread = None
        self.on_count = on_count or (lambda n: None)
        self.on_done = on_done or (lambda: None)
        self.on_phase = on_phase or (lambda label, deadline: None)
        self.on_trace = None  # optional fn(loop, step_no, step, event) for the debug recorder
        self._send = send
        self._move = move
        self._key = key
        self._glide_to = glide_to
        self._where = where
        self.profile = ClickProfile()

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, cfg):
        self._launch(self._run, cfg)

    def start_macro(self, cfg):
        """cfg: steps [{kind: hold|tap|wait|click, key, secs}], every_s (0 = back to back),
        limit (0 = forever), pre_delay_s."""
        self._launch(self._run_macro, cfg)

    def _launch(self, target, cfg):
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=target, args=(cfg,), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def join(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    def _wait(self, seconds):
        """Sleep, returning True if a stop was requested."""
        return self._stop.wait(max(0.0, seconds))

    def _run(self, cfg):
        down, up = BUTTON_FLAGS[cfg["button"]]
        human = cfg.get("human", False)
        pressed = False
        count = 0
        try:
            if cfg.get("pre_delay_ms", 0) and self._wait(cfg["pre_delay_ms"] / 1000):
                return
            while not self._stop.is_set():
                if cfg.get("fixed"):
                    self._move(*cfg["fixed"])
                extra = random.uniform(0, cfg.get("random_ms", 0)) / 1000

                if cfg["mode"] == "Hold":
                    self._send(down)
                    pressed = True
                    if self._wait(cfg["hold_s"]):
                        break
                    self._send(up)
                    pressed = False
                    count += 1
                    self.on_count(count)
                    if cfg["limit"] and count >= cfg["limit"]:
                        break
                    if self._wait(cfg["release_ms"] / 1000 + extra):
                        break
                else:
                    clicks = 2 if cfg["mode"] == "Double" else 1
                    for i in range(clicks):
                        self._send(down)
                        pressed = True
                        time.sleep(random.uniform(0.03, 0.09) if human else 0.01)
                        self._send(up)
                        pressed = False
                        if i + 1 < clicks:
                            time.sleep(random.uniform(0.04, 0.08) if human else 0.05)
                    count += 1
                    self.on_count(count)
                    if cfg["limit"] and count >= cfg["limit"]:
                        break
                    gap = cfg["interval_s"] + extra
                    if human:
                        gap *= random.uniform(0.9, 1.1)
                    if self._wait(gap):
                        break
        finally:
            if pressed:
                self._send(up)  # never leave the button stuck down
            self.on_done()


    def _glide(self, x, y):
        """Move to (x, y) along a slightly curved, eased path at your recorded speed.
        Returns True if a stop was requested."""
        import math
        sx, sy = self._where()
        dist = math.hypot(x - sx, y - sy)
        if dist < 2:
            self._move(x, y)
            return False
        dur = self.profile.move(dist)
        frames = max(2, int(dur / 0.008))
        bend = random.uniform(-0.12, 0.12) * dist  # sideways bow, like a wrist arc
        cx, cy = (sx + x) / 2 - (y - sy) / dist * bend, (sy + y) / 2 + (x - sx) / dist * bend
        for f in range(1, frames + 1):
            t = f / frames
            t = t * t * (3 - 2 * t)  # ease in and out
            px = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t * t * x
            py = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t * t * y
            self._glide_to(round(px), round(py))
            if self._wait(dur / frames):
                return True
        self._move(x, y)  # land exactly on the spot
        return False

    def _run_macro(self, cfg):
        held = None  # what is pressed right now, so a stop can let go of it
        count = 0
        steps = cfg["steps"]
        try:
            pre = cfg.get("pre_delay_s", 0)
            if pre:
                self.on_phase("STARTS IN", time.monotonic() + pre)
                if self._wait(pre):
                    return
            while not self._stop.is_set():
                t0 = time.monotonic()
                for i, st in enumerate(steps):
                    if self._stop.is_set():
                        break
                    self.on_phase(f"STEP {i + 1}/{len(steps)}", None)
                    kind = st["kind"]
                    if self.on_trace:
                        self.on_trace(count + 1, i + 1, st, "start")
                    if kind == "wait":
                        if self._wait(st["secs"]):
                            break
                    elif kind in ("hold", "tap"):
                        self._key(st["key"], False)
                        held = ("key", st["key"])
                        stopped = self._wait(st["secs"] if kind == "hold" else 0.05)
                        self._key(st["key"], True)
                        held = None
                        if stopped:
                            break
                    elif kind == "click":
                        human = cfg.get("human")
                        if st.get("pos"):
                            if human:
                                if self._glide(*st["pos"]):
                                    break
                            else:
                                self._move(*st["pos"])
                                time.sleep(0.03)
                        if human and self._wait(self.profile.dwell()):
                            break
                        if self.on_trace:
                            self.on_trace(count + 1, i + 1, st, "click")
                        down, up = BUTTON_FLAGS[st["key"]]
                        self._send(down)
                        held = ("mouse", up)
                        time.sleep(self.profile.hold() if human else 0.03)
                        self._send(up)
                        held = None
                else:
                    count += 1
                    self.on_count(count)
                    if cfg["limit"] and count >= cfg["limit"]:
                        break
                    deadline = t0 + max(cfg["every_s"], 0.05)
                    if deadline - time.monotonic() > 1:
                        self.on_phase("NEXT IN", deadline)
                    if self._wait(deadline - time.monotonic()):
                        break
                    continue
                break  # a step saw the stop
        finally:
            if held and held[0] == "key":
                self._key(held[1], True)
            elif held:
                self._send(held[1])
            self.on_done()


# ---------------------------------------------------------------- settings

SETTINGS_PATH = os.path.join(os.environ.get("APPDATA", "."), "AutoClicker", "settings.json")

UNITS = {"ms": 0.001, "sec": 1.0, "min": 60.0, "hour": 3600.0}

STEP_KINDS = {"Hold key": "hold", "Tap key": "tap", "Wait": "wait", "Click": "click"}
MOUSE_KEYS = ["Left", "Right"]
STEPS_VISIBLE = 8  # rows shown; longer lists scroll

# Build a Bakery: claim money, walk to the tree, claim snowflakes, walk back.
BAKERY_PRESET = [
    {"kind": "Hold key", "key": "E", "val": "2.2", "unit": "sec"},
    {"kind": "Hold key", "key": "D", "val": "2.5", "unit": "sec"},
    {"kind": "Wait", "key": "", "val": "300", "unit": "ms"},
    {"kind": "Tap key", "key": "F", "val": "", "unit": "ms"},
    {"kind": "Wait", "key": "", "val": "300", "unit": "ms"},
    {"kind": "Hold key", "key": "A", "val": "2.5", "unit": "sec"},
    {"kind": "Wait", "key": "", "val": "300", "unit": "ms"},
]

DEFAULTS = {
    "button": "Left",
    "mode": "Single",
    "every_val": "100", "every_unit": "ms",
    "hold_val": "5", "hold_unit": "sec",
    "release_val": "100", "release_unit": "ms",
    "limit_on": False, "limit": "20",
    "fixed_on": False, "x": "0", "y": "0",
    "pre_on": False, "pre_val": "2", "pre_unit": "sec",
    "rand_on": False, "rand_val": "50", "rand_unit": "ms",
    "human": False,
    "hotkey": "F6",
    "theme": "system",
    "tab": "clicker",
    "m_every_val": "6", "m_every_unit": "min",
    "m_limit_on": False, "m_limit": "10",
    "m_pre_on": True, "m_pre_val": "3", "m_pre_unit": "sec",
    "m_debug": False,
    "m_human": True,
    "click_profile": None,
    "macro_steps": BAKERY_PRESET,
    "m_name": "Bakery",
    "saved_macros": {},
}
NOT_VARS = ("theme", "tab", "macro_steps", "saved_macros", "click_profile")
MACRO_FIELDS = ("m_every_val", "m_every_unit", "m_limit_on", "m_limit", "m_pre_on", "m_pre_val", "m_pre_unit")
STEP_FIELDS = ("kind", "key", "val", "unit", "x", "y")


def load_settings():
    data = dict(DEFAULTS)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            data.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except Exception:
        pass
    for k in ("every_unit", "hold_unit", "release_unit", "pre_unit", "rand_unit",
              "m_every_unit", "m_pre_unit"):
        if data[k] not in UNITS:
            data[k] = DEFAULTS[k]
    steps = data["macro_steps"]
    if not (isinstance(steps, list) and all(isinstance(d, dict) and d.get("kind") in STEP_KINDS for d in steps)):
        data["macro_steps"] = BAKERY_PRESET
    data["macro_steps"] = [dict(d) for d in data["macro_steps"]]
    saved = data["saved_macros"]
    if not isinstance(saved, dict):
        saved = {}
    data["saved_macros"] = {n: m for n, m in saved.items()
                            if isinstance(m, dict) and isinstance(m.get("steps"), list)}
    if data["tab"] not in ("clicker", "macro"):
        data["tab"] = "clicker"
    if data["hotkey"] not in FKEYS or data["hotkey"] == PICK_KEY:
        data["hotkey"] = "F6"
    return data


def save_settings(data):
    try:
        os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def to_seconds(value, unit, what):
    try:
        n = float(str(value).strip())
    except ValueError:
        raise ValueError(f"{what}: \"{value}\" isn't a number.")
    if n < 0:
        raise ValueError(f"{what} can't be negative.")
    return n * UNITS[unit]


# ---------------------------------------------------------------- look (I-Bell palette)


def _mix(a, b, t):
    """Blend hex colour a toward b by t (0..1)."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def _palette(**c):
    c["wash"] = _mix(c["sheet"], c["accent"], 0.14)
    c["accent_hot"] = _mix(c["accent"], c["ink"], 0.18)
    c["bronze_hot"] = _mix(c["bronze"], c["ink"], 0.18)
    c["btn_hot"] = _mix(c["btn"], "#000000", 0.18)
    return c


PALETTES = {
    "light": _palette(bg="#EEEDF1", sheet="#F8F7FB", ink="#1B1722", muted="#615C6B",
                      line="#D9D6E0", line_strong="#B4AFBF", accent="#4F2BD1", accent_ink="#FFFFFF",
                      bronze="#A4692B", bronze_ink="#FFFFFF", band="#1B1722", band_ink="#EEEDF1",
                      band_muted="#A29DAD", btn="#4F2BD1", btn_ink="#FFFFFF"),
    "dark": _palette(bg="#14121A", sheet="#1C1924", ink="#EDEBF2", muted="#A29DAD",
                     line="#2F2B38", line_strong="#4C4757", accent="#A08CFF", accent_ink="#14121A",
                     bronze="#D69A55", bronze_ink="#14121A", band="#D9D0FF", band_ink="#1B1722",
                     band_muted="#615C6B", btn="#4F2BD1", btn_ink="#FFFFFF"),
}

MODE_HINTS = {
    "Single": "One click, repeated at the interval below.",
    "Double": "Two quick clicks, repeated at the interval below.",
    "Hold": "Press and keep it down, let go briefly, then press again, so resetting hold prompts keep counting.",
}


def resource_dir():
    """Bundled files (fonts, icon): inside the .exe's unpack folder, or next to this script."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def app_dir():
    """Where files the user keeps go (debug screenshots): next to the .exe or this script."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def load_brand_fonts():
    """Register the bundled fonts for this process only (nothing is installed)."""
    for path in glob.glob(os.path.join(resource_dir(), "fonts", "*.ttf")):
        try:
            ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0)  # FR_PRIVATE
        except Exception:
            pass


def windows_prefers_dark():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


def style_title_bar(root, dark, color):
    """Match the Windows 11 title bar to the theme (ignored on older Windows)."""
    try:
        hwnd = user32.GetParent(root.winfo_id())
        dwm = ctypes.windll.dwmapi
        val = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        ref = ctypes.c_int(r | (g << 8) | (b << 16))
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ref), 4)
    except Exception:
        pass


# ---------------------------------------------------------------- macro recorder

MOUSE_VKS = {"Left": 0x01, "Right": 0x02}
TAP_MS = 150       # shorter presses become "Tap key", longer ones "Hold key"
MIN_WAIT_MS = 30   # smaller gaps between actions are dropped


class InputRecorder:
    """Watches the keyboard and mouse buttons (polling, every ~4 ms) and logs every press
    and release with its time. Keys already down when recording starts are ignored."""

    def __init__(self, key_state=key_down, where=cursor_pos, clock=time.perf_counter, interval=0.004):
        self._state, self._where, self._clock, self._interval = key_state, where, clock, interval
        self.events = []  # (t, kind 'key'|'mouse', name, is_down, pos)
        self._stop = threading.Event()
        self._thread = None
        self.started_at = None

    def _watch(self):
        return [("key", n, vk) for n, vk in KEYS.items()] + [("mouse", n, vk) for n, vk in MOUSE_VKS.items()]

    def start(self):
        watch = self._watch()
        self._prev = {(k, n): self._state(vk) for k, n, vk in watch}
        self.started_at = self._clock()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, args=(watch,), daemon=True)
        self._thread.start()

    def _loop(self, watch):
        while not self._stop.is_set():
            self.poll(watch)
            self._stop.wait(self._interval)

    def poll(self, watch=None):
        t = self._clock()
        for kind, name, vk in watch or self._watch():
            now = self._state(vk)
            if now != self._prev[(kind, name)]:
                self._prev[(kind, name)] = now
                self.events.append((t, kind, name, now, self._where() if kind == "mouse" else None))

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(1)
        t = self._clock()
        for (kind, name), down in self._prev.items():  # close anything still held
            if down and any(e[1] == kind and e[2] == name for e in self.events):
                self.events.append((t, kind, name, False, None))
        return self.events


def _fmt_ms(ms):
    if ms >= 1000:
        return f"{ms / 1000:.2f}".rstrip("0").rstrip("."), "sec"
    return str(max(10, int(round(ms / 10.0)) * 10)), "ms"


def events_to_steps(events):
    """Turn recorded presses into step rows (the same dicts the step list uses)."""
    presses, open_ = [], {}
    for t, kind, name, down, pos in events:
        k = (kind, name)
        if down:
            open_[k] = (t, pos)
        elif k in open_:
            t0, p = open_.pop(k)
            presses.append((t0, t, kind, name, p))
    presses.sort(key=lambda x: x[0])
    steps, last_end = [], None
    for t0, t1, kind, name, pos in presses:
        if last_end is not None:
            gap = (t0 - last_end) * 1000
            if gap >= MIN_WAIT_MS:
                val, unit = _fmt_ms(gap)
                steps.append({"kind": "Wait", "key": "", "val": val, "unit": unit, "x": "", "y": ""})
        dur = (t1 - t0) * 1000
        if kind == "mouse":
            steps.append({"kind": "Click", "key": name, "val": "", "unit": "ms",
                          "x": str(pos[0]) if pos else "", "y": str(pos[1]) if pos else ""})
        elif dur < TAP_MS:
            steps.append({"kind": "Tap key", "key": name, "val": "", "unit": "ms", "x": "", "y": ""})
        else:
            val, unit = _fmt_ms(dur)
            steps.append({"kind": "Hold key", "key": name, "val": val, "unit": unit, "x": "", "y": ""})
        last_end = t1
    return steps


# ---------------------------------------------------------------- debug recorder


class DebugRecorder:
    """Writes a step log and, just before each click, a screenshot with a crosshair
    on the click spot. Output: <app folder>/debug/<date-time>/."""

    MAX_SHOT_LOOPS = 20  # screenshots for the first 20 loops; the log keeps going

    def __init__(self, base):
        self.dir = os.path.join(base, "debug", time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir, exist_ok=True)
        self.log = open(os.path.join(self.dir, "log.txt"), "a", encoding="utf-8")
        self.t0 = time.perf_counter()
        from PIL import ImageGrab  # load now so the first screenshot isn't slow
        ImageGrab.grab(bbox=(0, 0, 1, 1))

    def _line(self, text):
        self.log.write(f"{time.perf_counter() - self.t0:9.3f}s  {text}\n")
        self.log.flush()

    def __call__(self, loop, step_no, st, event):
        try:
            if event == "start":
                what = st["kind"]
                if st["kind"] in ("hold", "tap"):
                    what += f" {st['key']}"
                if st["kind"] in ("hold", "wait"):
                    what += f" {st['secs']:g}s"
                if st["kind"] == "click":
                    what += f" {st['key']} at {st.get('pos')}"
                self._line(f"loop {loop:3d}  step {step_no:2d}  {what}")
                return
            # just before the mouse goes down
            cur = cursor_pos()
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 256)
            self._line(f"loop {loop:3d}  step {step_no:2d}  CLICK cursor={cur} window=\"{buf.value}\"")
            if loop <= self.MAX_SHOT_LOOPS:
                self._shot(loop, step_no, st, cur)
        except Exception as e:  # never let debugging break the macro
            self._line(f"debug error: {e!r}")

    def _shot(self, loop, step_no, st, cur):
        from PIL import ImageDraw, ImageGrab
        img = ImageGrab.grab(all_screens=True)
        vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)  # virtual screen origin
        x, y = st["pos"][0] - vx, st["pos"][1] - vy
        d = ImageDraw.Draw(img)
        for r, w in ((22, 3), (4, 0)):
            d.ellipse((x - r, y - r, x + r, y + r), outline="#ff2d2d", width=w or 1, fill=None if w else "#ff2d2d")
        d.line((x - 34, y, x - 10, y), fill="#ff2d2d", width=3)
        d.line((x + 10, y, x + 34, y), fill="#ff2d2d", width=3)
        d.line((x, y - 34, x, y - 10), fill="#ff2d2d", width=3)
        d.line((x, y + 10, x, y + 34), fill="#ff2d2d", width=3)
        label = f"loop {loop} step {step_no}  {st['key']} click at {st['pos']}  cursor {cur}"
        d.rectangle((x + 26, y - 30, x + 26 + 7 * len(label), y - 12), fill="#000000")
        d.text((x + 30, y - 28), label, fill="#ffffff")
        img.convert("RGB").save(os.path.join(self.dir, f"loop{loop:03d}_step{step_no:02d}.jpg"), quality=70)

    def close(self):
        try:
            self._line("stopped")
            self.log.close()
        except Exception:
            pass


# ---------------------------------------------------------------- click-style recorder


class CalibrateWindow(tk.Toplevel):
    """Click a moving target; records hold time, pause before the click and movement speed."""

    CLICKS = 20
    R = 28  # target radius, px

    def __init__(self, app):
        super().__init__(app.root)
        self.app, p = app, app.p
        self.title("Record my click style")
        self.configure(bg=p["bg"])
        self.resizable(False, False)
        self.transient(app.root)
        head = ttk.Frame(self, style="Bg.TFrame", padding=(22, 16, 22, 8))
        head.pack(fill="x")
        ttk.Label(head, text="CLICK STYLE", style="BgKicker.TLabel").pack(anchor="w")
        ttk.Label(head, text="Click the circle", style="Title.TLabel").pack(anchor="w")
        self.w_info = ttk.Label(head, style="Status.TLabel")
        self.w_info.pack(anchor="w", pady=(6, 0))
        self.cv = tk.Canvas(self, width=820, height=460, bg=p["sheet"], highlightthickness=1,
                            highlightbackground=p["line"], cursor="arrow")
        self.cv.pack(padx=22, pady=(4, 12))
        bar = ttk.Frame(self, style="Bg.TFrame", padding=(22, 0, 22, 16))
        bar.pack(fill="x")
        self.w_save = ttk.Button(bar, text="SAVE MY STYLE", style="Primary.TButton", command=self._save,
                                 takefocus=False)
        ttk.Button(bar, text="START OVER", style="Ghost.TButton", command=self._reset,
                   takefocus=False).pack(side="right")
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self._reset()
        self.update_idletasks()
        style_title_bar(self, app.dark, p["bg"])
        self.grab_set()

    def _reset(self):
        self.samples, self.motion, self.down = [], [], None
        self.prev_pt = None
        self.shown_at = None
        self.w_save.pack_forget()
        self._place_target(410, 230)
        self._info()

    def _info(self, extra=""):
        n = len(self.samples)
        if n < self.CLICKS:
            self.w_info.config(text=f"{n} / {self.CLICKS}  ·  CLICK IT LIKE YOU NORMALLY WOULD. IT MOVES AFTER EACH CLICK. {extra}")
        else:
            self.w_info.config(text=extra)

    def _place_target(self, x=None, y=None):
        import math
        W, H, m = 820, 460, self.R + 12
        if x is None:
            for _ in range(50):  # far enough away to measure a real movement
                x, y = random.randint(m, W - m), random.randint(m, H - m)
                if self.prev_pt is None or math.hypot(x - self.prev_pt[0], y - self.prev_pt[1]) > 140:
                    break
        self.tx, self.ty = x, y
        p, r, cv = self.app.p, self.R, self.cv
        cv.delete("all")
        cv.create_oval(x - r, y - r, x + r, y + r, fill=p["accent"], outline="")
        cv.create_oval(x - r - 6, y - r - 6, x + r + 6, y + r + 6, outline=p["accent"], width=1.5)
        cv.create_oval(x - 4, y - 4, x + 4, y + 4, fill=p["accent_ink"], outline="")
        self.motion = []
        self.shown_at = None  # set by the first motion event's clock

    def _motion(self, e):
        if self.shown_at is None:
            self.shown_at = e.time
        self.motion.append((e.time, e.x, e.y))

    def _press(self, e):
        import math
        if len(self.samples) >= self.CLICKS:
            return
        if math.hypot(e.x - self.tx, e.y - self.ty) > self.R + 4:
            self._info("(MISSED, TRY AGAIN)")
            return
        self.down = (e.time, e.x, e.y)

    def _release(self, e):
        import math
        if not self.down:
            return
        t_down, dx, dy = self.down
        self.down = None
        sample = {"hold": e.time - t_down, "dwell": None, "move": None, "dist": 0}
        before = [m for m in self.motion if m[0] <= t_down]
        far = [m for m in before if math.hypot(m[1] - dx, m[2] - dy) > 3]
        if far:
            # arrival = first motion that reached the click point after the last far one
            idx = before.index(far[-1])
            t_arrive = before[idx + 1][0] if idx + 1 < len(before) else far[-1][0]
            sample["dwell"] = t_down - t_arrive
            if self.prev_pt is not None and before:
                sample["move"] = t_arrive - before[0][0]
                sample["dist"] = math.hypot(self.tx - self.prev_pt[0], self.ty - self.prev_pt[1])
        if self.prev_pt is None:  # first click: no movement to measure yet
            sample["move"], sample["dist"] = None, 0
        self.samples.append(sample)
        self.prev_pt = (dx, dy)
        if len(self.samples) >= self.CLICKS:
            self._finish()
        else:
            self._place_target()
            self._info()

    def _finish(self):
        self.result = ClickProfile.fit(self.samples, self.R * 2)
        d = self.result
        med = lambda xs: sorted(xs)[len(xs) // 2]
        lo_hi = lambda xs: (sorted(xs)[len(xs) // 10], sorted(xs)[-1 - len(xs) // 10])
        h, w = lo_hi(d["hold_ms"]), lo_hi(d["dwell_ms"])
        import math
        move500 = d["move_a"] + d["move_b"] * math.log2(500 / d["target_w"] + 1)
        self.cv.delete("all")
        p = self.app.p
        lines = [("HOLD (button down)", f"{med(d['hold_ms'])} ms", f"usually {h[0]}–{h[1]} ms"),
                 ("PAUSE before clicking", f"{med(d['dwell_ms'])} ms", f"usually {w[0]}–{w[1]} ms"),
                 ("MOVE across 500 px", f"{round(move500)} ms", "used to time each glide")]
        for i, (k, v, sub) in enumerate(lines):
            y = 110 + i * 100
            self.cv.create_text(60, y, text=k, anchor="w", fill=p["muted"], font=self.app.F["mono_s"])
            self.cv.create_text(60, y + 34, text=v, anchor="w", fill=p["ink"], font=self.app.F["mono_xl"])
            self.cv.create_text(300, y + 38, text=sub, anchor="w", fill=p["muted"], font=self.app.F["small"])
        self._info("DONE. SAVE TO USE THIS STYLE FOR HUMAN-LIKE CLICKS.")
        self.w_save.pack(side="left")

    def _save(self):
        self.app.set_profile(self.result)
        self.grab_release()
        self.destroy()


# ---------------------------------------------------------------- UI


class App:
    def __init__(self, root):
        self.root = root
        root.title("Auto Clicker")
        root.resizable(False, False)
        s = load_settings()
        self.theme_name = s["theme"]

        self.v = {}
        for k, val in s.items():
            if k in NOT_VARS:
                continue
            self.v[k] = tk.BooleanVar(value=val) if isinstance(val, bool) else tk.StringVar(value=str(val))
        self.hotkey_vk = FKEYS[self.v["hotkey"].get()]
        self.tab = tk.StringVar(value=s["tab"])
        self.steps = [self._new_step(d) for d in s["macro_steps"]]
        self.saved = s["saved_macros"]
        self.profile_data = s["click_profile"] if ClickProfile.valid(s["click_profile"]) else None
        self.v_pick = tk.StringVar()
        self._pick_target = None  # a Click step waiting for F8
        self._phase = ("RUNNING", None)

        fams = set(tkfont.families(root))
        display = "Unbounded" if "Unbounded" in fams else "Segoe UI"
        text = "Onest" if "Onest" in fams else "Segoe UI"
        mono = "Martian Mono" if "Martian Mono" in fams else "Cascadia Mono"
        self.F = {
            "display": (display, 17, "bold"),
            "display_s": (display, 10, "bold"),
            "text": (text, 10),
            "text_b": (text, 10, "bold"),
            "small": (text, 9),
            "mono": (mono, 9),
            "mono_s": (mono, 8),
            "mono_xl": (mono, 20),
        }

        self.clicker = Clicker(
            on_count=lambda n: root.after(0, self._show_count, n),
            on_done=lambda: root.after(0, self._on_stopped),
            on_phase=lambda label, deadline: setattr(self, "_phase", (label, deadline)),
        )

        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self._build()
        self.apply_theme()
        self._refresh_states()
        self._show_tab()
        self.tab.trace_add("write", lambda *_: self._show_tab())
        for name in ("mode", "limit_on", "fixed_on", "pre_on", "rand_on"):
            self.v[name].trace_add("write", lambda *_: self._refresh_states())

        threading.Thread(target=self._poll_keys, daemon=True).start()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------------------------------------------------- theme
    @property
    def dark(self):
        if self.theme_name == "system":
            return windows_prefers_dark()
        return self.theme_name == "dark"

    def toggle_theme(self):
        self.theme_name = "light" if self.dark else "dark"
        self.apply_theme()

    def apply_theme(self):
        p = self.p = PALETTES["dark" if self.dark else "light"]
        F, st = self.F, self.style

        st.configure(".", background=p["sheet"], foreground=p["ink"], font=F["text"],
                     bordercolor=p["line"], lightcolor=p["sheet"], darkcolor=p["sheet"],
                     troughcolor=p["line"], focuscolor=p["accent"], insertcolor=p["ink"],
                     selectbackground=p["accent"], selectforeground=p["accent_ink"],
                     fieldbackground=p["bg"])
        st.configure("TFrame", background=p["sheet"])
        st.configure("Bg.TFrame", background=p["bg"])
        st.configure("Line.TFrame", background=p["line"])
        st.configure("Band.TFrame", background=p["band"])

        st.configure("TLabel", background=p["sheet"], foreground=p["ink"], font=F["text"])
        st.map("TLabel", foreground=[("disabled", p["line_strong"])], background=[("disabled", p["sheet"])])
        st.configure("Hint.TLabel", foreground=p["muted"], font=F["small"])
        st.configure("Kicker.TLabel", foreground=p["muted"], font=F["mono_s"])
        st.configure("Num.TLabel", foreground=p["accent"], font=F["mono_s"])
        st.configure("Title.TLabel", background=p["bg"], foreground=p["ink"], font=F["display"])
        st.configure("BgKicker.TLabel", background=p["bg"], foreground=p["muted"], font=F["mono_s"])
        st.configure("Status.TLabel", background=p["bg"], foreground=p["ink"], font=F["mono"])
        st.configure("Band.TLabel", background=p["band"], foreground=p["band_muted"], font=F["mono_s"])
        st.configure("BandBig.TLabel", background=p["band"], foreground=p["band_ink"], font=F["mono_xl"])

        # segmented buttons (radio buttons drawn as square chips)
        st.layout("Seg.TRadiobutton", [("Button.border", {"sticky": "nswe", "border": "1", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": "nswe"})]})]})])
        st.configure("Seg.TRadiobutton", background=p["sheet"], foreground=p["ink"], font=F["text_b"],
                     bordercolor=p["line_strong"], lightcolor=p["sheet"], darkcolor=p["sheet"],
                     relief="raised", borderwidth=1, padding=(14, 6), anchor="center")
        edge = [("disabled", "selected", p["line"]), ("disabled", p["sheet"]), ("selected", p["accent"])]
        st.map("Seg.TRadiobutton",
               background=[("disabled", "selected", p["line"]), ("disabled", p["sheet"]),
                           ("selected", p["accent"]), ("active", p["wash"])],
               foreground=[("disabled", p["line_strong"]), ("selected", p["accent_ink"])],
               bordercolor=[("disabled", p["line"]), ("selected", p["accent"]), ("active", p["accent"])],
               lightcolor=edge, darkcolor=edge)

        st.configure("TCheckbutton", background=p["sheet"], foreground=p["ink"], font=F["text"],
                     indicatorbackground=p["bg"], indicatorforeground=p["accent_ink"],
                     upperbordercolor=p["line_strong"], lowerbordercolor=p["line_strong"],
                     indicatormargin=(0, 0, 8, 0), indicatorsize=14, padding=(0, 3))
        st.map("TCheckbutton",
               background=[("active", p["sheet"])],
               indicatorbackground=[("selected", p["accent"]), ("active", p["wash"])],
               upperbordercolor=[("selected", p["accent"]), ("active", p["accent"])],
               lowerbordercolor=[("selected", p["accent"]), ("active", p["accent"])],
               foreground=[("disabled", p["line_strong"])])

        st.configure("TEntry", fieldbackground=p["bg"], foreground=p["ink"], insertcolor=p["ink"],
                     bordercolor=p["line_strong"], lightcolor=p["bg"], darkcolor=p["bg"], padding=(8, 4))
        st.map("TEntry",
               bordercolor=[("disabled", p["line"]), ("focus", p["accent"])],
               lightcolor=[("focus", p["accent"])],
               fieldbackground=[("disabled", p["sheet"])],
               foreground=[("disabled", p["line_strong"])])

        st.configure("TCombobox", fieldbackground=p["bg"], background=p["bg"], foreground=p["ink"],
                     arrowcolor=p["muted"], bordercolor=p["line_strong"], lightcolor=p["bg"],
                     darkcolor=p["bg"], padding=(8, 4), arrowsize=12)
        st.map("TCombobox",
               fieldbackground=[("disabled", p["sheet"]), ("readonly", p["bg"])],
               background=[("disabled", p["sheet"]), ("active", p["wash"])],
               foreground=[("disabled", p["line_strong"])],
               arrowcolor=[("disabled", p["line"]), ("active", p["accent"])],
               bordercolor=[("disabled", p["line"]), ("focus", p["accent"]), ("active", p["accent"])],
               selectbackground=[("readonly", p["bg"])], selectforeground=[("readonly", p["ink"])])
        for opt, val in (("background", p["sheet"]), ("foreground", p["ink"]),
                         ("selectBackground", p["accent"]), ("selectForeground", p["accent_ink"])):
            self.root.option_add(f"*TCombobox*Listbox.{opt}", val)
        self.root.option_add("*TCombobox*Listbox.font", F["mono"])

        for name, fill, hot, ink in (("Primary", p["btn"], p["btn_hot"], p["btn_ink"]),
                                     ("Stop", p["bronze"], p["bronze_hot"], p["bronze_ink"])):
            st.configure(f"{name}.TButton", background=fill, foreground=ink, bordercolor=fill,
                         lightcolor=fill, darkcolor=fill, font=F["display_s"], padding=(28, 11),
                         relief="flat", focuscolor=fill)
            st.map(f"{name}.TButton", background=[("pressed", hot), ("active", hot)],
                   lightcolor=[("active", hot)], darkcolor=[("active", hot)], bordercolor=[("active", hot)])
        st.configure("Ghost.TButton", background=p["bg"], foreground=p["ink"], font=F["mono_s"],
                     bordercolor=p["line_strong"], lightcolor=p["bg"], darkcolor=p["bg"],
                     padding=(10, 4), relief="raised", focuscolor=p["bg"])
        st.map("Ghost.TButton", background=[("active", p["bg"])], foreground=[("active", p["accent"])],
               bordercolor=[("active", p["accent"])])
        st.configure("Armed.TButton", background=p["accent"], foreground=p["accent_ink"], font=F["mono_s"],
                     bordercolor=p["accent"], lightcolor=p["accent"], darkcolor=p["accent"], padding=(4, 2),
                     relief="raised", focuscolor=p["accent"])
        st.map("Armed.TButton", background=[("active", p["accent_hot"])])
        for name, fill, hot, ink in (("RecArmed", p["accent"], p["accent_hot"], p["accent_ink"]),
                                     ("RecLive", p["bronze"], p["bronze_hot"], p["bronze_ink"])):
            st.configure(f"{name}.TButton", background=fill, foreground=ink, font=F["mono_s"], bordercolor=fill,
                         lightcolor=fill, darkcolor=fill, padding=(12, 5), relief="raised", focuscolor=fill)
            st.map(f"{name}.TButton", background=[("active", hot)], bordercolor=[("active", hot)])
        for name, pad, fg, edge in (("Card", (12, 5), p["ink"], p["line_strong"]),
                                    ("Icon", (4, 2), p["muted"], p["line"])):
            st.configure(f"{name}.TButton", background=p["sheet"], foreground=fg, font=F["mono_s"],
                         bordercolor=edge, lightcolor=p["sheet"], darkcolor=p["sheet"], padding=pad,
                         relief="raised", focuscolor=p["sheet"])
            st.map(f"{name}.TButton", background=[("active", p["wash"])],
                   foreground=[("disabled", p["line_strong"]), ("active", p["accent"])],
                   bordercolor=[("disabled", p["line"]), ("active", p["accent"])])

        st.configure("Vertical.TScrollbar", background=p["line_strong"], troughcolor=p["sheet"], bordercolor=p["sheet"],
                     lightcolor=p["line_strong"], darkcolor=p["line_strong"], arrowcolor=p["muted"], gripcount=0, arrowsize=11)
        st.map("Vertical.TScrollbar", background=[("active", p["accent"]), ("pressed", p["accent"])],
               lightcolor=[("active", p["accent"])], darkcolor=[("active", p["accent"])],
               arrowcolor=[("active", p["accent_ink"])])
        self.w_steps_cv.configure(bg=p["sheet"])
        self.root.configure(bg=p["bg"])
        self.w_dot.configure(bg=p["bg"])
        self.w_theme.config(text="LIGHT" if self.dark else "DARK")
        self._draw_dot()
        self.root.update_idletasks()
        style_title_bar(self.root, self.dark, p["bg"])

    # ---------------------------------------------------------- building blocks
    def _card(self, parent, num, title):
        outer = ttk.Frame(parent, style="Line.TFrame", padding=1)
        outer.pack(fill="x", pady=(0, 12))
        inner = ttk.Frame(outer, padding=(16, 12, 16, 14))
        inner.pack(fill="both")
        head = ttk.Frame(inner)
        head.pack(fill="x", pady=(0, 10))
        ttk.Label(head, text=num, style="Num.TLabel").pack(side="left")
        ttk.Label(head, text=title.upper(), style="Kicker.TLabel").pack(side="left", padx=(8, 0))
        return inner

    def _rule(self, parent):
        ttk.Frame(parent, style="Line.TFrame", height=1).pack(fill="x", pady=6)

    def _segs(self, parent, var, options, style="TFrame"):
        row = ttk.Frame(parent, style=style)
        row.pack(fill="x")
        buttons = []
        for i, (value, label) in enumerate(options):
            b = ttk.Radiobutton(row, text=label, value=value, variable=var, style="Seg.TRadiobutton",
                                takefocus=False)
            b.pack(side="left", padx=(0 if i == 0 else 4, 0))
            buttons.append(b)
        return row, buttons

    def _amount(self, row, val_key, unit_key=None, width=8):
        """Number box (and optional unit picker) packed at the right of a row."""
        widgets = []
        if unit_key:
            unit = ttk.Combobox(row, values=list(UNITS), width=5, state="readonly",
                                textvariable=self.v[unit_key], font=self.F["mono"], takefocus=False)
            unit.pack(side="right")
            widgets.append(unit)
        ent = ttk.Entry(row, width=width, textvariable=self.v[val_key], font=self.F["mono"], justify="right")
        ent.pack(side="right", padx=(0, 6 if unit_key else 0))
        widgets.append(ent)
        return widgets

    def _time_row(self, parent, label, val_key, unit_key):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=2)
        lbl = ttk.Label(row, text=label)
        lbl.pack(side="left")
        return [lbl] + self._amount(row, val_key, unit_key)

    # ---------------------------------------------------------- layout
    def _build(self):
        root = self.root

        # header
        head = ttk.Frame(root, style="Bg.TFrame", padding=(22, 16, 22, 12))
        head.pack(fill="x")
        left = ttk.Frame(head, style="Bg.TFrame")
        left.pack(side="left")
        ttk.Label(left, text="PERSONAL TOOL  ·  CLICKER + MACRO", style="BgKicker.TLabel").pack(anchor="w")
        ttk.Label(left, text="Auto Clicker", style="Title.TLabel").pack(anchor="w", pady=(2, 0))
        right = ttk.Frame(head, style="Bg.TFrame")
        right.pack(side="right", anchor="n")
        self.w_theme = ttk.Button(right, style="Ghost.TButton", command=self.toggle_theme, takefocus=False)
        self.w_theme.pack(side="right")
        status = ttk.Frame(right, style="Bg.TFrame")
        status.pack(side="right", padx=(0, 16), pady=(3, 0))
        self.w_dot = tk.Canvas(status, width=18, height=18, highlightthickness=0, bd=0)
        self.w_dot.pack(side="left")
        self.w_status = ttk.Label(status, text="STOPPED", style="Status.TLabel", width=15, anchor="w")
        self.w_status.pack(side="left", padx=(6, 0))
        self._pulse_on = False

        tabs = ttk.Frame(root, style="Bg.TFrame", padding=(22, 0, 22, 12))
        tabs.pack(fill="x")
        self._segs(tabs, self.tab, [("clicker", "Clicker"), ("macro", "Macro")], style="Bg.TFrame")

        pages = ttk.Frame(root, style="Bg.TFrame")
        pages.pack(fill="both")
        pages.columnconfigure(0, weight=1)
        pages.rowconfigure(0, weight=1)

        # clicker page: two equal columns of cards
        body = ttk.Frame(pages, style="Bg.TFrame", padding=(22, 4, 22, 10))
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure((0, 1), weight=1, uniform="col", minsize=330)
        colL = ttk.Frame(body, style="Bg.TFrame")
        colR = ttk.Frame(body, style="Bg.TFrame")
        colL.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        colR.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        c = self._card(colL, "01", "Mouse button")
        self._segs(c, self.v["button"], [(b, b) for b in ("Left", "Middle", "Right")])

        c = self._card(colL, "02", "Click type")
        self._segs(c, self.v["mode"], [(m, m) for m in ("Single", "Double", "Hold")])
        self.w_hint = ttk.Label(c, style="Hint.TLabel", wraplength=290, justify="left")
        self.w_hint.pack(fill="x", pady=(10, 0))

        c = self._card(colL, "03", "Timing")
        self.w_every = self._time_row(c, "Click every", "every_val", "every_unit")
        self._rule(c)
        self.w_holdrow = self._time_row(c, "Hold for", "hold_val", "hold_unit")
        self.w_holdrow += self._time_row(c, "Then release for", "release_val", "release_unit")

        c = self._card(colR, "04", "Click number")
        row, _ = self._segs(c, self.v["limit_on"], [(False, "Unlimited"), (True, "Stop after")])
        self.w_limit = self._amount(row, "limit", width=7)

        c = self._card(colR, "05", "Click location")
        self._segs(c, self.v["fixed_on"], [(False, "Follow mouse"), (True, "Fixed spot")])
        row = ttk.Frame(c)
        row.pack(fill="x", pady=(10, 0))
        self.w_xy = []
        for axis in ("x", "y"):
            lbl = ttk.Label(row, text=axis.upper())
            lbl.pack(side="left", padx=(0 if axis == "x" else 14, 6))
            ent = ttk.Entry(row, width=7, textvariable=self.v[axis], font=self.F["mono"], justify="right")
            ent.pack(side="left")
            self.w_xy += [lbl, ent]
        ttk.Label(c, text=f"Press {PICK_KEY} anywhere to pick the spot under the mouse.",
                  style="Hint.TLabel").pack(anchor="w", pady=(8, 0))

        c = self._card(colR, "06", "Delay")
        row = ttk.Frame(c)
        row.pack(fill="x", pady=2)
        ttk.Checkbutton(row, text="Wait before starting", variable=self.v["pre_on"], takefocus=False).pack(side="left")
        self.w_pre = self._amount(row, "pre_val", "pre_unit")
        row = ttk.Frame(c)
        row.pack(fill="x", pady=2)
        ttk.Checkbutton(row, text="Random extra delay", variable=self.v["rand_on"], takefocus=False).pack(side="left")
        self.w_rand = self._amount(row, "rand_val", "rand_unit")
        self._rule(c)
        ttk.Checkbutton(c, text="Emulate human click", variable=self.v["human"], takefocus=False).pack(anchor="w")

        # macro page
        mp = ttk.Frame(pages, style="Bg.TFrame", padding=(22, 4, 22, 10))
        mp.grid(row=0, column=0, sticky="nsew")
        self.pages = {"clicker": body, "macro": mp}
        mp.columnconfigure(0, weight=3, minsize=500)
        mp.columnconfigure(1, weight=2, minsize=320)
        colL = ttk.Frame(mp, style="Bg.TFrame")
        colR = ttk.Frame(mp, style="Bg.TFrame")
        colL.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        colR.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        c = self._card(colL, "01", "Steps")
        box = ttk.Frame(c)
        box.pack(fill="x")
        self.w_steps_cv = cv = tk.Canvas(box, highlightthickness=0, bd=0, height=300)
        self.w_steps_sb = sb = ttk.Scrollbar(box, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns", padx=(8, 0))
        self.w_steps = ttk.Frame(cv)
        cv.create_window(0, 0, window=self.w_steps, anchor="nw")
        self.w_steps.bind("<Configure>", lambda e: self._fit_steps_view())
        cv.bind("<MouseWheel>", self._wheel_steps)
        bar = ttk.Frame(c)
        bar.pack(fill="x", pady=(10, 0))
        self.w_add = ttk.Button(bar, text="+ ADD STEP", style="Card.TButton", command=self._add_step,
                                takefocus=False)
        self.w_add.pack(side="left")
        self.w_clear = ttk.Button(bar, text="CLEAR", style="Card.TButton", command=self._clear_steps,
                                  takefocus=False)
        self.w_clear.pack(side="right")
        self.w_rec = ttk.Button(bar, text="● RECORD", style="Card.TButton", command=self._rec_button,
                                takefocus=False)
        self.w_rec.pack(side="left", padx=(6, 0))
        self._rec_state, self._rec = None, None
        self._render_steps()

        c = self._card(colL, "02", "Saved macros")
        m = self.F["mono"]
        row = ttk.Frame(c)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Name", width=6).pack(side="left")
        ttk.Button(row, text="SAVE", style="Card.TButton", command=self._save_macro, width=6,
                   takefocus=False).pack(side="right")
        ttk.Entry(row, textvariable=self.v["m_name"], font=self.F["text"]).pack(
            side="left", fill="x", expand=True, padx=(0, 6))
        row = ttk.Frame(c)
        row.pack(fill="x", pady=(6, 2))
        ttk.Label(row, text="Saved", width=6).pack(side="left")
        ttk.Button(row, text="✕", width=2, style="Icon.TButton", command=self._delete_macro,
                   takefocus=False).pack(side="right", padx=(4, 0))
        ttk.Button(row, text="LOAD", style="Card.TButton", command=self._load_macro, width=6,
                   takefocus=False).pack(side="right")
        self.w_saved = ttk.Combobox(row, textvariable=self.v_pick, state="readonly", font=m, takefocus=False)
        self.w_saved.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Label(c, text="Saves the steps and the repeat settings.", style="Hint.TLabel").pack(anchor="w", pady=(6, 0))
        self._refresh_saved()

        c = self._card(colR, "03", "Repeat")
        row = ttk.Frame(c)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Run every").pack(side="left")
        self._amount(row, "m_every_val", "m_every_unit", width=6)
        ttk.Label(c, text="Counted from the start of each run.", style="Hint.TLabel").pack(anchor="w", pady=(4, 0))
        self._rule(c)
        row, _ = self._segs(c, self.v["m_limit_on"], [(False, "Forever"), (True, "Stop after")])
        self.w_mlimit = self._amount(row, "m_limit", width=5)
        self._rule(c)
        row = ttk.Frame(c)
        row.pack(fill="x", pady=2)
        ttk.Checkbutton(row, text="Delay start", variable=self.v["m_pre_on"], takefocus=False).pack(side="left")
        self.w_mpre = self._amount(row, "m_pre_val", "m_pre_unit", width=4)
        self._rule(c)
        ttk.Checkbutton(c, text="Debug: screenshot every click", variable=self.v["m_debug"],
                        takefocus=False).pack(anchor="w")

        c = self._card(colR, "04", "Click style")
        ttk.Checkbutton(c, text="Human-like clicks", variable=self.v["m_human"], takefocus=False).pack(anchor="w")
        ttk.Label(c, text="Glides to each spot, pauses, and holds the click like you do.",
                  style="Hint.TLabel", wraplength=280, justify="left").pack(anchor="w", pady=(2, 8))
        self.w_profile = ttk.Label(c, style="Kicker.TLabel", wraplength=280, justify="left")
        self.w_profile.pack(anchor="w", pady=(0, 8))
        ttk.Button(c, text="RECORD MY CLICK STYLE", style="Card.TButton", takefocus=False,
                   command=lambda: CalibrateWindow(self)).pack(anchor="w")
        ttk.Label(c, text=f"Click steps need a spot: press ◎ on the step, then {PICK_KEY} over it. "
                          "Keys go to the active window, so start from inside the game.",
                  style="Hint.TLabel", wraplength=280, justify="left").pack(anchor="w", pady=(10, 0))
        self._show_profile()

        # footer band
        band = ttk.Frame(root, style="Band.TFrame", padding=(22, 14))
        band.pack(fill="x")
        self.w_start = ttk.Button(band, style="Primary.TButton", command=self.toggle, takefocus=False)
        self.w_start.pack(side="left")
        hk = ttk.Frame(band, style="Band.TFrame")
        hk.pack(side="left", padx=(20, 0))
        ttk.Label(hk, text="START / STOP KEY", style="Band.TLabel").pack(anchor="w")
        keys = [k for k in FKEYS if k != PICK_KEY]
        self.w_hotkey = ttk.Combobox(hk, values=keys, width=5, state="readonly", textvariable=self.v["hotkey"],
                                     font=self.F["mono"], takefocus=False)
        self.w_hotkey.pack(anchor="w", pady=(3, 0))
        self.w_hotkey.bind("<<ComboboxSelected>>", self._hotkey_changed)
        cnt = ttk.Frame(band, style="Band.TFrame")
        cnt.pack(side="right")
        self.w_count_lbl = ttk.Label(cnt, text="COUNT", style="Band.TLabel")
        self.w_count_lbl.pack(anchor="e")
        self.w_count = ttk.Label(cnt, text="0", style="BandBig.TLabel")
        self.w_count.pack(anchor="e")
        self._update_start_text()

    # ---------------------------------------------------------- state helpers
    @staticmethod
    def _enable(widgets, on):
        for w in widgets:
            w.state(["!disabled"] if on else ["disabled"])

    def _refresh_states(self):
        mode = self.v["mode"].get()
        hold = mode == "Hold"
        self.w_hint.config(text=MODE_HINTS.get(mode, ""))
        self._enable(self.w_every, not hold)
        self._enable(self.w_holdrow, hold)
        self._enable(self.w_limit, self.v["limit_on"].get())
        self._enable(self.w_xy, self.v["fixed_on"].get())
        self._enable(self.w_pre, self.v["pre_on"].get())
        self._enable(self.w_rand, self.v["rand_on"].get())
        self._enable(self.w_mlimit, self.v["m_limit_on"].get())
        self._enable(self.w_mpre, self.v["m_pre_on"].get())

    # ---------------------------------------------------------- tabs and macro steps
    def _show_tab(self):
        if self.clicker.running:
            self.clicker.stop()
        tab = self.tab.get()
        self.pages[tab].tkraise()
        self.w_count_lbl.config(text="LOOPS" if tab == "macro" else "COUNT")

    def _new_step(self, d):
        st = {k: tk.StringVar(value=str(d.get(k, ""))) for k in STEP_FIELDS}
        if st["unit"].get() not in UNITS:
            st["unit"].set("sec")
        st["kind"].trace_add("write", lambda *_: self._kind_changed(st))
        return st

    def _kind_changed(self, st):
        kind = STEP_KINDS.get(st["kind"].get())
        if kind == "click" and st["key"].get() not in MOUSE_KEYS:
            st["key"].set("Left")
        elif kind in ("hold", "tap") and st["key"].get() not in KEYS:
            st["key"].set("E")
        if kind in ("hold", "wait") and not st["val"].get().strip():
            st["val"].set("1")
            st["unit"].set("sec")
        if kind != "click" and self._pick_target is st:
            self._pick_target = None
        self.root.after_idle(self._render_steps)  # the row's fields depend on the kind

    def _fit_steps_view(self):
        cv, inner = self.w_steps_cv, self.w_steps
        w, h = inner.winfo_reqwidth(), inner.winfo_reqheight()
        if self.steps:  # show exactly STEPS_VISIBLE whole rows
            self._row_h = h / len(self.steps)
        view = round(getattr(self, "_row_h", 36) * STEPS_VISIBLE)
        cv.configure(width=w, height=view, scrollregion=(0, 0, w, max(h, view)))
        if h <= view:
            cv.yview_moveto(0)

    def _wheel_steps(self, e):
        if self.w_steps.winfo_reqheight() > int(self.w_steps_cv.cget("height")):
            self.w_steps_cv.yview_scroll(int(-e.delta / 120), "units")
        return "break"  # stops dropdowns from changing value under the wheel

    def _render_steps(self):
        for w in self.w_steps.winfo_children():
            w.destroy()
        m = self.F["mono"]
        grid = self.w_steps
        for col, minsize in ((3, 76), (4, 76)):
            grid.columnconfigure(col, minsize=minsize)
        for i, st in enumerate(self.steps):
            kind = STEP_KINDS.get(st["kind"].get(), "hold")
            if kind == "wait" and st["key"].get():
                st["key"].set("")
            cells = []
            r = dict(row=i, pady=2)
            cells.append(ttk.Label(grid, text=f"{i + 1:02d}", style="Num.TLabel", width=3))
            cells[-1].grid(column=0, sticky="w", **r)
            cells.append(ttk.Combobox(grid, values=list(STEP_KINDS), width=8, state="readonly",
                                      textvariable=st["kind"], font=m, takefocus=False))
            cells[-1].grid(column=1, padx=(0, 4), **r)
            key = ttk.Combobox(grid, width=6, state="readonly", textvariable=st["key"], font=m, takefocus=False,
                               values=MOUSE_KEYS if kind == "click" else list(KEYS))
            key.grid(column=2, padx=(0, 4), **r)
            cells.append(key)
            if kind == "wait":
                key.state(["disabled"])
            if kind == "click":
                for col, axis in ((3, "x"), (4, "y")):
                    f = ttk.Frame(grid)
                    f.grid(column=col, sticky="ew", padx=(0, 4), **r)
                    ttk.Label(f, text=axis.upper(), style="Kicker.TLabel", width=2).pack(side="left")
                    ent = ttk.Entry(f, width=5, textvariable=st[axis], font=m, justify="right")
                    ent.pack(side="left", fill="x", expand=True)
                    cells += [f, ent]
                armed = self._pick_target is st
                pick = ttk.Button(grid, text=PICK_KEY if armed else "◎", width=3, takefocus=False,
                                  style="Armed.TButton" if armed else "Icon.TButton",
                                  command=lambda st=st: self._arm_pick(st))
                pick.grid(column=5, padx=(0, 8), **r)
                cells.append(pick)
            else:
                ent = ttk.Entry(grid, width=6, textvariable=st["val"], font=m, justify="right")
                ent.grid(column=3, sticky="ew", padx=(0, 4), **r)
                unit = ttk.Combobox(grid, values=list(UNITS), width=5, state="readonly", textvariable=st["unit"],
                                    font=m, takefocus=False)
                unit.grid(column=4, sticky="ew", padx=(0, 4), **r)
                cells += [ent, unit]
                if kind == "tap":
                    self._enable([ent, unit], False)
            for col, sym, fn in ((6, "↑", self._step_up), (7, "↓", self._step_down), (8, "✕", self._del_step)):
                b = ttk.Button(grid, text=sym, width=2, style="Icon.TButton", takefocus=False,
                               command=lambda fn=fn, i=i: fn(i))
                b.grid(column=col, padx=(2, 0), **r)
                cells.append(b)
            for w in cells:
                w.bind("<MouseWheel>", self._wheel_steps)
        grid.columnconfigure(5, minsize=48)
        if not self.steps:
            ttk.Label(grid, text="No steps yet. Add one below.", style="Hint.TLabel").grid(row=0, column=0, columnspan=9, sticky="w")
        if hasattr(self, "w_clear"):
            self.w_clear.state(["!disabled"] if self.steps else ["disabled"])
        self.root.after_idle(self._fit_steps_view)

    def _arm_pick(self, st):
        self._pick_target = None if self._pick_target is st else st
        self._render_steps()

    def _add_step(self):
        self.steps.append(self._new_step({"kind": "Hold key", "key": "E", "val": "1", "unit": "sec"}))
        self._render_steps()
        self.root.after_idle(lambda: self.w_steps_cv.yview_moveto(1.0))

    # ---- macro recorder: RECORD arms, F8 starts, F8 stops
    def _rec_button(self):
        if self._rec_state is None:
            if self.clicker.running:
                self.clicker.stop()
            self._pick_target = None
            self._rec_state = "armed"
            self._render_steps()
            self._rec_ui()
        elif self._rec_state == "armed":
            self._rec_state = None
            self._rec_ui()
        else:
            self._rec_finish()

    def _rec_start(self):
        self._rec = InputRecorder()
        self._rec.start()
        self._rec_state = "recording"
        self._rec_ui()
        self._rec_tick()

    def _rec_ui(self):
        st = self._rec_state
        if st == "armed":
            self.w_rec.config(text=f"READY · PRESS {PICK_KEY}", style="RecArmed.TButton")
            self.w_status.config(text=f"REC READY · {PICK_KEY}")
        elif st == "recording":
            self.w_rec.config(text=f"■ STOP · {PICK_KEY}", style="RecLive.TButton")
        else:
            self.w_rec.config(text="● RECORD", style="Card.TButton")
            self.w_status.config(text="STOPPED")
        self._draw_dot()

    def _rec_tick(self):
        if self._rec_state != "recording":
            return
        secs = time.perf_counter() - self._rec.started_at
        presses = sum(1 for e in self._rec.events if e[3])
        self.w_status.config(text=f"REC {self._fmt_left(secs)} · {presses}")
        self.root.after(200, self._rec_tick)

    def _rec_finish(self):
        events = self._rec.stop()
        self._rec_state, self._rec = None, None
        self._rec_ui()
        new = events_to_steps(events)
        root = self.root
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)  # show the question over the game
        try:
            if not new:
                messagebox.showinfo("Auto Clicker", "Nothing was recorded.", parent=root)
                return
            if self.steps:
                ans = messagebox.askyesnocancel(
                    "Auto Clicker", f"Recorded {len(new)} steps.\n\nYes: replace your current steps\n"
                                    "No: add them after your current steps\nCancel: throw the recording away",
                    parent=root)
                if ans is None:
                    return
                if ans:
                    self.steps = []
            self.steps += [self._new_step(d) for d in new]
            self._render_steps()
            self.root.after_idle(lambda: self.w_steps_cv.yview_moveto(0.0))
        finally:
            root.attributes("-topmost", False)

    def _clear_steps(self):
        if not self.steps:
            return
        if messagebox.askyesno("Auto Clicker", f"Remove all {len(self.steps)} steps?"):
            if self.clicker.running:
                self.clicker.stop()
            self._pick_target = None
            self.steps = []
            self._render_steps()

    def _del_step(self, i):
        if self._pick_target is self.steps[i]:
            self._pick_target = None
        del self.steps[i]
        self._render_steps()

    def _step_up(self, i):
        if i > 0:
            self.steps[i - 1], self.steps[i] = self.steps[i], self.steps[i - 1]
            self._render_steps()

    def _step_down(self, i):
        if i < len(self.steps) - 1:
            self.steps[i + 1], self.steps[i] = self.steps[i], self.steps[i + 1]
            self._render_steps()

    def _show_profile(self):
        prof = ClickProfile(self.profile_data)
        d = prof.data
        med = lambda xs: sorted(xs)[len(xs) // 2]
        who = f"YOUR STYLE · {d['n']} CLICKS" if prof.recorded else "DEFAULT HUMAN TIMING · NOT RECORDED"
        self.w_profile.config(text=f"{who}\nHOLD ~{med(d['hold_ms'])} MS · PAUSE ~{med(d['dwell_ms'])} MS")

    def set_profile(self, data):
        self.profile_data = data
        save_settings(self._snapshot())
        self._show_profile()

    def _refresh_saved(self):
        names = sorted(self.saved, key=str.lower)
        self.w_saved.configure(values=names)
        if self.v_pick.get() not in names:
            self.v_pick.set(self.v["m_name"].get() if self.v["m_name"].get() in names else "")

    def _save_macro(self):
        name = self.v["m_name"].get().strip()
        if not name:
            messagebox.showerror("Auto Clicker", "Type a name for this macro first.")
            return
        if name in self.saved and not messagebox.askyesno("Auto Clicker", f"Replace the saved macro \"{name}\"?"):
            return
        snap = self._snapshot()
        self.saved[name] = {"steps": snap["macro_steps"], **{k: snap[k] for k in MACRO_FIELDS}}
        self.v["m_name"].set(name)
        save_settings(self._snapshot())
        self.v_pick.set(name)
        self._refresh_saved()

    def _load_macro(self):
        name = self.v_pick.get()
        data = self.saved.get(name)
        if not data:
            messagebox.showerror("Auto Clicker", "Pick a saved macro to load.")
            return
        if self.clicker.running:
            self.clicker.stop()
        self._pick_target = None
        self.steps = [self._new_step(d) for d in data["steps"] if d.get("kind") in STEP_KINDS]
        for k in MACRO_FIELDS:
            if k in data:
                self.v[k].set(data[k])
        self.v["m_name"].set(name)
        self._render_steps()

    def _delete_macro(self):
        name = self.v_pick.get()
        if name not in self.saved:
            return
        if messagebox.askyesno("Auto Clicker", f"Delete the saved macro \"{name}\"?"):
            del self.saved[name]
            save_settings(self._snapshot())
            self.v_pick.set("")
            self._refresh_saved()

    def _draw_dot(self):
        """Status marker from the portfolio: hollow ring = stopped, violet dot in a ring = running."""
        p, cv = self.p, self.w_dot
        cv.delete("all")
        if getattr(self, "_rec_state", None) == "recording":
            cv.create_oval(4, 4, 14, 14, fill=p["bronze"], outline="")
        elif self.clicker.running:
            cv.create_oval(5, 5, 13, 13, fill=p["accent"], outline="")
            r = 8 if self._pulse_on else 7
            cv.create_oval(9 - r, 9 - r, 9 + r, 9 + r, outline=p["accent"], width=1.5)
        else:
            cv.create_oval(4, 4, 14, 14, outline=p["muted"], width=1.5)

    def _pulse(self):
        if not self.clicker.running:
            return
        self._pulse_on = not self._pulse_on
        self._draw_dot()
        self.root.after(500, self._pulse)

    def _update_start_text(self):
        key = self.v["hotkey"].get()
        if self.clicker.running:
            self.w_start.config(text=f"STOP  ·  {key}", style="Stop.TButton")
        else:
            self.w_start.config(text=f"START  ·  {key}", style="Primary.TButton")

    def _hotkey_changed(self, _e=None):
        self.hotkey_vk = FKEYS[self.v["hotkey"].get()]
        self._update_start_text()

    def _snapshot(self):
        data = {k: var.get() for k, var in self.v.items()}
        data["theme"] = self.theme_name
        data["tab"] = self.tab.get()
        data["macro_steps"] = [{k: st[k].get() for k in STEP_FIELDS} for st in self.steps]
        data["saved_macros"] = self.saved
        data["click_profile"] = self.profile_data
        return data

    def _build_macro_cfg(self):
        s = self._snapshot()
        if not s["macro_steps"]:
            raise ValueError("Add at least one step.")
        steps = []
        for i, st in enumerate(s["macro_steps"], 1):
            kind = STEP_KINDS.get(st["kind"])
            step = {"kind": kind, "key": st["key"], "secs": 0}
            if kind in ("hold", "tap") and st["key"] not in KEYS:
                raise ValueError(f"Step {i}: pick a key.")
            if kind == "click":
                if st["key"] not in MOUSE_KEYS:
                    raise ValueError(f"Step {i}: pick Left or Right click.")
                try:
                    step["pos"] = (int(st["x"]), int(st["y"]))
                except ValueError:
                    raise ValueError(f"Step {i}: set where to click. Press ◎ on the step, then {PICK_KEY} "
                                     "with the mouse over the spot.")
            if kind in ("hold", "wait"):
                step["secs"] = to_seconds(st["val"], st["unit"], f"Step {i}")
                if kind == "hold" and step["secs"] <= 0:
                    raise ValueError(f"Step {i}: hold time must be more than 0.")
            steps.append(step)
        every = to_seconds(s["m_every_val"], s["m_every_unit"], "Run every")
        limit = 0
        if s["m_limit_on"]:
            try:
                limit = int(s["m_limit"])
            except ValueError:
                raise ValueError("Stop after needs a whole number.")
            if limit < 1:
                raise ValueError("Stop after must be at least 1.")
        pre = to_seconds(s["m_pre_val"], s["m_pre_unit"], "Wait before starting") if s["m_pre_on"] else 0
        return s, {"steps": steps, "every_s": every, "limit": limit, "pre_delay_s": pre,
                   "human": bool(s["m_human"])}

    def _build_cfg(self):
        s = self._snapshot()
        mode = s["mode"]
        interval = to_seconds(s["every_val"], s["every_unit"], "Click every")
        hold = to_seconds(s["hold_val"], s["hold_unit"], "Hold for")
        release = to_seconds(s["release_val"], s["release_unit"], "Release for")
        if mode != "Hold" and interval <= 0:
            raise ValueError("Click every must be more than 0.")
        if mode == "Hold" and hold <= 0:
            raise ValueError("Hold for must be more than 0.")
        limit = 0
        if s["limit_on"]:
            try:
                limit = int(s["limit"])
            except ValueError:
                raise ValueError("Stop after needs a whole number.")
            if limit < 1:
                raise ValueError("Stop after must be at least 1.")
        fixed = None
        if s["fixed_on"]:
            try:
                fixed = (int(s["x"]), int(s["y"]))
            except ValueError:
                raise ValueError("X and Y need whole numbers (press F8 to pick a spot).")
        pre = to_seconds(s["pre_val"], s["pre_unit"], "Wait before starting") if s["pre_on"] else 0
        rand = to_seconds(s["rand_val"], s["rand_unit"], "Random extra delay") if s["rand_on"] else 0
        return s, {
            "button": s["button"],
            "mode": mode,
            "interval_s": interval,
            "hold_s": hold,
            "release_ms": release * 1000,
            "limit": limit,
            "fixed": fixed,
            "pre_delay_ms": pre * 1000,
            "random_ms": rand * 1000,
            "human": bool(s["human"]),
        }

    # ---------------------------------------------------------- actions
    def toggle(self):
        if self._rec_state:  # the start key does nothing while recording
            return
        if self.clicker.running:
            self.clicker.stop()
            return
        macro = self.tab.get() == "macro"
        try:
            snap, cfg = self._build_macro_cfg() if macro else self._build_cfg()
        except ValueError as e:
            messagebox.showerror("Auto Clicker", str(e))
            return
        save_settings(snap)
        self._show_count(0)
        self._phase = ("RUNNING", None)
        if macro:
            self._recorder = DebugRecorder(app_dir()) if snap.get("m_debug") else None
            self.clicker.on_trace = self._recorder
            self.clicker.profile = ClickProfile(self.profile_data)
            self.clicker.start_macro(cfg)
        else:
            self.clicker.start(cfg)
        self._update_start_text()
        self._pulse()
        self._tick()

    @staticmethod
    def _fmt_left(seconds):
        n = int(seconds + 0.999)
        h, r = divmod(n, 3600)
        m, sec = divmod(r, 60)
        return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"

    def _tick(self):
        if not self.clicker.running:
            return
        label, deadline = self._phase
        if deadline is not None:
            label = f"{label} {self._fmt_left(max(0.0, deadline - time.monotonic()))}"
        self.w_status.config(text=label)
        self.root.after(200, self._tick)

    def pick_location(self):
        if self._rec_state == "armed":
            self._rec_start()
            return
        if self._rec_state == "recording":
            self._rec_finish()
            return
        x, y = cursor_pos()
        st = self._pick_target
        if st is not None and st in self.steps:
            st["x"].set(str(x))
            st["y"].set(str(y))
            self._pick_target = None
            self._render_steps()
            return
        self.v["x"].set(str(x))
        self.v["y"].set(str(y))
        self.v["fixed_on"].set(True)

    def _show_count(self, n):
        self.w_count.config(text=f"{n:,}")

    def _on_stopped(self):
        rec = getattr(self, "_recorder", None)
        if rec:
            rec.close()
            self._recorder = None
            if messagebox.askyesno("Auto Clicker", "Debug screenshots saved. Open the folder?"):
                os.startfile(rec.dir)
        self.w_status.config(text="STOPPED")
        self._update_start_text()
        self._draw_dot()

    def _poll_keys(self):
        was = {}
        while True:
            for vk, action in ((self.hotkey_vk, self.toggle), (FKEYS[PICK_KEY], self.pick_location)):
                now = key_down(vk)
                if now and not was.get(vk):
                    self.root.after(0, action)
                was[vk] = now
            time.sleep(0.015)

    def _on_close(self):
        self.clicker.stop()
        self.clicker.join(1)
        save_settings(self._snapshot())
        self.root.destroy()


def main():
    load_brand_fonts()
    root = tk.Tk()
    try:
        root.iconbitmap(default=os.path.join(resource_dir(), "icon.ico"))
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
