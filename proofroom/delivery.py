"""Build a handoff ZIP with an offline, bilingual receipt."""

import hashlib
import json
import tempfile
import zipfile
from pathlib import Path

from .store import require


def delivery_zip(store, pack):
    """Use a seekable spool, never materialize the whole download in memory."""
    stream = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode="w+b")
    try:
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
            for f in pack["files"]:
                png = store.media(f["id"], f["version"], "image")
                require(hashlib.sha256(png).hexdigest() == f["sha256"], "damaged", 409)
                archive.writestr(f["name"], png)
            archive.writestr(
                "manifest.json", json.dumps(pack, indent=2, ensure_ascii=False)
            )
            template = Path(__file__).with_name("receipt.html").read_text("utf8")
            raw = (
                json.dumps(pack, ensure_ascii=True)
                .replace("<", "\\u003c")
                .replace(">", "\\u003e")
                .replace("&", "\\u0026")
            )
            archive.writestr("receipt.html", template.replace("__DELIVERY__", raw))
        stream.seek(0)
        return stream
    except BaseException:
        stream.close()
        raise
