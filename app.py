"""Compatibility CLI for four local CSV exports."""

from prototype.review import review

from change_impact.cli import main


if __name__ == "__main__":
    raise SystemExit(main(engine=review))
