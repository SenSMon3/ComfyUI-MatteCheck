"""Small loopback-only ComfyUI client. See COMFYUI.md for the graph format."""

from __future__ import annotations

import http.client
import io
import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image

_MAX_GRAPH = 512 * 1024
_MAX_REPLY = 4 * 1024 * 1024
_MAX_PNG = 32 * 1024 * 1024
_MAX_PIXELS = 16_777_216
_DEADLINE = 120
_POLL = 0.45

# The operator supplies a trusted graph. Keep its vocabulary small so a
# partner API or an arbitrary third-party node cannot be selected by mistake.
_LOCAL_NODES = frozenset(
    """
    LoadImage LoadImageMask EmptyImage ImageCompositeMasked PreviewImage SaveImage
    ImageScale ImageScaleBy ImageCrop ImageInvert ImageBlur ImageSharpen ImageBlend
    ImageToMask MaskToImage InvertMask GrowMask FeatherMask MaskComposite SolidMask
    CheckpointLoaderSimple UNETLoader VAELoader CLIPLoader DualCLIPLoader
    LoraLoader LoraLoaderModelOnly CLIPSetLastLayer CLIPTextEncode CLIPTextEncodeSDXL
    ConditioningZeroOut ConditioningCombine ConditioningSetMask FluxGuidance
    VAEEncode VAEEncodeForInpaint VAEDecode VAEDecodeTiled InpaintModelConditioning
    SetLatentNoiseMask EmptyLatentImage EmptySD3LatentImage KSampler KSamplerAdvanced
""".split()
)


def _port() -> int:
    value = os.environ.get("PROOFROOM_COMFY_PORT", "8188")
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise ValueError("Set PROOFROOM_COMFY_PORT to a local port number.")
    return int(value)


def _graph() -> tuple[dict, str]:
    raw = os.environ.get("PROOFROOM_COMFY_WORKFLOW", "")
    # Do not open UNC paths or a filesystem object supplied by an HTTP client.
    if not raw or raw.replace("\\", "/").startswith("//"):
        raise ValueError("Set PROOFROOM_COMFY_WORKFLOW to a local API JSON file.")
    path = Path(raw)
    try:
        if path.suffix.lower() != ".json" or not path.is_file():
            raise ValueError
        with path.open("rb") as file:
            blob = file.read(_MAX_GRAPH + 1)
        if len(blob) > _MAX_GRAPH:
            raise ValueError
        graph = json.loads(blob.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError("Cannot read the local ComfyUI API JSON file.") from exc
    if not isinstance(graph, dict) or not 1 <= len(graph) <= 256:
        raise ValueError("Expected a ComfyUI API graph.")
    outputs = []
    inputs = set()
    for key, node in graph.items():
        if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
            raise ValueError("Export the workflow in ComfyUI API format.")
        kind, args = node.get("class_type"), node["inputs"]
        if not isinstance(kind, str) or kind not in _LOCAL_NODES:
            raise ValueError("Workflow contains a node outside the local allowlist.")
        if kind in {"PreviewImage", "SaveImage"}:
            outputs.append(key)
        if kind in {"LoadImage", "LoadImageMask"}:
            token = "$reference" if kind == "LoadImage" else "$mask"
            if args.get("image") != token or (
                token == "$mask" and args.get("channel") != "red"
            ):
                raise ValueError(
                    "Bind LoadImage to $reference and LoadImageMask to $mask (red)."
                )
            inputs.add(token)
        if any(
            v == "$prompt"
            and not (
                kind.startswith("CLIPTextEncode") and k in {"text", "text_l", "text_g"}
            )
            for k, v in args.items()
        ):
            raise ValueError("Bind $prompt only to a CLIP text input.")
    if len(outputs) != 1 or inputs != {"$reference", "$mask"}:
        raise ValueError("Use both image inputs and one PreviewImage or SaveImage.")
    return graph, outputs[0]


def available() -> bool:
    """Check local configuration without pinging or starting any server."""
    try:
        _port()
        _graph()
    except ValueError:
        return False
    return True


class _Client:
    def __init__(self, port: int):
        self.port = port
        self.until = time.monotonic() + _DEADLINE

    def remaining(self) -> float:
        seconds = self.until - time.monotonic()
        if seconds <= 0:
            raise RuntimeError("ComfyUI timed out. Check its queue before retrying.")
        return seconds

    def request(
        self, route, body=None, content_type="application/json", *, image=False
    ):
        # HTTPConnection talks directly to this address. No URL parsing,
        # environment proxy, redirect handling or retries of submitted jobs.
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=min(15, self.remaining())
        )
        limit = _MAX_PNG if image else _MAX_REPLY
        try:
            headers = {"Content-Type": content_type} if body is not None else {}
            conn.request(
                "GET" if body is None else "POST", "/api/" + route, body, headers
            )
            with conn.getresponse() as response:
                if response.status != 200:
                    raise RuntimeError(
                        f"Local ComfyUI returned HTTP {response.status}."
                    )
                if response.length is not None and response.length > limit:
                    raise RuntimeError("ComfyUI response is too large.")
                data = bytearray()
                while True:
                    self.remaining()
                    block = response.read1(min(65536, limit + 1 - len(data)))
                    if not block:
                        break
                    data.extend(block)
                    if len(data) > limit:
                        raise RuntimeError("ComfyUI response is too large.")
                if response.length:
                    raise RuntimeError("Incomplete ComfyUI response.")
        except (OSError, http.client.HTTPException) as exc:
            raise RuntimeError(
                "Cannot reach local ComfyUI. Check its queue before retrying."
            ) from exc
        finally:
            conn.close()
        if image:
            return data
        try:
            result = json.loads(data)
        except (ValueError, RecursionError) as exc:
            raise RuntimeError("Invalid ComfyUI JSON response.") from exc
        if not isinstance(result, dict):
            raise RuntimeError("Expected a ComfyUI JSON object.")
        return result

    def upload(self, image: Image.Image) -> str:
        name = "proofroom_" + uuid.uuid4().hex + ".png"
        boundary = uuid.uuid4().hex
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        if buf.tell() > _MAX_PNG:
            raise ValueError("Image upload exceeds 32 MiB.")
        data = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                "Content-Type: image/png\r\n\r\n"
            ).encode()
            + buf.getvalue()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        result = self.request(
            "upload/image", data, f"multipart/form-data; boundary={boundary}"
        )
        if (
            result.get("name") != name
            or result.get("type") != "input"
            or result.get("subfolder", "") != ""
        ):
            raise RuntimeError("Unexpected ComfyUI upload receipt.")
        return name

    def run(self, graph: dict, output: str) -> dict:
        body = json.dumps({"prompt": graph}, allow_nan=False).encode()
        job = self.request("prompt", body).get("prompt_id")
        if not isinstance(job, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", job):
            raise RuntimeError("Invalid ComfyUI job receipt.")
        while True:
            data = self.request("history/" + job)
            if job not in data:
                time.sleep(min(_POLL, self.remaining()))
                continue
            try:
                entry = data[job]
                if entry["status"]["status_str"] != "success":
                    raise RuntimeError("ComfyUI could not run this workflow.")
                images = entry["outputs"][output]["images"]
                if (
                    isinstance(images, list)
                    and len(images) == 1
                    and isinstance(images[0], dict)
                ):
                    return images[0]
            except (KeyError, TypeError):
                pass
            raise RuntimeError("Expected one final image in ComfyUI history.")

    def view(self, item: dict, size: tuple[int, int]) -> Image.Image:
        name, folder, kind = (
            item.get("filename"),
            item.get("subfolder", ""),
            item.get("type"),
        )
        if (
            not isinstance(name, str)
            or not isinstance(folder, str)
            or kind not in ("temp", "output")
            or not name.lower().endswith(".png")
            or "/" in name
            or len(name) + len(folder) > 512
            or any(
                not part
                or part.strip().strip(".") == ""
                or "\\" in part
                or ":" in part
                or "\0" in part
                for part in [name, *(folder.split("/") if folder else [])]
            )
        ):
            raise RuntimeError("Unexpected ComfyUI output path.")
        query = urlencode({"filename": name, "subfolder": folder, "type": kind})
        raw = self.request("view?" + query, image=True)
        try:
            with Image.open(io.BytesIO(raw), formats=("PNG",)) as result:
                if result.size != size or getattr(result, "is_animated", False):
                    raise RuntimeError(
                        "Expected a single PNG at the original dimensions."
                    )
                result.load()
                # PNG transparency can also be a color key or a palette entry.
                if "A" in result.getbands() or "transparency" in result.info:
                    alpha = result.convert("RGBA").getchannel("A")
                    if alpha.getextrema() != (255, 255):
                        raise RuntimeError("ComfyUI must return a fully opaque proof.")
                clean = result.convert("RGB")
                clean.info.clear()
                return clean
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise RuntimeError("Invalid ComfyUI PNG output.") from exc


def generate(reference: Image.Image, mask: Image.Image, prompt: str) -> Image.Image:
    """Run one operator-configured graph. White mask pixels permit edits."""
    if (
        reference.mode != "RGB"
        or mask.mode != "L"
        or reference.size != mask.size
        or min(reference.size) < 1
        or reference.width * reference.height > _MAX_PIXELS
    ):
        raise ValueError(
            "Expected matching RGB and grayscale images up to 16 megapixels."
        )
    if not isinstance(prompt, str) or len(prompt) > 4096:
        raise ValueError("Use at most 4096 characters for the prompt.")
    graph, output = _graph()
    client = _Client(_port())
    # Rebuild the two pixel buffers so EXIF, comments and color profiles
    # from the original files cannot leak into a workflow.
    values = {
        "$prompt": prompt,
        "$width": reference.width,
        "$height": reference.height,
        "$reference": client.upload(
            Image.frombytes("RGB", reference.size, reference.tobytes())
        ),
        "$mask": client.upload(Image.frombytes("L", mask.size, mask.tobytes())),
    }
    for node in graph.values():
        args = node["inputs"]
        for key, value in args.items():
            if isinstance(value, str) and value in values:
                args[key] = values[value]
    return client.view(client.run(graph, output), reference.size)
