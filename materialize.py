"""Assemble a self-contained working copy from a reviewed two-file answer."""
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def make(kind, dest):
    source = ROOT / ("solution" if kind == "solution" else "trial/answer")
    if dest.exists() or dest.resolve().is_relative_to(ROOT / "starter"):
        raise ValueError("Choose a new directory outside starter")
    shutil.copytree(ROOT / "starter", dest, ignore=shutil.ignore_patterns("__pycache__"))
    for file in ("publisher.py", "test_regression.py"):
        shutil.copyfile(source / file, dest / file)
    print(f"ready: {kind}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("kind", choices=("solution", "trial"))
    cli.add_argument("dest", type=Path)
    args = cli.parse_args()
    make(args.kind, args.dest)
