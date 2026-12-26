# SparseStack Transfer Verifier

Create a sender receipt for a local OME-Zarr image before copying it. Verify the receiver against that receipt. The result identifies missing or changed chunks by resolution level and grid coordinate. Chunks that were already absent in the sender remain valid sparse data.

## Set up

Use Windows 11 x64 and Python 3.11. Run `py -3.11 --version` to check the Python launcher.

1. Download and extract the repository ZIP from GitHub.
2. Open PowerShell in the extracted `SparseStack_Transfer_Verifier` folder.
3. Install rclone 1.76.1. This step needs internet access.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\Codes\Install-Rclone.ps1
   ```

## Verify a transfer

Use paths to your actual source and destination stores. The example paths below are placeholders. Replace them with your paths. Put the receipt outside both stores.

1. Stop the application that writes to the source.
2. Keep the source unchanged.
3. Create the sender receipt.

   ```powershell
   py -3.11 .\Codes\sparsestack.py seal "D:\Frozen source.ome.zarr" "D:\Transfer receipt.json"
   ```

4. Copy the source folder to the destination with your normal transfer tool.

   ```powershell
   & ".\.tools\rclone-v1.76.1-windows-amd64\rclone.exe" copy "D:\Frozen source.ome.zarr" "D:\Received copy.ome.zarr"
   ```

5. Stop any application that writes to the destination.
6. Verify the received folder.

   ```powershell
   py -3.11 .\Codes\sparsestack.py verify "D:\Transfer receipt.json" "D:\Received copy.ome.zarr"
   ```

7. Read the result before using the received folder.

Exit code `0` means all recorded files match. Exit code `1` means files are missing, changed, or extra. Exit code `2` means the check could not complete. Read the error message and correct its cause.

The sender receipt records file names, SHA-256 digests, and source layout. The receiver uses the receipt without access to the sender folder. Give the receipt only to a trusted receiver. The check does not detect data that was already missing when the sender created the receipt.

## Supported input and limits

Use one local OME-Zarr 0.5 single-image folder with Zarr v3 metadata. Use a regular unsharded chunk grid and default slash or dot chunk keys. Keep source and receiver unchanged during each scan. Limit each folder to 2,000,000,000 bytes. The [supported profile](Documentation/Design.md) lists the remaining limits.

To see command options, run:

```powershell
py -3.11 .\Codes\sparsestack.py --help
```

If the source format is unsupported, the program stops with an error. If the receipt path already exists, select a new path. If rclone is missing, repeat the setup step. The program does not run a background service.
