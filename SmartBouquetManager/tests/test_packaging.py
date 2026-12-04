import hashlib
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

from sbm import __version__

ROOT = Path(__file__).resolve().parent.parent
RECIPE = ROOT / "meta-smartbouquet" / "recipes-smartbouquet" / "smartbouquetmanager" / "smartbouquetmanager.bb"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "packaging" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build, validate_ipk = load("build"), load("validate_ipk")


def control_depends():
    line = re.search(r"^Depends: (.*)$", (ROOT / "packaging/control/control").read_text(), re.M).group(1)
    return {d.strip() for d in line.split(",")}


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


class RecipeConsistencyTests(unittest.TestCase):
    def test_recipe_matches_package(self):
        text = RECIPE.read_text()
        block = re.search(r'RDEPENDS:\$\{PN\} = "(.*?)"', text, re.S).group(1)
        self.assertEqual({d for d in block.replace("\\", " ").split()}, control_depends())
        self.assertIn(f'PV = "{__version__}"', text)
        self.assertRegex(text, r'SRCREV = "[0-9a-f]{40}"')
        self.assertIn("inherit allarch", text)
