"""Smoke-test an installed extension against a running local ComfyUI server."""

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def run(port, timeout):
    url = f"http://127.0.0.1:{port}/api"
    prompt = json.loads((Path(__file__).parent / "workflow_api.json").read_text("utf-8"))
    request = Request(
        url + "/prompt",
        data=json.dumps({"prompt": prompt}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        job = json.load(response)["prompt_id"]
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        with urlopen(url + "/history/" + job, timeout=10) as response:
            entry = json.load(response).get(job)
        if entry:
            if entry["status"]["status_str"] != "success":
                raise RuntimeError("execution failed, check the ComfyUI log")
            return entry["outputs"]
        time.sleep(0.4)
    raise TimeoutError("the submitted workflow has not finished yet")


def verify(outputs):
    current = json.loads(outputs["8"]["text"][0])
    if str(outputs["14"]["text"][0]) != "2" or [r["pass"] for r in current["items"]] != [
        False,
        False,
        True,
    ]:
        raise RuntimeError("unexpected batch decision")
    counts = [len(outputs[n]["images"]) for n in ("9", "11", "13")]
    if counts != [3, 1, 1] or current["items"][0]["leaked"] != 4610:
        raise RuntimeError("unexpected image or spill count")
    return current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8188)
    parser.add_argument("--timeout", type=float, default=90.0)
    args = parser.parse_args()
    outputs = run(args.port, args.timeout)
    print(json.dumps(verify(outputs), indent=2))
