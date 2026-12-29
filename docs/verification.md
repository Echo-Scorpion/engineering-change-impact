# Verification and packaging

## Repeat the checks

Use Python 3.13 or 3.14 from the source root. No Python packages or network access are required. The HTTP tests need a free loopback port. The package checks use temporary directories.

```sh
python -B tools/check.py
```

The runner executes these checks in series and stops on failure. Run a narrower command when isolating a problem.

| Command | Evidence |
| --- | --- |
| `python verify.py` | Checks packet structure, matching answers and duplicate keys. It does not run the application. |
| `python -m unittest discover -s prototype -v` | Exercises the original JSON engine, including its independent queue calculation. |
| `python verify.py --run python app.py` | Runs all seven CSV cases on fresh copies. Compares JSON types, values, array order and unchanged input bytes. |
| `python -m unittest discover -s tests -v` | Checks imports, scheduling, decisions, replay, reporting, local HTTP, synthetic controls and packaging. |
| `python tools/proof.py` | Extracts a fresh bundle, rebuilds it byte for byte and runs the executable with `-I -S` from an empty working directory. Includes the seven cases, pump import, competing receipts, stale evidence, serial scope, clearance, staffing and planning handoff. |

The [CI workflow](https://github.com/Echo-Scorpion/engineering-change-impact/actions/workflows/ci.yml) checks both Python versions on Ubuntu 24.04, compares the README example against the executable, and runs the Chromium suite once. It runs only for public repositories, on a push to `main`, a pull request or manual dispatch. It does not publish packages.

## Build the offline kit

```sh
python tools/package.py dist
python -I -S dist/change-impact.pyz examples/01-late-purchase
```

Use a fresh output directory after any edit. The builder refuses to replace different existing files. The second command should reproduce the [cart result](../expected/01-late-purchase.json). For a browser review append `--serve --open`. The executable still needs Python and a source packet.

- `change-impact.pyz` contains the runtime, web assets and license notices.
- `engineering-change-impact.zip` contains the executable, source, documentation, examples, tests and a `MANIFEST.json` of file digests.
- `SHA256SUMS.txt` identifies both artifacts. From `dist` run `sha256sum --check SHA256SUMS.txt` on Linux or compare `Get-FileHash change-impact.pyz, engineering-change-impact.zip` in PowerShell with the recorded digests.

The [builder](../tools/package.py) fixes timestamps, permissions and file order, and stores the original bytes uncompressed. Rebuilding identical inputs should produce identical files. Only explicitly listed paths are included. Inspect their contents too. The list cannot protect against a real export replacing a fictional fixture.

## Optional browser checks

Use Node.js 24 and npm from the project root. These commands download the locked test dependencies and the corresponding Chromium build. On Ubuntu, add `--with-deps` after `install` if the browser's OS libraries are missing and you can install them.

```sh
npm ci --ignore-scripts --no-audit --no-fund
node node_modules/playwright/cli.js install chromium
npm test
```

The [test](../tests/browser.cjs) starts a temporary local server and a single headless browser. Set `REVIEW_APP` to `dist/change-impact.pyz` to target the built executable. Set `CAPTURE_UI=1` to save fictional screenshots under `work/checks`, including the buyer view used in the README. Check existing captures first, as the test reuses those filenames.

Earlier Windows checks exercised the original engine and application with Python 3.13 and 3.14. Chromium checks covered the three roles, keyboard focus, stale responses, interrupted previews, a canceled comparison, saved reviews, narrow layouts, doubled text size, sampled contrast and the Letter case sheet. Other browsers and screen readers remain unverified. Consult the workflow for results on a particular revision.

## Synthetic control

Run `python -m unittest discover -s tests -p test_workload.py -v`. The [workload](../tests/test_workload.py) compares the public analyzer with a separate cumulative-supply calculation. Two held pieces remain excluded. Free stock ranges from 8 through 16, Wednesday receipts from 0 to 2 in steps of 2, Friday and Monday each from 0 to 4 in steps of 2. The hand-calculated three jobs need 8, 4 and 2 before the proposal and 10, 4 and 2 after it.

The control subtracts cumulative earlier demand from the supply usable by each date and clamps to the current job's need. For each late allocation, advance exactly its assigned quantity and preserve the remainder. Reverse job and receipt input order and require the same outcome.

| Check | Observed synthetic result |
| --- | --- |
| Original plans | 162 |
| Known shortage rows | 252 identified, 0 missed |
| New or worsened | 171, including 135 unchanged-revision rows |
| Fully sourced timing problems | 70 plans, 0 sourcing prompts |
| Individual moves | 216, representing 376 assigned pieces |
| Actual on-time gain | 268 pieces. 138 full gains, 15 partial, 63 none |
| Advance only the first late allocation | All 114 full intended gains, 68 plans still with late material |

**After one move.** For each of the 216 first moves, compare the best number of additional jobs restored by one more move. The control considers incoming quantities currently assigned late on an open line. The expanded choice also retests outstanding balances from the original assignments. The independent cumulative calculation checked 418 follow-up options, including 126 added by rechecking those assignments. In 57 of the 216 scenarios, drawn from 50 distinct starting plans, the expanded choice restored more jobs. That gave 59 additional job recoveries counted across the hypothetical runs. The remaining 159 scenarios tied. These are repeated variations on the same three jobs. They do not establish demand frequency, supplier feasibility or profitability.

The same test module checks all 4,900 ordered transitions between 70 four-piece allocations. Each piece can be on time, on one of three late dates or unassigned. A reference comparison of individual pieces checks how many late pieces advance or slip, including when the last delivery date stays the same. This control covers the timing comparison for fixed demand. It cannot validate manufacturing policy.

The [ERP cases](../samples/erp/) separate a one-cart serial release, protected stock, a cleared split and an inspection hold. The bearing and work-center cases independently test substitute, supplier, routing and finite-resource tradeoffs. No figures above measure human speed, supplier acceptance, operational accuracy or business savings.

## Interpretation

These controls exercise code against fictional cases. No human adoption, speed, warning accuracy or purchase-error rate has been established. A replay can confirm a calculation under the supplied policy. It cannot validate an export, confirm supplier availability, or authorize production. See the [model boundaries](../README.md#where-the-model-stops) and [data contract](interchange.md).
