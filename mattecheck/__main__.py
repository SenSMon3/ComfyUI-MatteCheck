from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch

from .inspect import inspect_batch
from .io import load, save
from .policy import Policy
from .preview import overlay
from .select import NoMatch, best


def run(argv=None):
    parser = argparse.ArgumentParser(
        prog="mattecheck", description="Measure changes outside a mask"
    )
    parser.add_argument("reference", type=Path)
    parser.add_argument("mask", type=Path)
    parser.add_argument("edits", type=Path, nargs="+")
    parser.add_argument("--metric", choices=["rgb", "oklab"], default="rgb")
    parser.add_argument("--threshold", type=float, default=4)
    parser.add_argument(
        "--guard", type=int, default=0, help="exclude a ring outside the mask, in pixels"
    )
    parser.add_argument("--cutoff", type=float, default=0.5)
    parser.add_argument(
        "--allow", type=float, default=0, help="maximum percent of protected pixels changed"
    )
    parser.add_argument(
        "--require", type=float, default=1, help="minimum percent of edit area changed"
    )
    parser.add_argument("--max-blob", type=int, help="maximum connected spill in pixels")
    parser.add_argument("--rows", type=int, default=256)
    parser.add_argument("--output", type=Path, help="new folder for overlays and leak maps")
    parser.add_argument("--pick", action="store_true", help="pass if at least one edit passes")
    args = parser.parse_args(argv)
    policy = Policy(
        cutoff=args.cutoff,
        guard=args.guard,
        threshold=args.threshold,
        allowed_percent=args.allow,
        required_percent=args.require,
        metric=args.metric,
        max_blob=args.max_blob,
    )
    rows = args.rows
    origin = load(args.reference)
    mask = load(args.mask, mask=True)
    frames = [load(p) for p in args.edits]
    if any(f.shape != origin.shape for f in frames):
        raise ValueError("all image sizes must match")
    edits = torch.cat(frames)
    batch = inspect_batch(origin, edits, mask, policy, rows=rows)
    print(batch.json())
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "report.json").write_text(batch.json() + "\n", "utf-8")
        for i, bits in enumerate(batch.spill):
            save(args.output / f"spill-{i}.png", bits)
            save(args.output / f"check-{i}.png", overlay(edits[i], bits))
    if args.pick:
        try:
            winner = best(batch)
        except NoMatch:
            return 1
        if args.output:
            (args.output / "index.txt").write_text(str(winner) + "\n", "utf-8")
        print(f"selected index {winner}", file=sys.stderr)
        return 0
    return 0 if batch.passed else 1


def main(argv=None):
    try:
        return run(argv)
    except (ValueError, OSError) as exc:
        print(f"mattecheck: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
