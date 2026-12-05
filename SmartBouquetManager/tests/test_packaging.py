import hashlib
import importlib.util
import tempfile
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

from sbm import __version__

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "packaging" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build, validate_ipk = load("build"), load("validate_ipk")


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.package = build.build(self.out)

    def test_reproducible_and_valid(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(self.package.read_bytes(), build.build(Path(other)).read_bytes())
        result = validate_ipk.validate(self.package)
        self.assertEqual(result["fields"]["Version"], __version__)
        self.assertFalse(any("tests" in n or "pycache" in n for n in result["files"]))

    def test_validator_rejects_defects(self):
        def rewrite(data):
            self.package.write_bytes(data)
            (self.out / "SHA256SUMS").write_text(f"{hashlib.sha256(data).hexdigest()}  {self.package.name}\n")
        original = self.package.read_bytes()
        members = validate_ipk.ar_members(original)
        broken = [
            b"junk",
            build.archive([("debian-binary", 0o644, b"2.0\n")]),  # tar instead of ar
            build.ar_archive([("debian-binary", members["debian-binary"]), ("control.tar.gz", members["control.tar.gz"]),
                              ("data.tar.gz", build.archive([("etc/passwd", 0o644, b"x")]))]),
            build.ar_archive([("debian-binary", members["debian-binary"]), ("control.tar.gz", members["control.tar.gz"]),
                              ("data.tar.gz", build.archive([("usr/bin/smartbouquetmanager", 0o4755, b"x")]))]),
        ]
        for data in broken:
            rewrite(data)
            with self.assertRaises(ValueError):
                validate_ipk.validate(self.package)
        rewrite(original)
        (self.out / "SHA256SUMS").write_text("0  smartbouquetmanager.ipk\n")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            validate_ipk.validate(self.package)


class TargetScriptTests(unittest.TestCase):
    def test_scripts_avoid_missing_tools(self):
        """The OpenATV image has no `install` command."""
        scripts = [ROOT / "packaging" / "control" / n for n in ("postinst", "prerm", "postrm")]
        for path in scripts + list((ROOT / "packaging" / "files").iterdir()):
            self.assertNotRegex(path.read_text(), r"(?m)^\s*install\s", path.name)

    def test_version_override(self):
        with tempfile.TemporaryDirectory() as temp:
            members = validate_ipk.ar_members(build.build(Path(temp), "9.9").read_bytes())
        control = validate_ipk.tar_members(members["control.tar.gz"])["control"][1].decode()
        self.assertEqual(validate_ipk.control_fields(control)["Version"], "9.9")


class ScanPackageTests(unittest.TestCase):
    def test_contains_only_the_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            members = validate_ipk.ar_members(build.build_scan(Path(temp)).read_bytes())
        files = validate_ipk.tar_members(members["data.tar.gz"])
        self.assertEqual(sorted(Path(n).name for n in files), ["__init__.py", "engine.py", "plugin.py", "takeover.py"])
        self.assertTrue(all(n.startswith(build.SCAN_PATH) for n in files))
        scripts = validate_ipk.tar_members(members["control.tar.gz"])
        for name, (_, content) in scripts.items():
            if name != "control":
                self.assertNotRegex(content.decode(), r"init [346]|killall|restart enigma2")


@unittest.skipIf(sys.version_info < (3, 11) or os.name != "posix", "PYTHONSAFEPATH needs Python 3.11")
class LauncherTests(unittest.TestCase):
    def test_a_copy_in_the_current_directory_is_not_imported(self):
        launcher = (Path(__file__).parents[1] / "packaging" / "files" / "launcher").read_text()
        with tempfile.TemporaryDirectory() as temp:
            for place, answer in (("installed", "right"), ("cwd", "wrong")):
                package = Path(temp, place, "sbm")
                package.mkdir(parents=True)
                (package / "__init__.py").write_text("")
                (package / "__main__.py").write_text("print(%r)" % answer)
            script = Path(temp, "launcher")
            script.write_text(launcher.replace("/opt/smartbouquetmanager", str(Path(temp, "installed")))
                              .replace("python3", sys.executable))
            output = subprocess.run(["sh", str(script)], cwd=Path(temp, "cwd"), capture_output=True, text=True, check=True)
        self.assertEqual(output.stdout.strip(), "right")


@unittest.skipUnless(sys.platform.startswith("linux"), "needs /proc")
class StrayProcessTests(unittest.TestCase):
    def test_stop_ends_a_server_the_pid_file_does_not_name(self):
        script = Path(__file__).parents[1] / "packaging" / "files" / "init"
        stray = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "-m", "sbm", "serve"])
        self.addCleanup(stray.kill)
        time.sleep(0.5)
        subprocess.run(["sh", str(script), "stop"], check=True, timeout=30,
                       env=dict(os.environ, PATH=os.environ.get("PATH", "/usr/bin:/bin")))
        self.assertIsNotNone(stray.wait(timeout=5))
