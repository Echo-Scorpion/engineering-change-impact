# Build change review

**If engineering changes one job, which other job could run short?**

A small, read-only Python example for manufacturing planners. Compare two sets of job revisions against identical stock and dated supply. See the affected bill of materials (BOM) positions, the job that loses coverage and the purchase line a buyer could ask about. All records are fictional.

The standalone command produces text and JSON. For an interactive review or a printable case sheet, use the [main application](../README.md#preview-a-change).

## Try it in a minute

From the `prototype` directory run the following commands. The standalone engine requires Python 3.10 or newer. Use Python 3.13 or 3.14 for the complete application. The program uses only the standard library.

```sh
python review.py
python review.py --json
python -m unittest -v
```

On Windows, `py -3.13` can replace `python` if that is how you start Python. An optional first argument accepts a different input file, for example `python review.py alternate.json`. The default example is resolved next to the script.

## What happened on the shop floor?

Tuesday's job 41 makes two service carts. Wednesday's job 42 makes one. Each cart originally uses two clips on each rail. Of 14 clips in the building, two are on hold. The remaining 12 cover all three carts.

Engineering proposes revision B for job 41 only. The right rail now needs three clips per cart. Two additional clips go to job 41. Job 42 still calls for four, but only two are available in time. Purchase order PO-72, line 1, already covers the balance on Friday.

| Plan | Job 41 on time | Job 42 on time | Job 42 late | Job 42 unsourced |
| --- | ---: | ---: | ---: | ---: |
| Original | 8 of 8 | 4 of 4 | 0 | 0 |
| Proposed | 10 of 10 | 2 of 4 | 2 | 0 |

**Decision for review** — Ask whether two units can be ready for use on Wednesday. If a pull-in is impossible, ask planning to check sequencing or an alternate source. The program has no purchasing, inventory or release authority.

In the shortfall summary, **short** counts units unavailable by the need date. **Unsourced** is the subset with no supply at all. The first line for job 42 shows a two-unit shortfall and zero unsourced units. Compare both plans to distinguish a new risk from one that was already present.

### Try three counterexamples

Change one thing at a time in a copy of [carts.json](carts.json).

| Change | What should happen |
| --- | --- |
| Set the receipt's `usable` date to `2027-01-13`. | Both jobs are covered on time. |
| Keep Friday and set the receipt's `qty` to 1. | One clip is late and one needs a source. |
| Set job 41's `after` to `CART-C`. | Left and right requirements both change. Their deltas cancel, so purchasing totals stay the same. Engineering still has two changed positions to review. |

## Data and policy

- **Stock** lists every purchased part and its nonnegative whole counts for `on_hand` and `held`. An unknown quantity must be resolved before use. There is one shared pool per part. Only currently usable stock, less holds, enters the pool.
- **Assemblies** map a revision ID to stable occurrence names. Each entry is `[child ID, count per parent]`. Repeated children in different positions remain distinct. The example assumes every subassembly is built for the job. The comparison reports changes to leaf identity or quantity at each slot path. A revision rename with identical leaves and paths produces no leaf change.
- **Jobs** specify the original and proposed assembly ID, whole build quantity and calendar day material is needed. Both plans use the same job list. Revisions are explicit choices. The script never infers whether an engineering change applies to a serial number.
- **Receipts** list remaining open supply with a unique line or split ID and the first day units can be used. Exclude receipts already in stock. Same-day supply counts as on time. A missing date is an input error.
- **Allocation** starts fresh for each plan. Earlier needs come first, then job ID in character order. Use free stock first, followed by open supply in usable-date and receipt-ID order. Even a late supply line is claimed by the earliest unmet need. This is one visible policy choice. A shop protecting customer reservations or maximizing on-time jobs could choose a different rule.
- **Evidence** in `--json` includes quantities and assigned receipts. A null receipt and date indicate stock already available. For every job and part, on-time, late and unsourced units must add up to total demand. An absent path is distinct from a present part.
- **Limits** include 32 levels and 20,000 leaf paths per plan. Use small, trusted, synthetic inputs. An assembled node must have at least one child. Unrecognized fields, duplicate keys, duplicate job or receipt IDs, invalid dates, missing references, negative or fractional quantities, and cycles fail validation.

## What the tests establish

[The tests](test_review.py) cover the 12 example combinations, held stock, split receipts, ties, replacement parts and invalid input. A separate check assigns individual clips in a queue across 1,024 combinations of free stock and incoming supply for the fixed two-job example. The exercise checks a stated policy on bounded inputs. It does not estimate shop savings or validate a production ERP.

## Where the prototype stops

Use whole pieces of one known stock unit per part. There is no conversion between units, on-hand subassembly consumption, capacity analysis, supplier confirmation, scrap factor, lot eligibility, reservation logic, work-in-progress accounting or live integration. Availability of a component alone cannot establish that a job is ready for release.

The [CSV adapter](../SPEC.md) and [extended model](../docs/interchange.md) reuse this engine. The prototype and its fictional data are covered by the [project license](../LICENSE).
