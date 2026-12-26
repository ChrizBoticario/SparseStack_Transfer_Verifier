# Research and reuse decision

**MAJ-20261211-03-W01** · **REFRESH-20261222-01** · **Major criteria 2026-12-18.1**

Microscopy-core staff transfer instrument output from temporary storage to permanent storage. The representative task is to check a frozen receiver folder before relying on it. Charles University's facility guidance describes checksum verification after a transfer. Duke's facility guidance describes closing acquisition software and confirming backup. These sources support the workflow. They give no measurement of sparse OME-Zarr loss frequency or operator adoption. [Charles University guidelines](https://web.natur.cuni.cz/sekce-bi/VMCF/cs/storage-guidelines/) · [Duke guidance](https://microscopy.duke.edu/data-server)

## Source ledger

| Source and role | Finding and limit |
| --- | --- |
| Primary case. [Zarr issue #587](https://github.com/zarr-developers/zarr-python/issues/587) | A light-sheet user reported missing chunks. The example does not establish loss rate. |
| Supporting. [Zarr-Python array runtime configuration](https://zarr.readthedocs.io/en/stable/user-guide/arrays/#runtime-configuration) | Normal sparse reads return fill. Strict reads can reject a legitimately sparse store. We ran normal and strict comparisons. |
| Format. [Zarr v3 core](https://zarr-specs.readthedocs.io/en/latest/v3/core/) · [OME-Zarr 0.5 multiscales](https://ngff.openmicroscopy.org/0.5/#multiscales-md) | File keys describe a chunk. The ordered source dataset list identifies the level. |
| Baseline. [rclone checksum](https://rclone.org/commands/rclone_checksum/) · [rclone hashsum](https://rclone.org/commands/rclone_hashsum/) | A sealed file list checks path-level existence and content. A metadata adapter can supply the location. |
| Adjacent. [OME-NGFF Validator](https://github.com/ome/ome-ngff-validator) | Format and metadata verification. No sender inventory in the reviewed workflow. Read-only documentation review. |
| Adjacent. [Icechunk spec v1](https://icechunk.io/en/stable/reference/spec-v1/) · [current spec](https://icechunk.io/en/stable/reference/spec-v2-1/) | Managed snapshots in the Icechunk store layout. Requires a different storage workflow. Read-only documentation review. |
| Contrary prior art. [zarrbox source](https://github.com/ChaseHendrick/Scrolls/blob/main/kit/zarrbox.py#L95-L160) | The tool records and checks keys in a selected region. It writes its embedded receipt after its own copy. The experiment instead starts with a sender-sealed whole pyramid and verifies a separate copy. Read-only source review. |
| Provenance. [Zarr-Python repository](https://github.com/zarr-developers/zarr-python) | Zarr-Python 3.1.6 and 3.5.0 are fixture and comparison tools. Review their upstream notices. |

## Local comparison

Freeze each authored 2D, two-level pyramid. Record the source with rclone 1.76.1. For each of eight source variants, verify one intact copy, one copy with a source-recorded chunk missing, and one copy with edited data or metadata. Expected outcomes follow from the fixture generator before the checks. Every source intentionally lacks a fill chunk at the coarse grid coordinate [1, 0].

| Receiver task | rclone | Source metadata annotation |
| --- | --- | --- |
| 8 intact sparse copies | 8 matches | No findings |
| 8 copies with a source-recorded chunk absent | 8 missing-path results | All 8 map to level 1, grid [0, 1], bounds y [0, 2) and x [2, 4) |
| 8 copies with edits | 4 changed chunks and 4 changed array metadata files | All 8 map to level 1 |

The first probe used Zarr 3.1.6 and a live local source for the metadata. An independent evaluator checked its 24 entries. The repeat used Python 3.14.11 and Zarr 3.5.0. Strict reads rejected all eight intact sparse copies. Normal reads returned zero in both an unwritten region and the missing-chunk region. The strict comparison therefore shows a false-alarm mechanism for this profile. It is a laboratory fixture, with no operator timing or adoption measurement.

[Initial probe results](Evidence/rclone-comparison.json) · [Strict comparison results](Evidence/strict-comparison.json) · [Repeatable comparator](../Codes/compare_baseline.py)

## Selection

| Option | Receiver outcome | Decision |
| --- | --- | --- |
| rclone checksum only | Paths and statuses from a sender manifest | Baseline. Manual metadata lookup remains for level and coordinates. |
| rclone with sender metadata annotation | Sender-sealed verification with a location in one receiver command | Extend. The local comparison supported this route. |
| Standalone verifier | A new comparison engine could provide the same first workflow | Standalone Major ineligible. The experiment showed no residual task that requires it. |
| Store migration or format validation | Snapshot management or complementary metadata checks | Outside this transfer task. |

The evaluator issued reuse-first. Historical Major rank 81 remains an archived score. The extension is a private feasibility artifact. It uses original synthetic data and no hosted services or paid equipment. No standalone V1 scope or receiver adoption has been established. The next qualification evidence is a source-offline trial by an intended receiver that records any task still unmet.
