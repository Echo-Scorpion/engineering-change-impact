# Review a revision and leave the orders alone

Use the [launcher](../Review.cmd) or run `python app.py examples/01-late-purchase --serve --open` from the project root. Leave the console open. If the browser did not launch, open the printed `http://127.0.0.1` address with its port. The server listens on this machine only. Stop it with Ctrl+C.

## A buyer's first pass

1. Open the four CSV exports together, or use one JSON document. Review the source name and the first eight characters of the basis above the queue.
2. Start with **Short**. Select a job and part. The warning compares the revision to the original order. On-time, late and unsourced counts add up to demand. Unsourced pieces are already included in the shortfall.
3. Open **Source records** if the numbers surprise you. The evidence identifies job and stock records, position paths, release restrictions, receipt events and assumptions. Shared stock follows need date and exact job ID unless the scenario lists a priority order.
4. Check **Actions to review**. A late line still covers quantity. Ask when it could be usable. Investigate a new source only for unassigned pieces. A minimum pack can create excess or leave an existing line idle. Open **Compare whole plan** on a candidate to check cost, on-time confirmation, unused quantities, delayed pieces and remaining production constraints before selecting it.
5. Choose **Preview earlier availability** or **Adjust**. The first usable day assumes receiving and inspection are complete. When working hours are supplied, select **Arrival at receiving** to test a local dock time. Enter an optional premium in the currency's minor units. A blank price means unknown.
   When **Preview both changes** appears, compare the joint result against each action alone. Undo returns to the previous review in one step. The automatic comparison considers up to 12 pairs. A single change that restores the selected job can appear first even if another job stays short. **No on-time gain** can still mean earlier deliveries. Check the revised dates and quantities.
6. In **Planner**, check all affected jobs, any later slots and remaining shortages. **Engineering** shows the actual positions, approved release scope and both paths when totals cancel. Use **Undo** for the last preview and **Discard scenario** for the source proposal. No button issues, edits or cancels an order.

**Read the confidence note.** A confirmed piece is available stock, protected stock or a recorded clearance. An open scheduled line is a plan. Estimated inspection and any proposed move or quote are forecasts. A modeled production day is conditional on all required inputs. An unchecked kit still needs physical confirmation.

Use Tab to move between controls. Arrow keys, Home and End navigate the requirements. Enter selects a row or opens a dialog. Escape closes it and returns to the invoking control. Narrow screens show one requirement at a time with **All requirements** to return. Tables scroll inside their own area. Use the printer icon on a requirement for the verified case sheet.

## Worked reviews

| Source | Decision to test |
| --- | --- |
| [01 late purchase](../examples/01-late-purchase/) | Job 41 uses two extra clips on the right rail. Job 42 has two late and none unsourced. A Wednesday pull-in of PO-72/1 restores 4 of 4. Moving only one leaves one late. |
| [03 paths cancel](../examples/03-paths-cancel/) | The left fastener loses two units and the right gains two across the two carts. No net shortage. Engineering still reviews both positions. |
| [04 partial order](../examples/04-partial-order/) | One late and one unsourced. Moving the one-piece line cannot source the missing piece. |
| [Three jobs](../samples/three-jobs/) | Moving L2 to Thursday for job 43 leaves both 42 and 43 short. L2 goes to 42 and 43 inherits L1. In the new review, L1 on Thursday covers only job 43. **Preview recovery for 2 jobs** tests L1 on Wednesday, restoring both. Use **Undo** to compare. |
| [Nested pump export](../samples/pump.json) | Job 72 loses two seals. One is late and one lacks a source. ALT-8 on job 71 restores both by leaving original seals for the service job. Compare the pack excess and receiving cutoff on each offer. |
| [Three bearing orders](../samples/bearings.json) | A01 keeps B-16. A02 may use the authorized B-16 substitute. A03 needs B-18. Preview ALT-8 for one unit, then L-18 for Wednesday with a 500 minor-unit premium. Cost is USD 7.00 including the substitution. Two B-16 pieces remain unused in this workload. Their value elsewhere is unknown. |
| [Protected stock](../samples/erp/protected.json) | Four clips belong to 42. The material problem moves to 41. Do not spend another job's reservation. |
| [Inspection](../samples/erp/inspection.json) | A Wednesday arrival is still held. Thursday inspection cannot cover Wednesday. Check it separately from the one piece still open Friday. [After clearance](../samples/erp/cleared.json) only the open piece remains late. |
| [Bench and technician](../samples/erp/work-center.json) | A Wednesday material move with USD 10 premium leaves the first staffed slot on Friday. Preview Cover-1 too. The USD 25 alternate route restores Wednesday. Against USD 120 modeled delay cost, net avoided cost is USD 85. These are fictional amounts. |

**If the supplier can move only one piece**, try another branch of the three-job example. After the L2 change, select **Adjust** for the Thursday L1 option and move one piece. One L1 piece remains unadjusted. Either Thursday or Wednesday for that last piece covers job 43. Wednesday also brings 42 to 3 of 4. Choose **Preview shared improvement** and verify the remaining one-piece gap in Planner. Do not combine mutually exclusive dates for the same piece.

## Compare, export and recover

**Open files** accepts one JSON source or a four-file selection. Browser-selected files are an in-memory copy. The app does not monitor those original paths. Reopen them when the source changes. For monitored use, pass the source path to the command line. The browser checks its basis every three seconds while visible, on return to the tab and again before accepting a preview, comparison or export. The decision and evidence are hidden when returning until the check succeeds and during slow background checks. A change between checks can be visible until the next check. There is no live ERP connection.

- **Export → Snapshot** saves the versioned input. **Scenario** saves the ordered changes and basis. **Review** adds the exact results and supporting evidence. Save both snapshot and review if you need to reproduce an earlier decision. These files can contain all submitted data.
- **Open files → Restore review** replays a scenario or verifies every field of a review against the current input. Never edit a basis to bypass a hold. To reproduce a historical result, use its original snapshot and matching application version. A version 1 review cannot be restored in version 2. Open the snapshot for a fresh review under the current rules.
- **Compare snapshot** compares the current proposal to a previously exported snapshot. For example, open [serial-split.json](../samples/erp/serial-split.json) then compare [earlier.json](../samples/erp/earlier.json). Serial 0099 stays on A, so job 42 has one late instead of two. A comparison carries no earlier advice.
- **Case sheet** saves a detached HTML record of the selected job and part. The principal example fits a single letter-sized page. Large reviews summarize additional rows and can paginate. Retain the full JSON for reconciliation.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The terminal cannot find Python or `app.py` | Check `python --version` and run from the source root. On Windows, try `py -3.14` in place of `python`. |
| The browser did not open | Keep the terminal running and visit the exact address it printed, including the port. Omit `--port` to let the OS pick a free one. |
| A JSON file gives a directory error | A source alone expects four CSV files in a folder. For JSON use `python app.py samples/bearings.json --explain` or `--serve`. |
| Leading zeros disappeared | Inspect the original UTF-8 file as text. Import ID columns as text before editing them in a spreadsheet. |
| A report has broken characters | Choose **Export** in the UI to avoid shell encoding conversions. CLI output is UTF-8. |
| A saved preview no longer opens | Match the input snapshot and policy version. Recalculate against the new source before considering the result. |

### Missing or stale evidence

For a repeated position, open the indicated logical records in the source export. Record 1 is the header. A quoted cell can span lines. Confirm the stable position with engineering and export again. An unknown child needs a defined part or assembly. A stale open line needs either corrected remaining supply or a receiving event. Missing approval, unresolved units or an ambiguous serial assignment require an explicit data decision.

An invalid preview preserves the last valid decision and the form. A changed or unreadable watched source hides the advice. Finish the export, then **Reload source**. A recoverable interrupted preview can be replayed only on the identical basis. If the browser or server closes, unsaved previews disappear. Reopen the source and restore a saved file. Export one version atomically where possible. Identical repeated reads cannot detect a multi-file export left in a stable but incomplete intermediate state.

Use the original planning process to resolve disagreement. No submitted evidence, review or model output grants purchasing or release authority.
