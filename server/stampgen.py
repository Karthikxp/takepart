#!/usr/bin/env python3
"""
stampgen.py - photo -> collectible "stamp" poster (TakePart)

Pipeline
  1. load + EXIF-fix the user's photo
  2. cover-crop it to the poster frame (+ a margin so the subject can break out)
  3. segment a foreground subject (rembg if installed, else saliency + GrabCut)
  4. stylize: local contrast, S-curve, saturation, posterize, sharpen,
     optional duotone palette, halftone screen, film grain
  5. compose on black: photo split into vertical panels, foreground cut-out
     overlapping the gutters/frame, editorial typography block
  6. stamp the provenance footer (serial, date, HMAC code) + PNG metadata

Frames (see frames.py): panels | postage | film | polaroid | ticket

Usage (CLI)
  python stampgen.py photo.jpg -o stamp.png \
      --title "Hagiwara" --subtitle "Tea Garden Drive" \
      --venue "Japanese Tea Garden" --city "San Francisco, CA 94118" \
      --area "Golden Gate Park" --date 2026-02-26 --serial 303 \
      --blurb "Short description of the place or event ..."

Usage (library)
  from stampgen import StampMeta, StampStyle, generate_stamp
  img, info = generate_stamp("photo.jpg", StampMeta(title="..."), StampStyle())
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import io
import json
import os
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional, Union

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin

PhotoInput = Union[str, os.PathLike, bytes, Image.Image]

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

# Layout is authored on a 1125 x 1098 "unit" canvas and multiplied by style.scale.
REF_W, REF_H = 1125, 1098
BOX = (203, 160, 935, 718)  # photo frame: x0, y0, x1, y1 (units)

PALETTES = {  # gradient maps, dark -> light
    "noir": [(0, 0, 0), (255, 255, 255)],
    "sunset": [(10, 5, 30), (150, 30, 90), (255, 120, 60), (255, 230, 170)],
    "matcha": [(5, 15, 10), (30, 90, 50), (150, 200, 90), (240, 250, 200)],
    "cyanotype": [(2, 10, 35), (20, 70, 140), (120, 190, 230), (245, 250, 255)],
}


@dataclass
class StampMeta:
    title: str
    subtitle: str = ""
    venue: str = ""          # e.g. "Japanese Tea Garden"
    city: str = ""           # e.g. "San Francisco, CA 94118"
    area: str = ""           # bottom-right label, e.g. "Golden Gate Park"
    blurb: str = ""          # small paragraph (place/event description)
    when: Optional[datetime] = None
    serial: int = 1          # the Nth stamp minted for this place/event
    code: str = ""           # provenance code (see make_stamp_code)
    edition: str = ""        # e.g. "LTD 012/500" for seasonal drops
    mark: str = ""           # e.g. "FOUNDER", "HIDDEN SPOT", "REAL ONE"
    caption: str = ""        # the user's own one-liner (graffiti caption on the collector sheet)
    handle: str = ""         # owner handle, printed on the collector sheet
    crowd: int = 0           # how many people had stamped this place when it was minted
    time_label: str = ""     # local time of the check-in, e.g. "1730"
    sticker: str = ""        # collector-sheet doodle: first_fire | ear_damage | locked_in (auto when empty)


@dataclass
class StampStyle:
    scale: float = 2.0                 # output = 1125*scale x 1098*scale px
    frame: str = "panels"              # panels | postage | film | polaroid | ticket | collector  (see frames.py)
    palette: str = "none"              # none | noir | sunset | matcha | cyanotype
    palette_stops: Optional[list] = None  # explicit gradient stops, overrides `palette`
    palette_mix: float = 0.9
    clahe: float = 2.2                 # local contrast strength
    contrast: float = 0.35             # S-curve strength 0..1
    saturation: float = 1.35
    posterize_colors: int = 28
    posterize_mix: float = 0.45
    sharpen: float = 0.9
    grain: float = 9.0                 # noise sigma (0-255 scale)
    halftone: float = 0.16             # dot screen strength
    halftone_pitch: float = 3.2        # units
    breakout: bool = True              # foreground overlaps gutters/frame
    backend: str = "auto"              # auto | rembg | saliency | none
    gutters: tuple = (0.198, 0.781)    # gutter centres, fraction of frame width
    gutter_w: float = 0.019            # gutter width, fraction of frame width
    margin: Optional[tuple] = None     # breakout room (units): left, top, right, bottom; None = frame default
    seed: int = 7
    focus: tuple = (0.5, 0.5)          # which part of the photo to keep when cropping
    bg: tuple = (9, 9, 10)


# --------------------------------------------------------------------------
# Provenance
# --------------------------------------------------------------------------

def make_stamp_code(secret: bytes, *, checkin_id: str, user_id: str, place_id: str,
                    ts_iso: str, photo_bytes: bytes) -> str:
    """HMAC over a *validated* check-in. Keep `secret` on the server only.
    Printing it on the stamp is cosmetic; the real proof is the server-side
    lookup 'does this code exist for this check-in?'."""
    msg = "|".join([checkin_id, user_id, place_id, ts_iso,
                    hashlib.sha256(photo_bytes).hexdigest()]).encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()[:10].upper()


# --------------------------------------------------------------------------
# Image helpers
# --------------------------------------------------------------------------

def load_photo(src: PhotoInput) -> tuple[np.ndarray, bytes]:
    """-> RGB uint8 array (EXIF-rotated, long side <= 3600), raw bytes."""
    if isinstance(src, Image.Image):
        buf = io.BytesIO()
        src.save(buf, "PNG")
        raw, im = buf.getvalue(), src
    else:
        raw = bytes(src) if isinstance(src, (bytes, bytearray)) else Path(src).read_bytes()
        im = Image.open(io.BytesIO(raw))
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((3600, 3600), Image.LANCZOS)
    return np.asarray(im), raw


def cover_crop(arr: np.ndarray, w: int, h: int, focus=(0.5, 0.5)) -> np.ndarray:
    """Scale to fully cover (w, h), crop around `focus`."""
    H, W = arr.shape[:2]
    s = max(w / W, h / H)
    nw, nh = max(w, round(W * s)), max(h, round(H * s))
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
    r = cv2.resize(arr, (nw, nh), interpolation=interp)
    x0 = int(np.clip(focus[0] * nw - w / 2, 0, nw - w))
    y0 = int(np.clip(focus[1] * nh - h / 2, 0, nh - h))
    return np.ascontiguousarray(r[y0:y0 + h, x0:x0 + w])


def _norm(x: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(x, 2), np.percentile(x, 98)
    return np.clip((x - lo) / (hi - lo + 1e-8), 0, 1).astype(np.float32)


# --------------------------------------------------------------------------
# Foreground segmentation
# --------------------------------------------------------------------------

def _spectral_residual(ch: np.ndarray, size: int = 128) -> np.ndarray:
    g = cv2.resize(ch.astype(np.float32), (size, size), interpolation=cv2.INTER_AREA)
    f = np.fft.fft2(g)
    log_amp, phase = np.log(np.abs(f) + 1e-8), np.angle(f)
    resid = log_amp - cv2.blur(log_amp.astype(np.float32), (3, 3))
    sal = np.abs(np.fft.ifft2(np.exp(resid + 1j * phase))) ** 2
    return cv2.GaussianBlur(sal.astype(np.float32), (0, 0), 3)


def mask_saliency(rgb: np.ndarray) -> np.ndarray:
    """No-model fallback: spectral-residual saliency + local detail, refined by GrabCut."""
    h, w = rgb.shape[:2]
    k = 320 / max(h, w)
    small = cv2.resize(rgb, (max(8, round(w * k)), max(8, round(h * k))), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2LAB).astype(np.float32)
    sal = sum(_spectral_residual(lab[..., i]) for i in range(3))
    sal = _norm(cv2.resize(sal, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_CUBIC))
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    detail = _norm(cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), 4))
    score = 0.65 * sal + 0.35 * detail

    thr = cv2.threshold((score * 255).astype(np.uint8), 0, 255,
                        cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0] / 255.0
    m = np.full(score.shape, cv2.GC_PR_BGD, np.uint8)
    m[score < thr * 0.5] = cv2.GC_BGD
    m[score >= thr] = cv2.GC_PR_FGD
    m[score >= thr + (1 - thr) * 0.6] = cv2.GC_FGD
    if (m == cv2.GC_BGD).sum() < 50 or (m == cv2.GC_FGD).sum() < 50:
        return np.zeros((h, w), np.float32)
    try:
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), m, None, bgd, fgd, 4,
                    cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        pass
    fg = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return cv2.resize(fg.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)


def mask_rembg(rgb: np.ndarray) -> np.ndarray:
    from rembg import remove, new_session  # pip install rembg
    out = remove(Image.fromarray(rgb), session=new_session("isnet-general-use"), only_mask=True)
    return np.asarray(out, np.float32) / 255.0


_REMBG_FAILED = False  # remember a failed import/model load so servers don't retry per request


def foreground_mask(rgb: np.ndarray, backend: str = "auto") -> tuple[np.ndarray, str]:
    global _REMBG_FAILED
    if backend == "none":
        return np.zeros(rgb.shape[:2], np.float32), "none"
    if backend == "rembg" or (backend == "auto" and not _REMBG_FAILED):
        try:
            return mask_rembg(rgb), "rembg"
        except Exception as e:  # not installed / model download blocked
            if backend == "rembg":
                raise
            _REMBG_FAILED = True
            print(f"[stampgen] rembg unavailable ({type(e).__name__}); using saliency fallback",
                  file=sys.stderr)
    return mask_saliency(rgb), "saliency"


def refine_breakout_mask(mask: np.ndarray, margins: tuple, scale: float, seed: int = 7) -> np.ndarray:
    """Clean the cut-out: fill small holes, keep only blobs that touch the frame, drop absurd
    coverage, fade the outer margin edge with a ragged (foliage-like) boundary, crisp print edges.
    margins = (left, top, right, bottom) in px."""
    h, w = mask.shape
    mL, mT, mR, mB = margins
    m = (mask > 0.5).astype(np.uint8)

    # fill holes smaller than ~1.5% of the area (water gaps, window panes ...)
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is not None:
        for c, hh in zip(cnts, hier[0]):
            if hh[3] != -1 and cv2.contourArea(c) < 0.015 * h * w:
                cv2.drawContours(m, [c], -1, 1, thickness=-1)

    # keep blobs that overlap the frame itself (not ones living only in the margin)
    _, labels = cv2.connectedComponents(m)
    keep = set(np.unique(labels[mT:h - mB, mL:w - mR])) - {0}
    m = np.isin(labels, list(keep)).astype(np.float32) if keep else np.zeros((h, w), np.float32)
    if m.mean() > 0.7:  # segmentation selected everything -> no useful cut-out
        return np.zeros((h, w), np.float32)

    # ragged fade across the margin so cut-outs don't end on a straight line
    xs, ys = np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32)
    tl = np.clip(xs / mL, 0, 1) if mL else np.ones(w, np.float32)
    tr = np.clip((w - 1 - xs) / mR, 0, 1) if mR else np.ones(w, np.float32)
    tt = np.clip(ys / mT, 0, 1) if mT else np.ones(h, np.float32)
    tb = np.clip((h - 1 - ys) / mB, 0, 1) if mB else np.ones(h, np.float32)
    fade = np.minimum(np.minimum(tl, tr)[None, :], np.minimum(tt, tb)[:, None])
    rng = np.random.default_rng(seed)
    noise = cv2.GaussianBlur(rng.random((h, w), dtype=np.float32), (0, 0), 7 * scale)
    noise = (noise - noise.min()) / (np.ptp(noise) + 1e-8)
    m *= (fade * 1.3 - 0.15 > noise * 0.9).astype(np.float32)

    m = cv2.GaussianBlur(m, (0, 0), 1.1 * scale)
    return np.clip((m - 0.5) * 3.0 + 0.5, 0, 1)


# --------------------------------------------------------------------------
# Stylization
# --------------------------------------------------------------------------

def _gradient_lut(stops: list) -> np.ndarray:
    xs = np.linspace(0, 255, len(stops))
    st = np.array(stops, np.float32)
    return np.stack([np.interp(np.arange(256), xs, st[:, c]) for c in range(3)], 1).astype(np.uint8)


def _posterize(rgb: np.ndarray, k: int) -> np.ndarray:
    """k-means palette on a subsample; map every pixel via a 32^3 colour LUT (fast)."""
    sub = cv2.resize(rgb, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA).reshape(-1, 3)
    data = sub.astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, _, centers = cv2.kmeans(data, k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    g = (np.arange(32) * 8 + 4).astype(np.float32)
    grid = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
    d = ((grid[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
    lut = centers[d.argmin(1)].astype(np.uint8)
    idx = ((rgb[..., 0] >> 3).astype(np.int32) << 10) | ((rgb[..., 1] >> 3).astype(np.int32) << 5) \
        | (rgb[..., 2] >> 3).astype(np.int32)
    return lut[idx]


def stylize(rgb: np.ndarray, st: StampStyle) -> np.ndarray:
    rng = np.random.default_rng(st.seed)
    h, w = rgb.shape[:2]
    out = rgb

    # local contrast on luminance
    lab = cv2.cvtColor(out, cv2.COLOR_RGB2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=st.clahe, tileGridSize=(8, 8)).apply(lab[..., 0])
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)

    # S-curve (smoothstep blend) + slight black crush
    x = np.linspace(0, 1, 256, dtype=np.float32)
    y = (1 - st.contrast) * x + st.contrast * (3 * x ** 2 - 2 * x ** 3)
    y = np.clip((y - 0.03) / 0.97, 0, 1)
    out = cv2.LUT(out, (y * 255).astype(np.uint8))

    # saturation
    hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * st.saturation, 0, 255)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)

    # flatten micro-noise but keep edges, then posterize blend
    out = cv2.bilateralFilter(out, 9, 40, 9)
    if st.posterize_mix > 0 and st.posterize_colors >= 2:
        out = cv2.addWeighted(out, 1 - st.posterize_mix,
                              _posterize(out, st.posterize_colors), st.posterize_mix, 0)

    # unsharp
    if st.sharpen > 0:
        blur = cv2.GaussianBlur(out, (0, 0), max(1.0, min(h, w) * 0.0015))
        out = cv2.addWeighted(out, 1 + st.sharpen, blur, -st.sharpen, 0)

    # gradient-map palette (seasonal / limited editions)
    if st.palette_stops or st.palette != "none":
        lum = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
        mapped = _gradient_lut(st.palette_stops or PALETTES[st.palette])[lum]
        out = cv2.addWeighted(out, 1 - st.palette_mix, mapped, st.palette_mix, 0)

    f = out.astype(np.float32)
    lum = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0

    # halftone screen at 45 deg (darkens between dots -> screen-print feel)
    if st.halftone > 0:
        pitch = st.halftone_pitch * st.scale
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        c, s = np.cos(np.pi / 4), np.sin(np.pi / 4)
        u, v = (xx * c + yy * s) / pitch, (-xx * s + yy * c) / pitch
        pattern = (np.cos(2 * np.pi * u) + np.cos(2 * np.pi * v)) * 0.25 + 0.5
        dots = np.clip((lum - pattern) * 6 + 0.5, 0, 1)
        f *= (1 - st.halftone * (1 - dots))[..., None]

    # film grain, strongest in mid-tones
    if st.grain > 0:
        noise = rng.normal(0, st.grain, (h, w)).astype(np.float32)
        f += (noise * (1 - 0.6 * np.abs(2 * lum - 1)))[..., None]

    return np.clip(f, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------
# Typography
# --------------------------------------------------------------------------

_FONT_DIRS = [Path(__file__).parent / "fonts", Path("/usr/share/fonts"), Path("/Library/Fonts"),
              Path.home() / "Library/Fonts", Path.home() / ".fonts", Path("C:/Windows/Fonts")]
_FONT_PREFS = {
    # ./fonts ships Syne ExtraBold + Space Grotesk (both OFL, same families the app uses) so output
    # is identical on every machine. Later entries are only fallbacks.
    "display": ["Syne_800ExtraBold.ttf", "ArchivoBlack-Regular.ttf", "Inter-Black.otf",
                "Montserrat-Black.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf",
                "DejaVuSans-Bold.ttf"],
    "text": ["SpaceGrotesk_500Medium.ttf", "Inter-Medium.otf", "Inter-Regular.otf",
             "LiberationSans-Regular.ttf", "Arial.ttf", "arial.ttf", "DejaVuSans.ttf"],
    "sheet": ["InterTight_700Bold.ttf", "Inter-Bold.otf", "LiberationSans-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "sheetx": ["InterTight_800ExtraBold.ttf", "InterTight_700Bold.ttf", "LiberationSans-Bold.ttf", "arialbd.ttf"],
    "sheetm": ["InterTight_500Medium.ttf", "InterTight_700Bold.ttf", "LiberationSans-Regular.ttf", "arial.ttf"],
    "graffiti": ["SedgwickAveDisplay_400Regular.ttf", "Syne_800ExtraBold.ttf", "arialbd.ttf"],
    "bold": ["SpaceGrotesk_700Bold.ttf", "Inter-Bold.otf", "LiberationSans-Bold.ttf",
             "Arial Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}


@lru_cache(maxsize=1)
def _font_index() -> dict:
    idx = {}
    for d in _FONT_DIRS:
        if d.exists():
            for root, _, files in os.walk(d):
                for f in files:
                    idx.setdefault(f, os.path.join(root, f))
    return idx


@lru_cache(maxsize=None)
def get_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    idx = _font_index()
    for name in _FONT_PREFS[kind]:
        if name in idx:
            return ImageFont.truetype(idx[name], size)
    return ImageFont.load_default(size)


def _tw(font, text: str, tracking: float = 0.0) -> float:
    if tracking == 0:
        return font.getlength(text)
    return sum(font.getlength(ch) for ch in text) + tracking * max(len(text) - 1, 0)


def _draw(d: ImageDraw.ImageDraw, x: float, y: float, text: str, font, fill, tracking: float = 0.0,
          align: str = "left") -> float:
    """Draw on baseline y. Returns width."""
    w = _tw(font, text, tracking)
    if align == "right":
        x -= w
    if tracking == 0:
        d.text((x, y), text, font=font, fill=fill, anchor="ls")
    else:
        for ch in text:
            d.text((x, y), ch, font=font, fill=fill, anchor="ls")
            x += font.getlength(ch) + tracking
    return w


def _fit_size(kind: str, text: str, target_w: float, lo: int, hi: int) -> int:
    base = get_font(kind, 100)
    s = int(100 * target_w / max(_tw(base, text), 1))
    return int(np.clip(s, lo, hi))


def _wrap(text: str, font, first_w: float, rest_w: float, tracking: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        limit = first_w if not lines else rest_w
        if _tw(font, trial, tracking) <= limit or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _plus(d, cx, cy, r, t, fill):
    d.line([(cx - r, cy), (cx + r, cy)], fill=fill, width=max(1, round(t)))
    d.line([(cx, cy - r), (cx, cy + r)], fill=fill, width=max(1, round(t)))


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def generate_stamp(photo: PhotoInput, meta: StampMeta, style: Optional[StampStyle] = None, *,
                   mask: Optional[np.ndarray] = None,
                   segment_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None
                   ) -> tuple[Image.Image, dict]:
    """
    mask       optional float32 HxW (0..1) in *photo* space; overrides segmentation.
    segment_fn optional custom segmenter: rgb uint8 -> float mask (plug a depth model here).
    """
    from frames import FRAMES  # lazy: frames.py imports helpers from this module

    st = style or StampStyle()
    if st.frame not in FRAMES:
        raise ValueError(f"unknown frame {st.frame!r}; choose from {sorted(FRAMES)}")
    fr = FRAMES[st.frame]
    t0 = time.time()
    rgb, raw = load_photo(photo)
    S = st.scale
    bx0, by0, bx1, by1 = (round(v * S) for v in fr.box)
    mL, mT, mR, mB = (round(v * S) for v in (st.margin if st.margin is not None else fr.margin))
    ew, eh = (bx1 - bx0) + mL + mR, (by1 - by0) + mT + mB

    base = cover_crop(rgb, ew, eh, st.focus)  # photo covering frame window + breakout margin

    backend = "none"
    fg = None
    if st.breakout and fr.breakout:
        if mask is not None:
            m = cover_crop((np.clip(mask, 0, 1) * 255).astype(np.uint8)[..., None], ew, eh, st.focus)
            raw_mask, backend = m[..., 0].astype(np.float32) / 255.0, "provided"
        elif segment_fn is not None:
            raw_mask, backend = segment_fn(base).astype(np.float32), "custom"
        else:
            raw_mask, backend = foreground_mask(base, st.backend)
        fg = refine_breakout_mask(raw_mask, (mL, mT, mR, mB), S, st.seed)

    styled = stylize(base, st)
    img = fr.render(base, styled, fg, meta, st, (mL, mT, mR, mB))

    info = {"size": img.size, "backend": backend, "frame": st.frame,
            "seconds": round(time.time() - t0, 2), "stamp_code": meta.code,
            "breakout_pixels": int((fg > 0.5).sum()) if fg is not None else 0}
    return img, info


def save_png(img: Image.Image, path, meta: StampMeta, info: dict) -> None:
    pi = PngImagePlugin.PngInfo()
    pi.add_text("stamp_code", meta.code)
    pi.add_text("stamp_meta", json.dumps({
        "title": meta.title, "serial": meta.serial, "code": meta.code,
        "when": (meta.when or datetime.now(timezone.utc)).isoformat()}))
    img.save(path, "PNG", pnginfo=pi)  # no optimize=True: much slower, tiny gain


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _cli() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo")
    ap.add_argument("-o", "--out", default="stamp.png")
    ap.add_argument("--meta", help="JSON file with StampMeta fields (CLI flags override)")
    for f in ("title", "subtitle", "venue", "city", "area", "blurb"):
        ap.add_argument(f"--{f}")
    ap.add_argument("--date", help="ISO date, e.g. 2026-02-26")
    ap.add_argument("--serial", type=int)
    ap.add_argument("--checkin-id", default="dev-checkin")
    ap.add_argument("--user-id", default="dev-user")
    ap.add_argument("--place-id", default="dev-place")
    ap.add_argument("--frame", default="panels", help="panels | postage | film | polaroid | ticket")
    ap.add_argument("--edition", default="")
    ap.add_argument("--mark", default="")
    ap.add_argument("--palette", choices=["none", *PALETTES], default="none")
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--backend", choices=["auto", "rembg", "saliency", "none"], default="auto")
    ap.add_argument("--no-breakout", action="store_true")
    ap.add_argument("--mask", help="grayscale mask image (white = foreground that breaks out)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    md = json.loads(Path(a.meta).read_text()) if a.meta else {}
    for f in ("title", "subtitle", "venue", "city", "area", "blurb", "serial", "edition", "mark"):
        if getattr(a, f) not in (None, ""):
            md[f] = getattr(a, f)
    if "title" not in md:
        ap.error("--title (or --meta with a title) is required")
    when = datetime.fromisoformat(a.date) if a.date else (
        datetime.fromisoformat(md["when"]) if "when" in md else datetime.now(timezone.utc))
    md.pop("when", None)
    meta = StampMeta(**md, when=when)

    raw = Path(a.photo).read_bytes()
    meta.code = meta.code or make_stamp_code(
        os.environ.get("STAMP_SECRET", "dev-secret").encode(), checkin_id=a.checkin_id,
        user_id=a.user_id, place_id=a.place_id, ts_iso=when.isoformat(), photo_bytes=raw)

    style = StampStyle(scale=a.scale, frame=a.frame, palette=a.palette, backend=a.backend,
                       breakout=not a.no_breakout, seed=a.seed)
    mask = None
    if a.mask:
        mask = np.asarray(Image.open(a.mask).convert("L"), np.float32) / 255.0
    img, info = generate_stamp(raw, meta, style, mask=mask)
    save_png(img, a.out, meta, info)
    print(json.dumps({**info, "out": a.out}))


if __name__ == "__main__":
    _cli()
