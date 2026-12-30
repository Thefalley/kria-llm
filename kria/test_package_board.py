"""Tiny local fixtures only. Does not download wheels or require a board."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if __package__:
    from . import package_board as pkg
else:
    from kria import package_board as pkg


Q3 = "qwen3-0.6b"
Q35 = "qwen3.5-0.8b"


def fixture(repo, model):
    root = repo / "deploy/kv260" / pkg.EXPORTS[model]
    tests = root / "selftest"
    tests.mkdir(parents=True)
    m = dict(model=model, image_bytes=1, hidden=1, vocab=4, max_tokens=2,
             queue_index=[[0, 1], [64, 1]], chunks={})
    (root / "manifest.json").write_text(json.dumps(m))
    for name, size in (("image.bin", 1), ("embed_bf16.bin", 8),
                       ("queues.bin", 128), ("tokenizer.json", 2)):
        (root / name).write_bytes(bytes(size))
    step = dict(pos=0, token=1, argmax=2, sha256=hashlib.sha256(b"test").hexdigest())
    refs = [dict(name=name, prompt_ids=[1], new=1, generated=[2], output="a", steps=[step])
            for name in ("plain", "chat")]
    (root / "expected.json").write_text(json.dumps(refs))
    cases = [dict(name=f"case{i}", size=1) for i in range(24)]
    for case in cases:
        for suffix in ("in", "out"):
            (tests / f"{case['name']}_{suffix}.bin").write_bytes(b"x")
    (tests / "cases.json").write_text(json.dumps(cases))
    return root


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.out = self.repo / "kv260.tar"
        self.data = fixture(self.repo, Q3)

    def build(self, models):
        with patch.object(pkg, "upstream", side_effect=lambda repo: {"setup.sh": pkg.SETUP}), \
                patch.object(pkg, "wheels", return_value={}):
            return pkg.build(self.repo, self.repo, self.out, models)

    def test_requires_full_export_and_reference(self):
        with self.assertRaises(FileNotFoundError):
            self.build([Q3, Q35])
        (self.data / "expected.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.build([Q3])
        (self.data / "expected.json").write_text("[]")
        with self.assertRaisesRegex(ValueError, "references"):
            self.build([Q3])
        self.assertFalse(self.out.exists())

    def test_bad_steps_and_short_data(self):
        ref = self.data / "expected.json"
        original = ref.read_bytes()
        refs = json.loads(original)
        refs[1]["steps"][0]["sha256"] = "broken"
        ref.write_text(json.dumps(refs))
        with self.assertRaisesRegex(ValueError, "golden"):
            self.build([Q3])
        ref.write_bytes(original)
        (self.data / "embed_bf16.bin").write_bytes(b"x")
        with self.assertRaisesRegex(ValueError, "embed_bf16"):
            self.build([Q3])

    def test_reproducible_single_and_dual_bundles(self):
        first = self.build([Q3])
        self.assertEqual(first, self.build([Q3]))
        self.assertEqual(first, hashlib.sha256(self.out.read_bytes()).hexdigest())
        with tarfile.open(self.out) as tar:
            self.assertNotIn("kv260/SHA256SUMS.data", tar.getnames())
            self.assertIn("kv260/SHA256SUMS.data_qwen3", tar.getnames())
            self.assertIn("kv260/kria/worker.py", tar.getnames())
            self.assertIn("kv260/kria/verify_board.py", tar.getnames())
            self.assertNotIn("kv260/kria/api.py", tar.getnames())
        fixture(self.repo, Q35)
        self.assertNotEqual(first, self.build([Q3, Q35]))
        with tarfile.open(self.out) as tar:
            for dirname in ("", "data", "data_qwen3"):
                name = "kv260/SHA256SUMS" + ("." + dirname if dirname else "")
                for line in tar.extractfile(name).read().decode().splitlines():
                    want, rel = line.split()
                    path = "kv260/" + (dirname + "/" if dirname else "") + rel
                    self.assertEqual(want, hashlib.sha256(tar.extractfile(path).read()).hexdigest())

    def test_rejects_bad_wheel_without_network(self):
        (self.repo / next(iter(pkg.WHEELS))).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "wheel"):
            pkg.wheels(self.repo, False)

    def test_setup_selects_one_numpy_and_shared_tokenizer(self):
        installer = pkg.SETUP.split(b"<<'PY'\n")[1].split(b"\nPY\n")[0]
        for minor in (10, 12):
            root = self.repo / str(minor)
            (root / "wheels").mkdir(parents=True)
            sums = []
            for name in pkg.WHEELS:
                module, version, abi, _ = name.split("-", 3)
                path = root / "wheels" / name
                with ZipFile(path, "w") as wheel:
                    wheel.writestr(f"{module}/__init__.py", f"__version__ = '{version}'")
                    wheel.writestr(abi, "test marker")
                sums.append(f"{pkg.digest(path)}  wheels/{name}\n")
            (root / "SHA256SUMS").write_text("".join(sums))
            code = f"import sys; sys.version_info = (3, {minor})\n".encode() + installer
            proc = subprocess.run([sys.executable, "-I", "-"], cwd=root,
                                  input=code, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual({p.name for p in (root / "pylib").glob("cp*")},
                             {"cp39", f"cp3{minor}"})


if __name__ == "__main__":
    unittest.main()
