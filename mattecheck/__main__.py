from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch

from .inspect import inspect_batch
from .io import load
from .policy import Policy


def run(argv=None):
    parser = argparse.ArgumentParser(
        prog="mattecheck", description="Measure changes outside a mask"
    )
    parser.add_argument("reference", type=Path)
    parser.add_argument("mask", type=Path)
    parser.add_argument("edits", type=Path, nargs="+")
    args = parser.parse_args(argv)
    policy = Policy()
    rows = 256
    origin = load(args.reference)
    mask = load(args.mask, mask=True)
    frames = [load(p) for p in args.edits]
    if any(f.shape != origin.shape for f in frames):
        raise ValueError("all image sizes must match")
    edits = torch.cat(frames)
    batch = inspect_batch(origin, edits, mask, policy, rows=rows)
    print(batch.json())
    return 0 if batch.passed else 1


def main(argv=None):
    try:
        return run(argv)
    except (ValueError, OSError) as exc:
        print(f"mattecheck: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
