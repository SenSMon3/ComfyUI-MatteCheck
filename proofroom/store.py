"""Durable project state. Every client decision is attached to an immutable version."""

from __future__ import annotations

import io
import json
import math
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from . import render


class Problem(ValueError):
    def __init__(self, message, code=400):
        self.code = code
        super().__init__(message)


def require(ok, message, code=400):
    if not ok:
        raise Problem(message, code)


def uid():
    return uuid.uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def text(value, limit=120, optional=False):
    require(isinstance(value, str), "bad_text")
    value = value.strip()
    require(
        (optional or value)
        and len(value) <= limit
        and not any(
            ord(c) < 32 and c not in "\n\r\t" or 0xD800 <= ord(c) <= 0xDFFF
            for c in value
        ),
        "bad_text",
    )
    return value


def dump(data):
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def preview(image, edge=840):
    pic = image.copy()
    pic.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    pic.convert("RGB").save(buf, format="JPEG", quality=89)
    return buf.getvalue()


def layout(original, style, side):
    """Use the normalized source kept in this workspace.

    The lossless PNG can exceed its JPEG upload size. The wire limit was
    enforced at intake, and compose still checks the image dimensions.
    """
    with Image.open(io.BytesIO(original), formats=("PNG",)) as source:
        return render.compose(source, style, side)


def integer(x, low, high):
    require(type(x) is int and low <= x <= high, "out_of_range")
    return x


def one(db, sql, *args):
    row = db.execute(sql, args).fetchone()
    require(row is not None, "not_found", 404)
    return row


SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
 id TEXT PRIMARY KEY,title TEXT NOT NULL,client TEXT NOT NULL,brief TEXT NOT NULL,
 side INTEGER NOT NULL, unit INTEGER NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,
 receipt TEXT,confirmed TEXT,archived INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS items(
 id TEXT PRIMARY KEY, pid TEXT REFERENCES projects ON DELETE CASCADE NOT NULL,
 sku TEXT NOT NULL, original BLOB NOT NULL, current INTEGER NOT NULL,
 UNIQUE(pid,sku)
);
CREATE TABLE IF NOT EXISTS versions(
 iid TEXT REFERENCES items ON DELETE CASCADE NOT NULL, v INTEGER NOT NULL,
 style TEXT NOT NULL, engine TEXT NOT NULL, prompt TEXT NOT NULL, created TEXT NOT NULL,
 state TEXT NOT NULL, source BLOB, mask BLOB, image BLOB, thumb BLOB,
 qc TEXT, elapsed INTEGER, reviewer TEXT, note TEXT, x REAL, y REAL, reason TEXT,
 PRIMARY KEY(iid,v)
);
CREATE TABLE IF NOT EXISTS rounds(
 id TEXT PRIMARY KEY,pid TEXT REFERENCES projects ON DELETE CASCADE NOT NULL,
 selection TEXT NOT NULL, created TEXT NOT NULL,reply TEXT, voided TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON rounds(pid) WHERE reply IS NULL AND voided IS NULL;
CREATE TABLE IF NOT EXISTS exports(
 id TEXT PRIMARY KEY,pid TEXT REFERENCES projects ON DELETE CASCADE NOT NULL UNIQUE,
 created TEXT NOT NULL, details TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, pid TEXT REFERENCES projects ON DELETE CASCADE NOT NULL,
 at TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS log_order ON events(pid,id);
CREATE INDEX IF NOT EXISTS job_state ON versions(state,created);
"""
JOIN = " FROM items i JOIN versions v ON v.iid=i.id AND v.v=i.current "
SUMMARY = """i.id,i.sku,i.current AS version,v.style,v.engine,v.prompt,v.created,v.state,
             v.qc,v.elapsed,v.reviewer,v.note,v.x,v.y,v.reason"""


class Store:
    def __init__(self, folder):
        folder = Path(folder).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "proofroom.sqlite3"
        with self.connect() as db:
            db.commit()
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            # Unknown external effects are never retried automatically after a crash.
            db.execute("""UPDATE versions SET state='failed',reason='interrupted'
                       WHERE state='running'""")

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def event(self, db, pid, action, **detail):
        stamp = now()
        db.execute("UPDATE projects SET updated=? WHERE id=?", (stamp, pid))
        db.execute(
            "INSERT INTO events(pid,at,action,detail) VALUES (?,?,?,?)",
            (pid, stamp, action, dump(detail)),
        )

    def project(self, db, pid, editable=False):
        p = one(db, "SELECT * FROM projects WHERE id=?", pid)
        if editable:
            require(
                not p["confirmed"]
                and not p["archived"]
                and not db.execute(
                    "SELECT 1 FROM exports WHERE pid=?", (pid,)
                ).fetchone(),
                "sealed",
                409,
            )
            require(not self.active(db, pid), "round_open", 409)
        return p

    @staticmethod
    def active(db, pid):
        return db.execute(
            "SELECT id,created,selection FROM rounds WHERE pid=? AND reply IS NULL AND voided IS NULL",
            (pid,),
        ).fetchone()

    @staticmethod
    def status(rows, pack, confirmed):
        statuses = {r["state"] for r in rows}
        if confirmed:
            return "received"
        if pack:
            return "packed"
        if statuses & {"queued", "running"}:
            return "working"
        if "review" in statuses:
            return "review"
        if "changes" in statuses:
            return "changes"
        if statuses & {"failed", "blocked"}:
            return "blocked"
        if statuses == {"approved"}:
            return "approved"
        return "ready"

    def summary(self, db, project):
        p = dict(project)
        pid = p["id"]
        items = db.execute("SELECT v.state" + JOIN + "WHERE i.pid=?", (pid,)).fetchall()
        pack = db.execute(
            "SELECT id,created FROM exports WHERE pid=?", (pid,)
        ).fetchone()
        p.update(
            status=self.status(items, pack, p["confirmed"]),
            count=len(items),
            approved=sum(i["state"] == "approved" for i in items),
            pack=dict(pack) if pack else None,
        )
        return p

    def projects(self):
        with self.connect() as db:
            return [
                self.summary(db, p)
                for p in db.execute(
                    "SELECT * FROM projects ORDER BY updated DESC,rowid DESC"
                )
            ]

    def detail(self, pid):
        with self.connect() as db:
            p = self.summary(db, self.project(db, pid))
            active = self.active(db, pid)
            p["round"] = active["id"] if active else None
            p["items"] = []
            for row in db.execute(
                "SELECT " + SUMMARY + JOIN + "WHERE i.pid=? ORDER BY i.rowid", (pid,)
            ):
                it = dict(row)
                it["qc"] = json.loads(it["qc"]) if it["qc"] else None
                it["history"] = [
                    dict(r)
                    for r in db.execute(
                        """SELECT v AS version,style,engine,state,created,reviewer,note,x,y,elapsed,
                       image IS NOT NULL AS has_image FROM versions WHERE iid=? ORDER BY v DESC""",
                        (it["id"],),
                    )
                ]
                p["items"].append(it)
            p["events"] = [
                dict(e) | {"detail": json.loads(e["detail"])}
                for e in db.execute(
                    "SELECT at,action,detail FROM events WHERE pid=? ORDER BY id DESC LIMIT 150",
                    (pid,),
                )
            ]
            p["stats"] = dict(
                one(
                    db,
                    """SELECT count(image) AS renders,
                COALESCE(sum(elapsed),0) AS ms, sum(state='changes') AS revisions,
                sum(state='blocked') AS blocked FROM versions v JOIN items i ON i.id=v.iid WHERE i.pid=?""",
                    pid,
                )
            )
            return p

    def create(self, data, files):
        title = text(data.get("title"), 100)
        client = text(data.get("client", ""), 80, True)
        brief = text(data.get("brief", ""), 2000, True)
        unit = integer(data.get("unit", 0), 0, 10000000)
        side = data.get("side", 1200)
        require(type(side) is int and side in (800, 1024, 1200, 1600, 2048), "bad_size")
        require(1 <= len(files) <= 50, "file_count")
        style = text(data.get("style", "sand"))
        engine = text(data.get("engine", "studio"))
        prompt = text(data.get("prompt", brief), 2000, True)
        pid, stamp, used = uid(), now(), set()
        with self.connect(True) as db:
            db.execute(
                """INSERT INTO projects(id,title,client,brief,side,unit,created,updated)
                          VALUES(?,?,?,?,?,?,?,?)""",
                (pid, title, client, brief, side, unit, stamp, stamp),
            )
            self.event(db, pid, "created", count=len(files))
            for k, (name, raw) in enumerate(files):
                require(len(raw) <= render.MAX_BYTES, "oversized")
                # Re-encode, removing metadata before any image can leave this process.
                img = render.decode(raw)
                if img.mode == "RGBA":
                    # Match the composer's four-level tolerance. Reject the whole
                    # transaction before an invisible SKU can block every round.
                    require(img.getchannel("A").getextrema()[1] > 4, "bad_file")
                original = render.png(img)
                base = re.sub(
                    r"[^\w.-]+", "-", Path(name.replace("\\", "/")).stem
                ).strip("-.")[:48]
                base = base or f"SKU-{k + 1:03}"
                sku, idx = base, 1
                while sku.casefold() in used:
                    idx += 1
                    sku = f"{base}-{idx}"
                used.add(sku.casefold())
                iid = uid()
                db.execute(
                    "INSERT INTO items VALUES(?,?,?,?,1)", (iid, pid, sku, original)
                )
                self.queue(
                    db,
                    iid,
                    1,
                    ("sand", "mint", "ink")[k % 3] if style == "mix" else style,
                    engine,
                    prompt,
                )
        return pid

    @staticmethod
    def queue(db, iid, v, style, engine, prompt):
        require(style in ("sand", "mint", "ink"), "bad_style")
        require(engine in ("studio", "comfy"), "bad_engine")
        if engine == "comfy":
            from .comfy import available

            require(available(), "no_comfy")
        db.execute(
            """INSERT INTO versions(iid,v,style,engine,prompt,created,state)
                   VALUES(?,?,?,?,?,?,'queued')""",
            (iid, v, style, engine, prompt, now()),
        )

    def next_job(self):
        with self.connect(True) as db:
            r = db.execute(
                """SELECT i.id,i.sku,i.original,i.pid,p.side,v.*"""
                + JOIN
                + """JOIN projects p ON p.id=i.pid WHERE v.state='queued' AND p.archived=0
                   ORDER BY v.created,v.rowid LIMIT 1"""
            ).fetchone()
            if r is None:
                return None
            db.execute(
                "UPDATE versions SET state='running' WHERE iid=? AND v=?",
                (r["iid"], r["v"]),
            )
            return dict(r)

    def process_one(self):
        row = self.next_job()
        if row is None:
            return False
        start = time.monotonic()
        try:
            reference, mask, candidate = layout(
                row["original"], row["style"], row["side"]
            )
            plate = None
            if row["engine"] == "comfy":
                from .comfy import generate

                # A timeout may follow a successful external render. Commit the
                # exact inputs first so an operator can submit that PNG by hand.
                plate = render.png(reference), render.png(mask)
                with self.connect(True) as db:
                    saved = db.execute(
                        """UPDATE versions SET source=?,mask=?
                           WHERE iid=? AND v=? AND state='running'""",
                        (*plate, row["iid"], row["v"]),
                    )
                    if not saved.rowcount:
                        return True
                candidate = generate(reference, mask, row["prompt"])
            out = self.result(reference, mask, candidate, plate=plate)
            elapsed = round((time.monotonic() - start) * 1000)
            with self.connect(True) as db:
                self.save_result(db, row["iid"], row["v"], out, elapsed)
                self.event(db, row["pid"], out[-1], sku=row["sku"], version=row["v"])
        except Exception as exc:
            reason = "engine_error" if row["engine"] == "comfy" else "render_error"
            if isinstance(exc, MemoryError):
                reason = "memory"
            with self.connect(True) as db:
                updated = db.execute(
                    "UPDATE versions SET state='failed',reason=? WHERE iid=? AND v=? AND state='running'",
                    (reason, row["iid"], row["v"]),
                )
                if updated.rowcount:
                    self.event(
                        db,
                        row["pid"],
                        "failed",
                        sku=row["sku"],
                        version=row["v"],
                        reason=reason,
                    )
        return True

    @staticmethod
    def result(reference, mask, candidate, *, plate=None):
        require(reference.size == mask.size == candidate.size, "bad_size")
        report = render.inspect(reference, mask, candidate)
        if plate is None:
            plate = render.png(reference), render.png(mask)
        return (
            *plate,
            render.png(candidate.convert("RGB")),
            preview(candidate, 480),
            dump(report),
            "ready" if report["passed"] else "blocked",
        )

    @staticmethod
    def save_result(db, iid, v, out, elapsed):
        updated = db.execute(
            """UPDATE versions SET source=?,mask=?,image=?,thumb=?,qc=?,state=?,elapsed=?
                      WHERE iid=? AND v=? AND state IN ('queued','running')""",
            (*out, elapsed, iid, v),
        )
        require(updated.rowcount == 1, "stale", 409)

    def revise(self, pid, iid, data, image=None):
        version = integer(data.get("version"), 1, 10000)
        with self.connect(True) as db:
            project = self.project(db, pid, editable=True)
            row = one(
                db,
                "SELECT i.current,i.sku,v.state,v.style,v.source,v.mask"
                + JOIN
                + "WHERE i.id=? AND i.pid=?",
                iid,
                pid,
            )
            require(row["current"] == version, "stale", 409)
            require(
                row["state"] in ("ready", "failed", "blocked", "changes"), "locked", 409
            )
            v = version + 1
            if image is None:
                self.queue(
                    db,
                    iid,
                    v,
                    data.get("style", row["style"]),
                    data.get("engine", "studio"),
                    text(data.get("prompt", ""), 2000, True),
                )
            else:
                require(image.size == (project["side"], project["side"]), "bad_size")
                plate = None
                if row["source"] and row["mask"]:
                    plate = row["source"], row["mask"]
                    old = Image.open(io.BytesIO(plate[0])).convert("RGB")
                    mask = Image.open(io.BytesIO(plate[1])).convert("L")
                else:
                    # A crash can precede the first save. Recreate only this
                    # version's local plate, never resubmit the external job.
                    require(
                        row["state"] == "failed"
                        and row["source"] is None
                        and row["mask"] is None,
                        "missing_reference",
                    )
                    original = one(db, "SELECT original FROM items WHERE id=?", iid)[
                        "original"
                    ]
                    old, mask, _ = layout(original, row["style"], project["side"])
                out = self.result(old, mask, image, plate=plate)
                db.execute(
                    """INSERT INTO versions(iid,v,style,engine,prompt,created,state)
                           VALUES(?,?,?,'upload','',?,'queued')""",
                    (iid, v, row["style"], now()),
                )
                self.save_result(db, iid, v, out, 0)
            db.execute("UPDATE items SET current=? WHERE id=?", (v, iid))
            self.event(
                db,
                pid,
                "revised" if image is None else "uploaded",
                sku=row["sku"],
                version=v,
            )

    def media(self, iid, version, part):
        require(part in ("source", "mask", "thumb", "image"), "not_found", 404)
        with self.connect() as db:
            data = one(
                db, f"SELECT {part} FROM versions WHERE iid=? AND v=?", iid, version
            )[0]
            require(data is not None, "not_found", 404)
            return data

    def start_round(self, pid):
        with self.connect(True) as db:
            self.project(db, pid)
            active = self.active(db, pid)
            if active:
                return active["id"]
            self.project(db, pid, editable=True)
            rows = db.execute(
                "SELECT i.id,i.current,v.state,v.qc"
                + JOIN
                + "WHERE i.pid=? ORDER BY i.rowid",
                (pid,),
            ).fetchall()
            require(
                all(r["state"] in ("ready", "approved") for r in rows),
                "unresolved",
                409,
            )
            todo = {
                r["id"]: r["current"]
                for r in rows
                if r["state"] == "ready" and r["qc"] and json.loads(r["qc"])["passed"]
            }
            require(
                todo and len(todo) == sum(r["state"] == "ready" for r in rows),
                "unresolved",
                409,
            )
            rid = uid()
            db.execute(
                "INSERT INTO rounds(id,pid,selection,created) VALUES(?,?,?,?)",
                (rid, pid, dump(todo), now()),
            )
            db.executemany(
                "UPDATE versions SET state='review' WHERE iid=? AND v=?", todo.items()
            )
            self.event(db, pid, "sent_for_review", count=len(todo))
            return rid

    def cancel(self, pid, rid):
        with self.connect(True) as db:
            active = self.active(db, pid)
            require(active and active["id"] == rid, "stale", 409)
            db.execute("UPDATE rounds SET voided=? WHERE id=?", (now(), rid))
            db.executemany(
                "UPDATE versions SET state='ready' WHERE iid=? AND v=? AND state='review'",
                json.loads(active["selection"]).items(),
            )
            self.event(db, pid, "recalled")

    def packet(self, pid, rid, lang):
        import base64

        with self.connect() as db:
            p = self.project(db, pid)
            active = self.active(db, pid)
            require(active and active["id"] == rid, "stale", 409)
            items = []
            for row in db.execute(
                "SELECT i.id,i.sku,i.current,v.image"
                + JOIN
                + "WHERE i.pid=? AND v.state='review' ORDER BY i.rowid",
                (pid,),
            ):
                small = preview(Image.open(io.BytesIO(row["image"])), 1120)
                items.append(
                    dict(
                        id=row["id"],
                        sku=row["sku"],
                        version=row["current"],
                        preview="data:image/jpeg;base64,"
                        + base64.b64encode(small).decode(),
                    )
                )
            require(
                {x["id"]: x["version"] for x in items}
                == json.loads(active["selection"]),
                "stale",
                409,
            )
            return dict(
                project_id=pid,
                title=p["title"],
                client=p["client"],
                brief=p["brief"],
                lang=lang,
                round_id=rid,
                items=items,
            )

    def feedback(self, pid, data):
        require(data.get("project_id") == pid, "wrong_project", 409)
        reviewer = text(data.get("reviewer"), 80)
        rid = text(data.get("round_id"), 64)
        answers = data.get("items")
        require(isinstance(answers, list) and 1 <= len(answers) <= 50, "invalid_review")
        selection, rows = {}, []
        for item in answers:
            require(isinstance(item, dict), "invalid_review")
            iid = text(item.get("id"), 64)
            version = integer(item.get("version"), 1, 10000)
            require(iid not in selection, "invalid_review")
            selection[iid] = version
            action = item.get("decision")
            require(action in ("approved", "changes"), "invalid_review")
            note = text(item.get("note", ""), 1000, optional=action == "approved")
            x, y = item.get("x"), item.get("y")
            require(
                (x is None and y is None)
                or all(
                    type(z) in (int, float) and 0 <= z <= 1 and math.isfinite(z)
                    for z in (x, y)
                ),
                "invalid_review",
            )
            rows.append((action, reviewer, note, x, y, iid, version))
        record = dump(sorted(rows, key=lambda s: s[-2]))
        with self.connect(True) as db:
            r = one(db, "SELECT * FROM rounds WHERE pid=? AND id=?", pid, rid)
            require(
                not r["voided"] and json.loads(r["selection"]) == selection,
                "stale",
                409,
            )
            if r["reply"] == record:
                return False
            require(not r["reply"], "stale", 409)
            for row in rows:
                change = db.execute(
                    """UPDATE versions SET state=?,reviewer=?,note=?,x=?,y=?
                    WHERE iid=? AND v=? AND state='review' AND EXISTS(
                    SELECT 1 FROM items WHERE id=iid AND current=v AND pid=?)""",
                    (*row, pid),
                )
                require(change.rowcount == 1, "stale", 409)
            db.execute("UPDATE rounds SET reply=? WHERE id=?", (record, rid))
            self.event(
                db,
                pid,
                "reviewed",
                reviewer=reviewer,
                approved=sum(r[0] == "approved" for r in rows),
                count=len(rows),
            )
        return True

    def package(self, pid):
        import hashlib

        with self.connect(True) as db:
            p = self.project(db, pid)
            prior = db.execute(
                "SELECT details FROM exports WHERE pid=?", (pid,)
            ).fetchone()
            if prior:
                return json.loads(prior[0])
            self.project(db, pid, editable=True)
            assets = []
            for row in db.execute(
                "SELECT i.id,i.sku,i.current,v.state,v.image,v.qc"
                + JOIN
                + "WHERE i.pid=? ORDER BY i.rowid",
                (pid,),
            ):
                require(
                    row["state"] == "approved"
                    and row["image"]
                    and json.loads(row["qc"])["passed"],
                    "not_approved",
                    409,
                )
                path = f"{len(assets) + 1:02d}-{row['sku']}-v{row['current']:02d}.png"
                assets.append(
                    dict(
                        name=path,
                        sku=row["sku"],
                        id=row["id"],
                        version=row["current"],
                        sha256=hashlib.sha256(row["image"]).hexdigest(),
                        bytes=len(row["image"]),
                    )
                )
            require(assets, "not_approved", 409)
            aid, stamp = uid(), now()
            pack = dict(
                id=aid,
                project_id=pid,
                title=p["title"],
                created=stamp,
                side=p["side"],
                files=assets,
            )
            db.execute(
                "INSERT INTO exports VALUES(?,?,?,?)", (aid, pid, stamp, dump(pack))
            )
            self.event(db, pid, "packed", count=len(assets))
            return pack

    def exported(self, pid, aid):
        with self.connect() as db:
            row = one(db, "SELECT details FROM exports WHERE pid=? AND id=?", pid, aid)
            return json.loads(row["details"])

    def confirm(self, pid, data):
        require(data.get("project_id") == pid, "wrong_project", 409)
        aid = text(data.get("delivery_id"), 64)
        person = text(data.get("recipient"), 80)
        with self.connect(True) as db:
            pack = one(db, "SELECT details FROM exports WHERE pid=? AND id=?", pid, aid)
            require(
                data.get("digests")
                == [r["sha256"] for r in json.loads(pack[0])["files"]],
                "invalid_receipt",
                409,
            )
            p = self.project(db, pid)
            if p["confirmed"]:
                require(p["receipt"] == person, "sealed", 409)
                return False
            db.execute(
                "UPDATE projects SET receipt=?,confirmed=? WHERE id=?",
                (person, now(), pid),
            )
            self.event(db, pid, "received", recipient=person)
        return True

    def archive(self, pid, archived):
        require(type(archived) is bool, "bad_text")
        with self.connect(True) as db:
            self.project(db, pid)
            require(
                not db.execute(
                    "SELECT 1"
                    + JOIN
                    + "WHERE i.pid=? AND v.state IN ('queued','running','review')",
                    (pid,),
                ).fetchone(),
                "locked",
                409,
            )
            db.execute(
                "UPDATE projects SET archived=? WHERE id=?", (int(archived), pid)
            )
            self.event(db, pid, "archive" if archived else "restore")
