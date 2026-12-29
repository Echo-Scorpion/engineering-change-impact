# Input, decision and handoff reference

Use small fictional exports. Everything in this interface is a proposal. A deployment or integration with a live system is out of scope.

## Supported documents

| Entry point | Input | Result |
| --- | --- | --- |
| `python app.py DIRECTORY` | Exactly the four named CSV files under [SPEC.md](../SPEC.md) | The original `status`, `changes`, `risks` and `late_lines` contract, including the two specified invalid-input results |
| `--snapshot` | Four CSVs, the [original plan](../prototype/carts.json), a snapshot or equipment export | `change-impact.snapshot/1`, with validated plan and identities |
| `--explain` | Same sources | `change-impact.review/2` |
| `--scenario FILE` | A source plus `change-impact.scenario/1` | Replayed review |
| `--check FILE` | A source plus `change-impact.review/2` | Exact recomputed review or a hold |
| `--compare EARLIER` | Two independent inputs, later one first on the command line | `change-impact.comparison/2` with changed sections and coverage. No carried-forward advice |
| `--report [--job ID] [--part PART]` | A source, optionally with `--check` or `--scenario` | Escaped static HTML for the selected row |
| `--planning` | A source with operations, optionally with a scenario or review | `change-impact.planning/1` with resource bounds and material evidence |
| `--serve [--open] [--port NUMBER]` | One local input, or open a frozen copy from the browser | Loopback UI. The port is assigned automatically by default |

Options follow the source. `python -m change_impact` exposes the same command. Diagnostics go to stderr. The rich modes return nonzero with no partial decision if evidence is invalid or stale. The fixed CSV interface alone reports the two agreed business findings on stdout with exit 0.

Use UTF-8 text, exact case-sensitive identifiers, integer counts of stock pieces and dates `YYYY-MM-DD`. Leading zeros matter. Label contents must be printable without leading or trailing whitespace. The importer rejects duplicate keys, fractional quantities, booleans in counts, cycles, undefined references, missing fields and unrecognized policy switches. A comma or slash inside an ID stays part of that ID. Use structured arrays of slots to identify a path. Never reconstruct one by splitting a printed label.

### CLI examples

```sh
python app.py samples/bearings.json --explain
python app.py samples/erp/serial-split.json --compare samples/erp/earlier.json
python app.py examples/01-late-purchase --report --job 42
```

The first command shows the bearing requirements and proposed alternatives. The second shows how one retained serial reduces job 42's shortage by one. The third writes a complete HTML case sheet to standard output. To save it in a UTF-8 shell, append `> job-42.html` with a fresh filename. The browser also offers **Export**.

## Public Python API

Run this from the source folder. The original projection is separate from the richer evaluation.

```python
from change_impact import analyze, load_snapshot, preview, restore, scenario

source = load_snapshot("samples/three-jobs")
base = analyze(source)
move = {"type": "move", "line": "L2", "qty": 2, "usable": "2027-01-14"}
first = preview(source, base["basis"], [move])
assert first["effect"]["remaining_jobs"] == ["42", "43"]
second = {"type": "move", "line": "L1", "qty": 2, "usable": "2027-01-13"}
joint = preview(source, base["basis"], [move, second])
assert joint["effect"]["restored_jobs"] == ["42", "43"]
assert restore(source, scenario(joint)) == joint
assert restore(source, joint) == joint
assert preview(source, base["basis"], []) == base
```

`Snapshot(document)` freezes the input. `source.document` returns a detached copy. `analyze` and `preview` return ordinary dictionaries. Mutating a dictionary cannot edit the source. Reopen a monitored path and compare its basis before relying on a long-running result. `restore` always recomputes. A scenario supplies a list of changes. A saved review must reproduce the entire canonical JSON output, including exact types and arrays. `StaleReview` is a `ValueError`. A different input invalidates the previous scenario even if its visible label is unchanged.

`compare(previous, current)` evaluates proposals under the current calculation rules. Earlier and current dates are enforced when both are present. The earlier capture and its actual receipt events cannot fall after an explicit current capture, even on the same day. Without a current capture minute, same-day order comes from the caller. Different plants cannot be compared as one inventory pool. To establish cause, inspect the changed requirements and replay the affected allocations.

## Snapshot identity

A snapshot requires `schema` set to `change-impact.snapshot/1` and `plan` shaped like [carts.json](../prototype/carts.json). Optional `mapping` names a reviewed adapter version, `sources` maps input labels to lowercase 64-digit SHA-256 identities, `records` carries the logical CSV row numbers and `context` carries explicit policy evidence. Original CSV and equipment imports compute their own byte identities. Snapshot files use canonical document content so reformatting the wrapper does not invalidate a replay. Source identifiers embedded by third-party adapters are declarations. Keep the original export alongside the snapshot to audit them.

The basis covers canonical UTF-8 JSON with sorted keys, no extra whitespace, and the `whole-pieces/2` policy identifier. The exact preimage is the policy bytes, one zero byte and the canonical snapshot. `scenario_id` covers the basis and ordered actions. These hashes identify inputs and detect differences. They grant no identity, authorization or authenticity guarantee. Any change to semantics requires a new policy identifier. New shapes require versioned schema names. Reject unknown versions.

**Earlier builds.** This policy checks each assigned quantity for delays, accounts for inspection time used by preceding quotes and verifies route approval on the operation date. Saved `change-impact.review/1` decisions and scenarios bound to `whole-pieces/1` must stay historical. Keep the original application for an exact historical replay. To assess the same source now, open its snapshot and review each candidate anew. The four-file CSV comparison, snapshot, scenario and planning request formats retain their existing shapes.

CSV logical record 1 is the header. `records.assemblies[parent][slot]` identifies a component record. `records.jobs[job]`, `records.stock[part]` and `records.receipts[line]` identify the other source records. Nested JSON has native keys instead of invented row numbers. The full `requirements` arrays preserve occurrences even on unchanged jobs, including each multiplier, revision, split quantity and substitution approval. `traces` aligns with `changes`. Zero-based `drivers[].changes` indexes identify net engineering demand changes up to the affected job in allocation order. A hypothetical substitute changes demand in the replay but leaves the original revision delta intact. Inspect the allocation rows and reservations before attributing a shortfall.

## Independent adapter

The [pump export](../samples/pump.json) is a fictional `equipment.export/1` document, independent of the CSV layout. It exercises the `equipment/1` adapter.

| Source | Plan mapping |
| --- | --- |
| `inventory[].item, count, blocked` | Stock part, on-hand and held |
| `recipes[].revision` plus `components[].position, component, per_parent` | Parent revision and a unique slot mapped to child and per-parent count |
| `work[].number, kit_day, count, from, to` | Job ID, need, quantity, previous and proposed revisions |
| `supply[].reference, item, balance, available` | Open line ID, part, remaining pieces, first usable day |
| `context` | Explicit policy and evidence as below |

Do not infer stable occurrence identity from a row number, hierarchy depth or child part. Two slots can share the same child. A missing position must be resolved from a reviewed source mapping. Neither a release, cleared receipt, unit conversion nor plant identity follows from a matching name.

## Optional planning context

A nonempty `context` requires `plant` and `as_of`. Optional `configuration` identifies the exact accepted configuration in this snapshot. Optional `captured_at` includes the local minute on the same day. A working observation time cannot precede a known arrival or clearance. Without a minute the model starts at local midnight and advances to the latest actual event in the packet.

- **Applicability.** Without `effectivity`, the supplied jobs specify revisions directly and no approval is inferred. Otherwise each changed job needs exactly one assignment with `job, revision, release, plant, approved, start, effective_on`. Optional `until` is exclusive. The rule can require a matching `configuration`. Supply exactly one scope. Use unique, fixed-width decimal `serials`, one per unit, with inclusive `serial_from` and `serial_through`. Or use `lot_units` mapping lot IDs to positive counts totaling the job quantity and `lots` listing eligible lot IDs. Use `"all_units": true` only for an explicitly unrestricted assignment. Missing or mixed scope blocks the review. Outside scope, the previous revision remains. A split expands both segments. Check [the serial example](../samples/erp/serial-split.json).
- **Reservations.** Each `reservations` record has `job, part, qty`. Protect unheld physical stock first. Do not count a protected piece in `held` as well. Unused reserved pieces stay protected. Explicitly cleared arrivals retain their dates and do not fund an undated protected reservation. Remaining demand is allocated by earliest need then exact job ID, from free stock and then receipts by usable day and line ID. A late allocation stays with the earlier claim.
- **Receiving.** `plan.receipts` includes only open balances. `orders` adds order evidence with `id, part, qty, arrivals` and optional `cancelled`. A row with no open remainder must not appear as a receipt. Use `stock_includes_arrivals: true` only when arrivals are already in physical stock and pending pieces are included in holds. Ordered minus canceled minus arrived must equal open. Each arrival has a unique `id, qty, arrived` and optional `cleared`. Local timestamps use `YYYY-MM-DDTHH:MM`. A recorded clearance is confirmed supply counted once. Pending receipts need a calendar. A forecast that passed without confirmation blocks planning. See [inspection](../samples/erp/inspection.json) and [cleared](../samples/erp/cleared.json).
- **Working time.** A `calendar` includes `id, weekdays` (Monday 1 through Sunday 7), `start, cutoff, end` as `HH:MM`, `inspection_minutes` per receipt, `closed` and `inspection_closed` date arrays. Receiving ends at the exclusive cutoff. One inspector works through staffed minutes, carrying unfinished work to the next working day. Physical arrivals take priority by arrival and ID. Proposed appointments follow in scenario order within their type. The date-only move tests the earliest feasible inspection bound. A separate check assumes every outstanding receipt, split and selected quote could arrive at the observation time. It assigns remaining inspection minutes in order of usable date and line ID after the pending queue. If even this optimistic schedule misses a stated usable day, review stops. This bound cannot certify a specific arrival or clearance. No overnight shift or time-zone conversion is inferred.

- **Substitutes.** Each `substitutes` entry has `id, job, revision, slots, part, alternative, replace, with, plant, approved, start` and optional `until, cost_minor`. Check applicability at the job need date for the exact proposed revision and full slot path. Only whole approved replacement groups are permitted. Incremental cost is per group. A changed demand never creates alternate stock. A split applies only to its adopted occurrences.
- **Quotes.** A `conversions` record binds `part, unit, pieces`. Never infer a factor from the unit name. Each `offers` row has `id, supplier, part, unit, minimum, multiple, max_packs, price_minor, approved, plant, start, arrival, lead_days`. Optional `until` is exclusive and `reliability_bp` is an informational observation in basis points. Check approval on the as-of day, calendar-day lead time, pack minimum and multiple, quoted capacity and estimated inspection. An order request is capped by the actual unsourced balance. Record rounded pieces and any excess separately.
- **Production.** Model up to one operation per job. Each `resources` row has an `id` and a `days` dictionary from date to available minutes, at most 1440 per resource-day. A missing day has no capacity. Each `operations` row has `job, resource, minutes, due`. Optional `also` lists other simultaneous resource requirements with `resource, minutes`. A slot must fit them all on the same day. The model cannot verify intra-day overlap. Optional `handoff` requires `checked, day, revision` and must agree with confirmed material. Where a configuration is named, include the same `configuration` on the kit and the context. A missing match or any hypothetical change requires rechecking. An alternate `routes` entry adds `id, job, revision, plant, approved, start` and optional `until, cost_minor` to resource requirements. The approval must cover both the material need day and the operation day, including an externally supplied date. See [the bench example](../samples/erp/work-center.json).
- **Costs.** A `currency` is required for any cost. Examples use USD with 100 minor units per displayed unit. Use one currency and the same scale throughout. The browser uses two fractional digits. Avoid currencies with a different scale. `delay_cost_minor` is the modeled one-time cost of missing the operation due day. Net benefit subtracts known incremental cost from the signed delay cost avoided. Where slots, relevant costs or prices are unavailable, use the unpriced result. No exchange rates, penalties per hour or residual inventory value are invented.

## What-if actions

Every `change-impact.scenario/1` contains `basis` from the review and an `actions` array. No entry amends an order. Select up to 100 changes. Replay always begins from the captured source. A proposal can be abandoned by sending an empty array.

| Type | Inputs | Check |
| --- | --- | --- |
| `move` | `line, qty`, one of `usable` or `arrival`, optional `premium_minor` | Earlier availability, remaining line balance, date and calendar feasibility. Preserve any remainder. The premium is total for that move. |
| `substitute` | `approval, qty` | Count original pieces within the approved occurrence. Apply the directional ratio. |
| `source` | `offer, qty` | Request net stock pieces only. Reconcile pack size, pricing, supplier limit and post-receipt time. |
| `sequence` | `order` | Every job ID exactly once. Changes proposed allocation and task priority. Holds and reservations remain. |
| `route` | `route` | One approved alternate per job under the actual build scope. |
| `slots` | `provider, days` | Exactly one day per operation. All material and resource constraints are independently rechecked. |

Group order is deterministic. Select priority and effective demand, reconcile arrivals, move open lines, substitute components, calculate remaining supply, apply offers in input order with a replay after each, and finally allocate production resources. Reordering unrelated action types cannot authorize a duplicate buy.

Selected offers take inspection time in scenario order. Each unselected quote is evaluated as the next possible receipt after those bookings. Alternative quotes compete for the same time until selected. The preview recomputes their usable dates.

Automatic reviews try the late allocation at its own need date, preceding approved occurrences that can free the same part, applicable quotes for genuinely unsourced units, and alternate routes. They rank feasible recoveries before incomplete or displaced ones. The estimated gain is the reduction in shortfall for the target row. Check the full effects, especially for different parts. `effect.differences` includes quantity, confirmation and timing changes. `losses` and `later_slots` expose shifted harm. `exposure` includes balances left idle within this workload only. The tool cannot establish that unused stock is obsolete.

For each job and part, `delayed_supply` in a difference lists the `qty`, `from` and `to` days for already-late pieces pushed further back. Its counterpart `earlier_supply` shows pieces that advance but remain late. Pieces are matched in availability order across the two plans, with on-time pieces grouped first. If one of two receipts slips from Wednesday to Friday while the last was always Friday, that one-piece delay is visible. An additional late source for a previously unassigned piece does not push back the original receipt. A loss of on-time coverage or of a source has its own warning.

Open **Compare whole plan** to inspect the consequences before applying a preview. Each replayed candidate includes `effect.stock_changes` with before and after balances, `production_limits` with outstanding operation constraints and `unmodeled_jobs` for changed coverage without an operation. Material recovery alone cannot confirm a build date. The saved review also records a total effect relative to the original proposal.

After a change, an outstanding line can shift to another job. For a remaining shortage, the analyzer also retests the open balance of its originally late lines. Each trial is bounded by the original assignment, the current shortage and the remaining open quantity. An identical line, date and quantity for the same requirement is tested once. A tested move's `also_for` lists other jobs with a positive on-time gain on that part when no modeled work loses coverage or a slot. The option appears on those rows even when the original job still needs more. Check `effect.restored_jobs` for jobs that recover fully. An option’s `effect` compares with the **current** preview, while the overall review compares with the **original** proposal. The line in a candidate can differ from the one now assigned to that job.

This is a bounded suggestion list. The output gives `evaluated_options` and `omitted_options` under `evidence`. The automatic pass tests up to 64 candidates, fewer for large plans. Explicit scenarios remain available. The inherited engine allows 32 levels and 20,000 leaf paths per plan. Rich source files are limited to 16 MiB each. A browser import has a 16 MiB total limit. Use the CLI when counts exceed exact browser integer representation.

The `combinations` array tests up to 12 distinct pairs from the ranked individual actions. A pair must restore a strict superset of each member's recovered jobs or production due dates, with no modeled coverage losses or later production slots. A safe single action that covers the whole recovery suppresses a redundant pair. `evaluated_pairs` and `omitted_pairs` show the search boundary. This pass considers one action order per pair. It does not optimize all possible dates, orders or costs.

## Optional planning and ERP adapters

`planning_request(snapshot, snapshot.basis, actions)` exports daily capacity, material bounds, priorities, alternate routes and a versioned basis. An independent solver can return a scenario including its proposed dates. For example, a planner can combine a material move with an approved route and submit a candidate day.

```python
from change_impact import load_snapshot, planning_request, restore

source = load_snapshot("samples/erp/work-center.json")
moves = [
    {"type": "move", "line": "PO-72/1", "qty": 2, "usable": "2027-01-13",
     "premium_minor": 1000},
    {"type": "route", "route": "Cover-1"},
]
request = planning_request(source, source.basis, moves)
candidate = {
    "schema": "change-impact.scenario/1",
    "basis": request["basis"],
    "actions": request["scenario"] + [
        {"type": "slots", "provider": "Offline planner", "days": {"42": "2027-01-13"}}
    ],
}
assert restore(source, candidate)["effect"]["net_avoided_minor"] == 8500
```

A separate ERP can exchange this snapshot, scenario and review by file. Its adapter owns source reconciliation, release/configuration identity, source clock, units and approval records. The analyzer owns explanation, deterministic replay and explicit uncertainty. Only the ERP owner can approve release, spending and allocation. No external application, planning library, solver service or peer project is called by this tool.

To add an adapter, normalize to the unchanged `plan` structure, capture the source identities and supply a new mapping name. Validate at the boundary and add a fictional expected decision. Extend the policy identifier and conformance cases if allocation changes. Keep company-specific mappings outside the package. Do not infer physical cut yield, manufacturing lead time, subassembly inventory, scrap, substitutes or permission from an incomplete export.
