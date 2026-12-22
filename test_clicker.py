"""Tests for the click engine using a fake mouse (nothing is really clicked)."""
import threading
import time
import unittest

import math

from auto_clicker import BUTTON_FLAGS, KEYS, MOUSE_VKS, ClickProfile, Clicker, InputRecorder, events_to_steps

L_DOWN, L_UP = BUTTON_FLAGS["Left"]
R_DOWN, R_UP = BUTTON_FLAGS["Right"]


def base_cfg(**kw):
    cfg = dict(button="Left", mode="Single", interval_s=0.01, hold_s=0.05, release_ms=20,
               limit=0, fixed=None, pre_delay_ms=0, random_ms=0, human=False)
    cfg.update(kw)
    return cfg


class Recorder:
    def __init__(self):
        self.events = []
        self.moves = []
        self.lock = threading.Lock()

    def send(self, flags):
        with self.lock:
            self.events.append((time.perf_counter(), flags))

    def move(self, x, y):
        self.moves.append((x, y))

    def flags(self):
        return [f for _, f in self.events]


def run(cfg, stop_after=None):
    rec = Recorder()
    c = Clicker(send=rec.send, move=rec.move)
    c.start(cfg)
    if stop_after is not None:
        time.sleep(stop_after)
        c.stop()
    c.join(5)
    assert not c.running
    return rec


class EngineTests(unittest.TestCase):
    def test_single_limit(self):
        rec = run(base_cfg(limit=3))
        self.assertEqual(rec.flags(), [L_DOWN, L_UP] * 3)

    def test_double_limit(self):
        rec = run(base_cfg(mode="Double", limit=2))
        self.assertEqual(rec.flags(), [L_DOWN, L_UP] * 4)

    def test_right_button(self):
        rec = run(base_cfg(button="Right", limit=1))
        self.assertEqual(rec.flags(), [R_DOWN, R_UP])

    def test_hold_releases_and_repeats(self):
        rec = run(base_cfg(mode="Hold", hold_s=0.1, release_ms=50, limit=3))
        self.assertEqual(rec.flags(), [L_DOWN, L_UP] * 3)
        t = [ts for ts, _ in rec.events]
        for i in range(3):  # each hold lasts ~hold_s
            self.assertAlmostEqual(t[2 * i + 1] - t[2 * i], 0.1, delta=0.04)
        for i in range(2):  # each release gap lasts ~release_ms
            self.assertAlmostEqual(t[2 * i + 2] - t[2 * i + 1], 0.05, delta=0.04)

    def test_stop_mid_hold_releases_button(self):
        rec = run(base_cfg(mode="Hold", hold_s=10), stop_after=0.1)
        self.assertEqual(rec.flags(), [L_DOWN, L_UP])

    def test_unlimited_runs_until_stopped(self):
        rec = run(base_cfg(interval_s=0.01), stop_after=0.2)
        f = rec.flags()
        self.assertGreater(len(f), 6)
        self.assertEqual(f[-1], L_UP)

    def test_pre_delay(self):
        start = time.perf_counter()
        rec = run(base_cfg(limit=1, pre_delay_ms=150))
        self.assertGreaterEqual(rec.events[0][0] - start, 0.14)

    def test_stop_during_pre_delay_sends_nothing(self):
        rec = run(base_cfg(pre_delay_ms=5000), stop_after=0.05)
        self.assertEqual(rec.flags(), [])

    def test_fixed_location_moves_each_cycle(self):
        rec = run(base_cfg(limit=2, fixed=(100, 200)))
        self.assertEqual(rec.moves, [(100, 200), (100, 200)])

    def test_human_and_random_still_correct_sequence(self):
        rec = run(base_cfg(mode="Double", limit=2, human=True, random_ms=20))
        self.assertEqual(rec.flags(), [L_DOWN, L_UP] * 4)


class KeyRecorder(Recorder):
    def key(self, name, up):
        with self.lock:
            self.events.append((time.perf_counter(), ("up" if up else "down", name)))


def run_macro(cfg, stop_after=None):
    rec = KeyRecorder()
    phases = []
    c = Clicker(send=rec.send, move=rec.move, key=rec.key, on_phase=lambda l, d: phases.append(l))
    c.start_macro(cfg)
    if stop_after is not None:
        time.sleep(stop_after)
        c.stop()
    c.join(5)
    assert not c.running
    return rec, phases


def macro_cfg(steps, **kw):
    cfg = dict(steps=steps, every_s=0, limit=1, pre_delay_s=0)
    cfg.update(kw)
    return cfg


class MacroTests(unittest.TestCase):
    def test_bakery_sequence_and_timing(self):
        steps = [dict(kind="hold", key="E", secs=0.2), dict(kind="hold", key="D", secs=0.25),
                 dict(kind="wait", secs=0.1), dict(kind="tap", key="F", secs=0),
                 dict(kind="hold", key="A", secs=0.25)]
        rec, _ = run_macro(macro_cfg(steps))
        self.assertEqual(rec.flags(), [("down", "E"), ("up", "E"), ("down", "D"), ("up", "D"),
                                       ("down", "F"), ("up", "F"), ("down", "A"), ("up", "A")])
        t = [ts for ts, _ in rec.events]
        self.assertAlmostEqual(t[1] - t[0], 0.2, delta=0.04)   # E held
        self.assertAlmostEqual(t[3] - t[2], 0.25, delta=0.04)  # D held
        self.assertAlmostEqual(t[4] - t[3], 0.1, delta=0.04)   # wait
        self.assertLess(t[5] - t[4], 0.1)                      # tap is short

    def test_arrow_keys_and_click_step(self):
        steps = [dict(kind="tap", key="Up", secs=0), dict(kind="click", key="Right", secs=0)]
        rec, _ = run_macro(macro_cfg(steps))
        self.assertEqual(rec.flags(), [("down", "Up"), ("up", "Up"), R_DOWN, R_UP])

    def test_click_step_moves_to_its_spot_first(self):
        steps = [dict(kind="click", key="Left", secs=0, pos=(640, 360)),
                 dict(kind="click", key="Right", secs=0, pos=(10, 20))]
        rec, _ = run_macro(macro_cfg(steps))
        self.assertEqual(rec.moves, [(640, 360), (10, 20)])
        self.assertEqual(rec.flags(), [L_DOWN, L_UP, R_DOWN, R_UP])

    def test_stop_mid_hold_releases_key(self):
        rec, _ = run_macro(macro_cfg([dict(kind="hold", key="W", secs=10)]), stop_after=0.1)
        self.assertEqual(rec.flags(), [("down", "W"), ("up", "W")])

    def test_repeats_every_interval_from_start(self):
        steps = [dict(kind="hold", key="E", secs=0.1)]
        rec, phases = run_macro(macro_cfg(steps, every_s=0.3, limit=3))
        downs = [ts for ts, f in rec.events if f == ("down", "E")]
        self.assertEqual(len(downs), 3)
        for a, b in zip(downs, downs[1:]):  # start-to-start, not end-to-start
            self.assertAlmostEqual(b - a, 0.3, delta=0.05)

    def test_long_wait_reports_countdown(self):
        rec, phases = run_macro(macro_cfg([dict(kind="tap", key="E", secs=0)], every_s=60, limit=0),
                                stop_after=0.2)
        self.assertIn("NEXT IN", phases)
        self.assertEqual(rec.flags(), [("down", "E"), ("up", "E")])

    def test_stop_during_pre_delay_sends_nothing(self):
        rec, phases = run_macro(macro_cfg([dict(kind="tap", key="E", secs=0)], pre_delay_s=5),
                                stop_after=0.1)
        self.assertEqual(rec.flags(), [])
        self.assertEqual(phases, ["STARTS IN"])


class HumanClickTests(unittest.TestCase):
    def make(self, start=(0, 0)):
        rec = KeyRecorder()
        pos = {"p": start}
        glides = []
        def glide(x, y):
            glides.append((time.perf_counter(), x, y))
            pos["p"] = (x, y)
        def move(x, y):
            rec.move(x, y)
            pos["p"] = (x, y)
        c = Clicker(send=rec.send, move=move, key=rec.key, glide_to=glide, where=lambda: pos["p"])
        c.profile = ClickProfile({"hold_ms": [100], "dwell_ms": [120], "move_a": 150, "move_b": 0,
                                  "target_w": 56, "n": 20})
        return c, rec, glides

    def test_glides_then_pauses_then_holds(self):
        c, rec, glides = self.make()
        steps = [dict(kind="click", key="Left", secs=0, pos=(600, 300))]
        t0 = time.perf_counter()
        c.start_macro(dict(steps=steps, every_s=0, limit=1, pre_delay_s=0, human=True))
        c.join(5)
        self.assertGreater(len(glides), 5)                    # many small moves, not a jump
        self.assertEqual(rec.moves[-1], (600, 300))           # lands exactly on the spot
        xs = [g[1] for g in glides]
        self.assertEqual(xs, sorted(xs))                      # heads one way, no jitter back
        (t_down, f1), (t_up, f2) = rec.events
        self.assertEqual((f1, f2), (L_DOWN, L_UP))
        self.assertAlmostEqual(glides[-1][0] - glides[0][0], 0.15, delta=0.06)  # ~move time
        self.assertAlmostEqual(t_down - glides[-1][0], 0.12 + 0.019, delta=0.05)  # pause after arriving
        self.assertAlmostEqual(t_up - t_down, 0.10, delta=0.03)                   # hold like the profile

    def test_off_means_old_instant_click(self):
        c, rec, glides = self.make()
        steps = [dict(kind="click", key="Left", secs=0, pos=(600, 300))]
        c.start_macro(dict(steps=steps, every_s=0, limit=1, pre_delay_s=0, human=False))
        c.join(5)
        self.assertEqual(glides, [])
        self.assertEqual(rec.moves, [(600, 300)])

    def test_stop_during_glide_never_clicks(self):
        c, rec, glides = self.make()
        c.profile.data["move_a"] = 1000
        steps = [dict(kind="click", key="Left", secs=0, pos=(900, 900))]
        c.start_macro(dict(steps=steps, every_s=0, limit=1, pre_delay_s=0, human=True))
        time.sleep(0.15)
        c.stop()
        c.join(5)
        self.assertEqual(rec.flags(), [])

    def test_fit_recovers_speed(self):
        samples = []
        for d in (150, 250, 400, 600, 800, 300, 500, 700):
            x = math.log2(d / 56 + 1)
            samples.append(dict(hold=90, dwell=130, move=200 + 80 * x, dist=d))
        f = ClickProfile.fit(samples, 56)
        self.assertAlmostEqual(f["move_a"], 200, delta=1)
        self.assertAlmostEqual(f["move_b"], 80, delta=1)
        self.assertEqual(f["n"], 8)

    def test_bad_profile_falls_back_to_default(self):
        self.assertFalse(ClickProfile({"hold_ms": []}).recorded)
        self.assertFalse(ClickProfile(None).recorded)


class FakeInput:
    """A scripted keyboard/mouse: timeline of (time, name, down) changes."""
    def __init__(self, timeline, held_at_start=()):
        self.t = 0.0
        self.timeline = timeline
        self.held = set(held_at_start)
        self.pos = (500, 400)

    def vk_name(self, vk):
        for n, v in MOUSE_VKS.items():
            if v == vk:
                return "mouse:" + n
        for n, v in KEYS.items():
            if v == vk:
                return n
        return None

    def state(self, vk):
        return self.vk_name(vk) in self.held

    def advance(self, rec, until, step=0.004):
        pending = sorted(self.timeline, key=lambda e: e[0])
        while self.t < until:
            self.t = round(self.t + step, 6)
            while pending and pending[0][0] <= self.t:
                t, name, down, *pos = pending.pop(0)
                (self.held.add if down else self.held.discard)(name)
                if pos:
                    self.pos = pos[0]
            rec.poll()


def record(timeline, end, held_at_start=()):
    f = FakeInput(timeline, held_at_start)
    rec = InputRecorder(key_state=f.state, where=lambda: f.pos, clock=lambda: f.t)
    rec._prev = {(k, n): f.state(vk) for k, n, vk in rec._watch()}  # what start() does, minus the thread
    f.advance(rec, end)
    return events_to_steps(rec.stop())


class RecorderTests(unittest.TestCase):
    def test_bakery_routine_becomes_steps(self):
        steps = record([
            (0.100, "E", True), (0.200, "E", False),                                  # tap E
            (0.500, "mouse:Left", True, (468, 378)), (0.580, "mouse:Left", False),   # click milk
            (1.400, "mouse:Left", True, (469, 856)), (1.480, "mouse:Left", False),   # next page
            (2.000, "D", True), (4.500, "D", False),                                  # hold D 2.5 s
        ], end=5.0)
        kinds = [(st["kind"], st["key"]) for st in steps]
        self.assertEqual(kinds, [("Tap key", "E"), ("Wait", ""), ("Click", "Left"), ("Wait", ""),
                                 ("Click", "Left"), ("Wait", ""), ("Hold key", "D")])
        self.assertEqual((steps[2]["x"], steps[2]["y"]), ("468", "378"))
        self.assertEqual((steps[4]["x"], steps[4]["y"]), ("469", "856"))
        self.assertEqual((steps[1]["val"], steps[1]["unit"]), ("300", "ms"))    # 0.2 -> 0.5
        self.assertEqual((steps[3]["val"], steps[3]["unit"]), ("820", "ms"))    # 0.58 -> 1.4
        self.assertEqual((steps[6]["val"], steps[6]["unit"]), ("2.5", "sec"))

    def test_right_click_and_arrow_key(self):
        steps = record([(0.1, "mouse:Right", True, (10, 20)), (0.15, "mouse:Right", False),
                        (0.16, "Up", True), (0.9, "Up", False)], end=1.0)
        self.assertEqual([(s["kind"], s["key"]) for s in steps], [("Click", "Right"), ("Hold key", "Up")])

    def test_key_held_when_recording_starts_is_ignored(self):
        steps = record([(0.3, "W", False), (0.5, "E", True), (0.55, "E", False)], end=1.0, held_at_start={"W"})
        self.assertEqual([(s["kind"], s["key"]) for s in steps], [("Tap key", "E")])

    def test_key_still_held_at_stop_is_closed(self):
        steps = record([(0.1, "A", True)], end=1.1)
        self.assertEqual([(s["kind"], s["key"]) for s in steps], [("Hold key", "A")])
        self.assertEqual(steps[0]["unit"], "sec")

    def test_nothing_pressed_gives_no_steps(self):
        self.assertEqual(record([], end=0.5), [])


if __name__ == "__main__":
    unittest.main()
