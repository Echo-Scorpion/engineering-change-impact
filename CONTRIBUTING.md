# Contributing

A small example with a hand-calculated answer is the most useful way to report a planning discrepancy. Start with the closest [worked case](docs/guide.md#worked-reviews). Show the changed position, competing jobs, quantities and dates. Explain which piece should go to which job and why.

Use fictional data throughout. Keep exports, screenshots with real identifiers, contact details, credentials and local paths out of issues and pull requests. Use [private reporting](SECURITY.md) for security concerns. Follow the [community guidelines](CODE_OF_CONDUCT.md).

## Develop from a checkout

Use Python 3.13 or 3.14. No Python dependencies need installing. From the repository root run

```sh
python app.py examples/01-late-purchase
python -B tools/check.py
```

The [verification guide](docs/verification.md) covers focused tests, the optional browser setup and offline builds. Include the commands and outcomes in your pull request. Say which checks you left to CI.

- Preserve the [four-CSV contract](SPEC.md), the original engine and the distinct left and right occurrences. Keep parsing and report formatting separate from decision rules.
- Add an independent example and expected decision for new behavior. Check a neighboring case where the outcome must stay the same. A change in allocation semantics needs a new policy identifier and replay checks.
- Update the [API reference](docs/interchange.md) for public changes. For UI changes, check a narrow viewport, keyboard navigation and recovery from bad input.
- New paths are ignored by default to protect local data. Review and allow specific paths in `.gitignore`. If the offline kit needs them, update `tools/package.py` and its tests too. Inspect the staged diff and both archive manifests or file lists.

Submit changes you have the right to contribute under [Apache-2.0](LICENSE). Document third-party origins and preserve required notices.
