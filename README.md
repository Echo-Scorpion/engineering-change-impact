# Engineering Change Impact Analyzer

[![CI on main](https://github.com/Echo-Scorpion/engineering-change-impact/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Echo-Scorpion/engineering-change-impact/actions/workflows/ci.yml)

**Job 41 changes its right rail. Why does job 42 run short?**

Compare two bills of materials against the same stock and dated receipts. Engineers can trace the changed position, buyers can distinguish late pieces from missing supply, and planners can preview a fix across every submitted job. The analyzer runs locally and has no authority to place orders, edit inventory or release work.

## Run the cart example

Use **Python 3.13 or 3.14**. Clone or extract the source and open a terminal in its root. The application and build use only the Python standard library. No installation, account or ERP connection is required.

```sh
python app.py examples/01-late-purchase
```

The [four fictional CSVs](examples/01-late-purchase/) produce this single line of JSON, also available as a [formatted expected result](expected/01-late-purchase.json).

```json
{"status": "ok", "changes": [{"job": "41", "slots": ["right", "fastener"], "before": {"part": "CLIP", "qty": 4}, "after": {"part": "CLIP", "qty": 6}}], "risks": [{"job": "42", "part": "CLIP", "same_revision": true, "short_before": 0, "short_after": 2, "unsourced_before": 0, "unsourced_after": 0}], "late_lines": [{"job": "42", "part": "CLIP", "receipt": "PO-72/1", "qty": 2, "need": "2027-01-13", "usable": "2027-01-15"}]}
```

| Job | Original coverage | Proposed coverage | What changed |
| --- | --- | --- | --- |
| 41 · Tuesday | 8 of 8 | 10 of 10 | One extra clip on the right rail of each of two carts |
| 42 · Wednesday | 4 of 4 | 2 of 4 | Same revision, two clips now arrive Friday |

Of 14 physical clips, two are held. Job 41 takes ten of the twelve available clips. **The two missing on Wednesday are already on PO-72/1.** Ask whether they can clear receiving by January 13. Ordering two more would duplicate the supply in this plan. Compare [same-day delivery](examples/02-same-day/) with [only one piece on order](examples/04-partial-order/).

## Preview a change

```sh
python app.py examples/01-late-purchase --serve --open
```

On Windows you can also double-click [Review.cmd](Review.cmd). Keep the terminal open and stop the loopback server with Ctrl+C.

1. In **Buyer**, select job 42 and expand **Compare whole plan**. Choose **Preview earlier availability**. The model now covers 4 of 4 on Wednesday.
2. Check **Planner** for displaced demand and **Engineering** for the right-rail change. **Source records** shows the contributing rows. Choose **Discard scenario** to return to the proposal.
3. Try the [three-job example](samples/three-jobs/) with **Open files**. Select its four CSVs, then job 43. Advancing L2 to Thursday helps neither job because 42 claims the pieces first. Moving L1 to Wednesday as well restores both. [Check the counts](samples/three-jobs/expected.json).

![Buyer view for the fictional cart example. Job 42 has two clips on time, two late and none unsourced. The preview advances the two pieces on PO-72/1 from Friday to Wednesday.](docs/buyer.png)

## Work with your own fictional case

| Task | Reference |
| --- | --- |
| Prepare input and interpret a shortage | [CSV contract](SPEC.md) · [Original JSON example](prototype/carts.json) |
| Try a substitute, supplier quote or alternate route | [Worked reviews](docs/guide.md#worked-reviews) |
| Export a report, replay a scenario or compare two snapshots | [CLI and Python API](docs/interchange.md) |
| Resolve input errors, stale data or launch problems | [Troubleshooting](docs/guide.md#troubleshooting) |
| Run tests or build a single-file executable | [Verification and packaging](docs/verification.md) |

## Where the model stops

This is a **reference implementation** for small, trusted inputs. All examples and test data are synthetic. Adoption, human time savings, purchase-error rates and production accuracy are unverified.

Only submitted jobs compete for supply. The default allocation honors the earliest need even when that job claims a late receipt. Daily capacity cannot prove that people and equipment overlap within a shift. Suggestions cover a bounded set of changes. Confirm actual stock, inspection, supplier feasibility, kit readiness and authorization separately. Browser-selected files are frozen copies. Reopen them after an export changes.

## Project

See [Contributing](CONTRIBUTING.md), [community guidelines](CODE_OF_CONDUCT.md) and [private security reporting](SECURITY.md). Licensed under [Apache-2.0](LICENSE). See [NOTICE](NOTICE) and [provenance](THIRD_PARTY.md).
