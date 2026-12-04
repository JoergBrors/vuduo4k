"""HIL safety logic with a fake SSH runner. No receiver is contacted."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("hil", Path(__file__).resolve().parent.parent / "tools" / "hil.py")
hil = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hil)


def runner(recording="false", box="vuduo4k"):
    commands = []

    def run(host, command):
        commands.append(command)
        if command == hil.PROBES["box"]:
            return f"box_type={box}\nimageversion='8.0.1'\n"
        if command == hil.PROBES["recording"]:
            return f'{{"isRecording": "{recording}"}}'
        return ""
    return run, commands


class HilSafetyTests(unittest.TestCase):
    def test_probe_is_read_only(self):
        run, commands = runner()
        self.assertTrue(hil.probe("root@box", run)["is_target"])
        self.assertEqual(set(commands), set(hil.PROBES.values()))
        for command in commands:
            self.assertNotRegex(command, r"opkg (install|remove|update)|\brm\b|>")

    def test_install_refusals(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("must not copy")
        for kwargs, approved, answer in (({}, False, "box"), ({}, True, "wrong"),
                                                ({"recording": "true"}, True, "box"),
                                                ({"recording": "?"}, True, "box"),
                                                ({"box": "vuduo4kse"}, True, "box")):
            run, commands = runner(**kwargs)
            with self.assertRaises(SystemExit):
                hil.install("root@box", Path(__file__), approved, lambda _, reply=answer: reply, run, forbidden)
            self.assertFalse(any("opkg install" in c for c in commands))
