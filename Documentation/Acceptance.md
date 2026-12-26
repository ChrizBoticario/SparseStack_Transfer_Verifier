# STV-A1 acceptance contract

Owner-selected candidate **MAJ-20261211-03-W01**. Disposition **reuse-first**. This contract covers a local rclone extension. The existing research score applies to the archived Major review.

An imaging-core sender finishes acquisition and freezes a single OME-Zarr image pyramid. The sender creates a receipt before an independent copy. The receiver uses the receipt to check the frozen destination before relying on it for permanent storage. A dataset can omit all-fill chunks. For the synthetic fixture, use two levels and leave one fill chunk unwritten. Delete a different, source-recorded chunk only on the receiver.

## Delivery

Target Windows x64. Use Python 3.11 and rclone 1.76.1. Start PowerShell in the project directory. Run:

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Codes\Install-Rclone.ps1
py -3.11 .\Codes\sparsestack.py demo
~~~

The private ZIP contains source, setup, tests, documentation, and cover artwork. Initial rclone setup requires internet access. Seal and verify use local folders. Application outputs are a versioned JSON receipt and a terminal result. The demo creates and removes samples in the project directory. Use owned synthetic samples. Keep both folders frozen while they are scanned. Limit each store to 2,000,000,000 bytes.

## Checks

| ID | User action and expected result |
|---|---|
| S1 | Seal a source. Copy it. Move the source away. Verify the intact sparse copy. Exit 0 with no findings. |
| S2 | Remove the formerly present chunk at level 1, grid [0, 1]. Verify the copy. Exit 1 with exactly that missing chunk and level-local bounds [0, 2) on y and [2, 4) on x. The unwritten [1, 0] chunk produces no finding. |
| S3 | Change a data file, change or remove metadata, and add an extra file in separate cases. Exit 1 for each difference. Perturb receiver metadata to confirm locations come from the sender receipt. |
| S4 | Test sibling arrays with nonnumeric names and default slash or dot chunk keys. Test a partial edge chunk. Clip its bounds to the sender's shape. |
| S5 | Use a bad receipt, unsafe path, unsupported source layout, existing receipt output, or failed comparator. Exit 2 for operational failures. Leave original stores intact. Leave no partial receipt. |
| S6 | Extract the ZIP to a path with spaces. Run help and the demo. Run from another directory. Check the setup procedure and sample cleanup. |

The baseline uses 8 intact sparse copies, 8 copies with a missing source-recorded chunk, and 8 copies with altered data or metadata. Each classification has a predetermined expected result. The receiver gets the ordered level and coordinates in a single command. rclone alone supplies the pathname and status. A receiver who needs the coordinate interpretation must consult the metadata separately.

## Roles and stage exits

1. Research Critic reopens the baseline sources and challenges differentiation.
2. Opportunity Evaluator checks the comparison and issues the Stage 03 disposition.
3. Product Planner fixes STV-A1 and the supported scope.
4. Builder delivers both commands and the demo.
5. Test Engineer exercises the same revision through the CLI and reports any failure.
6. Main Codex and Release verify the source archive after extraction. They record the engineering result and the owner's pending decision.

The test engineer controls the acceptance assertions. Workspace access is shared. Role instructions provide procedural separation. A failed check returns to the owner of the affected code. Use up to three repair attempts per recurring blocker. This feasibility extension has no expected service cost. Operator adoption and a current standalone Major remain separate research questions.
