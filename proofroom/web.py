"""Loopback-only HTTP interface. No accounts, external CDN or hosted storage."""

from __future__ import annotations

import io
import json
import threading
from pathlib import Path

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from . import comfy, render
from .delivery import delivery_zip
from .review import build_review
from .store import Problem, Store, require


BASE = Path(__file__).resolve().parent


def body():
    require(
        request.is_json and (request.content_length or 0) <= 1024 * 1024, "bad_json"
    )
    raw = request.get_json(silent=True)
    require(isinstance(raw, dict), "bad_json")
    return raw


def form():
    try:
        data = json.loads(request.form.get("data", "{}"))
    except ValueError:
        raise Problem("bad_json")
    require(isinstance(data, dict), "bad_json")
    return data


def uploads():
    files = request.files.getlist("files")
    require(1 <= len(files) <= 50, "file_count")
    for file in files:
        require(bool(file.filename), "bad_file")
        yield file.filename, file.stream.read(20 * 1024 * 1024 + 1)


def create_app(folder):
    app = Flask(__name__, static_folder=str(BASE / "static"))
    app.config.update(
        MAX_CONTENT_LENGTH=128 * 1024 * 1024,
        MAX_FORM_PARTS=60,
        MAX_FORM_MEMORY_SIZE=512 * 1024,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    )
    store = Store(folder)
    wake = threading.Event()
    app.extensions.update(store=store, wake=wake)

    @app.before_request
    def local_only():
        host = request.host.split(":")[0]
        require(host in {"127.0.0.1", "localhost"}, "local_only", 403)
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("Origin")
            require(
                request.headers.get("X-Proofroom") == "1"
                and (not origin or origin == request.host_url.rstrip("/")),
                "local_only",
                403,
            )
        require(
            request.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site")
            or request.path == "/"
            and request.method == "GET",
            "local_only",
            403,
        )

    @app.after_request
    def headers(r):
        r.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; img-src 'self' blob:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.errorhandler(Problem)
    def problem(ex):
        return jsonify(error=str(ex)), ex.code

    @app.errorhandler(ValueError)
    def invalid(ex):
        return jsonify(error="bad_file"), 400

    @app.errorhandler(HTTPException)
    def http(ex):
        return jsonify(
            error="oversized" if ex.code == 413 else "request_error"
        ), ex.code

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/api/status")
    def status():
        from . import __version__

        return jsonify(app="Proofroom", version=__version__)

    @app.get("/sample.png")
    def example():
        return send_file(BASE / "samples/orbe.png", mimetype="image/png")

    @app.get("/api/projects")
    def overview():
        return jsonify(projects=store.projects(), comfy=comfy.available())

    @app.post("/api/projects")
    def create():
        data = form()
        pid = store.create(data, list(uploads()))
        wake.set()
        return jsonify(id=pid), 201

    @app.post("/api/sample")
    def sample():
        zh = body().get("lang") != "en"
        raw = (BASE / "samples/orbe.png").read_bytes()
        pid = store.create(
            {
                "title": "ORBE · 随行杯春季上新" if zh else "ORBE · Spring collection",
                "client": "ORBE Studio",
                "side": 1200,
                "style": "mix",
                "brief": "同一款随行杯，交付三张方形主图。保留杯身颜色、商标和提手，背景分别用暖色、薄荷色和深色。"
                if zh
                else "Three square campaign images. Keep the flask, type and handle intact. Use warm, mint and dark backgrounds.",
            },
            [(f"ORBE-{slug}.png", raw) for slug in ("01", "02", "03")],
        )
        wake.set()
        return jsonify(id=pid), 201

    @app.get("/api/projects/<pid>")
    def project(pid):
        return jsonify(store.detail(pid))

    @app.get("/api/images/<iid>/<int:version>/<part>")
    def media(iid, version, part):
        raw = store.media(iid, version, part)
        mime = "image/jpeg" if part == "thumb" else "image/png"
        return send_file(
            io.BytesIO(raw),
            mimetype=mime,
            as_attachment="save" in request.args,
            download_name=f"{iid[:8]}-{part}-v{version}.{'jpg' if part == 'thumb' else 'png'}",
        )

    @app.post("/api/projects/<pid>/items/<iid>")
    def revise(pid, iid):
        if request.is_json:
            store.revise(pid, iid, body())
        else:
            pairs = list(uploads())
            require(len(pairs) == 1, "file_count")
            store.revise(pid, iid, form(), render.decode(pairs[0][1]))
        wake.set()
        return jsonify(ok=True)

    @app.post("/api/projects/<pid>/review")
    def review(pid):
        return jsonify(id=store.start_round(pid))

    @app.get("/api/projects/<pid>/review/<rid>")
    def download_round(pid, rid):
        lang = "en" if request.args.get("lang") == "en" else "zh"
        data = build_review(store.packet(pid, rid, lang))
        return send_file(
            io.BytesIO(data),
            mimetype="text/html",
            as_attachment=True,
            download_name=f"review-{rid[:8]}.html",
        )

    @app.post("/api/projects/<pid>/recall")
    def recall(pid):
        store.cancel(pid, body().get("round_id"))
        return jsonify(ok=True)

    @app.post("/api/projects/<pid>/import")
    def feedback(pid):
        data = body()
        done = (
            store.confirm(pid, data)
            if "delivery_id" in data
            else store.feedback(pid, data)
        )
        return jsonify(changed=done)

    @app.post("/api/projects/<pid>/pack")
    def pack(pid):
        result = store.package(pid)
        return jsonify(id=result["id"])

    @app.get("/api/projects/<pid>/pack/<aid>")
    def download(pid, aid):
        stream = delivery_zip(store, store.exported(pid, aid))
        try:
            response = send_file(
                stream,
                mimetype="application/zip",
                as_attachment=True,
                download_name=f"Proofroom-{aid[:8]}.zip",
            )
        except BaseException:
            stream.close()
            raise
        response.call_on_close(stream.close)
        return response

    @app.post("/api/projects/<pid>/archive")
    def archive(pid):
        store.archive(pid, body().get("archived"))
        return jsonify(ok=True)

    return app


def start_worker(app):
    wake = app.extensions["wake"]
    store = app.extensions["store"]
    stop = threading.Event()

    def process():
        while not stop.is_set():
            try:
                if store.process_one():
                    continue
            except Exception:
                app.logger.exception(
                    "Local queue paused. Verify free space and file access."
                )
            wake.wait(timeout=2)
            wake.clear()

    thread = threading.Thread(target=process, daemon=True, name="proofroom-worker")
    thread.start()

    def finish():
        stop.set()
        wake.set()
        thread.join(timeout=3)

    return finish
