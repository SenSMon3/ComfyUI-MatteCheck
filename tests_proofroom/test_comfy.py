"""No model or running ComfyUI installation required."""

import io
import json
import os
import tempfile
import threading
import unittest
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from proofroom import comfy


EXAMPLE = Path(comfy.__file__).with_name("workflow.example.json")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, value, status=200):
        payload = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/must-not-follow")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        state = self.server
        state.routes.append(self.path)
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if state.fault == "redirect":
            return self.reply({}, 302)
        if state.fault == "invalid-json":
            return self.reply(b"broken JSON")
        if state.fault == "oversize":
            return self.reply(b"x" * 80)
        if self.path == "/api/upload/image":
            header = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
            form = BytesParser(policy=default).parsebytes(header + body)
            (part,) = form.iter_parts()
            name = part.get_filename()
            with Image.open(io.BytesIO(part.get_payload(decode=True))) as picture:
                state.uploads[name] = picture.copy()
            return self.reply({"name": name, "type": "input", "subfolder": ""})
        if self.path == "/api/prompt":
            state.submissions.append(json.loads(body)["prompt"])
            return self.reply({"prompt_id": "test-job"})
        self.reply({}, 404)

    def do_GET(self):
        state = self.server
        state.routes.append(self.path)
        if self.path == "/api/history/test-job":
            if state.routes.count(self.path) == 1:
                return self.reply({})
            name = "../private.png" if state.fault == "path" else "result.png"
            image = {"filename": name, "type": "temp", "subfolder": ""}
            status = "error" if state.fault == "engine" else "success"
            return self.reply(
                {
                    "test-job": {
                        "status": {"status_str": status},
                        "outputs": {"5": {"images": [image]}},
                    }
                }
            )
        if urlsplit(self.path).path == "/api/view":
            state.view = parse_qs(urlsplit(self.path).query)
            size = (1, 1) if state.fault == "resize" else (16, 12)
            out = io.BytesIO()
            Image.new("RGB", size, (24, 112, 137)).save(out, format="PNG")
            return self.reply(out.getvalue())
        self.reply({}, 404)


class LocalWorkflow(unittest.TestCase):
    def setUp(self):
        self.reference = Image.new("RGB", (16, 12), "#0b1821")
        self.mask = Image.new("L", (16, 12), 255)
        self.mask.putpixel((0, 0), 0)
        env = patch.dict(
            os.environ,
            PROOFROOM_COMFY_WORKFLOW=str(EXAMPLE),
            PROOFROOM_COMFY_PORT="8188",
        )
        env.start()
        self.addCleanup(env.stop)

    def serve(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.routes, server.uploads, server.submissions = [], {}, []
        server.fault = None
        os.environ["PROOFROOM_COMFY_PORT"] = str(server.server_port)
        os.environ["HTTP_PROXY"] = "http://127.0.0.1:1"
        os.environ["NO_PROXY"] = ""
        worker = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def graph(self, data):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        file = Path(temp.name) / "graph.json"
        file.write_text(json.dumps(data), encoding="utf-8")
        os.environ["PROOFROOM_COMFY_WORKFLOW"] = str(file)

    @patch.object(comfy, "_POLL", 0.001)
    def test_full_local_exchange(self):
        server = self.serve()
        graph = json.loads(EXAMPLE.read_text("utf-8"))
        graph["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": "$prompt"}}
        self.graph(graph)
        brief = '灰蓝色 "$reference" / 测试'
        self.assertTrue(comfy.available())
        self.assertFalse(server.routes)
        result = comfy.generate(self.reference, self.mask, brief)
        self.assertEqual(result.getpixel((0, 0)), (24, 112, 137))
        self.assertEqual(result.info, {})
        self.assertEqual(result.size, self.reference.size)
        self.assertEqual(server.routes.count("/api/history/test-job"), 2)
        self.assertEqual(server.view, {"filename": ["result.png"], "type": ["temp"]})
        (submission,) = server.submissions
        self.assertEqual(submission["6"]["inputs"]["text"], brief)
        self.assertEqual(submission["3"]["inputs"]["width"], 16)
        self.assertEqual(submission["3"]["inputs"]["height"], 12)
        for index, expected in [("1", self.reference), ("2", self.mask)]:
            picture = server.uploads[submission[index]["inputs"]["image"]]
            self.assertEqual(picture.tobytes(), expected.tobytes())

    @patch.object(comfy, "_POLL", 0.001)
    def test_bad_response_does_not_resubmit_or_follow_redirect(self):
        server = self.serve()
        for fault in ("redirect", "path", "resize", "engine"):
            with self.subTest(fault=fault):
                server.routes.clear()
                server.fault = fault
                with self.assertRaises(RuntimeError):
                    comfy.generate(self.reference, self.mask, "test")
                self.assertNotIn("/must-not-follow", server.routes)
                self.assertLessEqual(server.routes.count("/api/prompt"), 1)
                if fault != "resize":
                    self.assertFalse(any("/api/view" in path for path in server.routes))

    def test_png_transparency_is_checked_before_rgb_conversion(self):
        client = comfy._Client(8188)
        item = {"filename": "proof.png", "type": "temp"}

        def view(picture, **kwargs):
            data = io.BytesIO()
            picture.save(data, format="PNG", **kwargs)
            with patch.object(client, "request", return_value=data.getvalue()):
                return client.view(item, self.reference.size)

        rgba = self.reference.convert("RGBA")
        self.assertEqual(view(rgba).tobytes(), self.reference.tobytes())
        self.assertEqual(view(self.reference, transparency=(1, 2, 3)).mode, "RGB")
        rgba.putpixel((0, 0), (11, 24, 33, 254))
        for photo, kwargs in [
            (rgba, {}),
            (self.reference, {"transparency": (11, 24, 33)}),
            (Image.new("P", self.reference.size, 0), {"transparency": 0}),
            (Image.new("LA", self.reference.size, (85, 0)), {}),
        ]:
            with self.subTest(mode=photo.mode):
                with self.assertRaisesRegex(RuntimeError, "opaque"):
                    view(photo, **kwargs)

    def test_configuration_rejects_nonlocal_or_unbound_workflows(self):
        self.assertTrue(comfy.available())
        for value in ("", "0", "65536", "localhost:8188", "https://example.org"):
            os.environ["PROOFROOM_COMFY_PORT"] = value
            self.assertFalse(comfy.available())
        os.environ["PROOFROOM_COMFY_PORT"] = "8188"
        for value in ("", r"\\server\graph.json"):
            os.environ["PROOFROOM_COMFY_WORKFLOW"] = value
            self.assertFalse(comfy.available())
        for node, field, value in [
            ("2", "channel", "alpha"),
            ("1", "image", "other.png"),
        ]:
            graph = json.loads(EXAMPLE.read_text("utf-8"))
            graph[node]["inputs"][field] = value
            self.graph(graph)
            self.assertFalse(comfy.available())
        graph = json.loads(EXAMPLE.read_text("utf-8"))
        graph["3"]["class_type"] = "RemotePartnerNode"
        self.graph(graph)
        self.assertFalse(comfy.available())

    @patch.object(comfy, "_MAX_REPLY", 64)
    def test_malformed_upload_receipt_aborts_before_submitting(self):
        server = self.serve()
        for fault in ("invalid-json", "oversize"):
            with self.subTest(fault=fault):
                server.routes.clear()
                server.fault = fault
                with self.assertRaises(RuntimeError):
                    comfy.generate(self.reference, self.mask, "brief")
                self.assertEqual(server.routes, ["/api/upload/image"])

    def test_size_mismatch_and_deadline_before_upload(self):
        with patch.object(comfy._Client, "upload") as upload:
            with self.assertRaises(ValueError):
                comfy.generate(self.reference, Image.new("L", (1, 2)), "brief")
            upload.assert_not_called()
        with patch.object(comfy, "_DEADLINE", 0):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                comfy.generate(self.reference, self.mask, "brief")


if __name__ == "__main__":
    unittest.main()
