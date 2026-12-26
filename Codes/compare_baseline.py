"""Compare a conventional manifest with OME-Zarr metadata annotation."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
import zarr
from zarr.codecs import BytesCodec


def fixture(path, seed):
    group = zarr.open_group(path, mode="w", zarr_format=3)
    names = ("fine", "coarse")
    datasets = []
    for level, name in enumerate(names):
        step = 2 ** level
        shape = (8 // step, 8 // step)
        chunk = (4 // step, 4 // step)
        array = group.create_array(
            name, shape=shape, chunks=chunk, dtype="uint8", fill_value=0,
            serializer=BytesCodec(), compressors=None, dimension_names=("y", "x"),
            config={"write_empty_chunks": False},
        )
        array[:chunk[0], :chunk[1]] = seed + 1
        array[:chunk[0], chunk[1]:] = seed + 16
        datasets.append({"path": name, "coordinateTransformations": [
            {"type": "scale", "scale": [step, step]}
        ]})
    group.attrs["ome"] = {"version": "0.5", "multiscales": [{
        "name": "Sparse synthetic image",
        "axes": [{"name": name, "type": "space", "unit": "micrometer"} for name in ("y", "x")],
        "datasets": datasets,
    }]}


def annotate(source, item):
    """Translate a reported key using the sender's ordered dataset metadata."""
    prefix, _, filename = item.partition(" ")
    report = {"result": {"+": "missing", "*": "changed", "-": "extra", "!": "error"}[prefix],
              "path": filename}
    ome = json.loads((source / "zarr.json").read_text(encoding="utf-8"))["attributes"]["ome"]
    for level, dataset in enumerate(ome["multiscales"][0]["datasets"]):
        name = dataset["path"]
        if filename == f"{name}/zarr.json":
            report.update(kind="metadata", level=level)
        elif filename.startswith(f"{name}/c/"):
            array = json.loads((source / name / "zarr.json").read_text(encoding="utf-8"))
            grid = [int(part) for part in filename[len(name) + 3:].split("/")]
            shape = array["shape"]
            chunks = array["chunk_grid"]["configuration"]["chunk_shape"]
            region = [[index * size, min((index + 1) * size, axis)]
                      for index, size, axis in zip(grid, chunks, shape, strict=True)]
            report.update(kind="chunk", level=level, grid=grid, pixel_region=region)
    if filename == "zarr.json":
        report.update(kind="metadata")
    return report


def probe(rclone, parent):
    rclone = str(rclone.resolve(strict=True))
    results = []
    strict_supported = "read_missing_chunks" in zarr.config.get("array")
    with tempfile.TemporaryDirectory(prefix="Receiver comparison ", dir=parent) as run:
        work = Path(run)
        for seed in range(8):
            source = work / "Frozen source.ome.zarr"
            destination = work / "Received image.ome.zarr"
            receipt = work / "source.sha256"
            fixture(source, seed)
            lost = Path("coarse/c/0/1")
            assert (source / lost).is_file()
            assert not (source / "coarse/c/1/0").exists()
            common = [rclone, "--config", "NUL", "--log-level", "ERROR"]
            manifest = subprocess.run(
                [*common, "hashsum", "sha256", str(source)], check=True,
                capture_output=True, timeout=20,
            ).stdout
            assert len(manifest.splitlines()) == 7, manifest
            receipt.write_bytes(manifest)

            for scenario in ("correct", "missing", "changed"):
                shutil.copytree(source, destination)
                path = lost if seed < 4 or scenario != "changed" else Path("coarse/zarr.json")
                if scenario == "missing":
                    (destination / path).unlink()
                elif scenario == "changed":
                    target = destination / path
                    if path.name == "zarr.json":
                        doc = json.loads(target.read_text(encoding="utf-8"))
                        doc["attributes"]["fixture_edit"] = seed
                        target.write_text(json.dumps(doc), encoding="utf-8")
                    else:
                        target.write_bytes(bytes([127]) + target.read_bytes()[1:])

                checked = subprocess.run(
                    [*common, "checksum", "sha256", str(receipt), str(destination),
                     "--combined", "-"],
                    capture_output=True, text=True, encoding="utf-8", timeout=20,
                )
                differences = [line for line in checked.stdout.splitlines() if not line.startswith("= ")]
                mark = {"correct": None, "missing": "+", "changed": "*"}[scenario]
                expected = [f"{mark} {path.as_posix()}"] if mark is not None else []
                assert differences == expected, (scenario, differences, checked.stderr)
                assert (checked.returncode == 0) == (scenario == "correct"), checked.returncode

                coarse = zarr.open_array(destination / "coarse", mode="r")
                assert np.all(coarse[2:4, 0:2] == 0)
                if scenario == "missing":
                    assert np.all(coarse[0:2, 2:4] == 0)
                strict_rejects = None
                if strict_supported:
                    with zarr.config.set({"array.read_missing_chunks": False}):
                        try:
                            zarr.open_array(destination / "coarse", mode="r")[:]
                        except zarr.errors.ChunkNotFoundError:
                            strict_rejects = True
                        else:
                            strict_rejects = False

                details = [annotate(source, line) for line in differences]
                if differences:
                    assert details[0]["level"] == 1
                    if path == lost:
                        assert details[0]["grid"] == [0, 1]
                        assert details[0]["pixel_region"] == [[0, 2], [2, 4]]
                if strict_supported:
                    assert strict_rejects is True, "strict reader should reject the legitimate sparse gap"
                results.append({"seed": seed, "scenario": scenario,
                                "rclone_exit": checked.returncode, "rclone_differences": differences,
                                "annotation": details, "strict_rejects": strict_rejects})
                shutil.rmtree(destination)
            shutil.rmtree(source)

    return {"zarr": zarr.__version__, "numpy": np.__version__,
            "strict_supported": strict_supported, "entries": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rclone", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(probe(args.rclone, args.scratch), indent=2))
