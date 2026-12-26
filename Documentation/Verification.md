# Verification

Contract [STV-A1](Acceptance.md). Candidate `MAJ-20261211-03-W01`. Release scope is the rclone extension selected in the [reuse comparison](Research.md). The inputs are original synthetic fixtures.

## Repeat the owner task

Run the [README](../README.md) setup in the extracted directory. Run `py -3.11 .\Codes\sparsestack.py demo`. The demo makes a receipt of seven files, copies the pyramid, and moves the source. The first receiver check must match all seven records. The second must report one missing chunk at level 1, grid (0, 1). The demonstration removes its samples before it exits.

## Local baseline

rclone 1.76.1 passed the 24-case path comparison. The annotation used the live sender's metadata in the research probe. The delivered receipt carries an independent sender layout, which the CLI acceptance suite exercises with the sender path unavailable.

- [First comparison](Evidence/rclone-comparison.json) used Zarr 3.1.6 and Python 3.11.
- [Strict comparison](Evidence/strict-comparison.json) used Zarr 3.5.0 and Python 3.14.11. The eight intact sparse copies matched rclone and all eight raised a missing-chunk error in the strict reader.

To repeat the strict comparison, install Python 3.14 x64 and the pinned comparison dependencies in a project-local virtual environment. Run the following from the project directory after rclone setup.

~~~powershell
py -3.14 -m venv .\.tools\comparison
& ".\.tools\comparison\Scripts\python.exe" -m pip install -r ".\Codes\requirements-comparison.txt"
New-Item -ItemType Directory -Path ".\.work" -Force
& ".\.tools\comparison\Scripts\python.exe" -B ".\Codes\compare_baseline.py" --rclone ".\.tools\rclone-v1.76.1-windows-amd64\rclone.exe" --scratch ".\.work"
~~~

## Independent CLI results

| Check | Observed |
| --- | --- |
| S1 and S2 | Eight intact copies matched. Eight losses were localized. All source trees were removed before verification. |
| S3 and S4 | Four edited chunks and four edited metadata files were classified. Missing metadata, extras, both key separators, ranks two through five, and clipped bounds passed. |
| S5 | All targeted invalid-input and operational checks passed. These include file sharing failure, unsafe paths, and invalid layouts. |
| S6 local | Help and the demo passed from another working directory. Samples were removed. |

The independent suite ran nine tests in 24.147 s on Windows 11 x64, Python 3.11.5 and rclone 1.76.1. The transcript records stable SHA-256 digests for the exact application revision. [Independent test transcript](Evidence/independent-tests.txt)

Observed synthetic scenario:

~~~text
SEALED | 7 files | source moved out of its original path
MATCH | 7 files checked | 0 findings
DIFFERENT | 7 files checked | 1 finding
MISSING chunk overview/c/0/1 | level 1 | grid (0, 1) | y[0:2], x[2:4]
DEMO PASS | temporary files removed
~~~


## Gates

The owner controls V1 acceptance and publication. Fixture evidence supports the documented operating profile. Receiver adoption remains unmeasured. Full ASD-STE100 dictionary review remains open.
