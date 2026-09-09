import json
from base64 import b64decode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_embedded_evidence():
    page = (ROOT / "docs" / "index.html").read_text("utf-8")
    assert page.count("<!doctype html>") == 1
    payload = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    data = json.loads(payload)
    assert data["stats"] == json.loads((ROOT / "examples" / "report.json").read_bytes())
    for name in ("original", "spill", "clean", "mask"):
        png = b64decode(data["images"][name].split(",")[1], validate=True)
        assert png == (ROOT / "examples" / f"{name}.png").read_bytes()
