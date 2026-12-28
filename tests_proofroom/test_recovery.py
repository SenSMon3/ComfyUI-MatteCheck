"""Bad inputs and unavailable renderers must not strand an entire order."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from proofroom import render
from proofroom.store import Store
from proofroom.web import create_app


def artwork():
    canvas = Image.new("RGBA", (80, 90))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((7, 9, 73, 83), radius=12, fill=(222, 131, 45, 190))
    draw.rectangle((14, 30, 66, 68), fill="#293549")
    return render.png(canvas)


class Recovery(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.app = create_app(self.folder)
        self.app.testing = True
        self.client = self.app.test_client()
        self.store = self.app.extensions["store"]
        self.files = [("bag.png", artwork())]

    def post(self, path, options, expected, files=None):
        data = {"data": json.dumps(options)}
        if files:
            data["files"] = [(io.BytesIO(raw), name) for name, raw in files]
        with self.client.post(path, data=data, headers={"X-Proofroom": "1"}) as r:
            self.assertEqual(r.status_code, expected, r.data[:160])
            return r.json

    def test_invisible_item_rejects_the_entire_intake(self):
        for opacity in (0, 1, 4):
            with self.subTest(opacity=opacity):
                empty = Image.new("RGBA", (80, 90), (120, 80, 250, opacity))
                result = self.post(
                    "/api/projects",
                    {"title": "Intake"},
                    400,
                    self.files + [("invisible.png", render.png(empty))],
                )
                self.assertEqual(result["error"], "bad_file")
                self.assertEqual(self.store.projects(), [])
                self.assertFalse(self.store.process_one())

    def test_upload_limit_not_applied_to_the_normalized_png(self):
        # A small test budget exercises the same expansion as a large JPEG.
        pixels = bytes((i * 67 + i // 11) % 256 for i in range(3 * 80 * 90))
        photo = Image.frombytes("RGB", (80, 90), pixels)
        output = io.BytesIO()
        photo.save(output, "JPEG", quality=55)
        raw = output.getvalue()
        self.assertGreater(len(render.png(render.decode(raw))), len(raw))
        with patch.object(render, "MAX_BYTES", len(raw)):
            pid = self.store.create({"title": "JPEG", "side": 800}, [("card.jpg", raw)])
            self.assertTrue(self.store.process_one())
            self.assertEqual(self.store.detail(pid)["items"][0]["state"], "ready")

    def test_failed_external_job_keeps_its_plate_and_still_checks_manual_corrections(
        self,
    ):
        with patch("proofroom.comfy.available", return_value=True):
            pid = self.store.create(
                {"title": "Correction", "side": 800, "engine": "comfy"}, self.files
            )
        item = self.store.detail(pid)["items"][0]
        iid = item["id"]
        api = f"/api/projects/{pid}"
        upload = f"{api}/items/{iid}"
        media = f"/api/images/{iid}/1"
        captured = []

        def unavailable(reference, mask, prompt):
            # A second reader must see the plate even before the external call finishes.
            captured.append(
                (self.store.media(iid, 1, "source"), self.store.media(iid, 1, "mask"))
            )
            raise TimeoutError("No external result")

        with patch("proofroom.comfy.generate", side_effect=unavailable) as generate:
            self.assertTrue(self.store.process_one())
            failed = self.store.detail(pid)["items"][0]
            self.assertEqual(
                (failed["state"], failed["reason"]), ("failed", "engine_error")
            )
            self.assertEqual(len(captured), 1)
            saved = tuple(
                self.client.get(f"{media}/{part}").data for part in ("source", "mask")
            )
            self.assertEqual(saved, captured[0])
            reference, mask = map(render.decode, saved)
            self.assertEqual(self.client.get(f"{media}/image").status_code, 404)
            clean = Image.composite(
                Image.new("RGB", reference.size, "#83c7a5"),
                reference,
                mask.convert("L"),
            )
            damage = clean.copy()
            damage.putpixel((400, 400), (0, 255, 0))
            self.post(upload, {"version": 1}, 200, [("leak.png", render.png(damage))])
            blocked = self.store.detail(pid)["items"][0]
            self.assertEqual(
                (blocked["state"], blocked["qc"]["leaked"]), ("blocked", 1)
            )
            self.post(f"{api}/review", {}, 409)
            self.post(f"{api}/pack", {}, 409)
            self.post(
                upload, {"version": 2}, 200, [("correction.png", render.png(clean))]
            )
            ready = self.store.detail(pid)["items"][0]
            self.assertEqual(
                (ready["version"], ready["state"], ready["engine"]),
                (3, "ready", "upload"),
            )
            self.assertTrue(ready["qc"]["passed"])
            self.assertEqual(ready["history"][-1]["state"], "failed")
            self.post(f"{api}/pack", {}, 409)
            self.assertIn("id", self.post(f"{api}/review", {}, 200))
            self.assertFalse(self.store.process_one())
            generate.assert_called_once()

    def test_crash_before_saved_plate_rebuilds_the_right_version_without_resubmitting(
        self,
    ):
        pid = self.store.create(
            {"title": "Resume", "side": 800, "style": "sand"}, self.files
        )
        self.assertTrue(self.store.process_one())
        iid = self.store.detail(pid)["items"][0]["id"]
        prior = self.store.media(iid, 1, "source")
        with patch("proofroom.comfy.available", return_value=True):
            self.store.revise(
                pid, iid, {"version": 1, "style": "ink", "engine": "comfy"}
            )
        # Simulate exiting after a claim, before the renderer produced anything.
        self.assertEqual(self.store.next_job()["v"], 2)
        reopened = Store(self.folder)
        self.assertEqual(reopened.detail(pid)["items"][0]["reason"], "interrupted")
        source = render.decode(self.files[0][1])
        ref, mask, candidate = render.compose(source, "ink", 800)
        self.assertNotEqual(prior, render.png(ref))
        with patch("proofroom.comfy.generate") as generate:
            reopened.revise(pid, iid, {"version": 2}, image=candidate)
            generate.assert_not_called()
        self.assertEqual(reopened.media(iid, 1, "source"), prior)
        self.assertEqual(reopened.media(iid, 3, "source"), render.png(ref))
        self.assertEqual(reopened.media(iid, 3, "mask"), render.png(mask))
        self.assertEqual(reopened.detail(pid)["items"][0]["state"], "ready")


if __name__ == "__main__":
    unittest.main()
