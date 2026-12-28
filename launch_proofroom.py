"""Standalone launcher used by the local Windows build."""

import json
import os
import sys
import webbrowser
from http.client import HTTPConnection
from pathlib import Path

from proofroom.__main__ import main


def already_running():
    conn = HTTPConnection("127.0.0.1", 18741, timeout=1.0)
    try:
        conn.request("GET", "/api/status")
        response = conn.getresponse()
        return (
            response.status == 200
            and json.loads(response.read(512))["app"] == "Proofroom"
        )
    except (OSError, KeyError, ValueError, TypeError):
        return False
    finally:
        conn.close()


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        home = Path(sys.executable).resolve().parent
        os.environ.setdefault("PROOFROOM_DATA", str(home / "Workspace"))
    if len(sys.argv) == 1:
        if already_running():
            webbrowser.open_new_tab("http://127.0.0.1:18741/")
            raise SystemExit
        sys.argv.append("--open")
    main()
