"""Render the checked-in example, using only the Python standard library."""

import argparse
import json
from base64 import b64encode
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sample():
    report = json.loads((ROOT / "report.json").read_bytes())
    if report["format"] != "mattecheck/1" or len(report["items"]) != 3:
        raise ValueError("expected the three-item sample report")
    images = {}
    for name in ["original", "clean", "spill", "mask"]:
        images[name] = "data:image/png;base64," + b64encode(
            (ROOT / (name + ".png")).read_bytes()
        ).decode("ascii")
    return json.dumps({"stats": report, "images": images}, separators=(",", ":")).replace(
        "<", r"\u003c"
    )


def render():
    return (ROOT / "scene.html").read_text("utf8").replace("%%SAMPLE%%", sample())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with parser.parse_args().output.open("x", encoding="utf8", newline="\n") as f:
        f.write(render())
