"""Independent black-box acceptance for SparseStack STV-A1."""
import ctypes
from ctypes import wintypes
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "Codes" / "sparsestack.py"
LEVELS = ("fine image", "coarse image")
AXES = (
    {"name": "t", "type": "time", "unit": "second"},
    {"name": "c", "type": "channel"},
    {"name": "z", "type": "space", "unit": "micrometer"},
    {"name": "y", "type": "space", "unit": "micrometer"},
    {"name": "x", "type": "space", "unit": "micrometer"},
)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def chunk_path(root, level, coord, separator):
    tail = separator.join(("c", *(str(i) for i in coord)))
    return root / LEVELS[level] / tail


def pyramid(source, *, separator="/", coarse_shape=(4, 4), chunks=(2, 2)):
    """Write byte-codec Zarr metadata and deterministic, materialized uint8 blocks."""
    source.mkdir()
    axes = list(AXES[-len(chunks):])
    datasets = []
    for level, name in enumerate(LEVELS):
        size = 2 - level
        is_spatial = [axis["type"] == "space" for axis in axes]
        shape = [length * size if spatial else length
                 for length, spatial in zip(coarse_shape, is_spatial, strict=True)]
        chunk_shape = [length * size if spatial else length
                       for length, spatial in zip(chunks, is_spatial, strict=True)]
        scale = [2 ** level if spatial else 1 for spatial in is_spatial]
        datasets.append({
            "path": name,
            "coordinateTransformations": [{"type": "scale", "scale": scale}],
        })
        array = source / name
        array.mkdir()
        write_json(array / "zarr.json", {
            "zarr_format": 3,
            "node_type": "array",
            "shape": shape,
            "data_type": "uint8",
            "chunk_grid": {"name": "regular", "configuration": {"chunk_shape": chunk_shape}},
            "chunk_key_encoding": {"name": "default", "configuration": {"separator": separator}},
            "fill_value": 0,
            "codecs": [{"name": "bytes"}],
            "attributes": {},
            "dimension_names": [axis["name"] for axis in axes],
        })
        count = math.prod(chunk_shape)
        anchor = (0,) * len(axes)
        diagnostic = (*anchor[:-1], 1)
        for coord, fill in ((anchor, 19), (diagnostic, 31)):
            chunk = chunk_path(source, level, coord, separator)
            chunk.parent.mkdir(parents=True, exist_ok=True)
            chunk.write_bytes(bytes([fill + level]) * count)

    write_json(source / "zarr.json", {
        "zarr_format": 3,
        "node_type": "group",
        "attributes": {"ome": {"version": "0.5", "multiscales": [{
            "name": "Independent two-scale fixture",
            "axes": axes,
            "datasets": datasets,
        }]}},
    })


def bytes_in(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


class TransferAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CLI.is_file():
            raise FileNotFoundError(f"Required CLI is unavailable: {CLI}")

    def setUp(self):
        # Match the documented install path and isolate every disposable sample.
        parent = ROOT / ".work" / "quality"
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="quality run ", dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.cwd = self.work / "Other working directory"
        self.cwd.mkdir()
        self.source = self.work / "Frozen Source.ome.zarr"
        self.dest = self.work / "Received Copy.ome.zarr"
        self.receipt = self.work / "sender receipt.json"

    def call(self, *args, expected, custom_env=None, rclone=None):
        command = [sys.executable, "-B", str(CLI)]
        if rclone is not None:
            command.extend(("--rclone", str(rclone)))
        result = subprocess.run(
            [*command, *(str(item) for item in args)],
            cwd=self.cwd,
            env=custom_env,
            capture_output=True,
            encoding="utf-8",
            errors="strict",
            timeout=60,
        )
        self.assertEqual(result.returncode, expected, f"{args}\n{result.stdout}\n{result.stderr}")
        return result

    def setup_transfer(self, **options):
        pyramid(self.source, **options)
        original = bytes_in(self.source)
        self.call("seal", self.source, self.receipt, expected=0)
        self.assertEqual(bytes_in(self.source), original)
        raw = self.receipt.read_text(encoding="utf-8")
        self.assertNotIn(self.source.name, raw)
        self.assertNotIn(self.work.name, raw)
        shutil.copytree(self.source, self.dest)
        # Remove access to the original path and all source data.
        shutil.rmtree(self.source)
        self.assertFalse(self.source.exists())

    def report(self, exit_code, *, custom_env=None):
        before = bytes_in(self.dest)
        persisted = self.receipt.read_bytes()
        result = self.call("verify", self.receipt, self.dest, "--json",
                           expected=exit_code, custom_env=custom_env)
        self.assertEqual(result.stderr, "")
        self.assertEqual(bytes_in(self.dest), before)
        self.assertEqual(self.receipt.read_bytes(), persisted)
        report = json.loads(result.stdout)
        self.assertEqual((report["schema"], report["version"]), ("sparsestack-report", 1))
        self.assertEqual(report["status"], "match" if exit_code == 0 else "different")
        return report

    def expect_chunk(self, issue, *, status, separator, axes, grid, bounds):
        relative = f"{LEVELS[1]}/" + separator.join(("c", *(str(i) for i in grid)))
        self.assertEqual(issue, {
            "status": status, "kind": "chunk", "path": relative, "level": 1,
            "axes": axes, "grid": grid, "pixel_region": bounds,
        })

    def test_s1_s2_s3_s4_synthetic_matrix(self):
        """24 runs using 8 frozen receipts, split by correct/missing/changed."""
        for seed in range(8):
            with self.subTest(seed=seed):
                self.source = self.work / f"Frozen Source {seed}.ome.zarr"
                self.dest = self.work / f"Received Copy {seed}.ome.zarr"
                self.receipt = self.work / f"sender receipt {seed}.json"
                separator = "/" if seed % 2 == 0 else "."
                if seed < 2:
                    shape, chunks = (4, 4), (2, 2)
                    axes, grid, bounds = ["y", "x"], [0, 1], [[0, 2], [2, 4]]
                elif seed < 4:
                    shape, chunks = (3, 5), (2, 3)
                    axes, grid, bounds = ["y", "x"], [0, 1], [[0, 2], [3, 5]]
                elif seed < 6:
                    shape, chunks = (3, 5, 7), (2, 3, 4)
                    axes, grid, bounds = ["z", "y", "x"], [0, 0, 1], [[0, 2], [0, 3], [4, 7]]
                elif seed == 6:
                    shape, chunks = (2, 3, 5, 7), (1, 2, 3, 4)
                    axes, grid = ["c", "z", "y", "x"], [0, 0, 0, 1]
                    bounds = [[0, 1], [0, 2], [0, 3], [4, 7]]
                else:
                    shape, chunks = (2, 2, 3, 5, 7), (1, 1, 2, 3, 4)
                    axes, grid = ["t", "c", "z", "y", "x"], [0, 0, 0, 0, 1]
                    bounds = [[0, 1], [0, 1], [0, 2], [0, 3], [4, 7]]
                self.setup_transfer(separator=separator, coarse_shape=shape, chunks=chunks)
                target = chunk_path(self.dest, 1, grid, separator)
                sparse = (*([0] * (len(grid) - 2)), 1, 0)
                self.assertFalse(chunk_path(self.dest, 1, sparse, separator).exists())
                stored = target.read_bytes()

                clean = self.report(0)
                self.assertEqual(clean["findings"], [])
                self.assertEqual(clean["checked_files"], 7)
                target.unlink()
                findings = self.report(1)["findings"]
                self.assertEqual(len(findings), 1)
                self.expect_chunk(findings[0], status="missing", separator=separator,
                                  axes=axes, grid=grid, bounds=bounds)
                target.write_bytes(stored)
                if seed < 4:
                    target.write_bytes(b"\xaa" + stored[1:])
                    findings = self.report(1)["findings"]
                    self.assertEqual(len(findings), 1)
                    self.expect_chunk(findings[0], status="changed", separator=separator,
                                      axes=axes, grid=grid, bounds=bounds)
                else:
                    metadata = self.dest / LEVELS[1] / "zarr.json"
                    metadata.write_text("receiver metadata damaged", encoding="utf-8")
                    findings = self.report(1)["findings"]
                    self.assertEqual(findings, [{
                        "status": "changed", "kind": "metadata", "level": 1,
                        "path": f"{LEVELS[1]}/zarr.json",
                    }])
                shutil.rmtree(self.dest)
                self.receipt.unlink()

    def test_s3_source_index_when_receiver_metadata_absent(self):
        self.setup_transfer()
        (self.dest / "zarr.json").unlink()
        (self.dest / LEVELS[1] / "zarr.json").unlink()
        chunk_path(self.dest, 1, (0, 1), "/").unlink()
        (self.dest / "Operator note.txt").write_text("independent extra file", encoding="utf-8")

        report = self.report(1)
        self.assertEqual(report["checked_files"], 8)
        findings = {finding["path"]: finding for finding in report["findings"]}
        self.assertEqual(len(findings), 4)
        self.assertEqual(findings["zarr.json"], {
            "status": "missing", "kind": "metadata", "path": "zarr.json"})
        self.assertEqual(findings[f"{LEVELS[1]}/zarr.json"], {
            "status": "missing", "kind": "metadata", "path": f"{LEVELS[1]}/zarr.json", "level": 1})
        self.expect_chunk(findings[f"{LEVELS[1]}/c/0/1"], status="missing", separator="/",
                          axes=["y", "x"], grid=[0, 1], bounds=[[0, 2], [2, 4]])
        self.assertEqual(findings["Operator note.txt"], {
            "status": "extra", "kind": "file", "path": "Operator note.txt"})

    def test_s3_empty_receiver_reports_every_materialized_key(self):
        self.setup_transfer()
        shutil.rmtree(self.dest)
        self.dest.mkdir()
        report = self.report(1)
        self.assertEqual(report["checked_files"], 7)
        self.assertEqual({entry["status"] for entry in report["findings"]}, {"missing"})
        self.assertEqual({entry["path"] for entry in report["findings"]}, {
            "zarr.json",
            *(f"{level}/{suffix}" for level in LEVELS
              for suffix in ("zarr.json", "c/0/0", "c/0/1")),
        })

    def test_s5_reject_unsupported_source_and_unsafe_destination_for_receipt(self):
        pyramid(self.source)
        original = bytes_in(self.source)
        inside = self.source / "receipt.json"
        self.call("seal", self.source, inside, expected=2)
        self.assertFalse(inside.exists())
        self.assertEqual(bytes_in(self.source), original)

        metadata = self.source / LEVELS[1] / "zarr.json"
        source_metadata = json.loads(metadata.read_text(encoding="utf-8"))
        for field, value in (
            ("zarr_format", 2),
            ("chunk_grid", {"name": "unsupported-grid"}),
            ("codecs", [{"name": "sharding_indexed", "configuration": {"chunk_shape": [1, 1]}}]),
        ):
            with self.subTest(field=field):
                write_json(metadata, {**source_metadata, field: value})
                result = self.call("seal", self.source, self.receipt, expected=2)
                self.assertTrue(result.stderr.strip())
                self.assertFalse(self.receipt.exists())
        write_json(metadata, source_metadata)
        self.receipt.write_bytes(b"preexisting")
        self.call("seal", self.source, self.receipt, expected=2)
        self.assertEqual(self.receipt.read_bytes(), b"preexisting")

    def test_s5_reject_malformed_receipt_and_unsafe_manifest_keys(self):
        self.setup_transfer()
        original = json.loads(self.receipt.read_text(encoding="utf-8"))
        self.receipt.write_text("{", encoding="utf-8")
        result = self.call("verify", self.receipt, self.dest, "--json", expected=2)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.strip())
        for path in ("../inaccessible", "C:/outside", "coarse image/CON.txt", "zarr.json:stream"):
            with self.subTest(path=path):
                manifest = {**original["manifest"], path: "a" * 64}
                write_json(self.receipt, {**original, "manifest": manifest})
                result = self.call("verify", self.receipt, self.dest, "--json", expected=2)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.strip())

    def test_s5_tool_failure_and_environment_isolation(self):
        self.setup_transfer()
        target = chunk_path(self.dest, 1, (0, 1), "/")
        target.unlink()
        (self.dest / "Unexpected.txt").write_text("rclone must report extras", encoding="utf-8")
        env = {**os.environ, "RCLONE_EXCLUDE": "**", "RCLONE_ONE_WAY": "true"}
        result = self.report(1, custom_env=env)
        self.assertEqual({finding["status"] for finding in result["findings"]}, {"missing", "extra"})

        failed = self.call("verify", self.receipt, self.dest, "--json", expected=2,
                           rclone=self.work / "missing rclone.exe")
        self.assertEqual(failed.stdout, "")
        self.assertTrue(failed.stderr.strip())

    @unittest.skipUnless(os.name == "nt", "Windows file sharing semantics required")
    def test_s5_read_failure_is_distinct_from_difference(self):
        self.setup_transfer()
        target = chunk_path(self.dest, 1, (0, 1), "/")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                           wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        create.restype = wintypes.HANDLE
        close = kernel.CloseHandle
        close.argtypes = (wintypes.HANDLE,)
        close.restype = wintypes.BOOL
        # GENERIC_READ, share mode 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL.
        handle = create(str(target), 0x80000000, 0, None, 3, 0x80, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            result = self.call("verify", self.receipt, self.dest, "--json", expected=2)
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr.strip())
        finally:
            close(handle)
        self.assertEqual(self.report(0)["findings"], [])

    @unittest.skipUnless(os.name == "nt", "Windows directory junction required")
    def test_s5_reject_directory_junction(self):
        pyramid(self.source)
        junction = self.source / "Outside Data"
        command = "New-Item -ItemType Junction -Path '{}' -Target '{}' | Out-Null".format(
            str(junction).replace("'", "''"), str(self.cwd).replace("'", "''"))
        created = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                                 capture_output=True, text=True, check=False, timeout=30)
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertTrue(junction.exists())
        try:
            self.call("seal", self.source, self.receipt, expected=2)
            self.assertFalse(self.receipt.exists())
        finally:
            junction.rmdir()

    def test_s6_cli_help_and_documented_demo_cleanup(self):
        help_result = self.call("--help", expected=0)
        for command in ("seal", "verify", "demo"):
            self.assertIn(command, help_result.stdout)
        before = set(ROOT.glob(".sparsestack-*"))
        demo = self.call("demo", expected=0)
        self.assertIn("MATCH", demo.stdout)
        self.assertIn("MISSING chunk", demo.stdout)
        self.assertIn("/c/0/1", demo.stdout)
        self.assertIn("level 1 | grid (0, 1)", demo.stdout)
        self.assertEqual(set(ROOT.glob(".sparsestack-*")), before)
        self.assertEqual(list(self.cwd.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
