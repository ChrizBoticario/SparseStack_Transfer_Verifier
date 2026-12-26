"""Local OME-Zarr profile and validation for SparseStack receipts."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat

MAX_TREE_BYTES = 2_000_000_000
MAX_ENTRIES = 100_000
MAX_KEY_LENGTH = 320
MAX_LEVELS = 128
MAX_METADATA_BYTES = 1_000_000
MAX_RECEIPT_BYTES = 45_000_000
RECEIPT_SCHEMA = "sparsestack-receipt"
VERSION = 1
ALGORITHM = "sha256"

_COMPONENT = re.compile(r"[A-Za-z0-9_.-][A-Za-z0-9_. -]{0,127}")
_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])", re.I)
_COORDINATE = re.compile(r"0|[1-9][0-9]{0,18}")
_AXIS_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
DIGEST = re.compile(r"[0-9a-f]{64}")


class InputError(Exception):
    """An operation cannot produce a trustworthy result."""


def _safe_component(name):
    return (
        name not in {".", ".."}
        and not name.endswith((".", " "))
        and not _DEVICE.fullmatch(name.split(".", 1)[0].rstrip(" "))
    )


def portable_key(key):
    if not isinstance(key, str) or len(key) > MAX_KEY_LENGTH:
        return False
    return all(
        _COMPONENT.fullmatch(part) and _safe_component(part)
        for part in key.split("/")
    )


def _checked_stat(path):
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if reparse or stat.S_ISLNK(info.st_mode):
        raise InputError(f"Links and reparse points are unsupported: {path}")
    return info


def local_path(value, *, directory):
    """Check every existing component before opening a local input."""
    path = Path(os.path.abspath(value))
    if os.name == "nt":
        import ctypes

        if not re.fullmatch(r"[A-Za-z]:\\", path.anchor):
            raise InputError("Use a local drive path. UNC and device paths are unsupported.")
        get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
        get_drive_type.argtypes = [ctypes.c_wchar_p]
        get_drive_type.restype = ctypes.c_uint
        if get_drive_type(path.anchor) not in {2, 3, 5, 6}:
            raise InputError("Use a local drive. Network drives are unsupported.")
        for part in path.parts[1:]:
            if not _safe_component(part) or re.search(r'[<>:"|?*\x00-\x1f]', part):
                raise InputError(f"Unsupported Windows path: {path}")
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(_checked_stat(parent).st_mode):
            raise InputError(f"Expected a directory: {parent}")
    info = _checked_stat(path)
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode):
        kind = "directory" if directory else "regular file"
        raise InputError(f"Expected a {kind}: {path}")
    return path


def _fingerprint(info):
    # Access time can change when rclone or this process reads a file.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, getattr(info, "st_file_attributes", 0))


def inventory(root):
    """Return file keys and an observable snapshot of the regular local tree."""
    root = local_path(root, directory=True)
    folders = [root]
    observed = {"": _fingerprint(_checked_stat(root))}
    case_keys = set()
    files = set()
    total_bytes = 0
    while folders:
        with os.scandir(folders.pop()) as entries:
            for entry in entries:
                path = Path(entry.path)
                key = path.relative_to(root).as_posix()
                if not portable_key(key):
                    raise InputError(f"Unsupported file or directory key: {key!r}")
                folded = key.lower()
                if folded in case_keys:
                    raise InputError(f"Case-ambiguous path: {key!r}")
                case_keys.add(folded)
                if len(case_keys) > MAX_ENTRIES:
                    raise InputError(f"Tree exceeds the limit of {MAX_ENTRIES:,} entries.")
                info = _checked_stat(path)
                observed[key] = _fingerprint(info)
                if stat.S_ISDIR(info.st_mode):
                    folders.append(path)
                    continue
                if not stat.S_ISREG(info.st_mode):
                    raise InputError(f"Unsupported file type: {key!r}")
                files.add(key)
                total_bytes += info.st_size
                if total_bytes > MAX_TREE_BYTES:
                    raise InputError("Tree exceeds the 2,000,000,000-byte limit.")
    return files, observed


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"Duplicate JSON member: {key!r}")
        result[key] = value
    return result


def _invalid_number(value):
    raise InputError(f"Invalid JSON number: {value}")


def read_json(path, limit):
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise InputError(f"JSON file exceeds the size limit: {path.name}")
    try:
        value = json.loads(
            content.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_invalid_number,
        )
    except (ValueError, RecursionError) as error:
        raise InputError(f"Invalid UTF-8 JSON in {path.name}: {error}") from error
    return _object(value, path.name)


def _object(value, label):
    if not isinstance(value, dict):
        raise InputError(f"Expected a JSON object for {label}.")
    return value


def _array(value, label):
    if not isinstance(value, list):
        raise InputError(f"Expected a JSON array for {label}.")
    return value


def _axes(value):
    names = _array(value, "axes")
    if (
        not 2 <= len(names) <= 5
        or any(not isinstance(name, str) or not _AXIS_NAME.fullmatch(name) for name in names)
        or len(set(names)) != len(names)
    ):
        raise InputError("Expected 2–5 unique, portable axis names.")
    return tuple(names)


def _lengths(value, rank, label):
    lengths = _array(value, label)
    if len(lengths) != rank or any(type(n) is not int or not 0 < n < 2**63 for n in lengths):
        raise InputError(f"Expected {rank} positive dimensions for {label}.")
    return tuple(lengths)


def _level_path(path):
    if not portable_key(path) or "/" in path or path.lower() == "zarr.json":
        raise InputError(f"Level must name an immediate child array: {path!r}")
    return path


@dataclass(frozen=True)
class Level:
    number: int
    shape: tuple
    chunks: tuple
    separator: str

    def grid_and_region(self, filename):
        parts = filename.split(self.separator)
        if parts[0] != "c" or len(parts) != len(self.shape) + 1:
            return None
        if any(not _COORDINATE.fullmatch(part) for part in parts[1:]):
            return None
        grid = [int(part) for part in parts[1:]]
        start = [index * width for index, width in zip(grid, self.chunks, strict=True)]
        if any(offset >= size for offset, size in zip(start, self.shape, strict=True)):
            return None
        bounds = [[offset, min(offset + width, size)]
                  for offset, width, size in zip(start, self.chunks, self.shape, strict=True)]
        return grid, bounds


@dataclass(frozen=True)
class Layout:
    axes: tuple
    levels: dict

    def describe(self, key):
        if key == "zarr.json":
            return {"kind": "metadata"}
        dataset, _, filename = key.partition("/")
        level = self.levels.get(dataset)
        if level is None:
            return {"kind": "file"}
        if filename == "zarr.json":
            return {"kind": "metadata", "level": level.number}
        location = level.grid_and_region(filename)
        if location is None:
            return {"kind": "file"}
        grid, bounds = location
        return {"kind": "chunk", "level": level.number, "axes": list(self.axes),
                "grid": grid, "pixel_region": bounds}

    def check_source_keys(self, keys):
        required = {"zarr.json"} | {f"{path}/zarr.json" for path in self.levels}
        if not required <= keys:
            raise InputError("Source inventory is missing required Zarr metadata.")
        unexpected = next((key for key in sorted(keys) if self.describe(key)["kind"] == "file"), None)
        if unexpected is not None:
            raise InputError(f"File is outside the supported image layout: {unexpected!r}")

    def serializable_levels(self):
        return [
            {"path": path, "shape": level.shape, "chunks": level.chunks,
             "separator": level.separator}
            for path, level in self.levels.items()
        ]


def make_layout(axes, records):
    axes = _axes(axes)
    records = _array(records, "levels")
    if not 1 <= len(records) <= MAX_LEVELS:
        raise InputError(f"Expected 1–{MAX_LEVELS} pyramid levels.")
    levels = {}
    case_paths = set()
    for number, record in enumerate(records):
        data = _object(record, "level")
        path = _level_path(data.get("path"))
        if path.lower() in case_paths:
            raise InputError(f"Duplicate or case-ambiguous pyramid level: {path!r}")
        case_paths.add(path.lower())
        separator = data.get("separator")
        if separator not in ("/", "."):
            raise InputError("Only '/' and '.' default chunk key separators are supported.")
        levels[path] = Level(number, _lengths(data.get("shape"), len(axes), "shape"),
                             _lengths(data.get("chunks"), len(axes), "chunk shape"), separator)
    return Layout(axes, levels)


def _level_record(source, dataset, axes, keys):
    path = _level_path(_object(dataset, "dataset").get("path"))
    if f"{path}/zarr.json" not in keys:
        raise InputError(f"Missing Zarr metadata for level {path!r}.")
    metadata = read_json(source / path / "zarr.json", MAX_METADATA_BYTES)
    if (
        metadata.get("zarr_format") != 3 or metadata.get("node_type") != "array"
        or not {"data_type", "fill_value"} <= metadata.keys()
        or metadata.get("dimension_names") != list(axes)
    ):
        raise InputError(f"Expected a Zarr v3 array with matching NGFF axis names: {path!r}")
    codecs = _array(metadata.get("codecs"), "array codecs")
    if any(_object(codec, "codec").get("name") == "sharding_indexed" for codec in codecs):
        raise InputError(f"Sharded arrays are unsupported: {path!r}")
    if metadata.get("storage_transformers", []) != []:
        raise InputError(f"Storage transformers are unsupported: {path!r}")
    grid = _object(metadata.get("chunk_grid"), "chunk grid")
    encoding = _object(metadata.get("chunk_key_encoding"), "chunk key encoding")
    if grid.get("name") != "regular" or encoding.get("name") != "default":
        raise InputError("Use a regular grid with default chunk key encoding.")
    chunks = _object(grid.get("configuration"), "chunk grid configuration").get("chunk_shape")
    separator = _object(encoding.get("configuration", {}), "chunk key configuration")
    return {"path": path, "shape": metadata.get("shape"), "chunks": chunks,
            "separator": separator.get("separator", "/")}


def read_source_layout(source, keys):
    if "zarr.json" not in keys:
        raise InputError("Expected zarr.json at the root of the sender's image.")
    metadata = read_json(source / "zarr.json", MAX_METADATA_BYTES)
    if metadata.get("zarr_format") != 3 or metadata.get("node_type") != "group":
        raise InputError("Expected a Zarr v3 group at the root of the image.")
    attrs = _object(metadata.get("attributes"), "group attributes")
    ome = _object(attrs.get("ome"), "OME group metadata")
    profiles = _array(ome.get("multiscales"), "OME multiscales")
    if ome.get("version") != "0.5" or len(profiles) != 1:
        raise InputError("Expected one OME-Zarr 0.5 multiscales image at the root.")
    image = _object(profiles[0], "multiscales image")
    axes = [_object(axis, "axis").get("name") for axis in _array(image.get("axes"), "axes")]
    axis_names = _axes(axes)
    datasets = _array(image.get("datasets"), "datasets")
    if len(datasets) > MAX_LEVELS:
        raise InputError(f"Expected 1–{MAX_LEVELS} pyramid levels.")
    levels = [_level_record(source, dataset, axis_names, keys) for dataset in datasets]
    layout = make_layout(axes, levels)
    layout.check_source_keys(keys)
    return layout


def read_receipt(path):
    data = read_json(path, MAX_RECEIPT_BYTES)
    if (
        data.get("schema") != RECEIPT_SCHEMA or type(data.get("version")) is not int
        or data.get("version") != VERSION or data.get("algorithm") != ALGORITHM
    ):
        raise InputError("Unsupported SparseStack receipt schema, version, or checksum algorithm.")
    layout = make_layout(data.get("axes"), data.get("levels"))
    manifest = _object(data.get("manifest"), "manifest")
    if len(manifest) > MAX_ENTRIES:
        raise InputError(f"Receipt exceeds the limit of {MAX_ENTRIES:,} entries.")
    case_keys = set()
    for key, digest in manifest.items():
        if not portable_key(key):
            raise InputError(f"Unsafe manifest key: {key!r}")
        if key.lower() in case_keys:
            raise InputError(f"Case-ambiguous manifest key: {key!r}")
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise InputError(f"Invalid SHA-256 digest for key: {key!r}")
        case_keys.add(key.lower())
    layout.check_source_keys(manifest.keys())
    return layout, manifest

