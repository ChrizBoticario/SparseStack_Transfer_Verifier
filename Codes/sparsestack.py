"""Seal and verify a frozen local OME-Zarr transfer with rclone."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from sparsestack_profile import (
    ALGORITHM,
    DIGEST,
    RECEIPT_SCHEMA,
    VERSION,
    InputError,
    inventory,
    local_path,
    portable_key,
    read_receipt,
    read_source_layout,
)

PROJECT = Path(__file__).resolve().parent.parent
RCLONE_VERSION = "v1.76.1"
RCLONE_PATH = PROJECT / ".tools" / f"rclone-{RCLONE_VERSION}-windows-amd64" / "rclone.exe"
REPORT_SCHEMA = "sparsestack-report"
TEMP_PREFIX = ".sparsestack-"
STATUS_NAMES = {"+": "missing", "*": "changed", "-": "extra"}


class Comparator:
    """Run the pinned, read-only rclone commands with an isolated configuration."""

    def __init__(self, executable):
        try:
            executable = local_path(executable, directory=False)
        except FileNotFoundError as error:
            raise InputError("rclone is missing. Run the project setup step or use --rclone PATH.") from error
        config = "NUL" if os.name == "nt" else os.devnull
        self.command = [str(executable), "--config", config, "--log-level", "ERROR",
                        "--use-json-log", "--local-case-sensitive"]
        self.environment = {
            key: value for key, value in os.environ.items() if not key.upper().startswith("RCLONE_")
        }
        version = self.run("version", timeout=10)
        if (
            version.returncode != 0 or version.stderr
            or version.stdout.splitlines()[:1] != [f"rclone {RCLONE_VERSION}".encode("ascii")]
        ):
            raise InputError(f"The verifier requires rclone {RCLONE_VERSION}.")

    def run(self, *arguments, timeout=300):
        try:
            return subprocess.run(
                [*self.command, *map(str, arguments)], stdin=subprocess.DEVNULL,
                capture_output=True, env=self.environment, timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise InputError("rclone timed out. No verification result is available.") from error

    def seal(self, source, expected):
        result = self.run("hashsum", ALGORITHM, source)
        if result.returncode != 0 or result.stderr:
            raise InputError(f"rclone could not inventory the source (exit {result.returncode}).")
        entries = {}
        for row in result.stdout.decode("utf-8").splitlines():
            digest, separator, key = row.partition("  ")
            if (
                not separator or not DIGEST.fullmatch(digest)
                or key not in expected or key in entries
            ):
                raise InputError("rclone returned an invalid or unexpected manifest entry.")
            entries[key] = digest
        if entries.keys() != expected:
            raise InputError("The rclone manifest does not cover the full source inventory.")
        return entries

    def compare(self, manifest, receiver, receiver_keys):
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX, dir=PROJECT) as temp:
            sumfile = Path(temp) / "source.sha256"
            with sumfile.open("w", encoding="utf-8", newline="\n") as stream:
                for key, digest in sorted(manifest.items()):
                    stream.write(f"{digest}  {key}\n")
            result = self.run("checksum", ALGORITHM, sumfile, receiver, "--combined", "-")

        if result.returncode not in {0, 1}:
            raise InputError(f"rclone verification failed (exit {result.returncode}).")

        expected_keys = manifest.keys() | receiver_keys
        statuses = {}
        for row in result.stdout.decode("utf-8").splitlines():
            marker, separator, key = row.partition(" ")
            if marker == "!":
                raise InputError(f"rclone could not read or hash: {key!r}")
            if not separator or key not in expected_keys or key in statuses:
                raise InputError("rclone returned an invalid or unexpected comparison entry.")
            if key not in manifest:
                allowed = {"-"}
            elif key not in receiver_keys:
                allowed = {"+"}
            else:
                allowed = {"=", "*"}
            if marker not in allowed:
                raise InputError("rclone reported a result inconsistent with the file inventories.")
            statuses[key] = marker

        if statuses.keys() != expected_keys:
            raise InputError("rclone did not report a result for every file.")
        findings = {key: marker for key, marker in statuses.items() if marker != "="}
        if result.returncode != int(bool(findings)):
            raise InputError(f"rclone verification failed (exit {result.returncode}).")
        self._check_diagnostics(result.stderr, findings)
        return findings, len(expected_keys)

    @staticmethod
    def _check_diagnostics(content, findings):
        # rclone logs ordinary differences as errors. Allow only diagnostics that
        # match the corresponding finding in the pinned version's combined report.
        for row in content.decode("utf-8").splitlines():
            try:
                diagnostic = json.loads(row)
            except ValueError as error:
                raise InputError("rclone returned an unreadable diagnostic.") from error
            if not isinstance(diagnostic, dict) or not isinstance(diagnostic.get("object"), str):
                raise InputError("rclone reported an operational error.")
            marker = findings.get(diagnostic["object"])
            message = diagnostic.get("msg")
            if (
                (marker == "-" and message == "sum not found")
                or (marker == "*" and message == "files differ")
                or (marker == "+" and isinstance(message, str)
                    and message.startswith("file not in Local file system at "))
            ):
                continue
            raise InputError("rclone reported an operational error.")


def _checked_output(output, source):
    output = Path(os.path.abspath(output))
    if output.is_relative_to(source):
        raise InputError("Save the receipt outside the source directory.")
    parent = local_path(output.parent, directory=True)
    if os.name == "nt" and (
        re.search(r'[<>:"|?*\x00-\x1f]', output.name)
        or output.name.endswith((" ", "."))
        or output.is_reserved()
    ):
        raise InputError("Use an ordinary receipt filename.")
    output = parent / output.name
    if os.path.lexists(output):
        raise InputError(f"Receipt path already exists: {output}")
    return output


def _write_new_receipt(path, receipt):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent,
            prefix=TEMP_PREFIX, suffix=".tmp", delete=False,
        ) as stream:
            temp = Path(stream.name)
            json.dump(receipt, stream, separators=(",", ":"), ensure_ascii=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            # On Windows rename rejects an existing target, including a racing writer.
            temp.rename(path)
        else:
            path.hardlink_to(temp)  # The declared delivery target is Windows.
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _ensure_unchanged(path, before):
    _, after = inventory(path)
    if before != after:
        raise InputError(f"The file tree changed during the operation: {path}")


def seal(comparator, source, output):
    source = local_path(source, directory=True)
    output = _checked_output(output, source)
    source_keys, snapshot = inventory(source)
    layout = read_source_layout(source, source_keys)
    manifest = comparator.seal(source, source_keys)
    _ensure_unchanged(source, snapshot)
    receipt = {"schema": RECEIPT_SCHEMA, "version": VERSION, "algorithm": ALGORITHM,
               "axes": layout.axes, "levels": layout.serializable_levels(),
               "manifest": dict(sorted(manifest.items()))}
    _write_new_receipt(output, receipt)
    return len(manifest)


def verify(comparator, receipt, receiver):
    receiver = local_path(receiver, directory=True)
    if PROJECT.is_relative_to(receiver):
        raise InputError("The receiver directory must not contain the verifier's project folder.")
    receipt = local_path(receipt, directory=False)
    if receipt.is_relative_to(receiver):
        raise InputError("Keep the receipt outside the receiver directory.")
    layout, manifest = read_receipt(receipt)
    receiver_keys, snapshot = inventory(receiver)
    changes, checked_files = comparator.compare(manifest, receiver, receiver_keys)
    _ensure_unchanged(receiver, snapshot)
    findings = [
        {"status": STATUS_NAMES[marker], "path": key, **layout.describe(key)}
        for key, marker in sorted(changes.items())
    ]
    return {
        "schema": REPORT_SCHEMA, "version": VERSION,
        "status": "different" if findings else "match",
        "checked_files": checked_files, "findings": findings,
    }


def _show_report(report):
    findings = report["findings"]
    if not findings:
        print(f"MATCH | {report['checked_files']} files checked | 0 findings")
        return
    label = "finding" if len(findings) == 1 else "findings"
    print(f"DIFFERENT | {report['checked_files']} files checked | {len(findings)} {label}")
    for item in findings:
        line = f"{item['status'].upper()} {item['kind']} {item['path']}"
        if "level" in item:
            line += f" | level {item['level']}"
        if "grid" in item:
            grid = ", ".join(map(str, item["grid"]))
            bounds = ", ".join(
                f"{axis}[{start}:{stop}]" for axis, (start, stop) in
                zip(item["axes"], item["pixel_region"], strict=True)
            )
            line += f" | grid ({grid}) | {bounds}"
        print(line)


def _demo_image(root):
    scales = []
    axes = [{"name": name, "type": "space", "unit": "micrometer"} for name in ("y", "x")]
    for level, name in enumerate(("detail", "overview")):
        scale = 2 ** level
        shape = 8 // scale
        width = 4 // scale
        array = root / name
        (array / "c" / "0").mkdir(parents=True)
        metadata = {
            "zarr_format": 3, "node_type": "array", "shape": [shape, shape],
            "dimension_names": ["y", "x"], "data_type": "uint8", "fill_value": 0,
            "chunk_grid": {"name": "regular", "configuration": {"chunk_shape": [width, width]}},
            "chunk_key_encoding": {"name": "default", "configuration": {"separator": "/"}},
            "codecs": [{"name": "bytes"}], "attributes": {}, "storage_transformers": [],
        }
        (array / "zarr.json").write_text(json.dumps(metadata), encoding="utf-8")
        (array / "c" / "0" / "0").write_bytes(bytes([12]) * width**2)
        (array / "c" / "0" / "1").write_bytes(bytes([33]) * width**2)
        scales.append({"path": name, "coordinateTransformations": [
            {"type": "scale", "scale": [scale, scale]},
        ]})
    group = {"zarr_format": 3, "node_type": "group", "attributes": {"ome": {
        "version": "0.5", "multiscales": [{"axes": axes, "datasets": scales}],
    }}}
    (root / "zarr.json").write_text(json.dumps(group), encoding="utf-8")


def demo(comparator):
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX, dir=PROJECT) as directory:
        demo_root = Path(directory)
        source = demo_root / "Frozen source.ome.zarr"
        receiver = demo_root / "Received image.ome.zarr"
        receipt = demo_root / "Sender receipt.json"
        _demo_image(source)
        count = seal(comparator, source, receipt)
        shutil.copytree(source, receiver)
        source.rename(demo_root / "Offline source.ome.zarr")
        print(f"SEALED | {count} files | source moved out of its original path")
        intact = verify(comparator, receipt, receiver)
        _show_report(intact)
        missing_key = "overview/c/0/1"
        (receiver / missing_key).unlink()
        damaged = verify(comparator, receipt, receiver)
        _show_report(damaged)
        expected = [{"status": "missing", "kind": "chunk", "path": missing_key, "level": 1,
                     "axes": ["y", "x"], "grid": [0, 1], "pixel_region": [[0, 2], [2, 4]]}]
        if intact["findings"] or damaged["findings"] != expected:
            raise InputError("The synthetic comparison did not reach the expected result.")
    print("DEMO PASS | temporary files removed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rclone", type=Path, default=RCLONE_PATH,
                        help=f"path to rclone {RCLONE_VERSION}")
    commands = parser.add_subparsers(dest="action", required=True)
    sender = commands.add_parser("seal", help="create a verified inventory of a frozen source")
    sender.add_argument("source", type=Path)
    sender.add_argument("receipt", type=Path)
    receiver = commands.add_parser("verify", help="compare a frozen receiver with a sender receipt")
    receiver.add_argument("receipt", type=Path)
    receiver.add_argument("destination", type=Path)
    receiver.add_argument("--json", action="store_true", help="write the result as JSON")
    commands.add_parser("demo", help="run a clean and a missing-chunk transfer using synthetic data")
    args = parser.parse_args()
    try:
        comparator = Comparator(args.rclone)
        if args.action == "seal":
            count = seal(comparator, args.source, args.receipt)
            print(f"SEALED | {count} files | {args.receipt}")
        elif args.action == "verify":
            result = verify(comparator, args.receipt, args.destination)
            if args.json:
                print(json.dumps(result, ensure_ascii=True))
            else:
                _show_report(result)
            return int(bool(result["findings"]))
        else:
            demo(comparator)
    except (InputError, OSError, UnicodeError) as error:
        print(f"ERROR | {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("ERROR | Operation canceled.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

