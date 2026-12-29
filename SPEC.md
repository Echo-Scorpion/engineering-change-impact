# Four-CSV comparison contract

**Question.** Which order loses material coverage when a different order changes revision? The [original engine](prototype/review.py) compares two plans in one JSON document. The adapter reads four CSV files and returns the changes, risks and late purchase lines. This contract applies to a directory passed without any review options. See the [extended interface](docs/interchange.md) for other inputs.

## Inputs

Each directory under [examples](examples/) has four comma-separated UTF-8 files. Use a real CSV reader. Require the named headers. Keep IDs as exact text, including leading zeros, commas inside quotes and case. The header is logical record 1. Assign record numbers before any sorting. One quoted record can span physical lines.

| File | Meaning | Adapter responsibility |
| --- | --- | --- |
| `stock.csv` | Purchased part, physical `on_hand`, unavailable `held` | Key by `part` and parse nonnegative whole counts. Held cannot exceed on hand. |
| `assemblies.csv` | One occurrence at `parent` + `slot` with a `child` and positive `qty` per parent | Build the nested slot map. A child can be stock or a defined assembly, including one listed later. Distinct slots can reference the same child. |
| `jobs.csv` | `job_id`, material need day, positive cart count and `before` / `after` assembly IDs | Rename `job_id` to `id`. Keep both explicit revisions and the ISO calendar day. |
| `receipts.csv` | Open supply `line_id`, `part`, positive `qty` and first `usable` day | Rename `line_id` to `id`. A header-only file means no open supply. Never include units already in stock. |

Create the structure shown in [prototype/carts.json](prototype/carts.json). Collect parent IDs before checking child references. Preserve both record locations on a repeated slot. Never silently keep the last row. Call `review(plan)` once with both plans. In a root-level Python module use `from prototype.review import review`.

## Decision rule

Only purchased leaf components consume stock. A slot's demand equals the product of counts along its path times the job quantity. Start both plans with the same available stock and outstanding lines. Allocate to the earliest job need first, then lexicographic job ID. Consume unheld stock followed by purchase lines ordered by usable day and line ID. A same-day receipt counts as ready. A late line still belongs to the earliest unmet need. This deliberately limits the experiment to one visible policy.

**Short** means missing at the need date. **Unsourced** is the part of that shortfall with no assigned future receipt. Adding these two quantities would double count. A change in assembly position still matters if two deltas cancel in the total.

## Required result

- For valid input return `status = ok`, the engine's `changes` and `risks` arrays without alteration, and `late_lines`. Keep every risk in either plan so resolved and pre-existing risks remain visible. Preserve the engine's order.
- For each delayed allocation in the proposed plan, in plan and allocation order, emit `job`, `part`, `receipt`, `qty`, `need` and `usable`. Keep an unsourced need out of the receipt list.
- The two input-error fixtures return `status = invalid`, the supplied machine-readable `code`, `file` and ascending `records`. Repeated parent/slot uses `duplicate_slot` with both affected records. An undefined child uses `unknown_child` with the referring record. Report these before constructing a lossy dictionary.
- For additional malformed inputs provide a useful error, preserve the input and never publish a partial recommendation. The engine also checks cycles, depth, expansion, field names and identifiers.

## Check by hand

Job 41 makes two carts. Changing only its right rail from two clips to three takes total demand from 8 to 10. Of 14 physical clips, 2 are held, leaving job 42 only 2 of its required 4 on Wednesday. The Friday line covers the other 2. Review a pull-in with the buyer. A delivery on Wednesday clears the timing risk. A Friday shipment of 1 leaves 1 late and 1 unsourced.

Revision C moves a clip from left to right on each cart. Two paths change while total coverage stays constant. The last example also exercises a quoted comma and job IDs beginning with zero.

## Implementation boundary

Keep parsing, the existing planning function, and report projection separate. For this interface use one whole stock unit per part and explicit job revisions. Releases, substitutions, customer priority, on-hand subassemblies, lot restrictions, capacity, promised ship dates and purchasing authority are separate concerns. A reviewer should be able to point to the exact purchase line without changing it.

## Command-line contract and verification

Read the single directory argument in [the cart example](README.md#run-the-cart-example). It may be an absolute path containing spaces. Use only the files in that directory. Preserve the inputs. The directory name has no domain meaning. Emit exactly one UTF-8 JSON object on stdout. Send human diagnostics to stderr. Expected business findings and documented invalid packets produce their specified JSON with exit code zero. Unknown file, shape or runtime failures outside this profile should return a nonzero exit and a useful diagnostic.

`python verify.py` checks readability, including paired files, CSV shape and duplicate JSON keys. `python verify.py --run python app.py` runs the implementation separately on fresh copies of all 7 input sets. Object key order is immaterial. Field presence, values, JSON types and array order must agree. The harness checks input preservation. The 30-second per-example allowance applies only to this tiny acceptance suite.

Additional acceptance checks — Change only the receipt day from Wednesday to Thursday and verify that job 42 has two late units and zero unsourced units. Also test a repeated child in two different slots.

The [examples](examples/) and [expected answers](expected/) cover selected cases. They do not establish full correctness or business approval. Document the assumptions behind any extension.
