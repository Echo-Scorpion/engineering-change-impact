# Provenance and third-party software

The Python engine, CSV and JSON adapters, HTML reports, web interface, inline icon paths, rail mark, documentation and tests are part of Engineering Change Impact Analyzer. The [Apache License 2.0](LICENSE) and [notice](NOTICE) accompany both offline archives. The [license text](https://www.apache.org/licenses/LICENSE-2.0.txt) is the unmodified Apache Software Foundation template.

The cart, pump and bearing cases were written for this project. All jobs, plants, costs, supplier names, part numbers and dates are synthetic. No factory export or de-identified customer record was used. The buyer screenshot shows the running UI with the first four-CSV example, captured by the project's browser test using a temporary folder named `cart sample`. It contains no desktop or browser chrome.

## Tools obtained separately

| Tool | Role and upstream terms |
| --- | --- |
| [CPython](https://docs.python.org/3/license.html) | Interpreter and standard library supplied by the user. The executable archive contains Python source. |
| [Node.js](https://github.com/nodejs/node/blob/main/LICENSE) and [npm](https://github.com/npm/cli/blob/latest/LICENSE) | Optional browser-test runtime and package manager. |
| [Playwright and playwright-core](https://github.com/microsoft/playwright/blob/main/LICENSE) | Apache-2.0 browser automation packages pinned by the npm lockfile. |
| [Chromium](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) | Browser installed separately by Playwright for UI checks. Its component notices ship with the browser. |
| [checkout](https://github.com/actions/checkout), [setup-python](https://github.com/actions/setup-python) and [setup-node](https://github.com/actions/setup-node) | Official GitHub Actions used by CI, pinned to specific commits. |

The archives contain no vendored interpreter, npm packages, browser binaries, fonts, action implementations or external data sets. The UI uses local scripts, styles and system fonts.
