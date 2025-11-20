"""Smoke-test an installed extension against a running local ComfyUI server."""

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def run(port, timeout):
    url = f"http://127.0.0.1:{port}"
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8188)
    parser.add_argument("--timeout", type=float, default=90.0)
    args = parser.parse_args()
    outputs = run(args.port, args.timeout)
    print(outputs["8"]["text"][0])
