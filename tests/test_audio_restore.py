"""denniz-audio against a fake pactl and sleep. No sound server, no waiting, no phone."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / "device/testing/oneplus-denniz-mobile/denniz-audio"
CARD = "alsa_card.platform-sound"
SINK = "alsa_output.platform-sound.Speaker__Speaker__sink"
CAP = 26214
SET_PROFILE = ["set-card-profile", CARD, "Speaker"]
SET_VOLUME = ["set-sink-volume", SINK, str(CAP)]

# One program for pactl and sleep. Each sleep is a tick; "events" changes the state at a given tick.
# Any call that is not listed here, such as one for another device, fails.
FAKE = r'''
import json, os, sys
path = os.environ["FAKE_STATE"]
s = json.load(open(path))
a = sys.argv[1:]
code = 0
if os.path.basename(sys.argv[0]) == "sleep":
    s["ticks"] += 1
    if s["sink"] == "IDLE" and not s["stuck"]:
        s["sink"] = "SUSPENDED"
    if s["drift"]:
        s["volume"] = [65536, 65536]
    s.update(s["events"].get(str(s["ticks"]), {}))
else:
    s["calls"].append(a)
    if s["fail"] and " ".join(a).startswith(s["fail"]):
        code = 1
    elif a == ["list", "cards"]:
        for name, active in [("alsa_card.usb-other", "off")] + [(s["card"], s["profile"])] * s["cards"]:
            print(f"Card #1\n\tName: {name}\n\tDriver: alsa\n\tProfiles:")
            print("\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)")
            print(f"\t\tSpeaker: Speaker (sinks: 1, sources: 1, priority: 200, available: {s['available']})")
            print(f"\tActive Profile: {active}")
    elif a == ["list", "short", "sinks"]:
        print("7\tbluez_output.other\tPipeWire\ts16le 2ch 48000Hz\tRUNNING")
        print(f"8\t{s['sink_name']}.other\tPipeWire\ts32le 2ch 48000Hz\tRUNNING")
        if s["profile"] == "Speaker":
            print(f"9\t{s['sink_name']}\tPipeWire\ts32le 2ch 48000Hz\t{s['sink']}")
    elif a in (["list", "short", "sink-inputs"], ["list", "short", "source-outputs"]):
        if s["stream"] == a[2]:
            print("20\t9\t30\tPipeWire\ts16le 2ch 48000Hz")
    elif a == ["get-sink-volume", s["sink_name"]]:
        if s["reading"] is not None:
            print(s["reading"])
        else:
            print("Volume: " + ",   ".join(
                f"{side}: {v} / {round(v * 100 / 65536):3d}% / -23.88 dB"
                for side, v in zip(("front-left", "front-right"), s["volume"])))
            print("        balance 0.00")
    elif a[0] == "set-sink-volume" and a[1] == s["sink_name"]:
        s["volume"] = [int(a[2])] * 2
    elif a[:2] == ["set-card-profile", s["card"]]:
        s["profile"], s["sink"] = a[2], "IDLE"
    else:
        code = 9
json.dump(s, open(path, "w"))
sys.exit(code)
'''


class DennizAudio(unittest.TestCase):
    def run_tool(self, *args: str, uid: int = 10000, **changes):
        """Returns the finished process, the writes it made and the final fake state."""
        state = dict(card=CARD, cards=1, sink_name=SINK, profile="Speaker", available="yes",
                     sink="SUSPENDED", stuck=False, volume=[CAP, CAP], reading=None, stream="",
                     drift=False, fail="", events={}, ticks=0, calls=[])
        self.assertLessEqual(changes.keys(), state.keys())
        state.update(changes)
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("pactl", "sleep"):
                (Path(tmp) / name).write_text(f"#!{sys.executable} -IS\n{FAKE}")
                (Path(tmp) / name).chmod(0o755)
            (Path(tmp) / "id").write_text(f"#!/bin/sh\necho {uid}\n")
            (Path(tmp) / "id").chmod(0o755)
            path = Path(tmp) / "state.json"
            path.write_text(json.dumps(state))
            env = dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}", FAKE_STATE=str(path))
            done = subprocess.run(["sh", str(SCRIPT), *args], env=env, text=True,
                                  capture_output=True, timeout=120)
            state = json.loads(path.read_text())
        return done, [c for c in state["calls"] if c[0].startswith("set-")], state

    def assert_stop(self, done, reason: str):
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("STOP: ", done.stderr)
        self.assertIn(reason, done.stderr)

    def test_usage_and_root_make_no_call(self):
        for args, uid, code in (((), 10000, 2), (("login",), 10000, 2), (("volume", "x"), 10000, 2),
                                (("volume",), 0, 1), (("migrate",), 0, 1)):
            with self.subTest(args=args, uid=uid):
                done, _, state = self.run_tool(*args, uid=uid)
                self.assertEqual(done.returncode, code)
                self.assertEqual(state["calls"], [])

    def test_migrate_off_to_speaker_once(self):
        done, writes, state = self.run_tool("migrate", profile="off", volume=[65536, 65536])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(writes, [SET_PROFILE, SET_VOLUME])
        self.assertEqual(state["volume"], [CAP, CAP])
        self.assertEqual((state["profile"], state["sink"]), ("Speaker", "SUSPENDED"))

    def test_migrate_leaves_speaker_and_other_choices_alone(self):
        done, writes, _ = self.run_tool("migrate")
        self.assertEqual((done.returncode, writes), (0, []))
        done, writes, _ = self.run_tool("migrate", profile="pro-audio")
        self.assert_stop(done, "pro-audio")
        self.assertEqual(writes, [])

    def test_migrate_refuses_before_writing(self):
        for changes, reason in ((dict(stream="sink-inputs"), "stream open"),
                                (dict(stream="source-outputs"), "stream open"),
                                (dict(available="no"), "no available Speaker"),
                                (dict(card=CARD + ".2"), "missing"),
                                (dict(cards=2), "missing or unreadable"),
                                (dict(fail="list short source-outputs"), "cannot list"),
                                (dict(fail="list cards"), "cannot list cards")):
            with self.subTest(changes=changes):
                done, writes, _ = self.run_tool("migrate", profile="off", **changes)
                self.assert_stop(done, reason)
                self.assertEqual(writes, [])

    def test_migrate_reports_failed_or_lost_switch(self):
        for changes, reason in ((dict(fail="set-card-profile"), "cannot select"),
                                (dict(stuck=True), "not suspended"),
                                (dict(events={"3": {"profile": "off"}}), "did not stay")):
            with self.subTest(changes=changes):
                done, writes, _ = self.run_tool("migrate", profile="off", **changes)
                self.assert_stop(done, reason)
                self.assertEqual(writes, [SET_PROFILE])

    def test_high_volume_is_capped_after_suspend(self):
        done, writes, state = self.run_tool("volume", sink="IDLE", volume=[65536, 65536])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(writes, [SET_VOLUME])
        self.assertEqual(state["volume"], [CAP, CAP])
        first_read = state["calls"].index(["get-sink-volume", SINK])
        self.assertEqual(state["calls"][:first_read].count(["list", "short", "sinks"]), 2)

    def test_volume_at_or_below_cap_is_never_written(self):
        for level in (0, 9999, CAP):
            with self.subTest(level=level):
                done, writes, state = self.run_tool("volume", volume=[level, level])
                self.assertEqual((done.returncode, writes), (0, []), done.stderr)
                self.assertEqual(state["volume"], [level, level])

    def test_late_jump_is_capped_again(self):
        done, writes, state = self.run_tool("volume", volume=[65536, 65536],
                                            events={"4": {"volume": [65536, 65536]}})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(writes, [SET_VOLUME] * 2)
        self.assertEqual(state["volume"], [CAP, CAP])

    def test_user_lowering_it_meanwhile_is_kept(self):
        done, writes, state = self.run_tool("volume", volume=[65536, 65536],
                                            events={"2": {"volume": [5000, 5000]}})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(writes, [SET_VOLUME])
        self.assertEqual(state["volume"], [5000, 5000])

    def test_retries_are_bounded(self):
        done, writes, _ = self.run_tool("volume", drift=True, volume=[65536, 65536])
        self.assert_stop(done, "not stable after 3")
        self.assertEqual(writes, [SET_VOLUME] * 3)
        done, writes, state = self.run_tool("volume", sink="IDLE", stuck=True)
        self.assert_stop(done, "not suspended")
        self.assertEqual((writes, state["ticks"]), ([], 30))

    def test_volume_refuses_before_writing(self):
        good = "front-left: 65536 / 100% / 0.00 dB"
        for changes, reason in ((dict(stream="sink-inputs"), "stream open"),
                                (dict(stream="source-outputs"), "stream open"),
                                (dict(profile="off"), "not Speaker"),
                                (dict(sink_name=SINK + ".2"), "not suspended"),
                                (dict(sink="BROKEN"), "bad sink state"),
                                (dict(volume=[65536, 1000]), "unequal"),
                                (dict(reading=""), "bad or unequal"),
                                (dict(reading=f"Volume: {good}"), "bad or unequal"),
                                (dict(reading=f"Volume: {good},   front-right: ? / ?% / ? dB"), "bad or unequal"),
                                (dict(fail="list short sinks"), "cannot list sinks"),
                                (dict(fail="get-sink-volume"), "cannot read")):
            with self.subTest(changes=changes):
                done, writes, _ = self.run_tool("volume", **{"volume": [65536, 65536], **changes})
                self.assert_stop(done, reason)
                self.assertEqual(writes, [])

    def test_failed_write_and_late_stream_stop(self):
        done, writes, _ = self.run_tool("volume", volume=[65536, 65536], fail="set-sink-volume")
        self.assert_stop(done, "cannot set")
        self.assertEqual(writes, [SET_VOLUME])
        done, writes, _ = self.run_tool("volume", volume=[65536, 65536],
                                        events={"2": {"stream": "sink-inputs"}})
        self.assert_stop(done, "stream open")
        self.assertEqual(writes, [SET_VOLUME])


if __name__ == "__main__":
    unittest.main()
