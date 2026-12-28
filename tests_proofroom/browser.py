"""Run the full handoff in headless Chromium, isolated from the user's projects."""

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from werkzeug.serving import make_server

from proofroom.web import create_app, start_worker


def main():
    with tempfile.TemporaryDirectory(prefix="proofroom-browser-") as folder:
        app = create_app(Path(folder) / "workspace")
        with make_server("127.0.0.1", 0, app, threaded=True) as server:
            stop_worker = start_worker(app)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            env = dict(
                os.environ,
                PROOFROOM_TEST_DIR=folder,
                PROOFROOM_TEST_URL=f"http://127.0.0.1:{server.server_port}",
                PROOFROOM_TEST_PYTHON=sys.executable,
            )
            try:
                subprocess.run(
                    ["node", str(Path(__file__).with_suffix(".cjs"))],
                    env=env,
                    check=True,
                    timeout=180,
                )
            finally:
                server.shutdown()
                thread.join()
                stop_worker()


if __name__ == "__main__":
    main()
