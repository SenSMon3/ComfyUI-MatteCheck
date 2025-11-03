import json
from pathlib import Path


def test_fixture_wires():
    root = Path(__file__).resolve().parents[1] / "examples"
    prompt = json.loads((root / "workflow_api.json").read_text("utf-8"))
    for node_id, node in prompt.items():
        for key, value in node["inputs"].items():
            if isinstance(value, list):
                other, port = value
                assert int(other) < int(node_id) and other in prompt and port >= 0
            elif key == "image":
                assert (root / Path(value).name).is_file()
    assert prompt["2"]["inputs"]["channel"] == "red"
