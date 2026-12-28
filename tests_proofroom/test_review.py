"""The client receives a static, standalone proof, never a project database."""

import base64
import hashlib
import io
import json
import re
import unittest

from PIL import Image

from proofroom.review import build_review


def sample():
    stream = io.BytesIO()
    Image.new("RGB", (9, 8), "coral").save(stream, "JPEG")
    url = "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode()
    return {
        "project_id": "order-1",
        "client": "陈女士",
        "title": "Summer proofs",
        "brief": "Confirm the label before publication.",
        "round_id": "round-2",
        "lang": "en",
        "items": [{"id": "sku-id", "version": 2, "sku": "Bottle", "preview": url}],
    }


def embedded(page):
    match = re.search(
        r'<script type="application/json" id="packet">(.*?)</script>', page
    )
    return json.loads(match.group(1))


class ClientProof(unittest.TestCase):
    def test_read_only_fields_and_script_policy(self):
        packet = sample()
        expected = build_review(packet)
        packet["internal_cost"] = "PRIVATE"
        packet["items"][0]["original"] = "PRIVATE"
        self.assertEqual(expected, build_review(packet))
        page = expected.decode()
        self.assertNotIn("PRIVATE", page)
        self.assertEqual(embedded(page), sample())
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "'", page)
        self.assertIn("connect-src 'none'", page)
        self.assertIn("img-src data:", page)
        self.assertNotIn("<script src", page)

    def test_untrusted_names_are_data_not_markup(self):
        packet = sample()
        packet["title"] = '</ScRiPt><script>alert("unsafe")</script>\u2028&'
        packet["client"] = '"><img src="https://example.invalid"> {{PACKET}}'
        packet["lang"] = "zh"
        packet["items"][0]["sku"] = "</script><iframe>"
        page = build_review(packet).decode()
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertNotIn("<iframe>", page)
        self.assertNotIn("innerHTML", page)
        self.assertEqual(embedded(page), packet)

    def test_reject_bad_previews_empty_or_duplicate_selections(self):
        packet = sample()
        item = packet["items"][0]
        for items in [
            [],
            [item, item],
            [dict(item, id="  ")],
            [dict(item, version=True)],
            [dict(item, version=0)],
            [dict(item, preview="data:image/jpeg;base64,!!")],
            [dict(item, preview="data:image/jpeg;base64,Zm9v")],
            [dict(item, preview="https://example.invalid/customer.jpg")],
            [dict(item, preview="data:image/svg+xml;base64,PHN2Zz4=")],
        ]:
            with self.subTest(items=len(items)), self.assertRaises(ValueError):
                build_review(dict(packet, items=items))
