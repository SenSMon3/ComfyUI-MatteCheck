"""Run with python -m proofroom. Bind only to loopback."""

import argparse
import contextlib
import os
import webbrowser
from pathlib import Path

from werkzeug.serving import make_server

from .web import create_app, start_worker


@contextlib.contextmanager
def lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".proofroom.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("This workspace is already open.")
        yield


def main():
    ap = argparse.ArgumentParser(description="Proofroom · product delivery workspace")
    ap.add_argument(
        "--data",
        type=Path,
        default=Path(os.getenv("PROOFROOM_DATA", str(Path.home() / "Proofroom-data"))),
    )
    ap.add_argument("--port", type=int, default=18741)
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    with lock(args.data):
        app = create_app(args.data)
        with make_server("127.0.0.1", args.port, app, threaded=True) as http:
            done = start_worker(app)
            url = "http://127.0.0.1:%d/" % http.server_port
            print("Proofroom", url, flush=True)
            if args.open:
                webbrowser.open_new_tab(url)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                done()


if __name__ == "__main__":
    main()
