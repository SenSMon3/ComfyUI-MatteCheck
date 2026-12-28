"""Exercise an actual three-image order through the loopback HTTP interface."""

import hashlib
import io
import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from proofroom.web import create_app


def embedded(page, element):
    match = re.search(rf'<script [^>]*id="{element}"[^>]*>(.*?)</script>', page, re.S)
    return json.loads(match.group(1))


class OrderFlow(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.start()

    def start(self):
        app = create_app(self.directory)
        app.testing = True
        self.client = app.test_client()
        self.store = app.extensions["store"]

    def post(self, path, body=None, status=200, error=None):
        with self.client.post(path, json=body or {}, headers={"X-Proofroom": "1"}) as r:
            self.assertEqual(r.status_code, status, (path, r.data[:200]))
            if error:
                self.assertEqual(r.json["error"], error)
            return r.json

    def read(self, path, mime):
        with self.client.get(path) as r:
            self.assertEqual(r.status_code, 200, path)
            self.assertEqual(r.mimetype, mime)
            if mime in ("text/html", "application/zip"):
                self.assertIn("attachment", r.headers["Content-Disposition"])
            return r.data

    def project(self):
        return json.loads(self.read(self.url, "application/json"))

    def create(self, size):
        form = {
            "data": json.dumps(
                {
                    "title": "ORBE · Spring collection",
                    "client": "Orbe Studio",
                    "brief": "Keep the bottle and wordmark intact.",
                    "side": 800,
                    "style": "mix",
                }
            ),
            "files": [
                (io.BytesIO(self.original), f"ORBE-{i:02}.png")
                for i in range(1, size + 1)
            ],
        }
        with self.client.post(
            "/api/projects", data=form, headers={"X-Proofroom": "1"}
        ) as r:
            # Werkzeug's test builder spools the multipart request to a temporary file.
            r.request.input_stream.close()
            self.assertEqual(r.status_code, 201, r.data[:160])
            return "/api/projects/" + r.json["id"]

    def download_review(self):
        token = self.post(self.url + "/review")["id"]
        self.assertEqual(self.post(self.url + "/review")["id"], token)
        path = self.url + "/review/" + token
        page = self.read(path, "text/html").decode()
        packet = embedded(page, "packet")
        self.assertEqual(packet["round_id"], token)
        self.assertEqual(packet["project_id"], self.project()["id"])
        self.assertTrue(
            all(
                i["preview"].startswith("data:image/jpeg;base64,")
                for i in packet["items"]
            )
        )
        return page, packet

    def decisions(self, page, packet, first):
        rows = []
        for i, item in enumerate(packet["items"]):
            returned = first and i == 1
            rows.append(
                {
                    "id": item["id"],
                    "version": item["version"],
                    "decision": "changes" if returned else "approved",
                    "note": "Switch to a warm background" if returned else "",
                    "x": 0.7 if returned else None,
                    "y": 0.6 if returned else None,
                }
            )
        return {
            "project_id": packet["project_id"],
            "round_id": packet["round_id"],
            "reviewer": "Ari",
            "items": rows,
        }

    def receipt(self, raw, pack):
        return {
            "project_id": pack["project_id"],
            "delivery_id": pack["id"],
            "recipient": "June",
            "digests": [f["sha256"] for f in pack["files"]],
        }

    def check_delivery(self, archive, approved, discarded):
        raw = self.read(self.url + "/pack/" + archive, "application/zip")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertIsNone(z.testzip())
            manifest = json.loads(z.read("manifest.json"))
            self.assertEqual(manifest["id"], archive)
            self.assertEqual(manifest["project_id"], approved["id"])
            self.assertEqual(len(manifest["files"]), 3)
            self.assertEqual(
                embedded(z.read("receipt.html").decode(), "pack"), manifest
            )
            self.assertCountEqual(
                z.namelist(),
                [
                    "receipt.html",
                    "manifest.json",
                    *(f["name"] for f in manifest["files"]),
                ],
            )
            for index, (item, f) in enumerate(
                zip(approved["items"], manifest["files"]), 1
            ):
                self.assertEqual((f["id"], f["version"]), (item["id"], item["version"]))
                self.assertEqual(
                    f["name"], f"{index:02}-{item['sku']}-v{item['version']:02}.png"
                )
                png = z.read(f["name"])
                self.assertEqual(hashlib.sha256(png).hexdigest(), f["sha256"])
                self.assertEqual(len(png), f["bytes"])
                self.assertEqual(Image.open(io.BytesIO(png)).size, (800, 800))
                base = f"/api/images/{item['id']}/{item['version']}/"
                self.assertEqual(png, self.read(base + "image", "image/png"))
                self.assertNotIn(
                    png,
                    (discarded, self.original, self.read(base + "source", "image/png")),
                )
        return self.receipt(raw, manifest)

    def test_review_revise_pack_receive(self):
        original = (
            Path(__file__).resolve().parents[1] / "proofroom" / "samples" / "orbe.png"
        )
        self.original = original.read_bytes()
        self.url = self.create(3)
        post = self.post
        send = self.url + "/import"
        pack = self.url + "/pack"
        self.assertEqual(self.project()["status"], "working")
        for _ in range(3):
            self.assertTrue(self.store.process_one())
        self.assertFalse(self.store.process_one())
        draft = self.project()
        self.assertEqual(draft["status"], "ready")
        self.assertTrue(all(it["qc"]["passed"] for it in draft["items"]))
        post(pack, status=409, error="not_approved")
        _, withdrawn = self.download_review()
        post(self.url + "/recall", {"round_id": withdrawn["round_id"]})
        page, first = self.download_review()
        first_reply = self.decisions(page, first, True)
        self.assertNotEqual(first["round_id"], withdrawn["round_id"])
        post(send, dict(first_reply, round_id=withdrawn["round_id"]), 409, "stale")
        post(send, dict(first_reply, items=first_reply["items"][:2]), 409, "stale")
        self.assertEqual(self.project()["approved"], 0)
        self.assertTrue(post(send, first_reply)["changed"])
        self.assertFalse(post(send, first_reply)["changed"])
        post(send, dict(first_reply, reviewer="Someone else"), 409, "stale")
        torn = self.project()
        self.assertEqual((torn["approved"], torn["status"]), (2, "changes"))
        redo = torn["items"][1]
        self.assertEqual((redo["x"], redo["y"]), (0.7, 0.6))
        discarded = self.read(f"/api/images/{redo['id']}/1/image", "image/png")
        post(pack, status=409, error="not_approved")
        revise = self.url + "/items/" + redo["id"]
        post(revise, {"version": 1, "style": "sand"})
        post(revise, {"version": 1}, 409, "stale")
        self.assertTrue(self.store.process_one())
        post(pack, status=409, error="not_approved")
        page, second = self.download_review()
        self.assertEqual(
            [(r["id"], r["version"]) for r in second["items"]], [(redo["id"], 2)]
        )
        self.assertFalse(post(send, first_reply)["changed"])
        second_reply = self.decisions(page, second, False)
        old_version = dict(second_reply["items"][0], version=1)
        post(send, dict(second_reply, items=[old_version]), 409, "stale")
        self.assertEqual(self.project()["round"], second["round_id"])
        self.assertTrue(post(send, second_reply)["changed"])
        self.start()  # A restart must preserve approvals and block stale replies.
        final = self.project()
        self.assertEqual((final["status"], final["approved"]), ("approved", 3))
        self.assertEqual([i["version"] for i in final["items"]], [1, 2, 1])
        self.assertEqual(
            final["items"][1]["history"][1]["note"], first_reply["items"][1]["note"]
        )
        self.assertEqual(
            (final["stats"]["renders"], final["stats"]["revisions"]), (4, 1)
        )
        aid = post(pack)["id"]
        self.assertEqual(post(pack)["id"], aid)
        self.assertEqual(self.project()["status"], "packed")
        post(revise, {"version": 2}, 409, "sealed")
        receipt = self.check_delivery(aid, final, discarded)
        other = self.create(1)
        post(other + "/import", first_reply, 409, "wrong_project")
        post(other + "/import", receipt, 409, "wrong_project")
        post(
            send, dict(receipt, digests=receipt["digests"][:2]), 409, "invalid_receipt"
        )
        self.assertEqual(self.project()["status"], "packed")
        self.assertTrue(post(send, receipt)["changed"])
        self.assertFalse(post(send, receipt)["changed"])
        post(send, dict(receipt, recipient="Someone else"), 409, "sealed")
        self.start()
        received = self.project()
        self.assertEqual(
            (received["status"], received["receipt"]),
            ("received", receipt["recipient"]),
        )
        events = [e["action"] for e in received["events"]]
        self.assertEqual(events.count("reviewed"), 2)
        self.assertEqual(events.count("packed"), 1)
        self.assertEqual(events.count("received"), 1)
