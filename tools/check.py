"""Serial local checks designed to run under each supported Python interpreter."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--browser",
        action="store_true",
        help="also run the installed Playwright harness",
    )
    args = parser.parse_args()
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHON": sys.executable,
    }
    for name in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(name, None)
    commands = [
        ["verify.py"],
        ["-m", "unittest", "discover", "-s", "prototype", "-v"],
        ["verify.py", "--run", sys.executable, "-B", "-S", "app.py"],
        ["-m", "unittest", "discover", "-s", "tests", "-v"],
        ["tools/proof.py"],
    ]
    print(f"Python {sys.version.split()[0]} · local checks", flush=True)
    for command in commands:
        print(
            "> python",
            " ".join("python" if s == sys.executable else s for s in command),
            flush=True,
        )
        subprocess.run(
            [sys.executable, "-B", "-S", *command], check=True, env=env, cwd=ROOT
        )
    if args.browser:
        subprocess.run(["node", "tests/browser.cjs"], check=True, env=env, cwd=ROOT)
    print("All selected checks passed.")


if __name__ == "__main__":
    main()
