# SparseStack Transfer Verifier

Check a local OME-Zarr transfer against a receipt from the sender. Sparse chunks that were absent when the sender made the receipt can stay absent. The verifier uses rclone for byte comparison and adds the resolution level, grid coordinate, and pixel bounds to chunk findings.

![Generated portfolio illustration of two sparse image pyramids with one missing tile](Assets/Portfolio/sparsestack-cover.png)

## Set up and run

Use Windows 11 x64 and [Python 3.11](https://www.python.org/downloads/). The Python launcher must respond to `py -3.11 --version`.

1. Extract `SparseStack_Transfer_Verifier-0.1.0.zip`.
2. Open PowerShell in the writable, extracted `SparseStack_Transfer_Verifier` directory.
3. Install the pinned rclone release. This step needs internet access.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\Codes\Install-Rclone.ps1
   ```

4. Run the demo.

   ```powershell
   py -3.11 .\Codes\sparsestack.py demo
   ```

## First task

An imaging-core receiver needs to check a copy before it becomes the permanent copy. The demo creates a synthetic two-level pyramid. It leaves a fill chunk unwritten. It records the source file inventory and creates a receiver copy. It checks the intact copy, removes one materialized receiver chunk, and checks again.

The intact copy must match. The second check must report one missing chunk at level 1, grid `[0, 1]`. Its pixel bounds are `y [0, 2)` and `x [2, 4)` at that level. The unwritten chunk at grid `[1, 0]` must produce zero findings. The demo exits with code 0 after both expected outcomes occur. The generated datasets are removed when the demo ends. Run the same command to repeat it.

## Check your own transfer

Run these commands from the installed project directory. The example paths stand for your two existing local data locations. Put the receipt outside both stores.

1. Close every writer to the source store.
2. Make the source receipt.

   ```powershell
   py -3.11 .\Codes\sparsestack.py seal "D:\Frozen source.ome.zarr" ".\transfer-receipt.json"
   ```

3. Copy the frozen source with your normal file transfer tool.
4. Close every writer to the receiver store.
5. Verify the receiver with the sender's receipt.

   ```powershell
   py -3.11 .\Codes\sparsestack.py verify ".\transfer-receipt.json" "D:\Received copy.ome.zarr"
   ```

6. Add `--json` to the previous command for machine-readable results.
7. If the verifier reports a difference, investigate or repeat the transfer from the frozen source.

| Verify exit | Meaning |
| --- | --- |
| `0` | The recorded files match the receiver. |
| `1` | The receiver has missing, changed, or extra files. |
| `2` | The verifier could not complete the check. Read the error and correct its cause. |

The receiver needs the receipt and the receiver folder. Use a receipt from a trusted sender. It contains relative file names, digests, and the source layout. Share it with the intended receiver. Loss that happened before the sender made the receipt is outside the check.

## Supported input

Use one OME-Zarr 0.5 single-image folder with Zarr v3 metadata. Use regular, unsharded chunk grids and default slash or dot chunk keys. Use portable names and local paths. Limit each tree to 2,000,000,000 bytes. Both stores must stay frozen while the verifier scans them. See the [supported profile](Documentation/Design.md).

An example of an incomplete input is a missing source folder. The following command exits 2.

```powershell
py -3.11 .\Codes\sparsestack.py seal ".\missing-source.ome.zarr" ".\new-receipt.json"
```

If rclone is missing, repeat the setup step. If the receipt output already exists, choose a new name. If the source format is unsupported, consult the profile. The commands exit when the work ends. No background service is required.

## Test and rebuild

Run these commands from the project root after rclone setup.

```powershell
py -3.11 -B -m unittest discover -s .\Codes\tests -v
py -3.11 -B .\Codes\build_package.py
```

The rebuild writes the ZIP to `Assets/Packages/`. See the [acceptance contract](Documentation/Acceptance.md), [research comparison](Documentation/Research.md), and [verification record](Documentation/Verification.md).
