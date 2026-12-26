# Design

SparseStack Transfer Verifier is an offline command-line extension for rclone. rclone creates the SHA-256 file inventory and compares local file bytes. The Python adapter reads the sender's layout, writes a versioned receipt, and annotates the receiver's findings.

## Data flow

1. Inventory the frozen source.
2. Read the supported OME-Zarr metadata.
3. Run rclone with the source directory.
4. Save the inventory and the sender layout in the receipt.
5. Use rclone with the receipt and the receiver directory.
6. Translate file keys into level-local pixel bounds from the sender layout.
7. Print the human or JSON result.

The level is the zero-based position in the sender's OME datasets array. Each axis interval starts at the product of the grid coordinate and chunk size. The interval ends at the next chunk boundary or the sender's shape, whichever comes first. Indices start at zero. The intervals are half-open. This calculation uses array pixels, independent of OME physical coordinate transformations.

## Supported profile

- Windows x64 with Python 3.11 and rclone 1.76.1.
- One root OME-Zarr 0.5 image with one multiscales entry.
- Immediate child arrays in a Zarr v3 regular grid.
- Unsharded data and the default slash or dot chunk key.
- Two to five axes with portable names for store paths.
- 2,000,000,000 bytes per tree. Up to 100,000 filesystem entries per tree. Up to 128 levels, 1,000,000 bytes per metadata file, and 45,000,000 bytes per receipt.
- Local directories with regular files. Links and Windows reparse points are unsupported. The supported profile limits portable ASCII keys to 320 characters and path components to 128 characters.

The receipt records materialized files. Empty directories and unstored fill chunks have no file records. The tool checks bytes from the frozen sender state. It cannot establish acquisition completeness or recover missing data. Keep the unsigned receipt in a trusted handoff channel. Keep both directory trees frozen during inspection. Use a writable project directory. Put the project directory and the receipt outside the two stores. Filesystem checks can detect some concurrent edits. They cannot freeze a writer.

## Operating choices

Python is sufficient for bounded JSON metadata and orchestration. rclone provides the file comparison. Rust would add another build chain to the authorized adapter. Zarr-Python is a research and fixture dependency only. The runtime uses the Python standard library and rclone. The package setup uses a fixed upstream release and verifies the ZIP and executable digests.

Preparation uses a source ZIP and project-local tool setup. The owner controls publication and licensing. The tool does not use the factory, Obsidian, Codex, a network service, or a developer build chain during normal operation.
