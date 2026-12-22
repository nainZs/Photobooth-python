"""Photobooth jarak jauh. Jalanin: python app.py, lalu buka http://localhost:5000"""
import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from strip import compose, process_photo

BASE = Path(__file__).resolve().parent
ROOMS = BASE / "rooms"
STATIC = BASE / "static"

POSES = 4
LEAD = 5            # detik dari tombol start ke foto pertama
INTERVAL = 4        # detik antar foto
ONLINE_FOR = 6      # dianggap offline kalau nggak ada kabar selama ini
KEEP_FOR = 3 * 24 * 3600   # foto dihapus setelah 3 hari
MAX_ROOMS = 200     # biar disk server nggak dipenuhin orang iseng

app = Flask(__name__, static_folder=str(STATIC))
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
lock = threading.RLock()
live = {}           # room -> {"seen": {side: waktu}, "run": {...}}


# ---------- penyimpanan ----------

def room_dir(room):
    if not re.fullmatch(r"[a-z0-9]{10}", room):
        abort(404)
    path = ROOMS / room
    if not (path / "meta.json").exists():
        abort(404)
    return path


def read_meta(path):
    return json.loads((path / "meta.json").read_text("utf-8"))


def write_file(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_meta(path, meta):
    write_file(path / "meta.json", json.dumps(meta).encode("utf-8"))


def photo(path, side, i):
    return path / f"{side}{i}.jpg"


def shots(path, side):
    """Versi tiap foto (0 = belum ada)."""
    files = [photo(path, side, i) for i in range(POSES)]
    return [f.stat().st_mtime_ns // 1_000_000 if f.exists() else 0 for f in files]


def room_live(room):
    return live.setdefault(room, {"seen": {}, "run": None})


def who(meta):
    token = request.headers.get("X-Token", "")
    for side in ("a", "b"):
        saved = meta["tokens"].get(side)
        if saved and secrets.compare_digest(saved.encode(), token.encode()):
            return side
    abort(403)


def cleanup():
    if not ROOMS.exists():
        return
    for path in ROOMS.iterdir():
        if path.is_dir() and time.time() - path.stat().st_mtime > KEEP_FOR:
            shutil.rmtree(path, ignore_errors=True)
            live.pop(path.name, None)


# ---------- halaman ----------

@app.get("/")
@app.get("/r/<room>")
def page(room=None):
    return send_from_directory(STATIC, "index.html")


# ---------- API ----------

@app.post("/api/rooms")
def create_room():
    with lock:
        cleanup()
        if ROOMS.exists() and sum(1 for _ in ROOMS.iterdir()) >= MAX_ROOMS:
            return jsonify(error="Booth lagi penuh, coba lagi nanti."), 503
        room = "".join(secrets.choice("abcdefghijkmnpqrstuvwxyz23456789") for _ in range(10))
        path = ROOMS / room
        path.mkdir(parents=True)
        write_meta(path, {"tokens": {}, "cities": {}})
    return jsonify(room=room)


@app.post("/api/rooms/<room>/join")
def join(room):
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    city = str(body.get("city") or "").strip()[:20]
    token = request.headers.get("X-Token", "")
    with lock:
        path = room_dir(room)
        meta = read_meta(path)
        side = next((s for s, t in meta["tokens"].items() if t == token), None)
        if side is None:
            side = next((s for s in ("a", "b") if s not in meta["tokens"]), None)
            if side is None:
                return jsonify(error="Booth ini udah diisi dua orang."), 409
            token = meta["tokens"][side] = secrets.token_urlsafe(18)
        meta["cities"][side] = city
        write_meta(path, meta)
    return jsonify(side=side, token=token, has_song=(STATIC / "song.mp3").exists())


@app.get("/api/rooms/<room>/state")
def state(room):
    with lock:
        path = room_dir(room)
        meta = read_meta(path)
        side = who(meta)
        now = time.time()
        info = room_live(room)
        info["seen"][side] = now
        return jsonify(
            now=now,
            interval=INTERVAL,
            run=info["run"],
            cities=meta["cities"],
            online={s: now - info["seen"].get(s, 0) < ONLINE_FOR for s in "ab"},
            shots={s: shots(path, s) for s in "ab"},
        )


@app.post("/api/rooms/<room>/start")
def start(room):
    with lock:
        path = room_dir(room)
        side = who(read_meta(path))
        other = "b" if side == "a" else "a"
        now = time.time()
        info = room_live(room)
        run = info["run"]
        if run and now < run["start_at"] + INTERVAL * (POSES - 1) + 3:
            return jsonify(error="Sesi foto masih jalan."), 409
        sides = [side]
        # Kalau temennya lagi online dan belum selesai, foto barengan.
        if now - info["seen"].get(other, 0) < ONLINE_FOR and not all(shots(path, other)):
            sides.append(other)
        for s in sides:
            for i in range(POSES):
                photo(path, s, i).unlink(missing_ok=True)
        info["run"] = {"id": secrets.token_hex(4), "start_at": now + LEAD, "sides": sides}
        return jsonify(run=info["run"])


@app.post("/api/rooms/<room>/shot/<int:i>")
def upload(room, i):
    if i >= POSES:
        abort(404)
    with lock:
        side = who(read_meta(room_dir(room)))
    try:
        data = process_photo(request.get_data())
    except Exception:
        return jsonify(error="Fotonya nggak kebaca."), 400
    with lock:
        path = room_dir(room)
        write_file(photo(path, side, i), data)
    return jsonify(ok=True)


@app.get("/api/rooms/<room>/photo/<any(a, b):side>/<int:i>")
def get_photo(room, side, i):
    with lock:
        file = photo(room_dir(room), side, i)
        if not file.exists():
            abort(404)
        data = file.read_bytes()
    return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/rooms/<room>/strip.jpg")
def get_strip(room):
    with lock:
        path = room_dir(room)
        if not all(shots(path, "a") + shots(path, "b")):
            return jsonify(error="Strip belum lengkap."), 409
        left, right = ([photo(path, s, i).read_bytes() for i in range(POSES)] for s in "ab")
        cities = read_meta(path)["cities"]
    data = compose(left, right, cities.get("a", ""), cities.get("b", ""))
    return Response(data, mimetype="image/jpeg", headers={
        "Content-Disposition": 'attachment; filename="photobooth.jpg"',
        "Cache-Control": "no-store",
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"\n  Photobooth siap: http://localhost:{port}\n")
    app.run(host="127.0.0.1", port=port, threaded=True)
