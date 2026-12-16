"""TakePart stamp server, test build.

Only the stamp engine is kept: upload a photo, get a stamp back, re-frame it.
There is no sign-in, no database and no presence check. Stamps live in
./data until you delete the folder. Don't expose this to the internet.

    pip install -r requirements.txt
    uvicorn app:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import hashlib
import io
import json
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, ImageOps

import stampgen
from frames import FRAMES, list_frames

DATA = Path(__file__).resolve().parent / "data"
(DATA / "photos").mkdir(parents=True, exist_ok=True)
(DATA / "renders").mkdir(parents=True, exist_ok=True)
(DATA / "stamps").mkdir(parents=True, exist_ok=True)

MAX_UPLOAD = 25 * 1024 * 1024
RENDER_SCALE = 1.0  # 1125 px wide for most frames: plenty for a phone screen, fast to render
_SLOTS = threading.BoundedSemaphore(2)  # rendering is CPU-heavy
_SERIAL_LOCK = threading.Lock()

app = FastAPI(title="TakePart stamp server (test)")


def _stamp_path(sid: str) -> Path:
    if not sid.isalnum():
        raise HTTPException(404, "No such stamp")
    return DATA / "stamps" / f"{sid}.json"


def _load(sid: str) -> dict:
    p = _stamp_path(sid)
    if not p.exists():
        raise HTTPException(404, "No such stamp")
    return json.loads(p.read_text())


def _next_serial() -> int:
    with _SERIAL_LOCK:
        f = DATA / "serial.txt"
        n = int(f.read_text()) + 1 if f.exists() else 1
        f.write_text(str(n))
        return n


def _out(s: dict) -> dict:
    return {**s, "frames": list_frames(), "palettes": ["none", *stampgen.PALETTES]}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/frames")
def frames():
    return {"frames": list_frames(), "palettes": ["none", *stampgen.PALETTES]}


@app.post("/stamps")
async def create_stamp(
    photo: UploadFile = File(...),
    title: str = Form("Untitled"),
    subtitle: str = Form(""),
    caption: str = Form(""),
    handle: str = Form("tester"),
    venue: str = Form(""),
    city: str = Form(""),
    frame: str = Form("collector"),
):
    raw = await photo.read()
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "Photo is larger than 25 MB")
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    except Exception:
        raise HTTPException(400, "That file isn't an image we can read")
    if frame not in FRAMES:
        raise HTTPException(400, f"Unknown frame {frame!r}")

    im.thumbnail((2000, 2000), Image.LANCZOS)
    sid = secrets.token_hex(8)
    im.save(DATA / "photos" / f"{sid}.jpg", "JPEG", quality=90)  # saved without EXIF/GPS

    now = datetime.now(timezone.utc)
    title = title.strip()[:40] or "Untitled"
    s = {
        "id": sid,
        "title": title,
        "subtitle": subtitle.strip()[:60],
        "caption": caption.strip()[:60],
        "handle": handle.strip()[:24] or "tester",
        "venue": venue.strip()[:60] or title,
        "city": city.strip()[:60],
        "serial": _next_serial(),
        "code": hashlib.sha256(f"{sid}{now.isoformat()}".encode()).hexdigest()[:10].upper(),
        "created_at": now.isoformat(),
        "frame": frame,
        "seed": int(sid[:4], 16) % 10_000,
    }
    _stamp_path(sid).write_text(json.dumps(s))
    return _out(s)


@app.get("/stamps/{sid}")
def get_stamp(sid: str):
    return _out(_load(sid))


@app.get("/stamps/{sid}/image")
def stamp_image(sid: str, frame: str = "collector", palette: str = "none"):
    """The stamp rendered in one frame + palette, as JPEG. Rendered once, then cached."""
    s = _load(sid)
    if frame not in FRAMES:
        raise HTTPException(400, f"Unknown frame {frame!r}")
    if palette != "none" and palette not in stampgen.PALETTES:
        raise HTTPException(400, f"Unknown palette {palette!r}")

    out = DATA / "renders" / f"{sid}-{frame}-{palette}.jpg"
    if not out.exists():
        meta = stampgen.StampMeta(
            title=s["title"], subtitle=s["subtitle"], venue=s["venue"], city=s["city"],
            when=datetime.fromisoformat(s["created_at"]), serial=s["serial"], code=s["code"],
            mark="FOUNDER" if s["serial"] == 1 else "", caption=s["caption"], handle=s["handle"],
            time_label=datetime.fromisoformat(s["created_at"]).astimezone().strftime("%H%M"))
        st = stampgen.StampStyle(scale=RENDER_SCALE, frame=frame, palette=palette, seed=s["seed"])
        with _SLOTS:
            img, _ = stampgen.generate_stamp((DATA / "photos" / f"{sid}.jpg").read_bytes(), meta, st)
        img.convert("RGB").save(out, "JPEG", quality=88)
    return Response(out.read_bytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})
