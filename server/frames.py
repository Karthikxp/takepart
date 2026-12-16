"""
frames.py - the collectible frame layouts for stampgen (TakePart).

Every frame renders the SAME validated data (title, serial, date, HMAC code ...) into a different
physical object, so users can flip through looks without changing what the stamp *proves*:

  panels    the original editorial poster: photo cut into panels, subject breaks the gutters
  postage   perforated postage stamp with a rotated postmark + wavy cancellation lines
  film      35mm contact strip: 3 frames of the shot in 3 different treatments, sprocket holes
  polaroid  taped, tilted instant photo with a serial sticker (subject can pop out of the print)
  ticket    admit-one ticket stub with a barcode derived from the stamp code
  collector the TakePart sheet (off-white, wordmark, doodle sticker, photo, graffiti caption)

All canvases are REF_W x REF_H units (x style.scale), so they sit in one grid in the app.
`Frame.box` is the photo window (units); for custom layouts only its size matters.
"""
from __future__ import annotations

import colorsys
import hashlib
import math
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Callable, Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from stampgen import (REF_H, REF_W, StampMeta, StampStyle, _draw, _fit_size, _plus, _tw, _wrap,
                      get_font, stylize)

INK = (244, 244, 240)


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------

def _when(meta: StampMeta) -> datetime:
    return meta.when or datetime.now(timezone.utc)


def _mix(a, b, t: float) -> tuple:
    return tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))


def accent_color(rgb: np.ndarray) -> tuple:
    """Dominant *colourful* hue of the photo (saturation x brightness weighted). Used to tint the
    paper / tape / ticket so every stamp inherits the mood of its photo."""
    small = cv2.resize(rgb, (96, 96), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV).reshape(-1, 3).astype(np.float32)
    w = (hsv[:, 1] / 255.0) * (hsv[:, 2] / 255.0) ** 1.5
    bins = (hsv[:, 0] / 15.0).astype(int) % 12
    score = np.bincount(bins, weights=w, minlength=12)
    k = int(score.argmax())
    if score[k] < 2.0:  # grey / washed-out photo -> house colour
        return (236, 196, 84)
    sel, ww = bins == k, w[bins == k]
    h = float((hsv[sel, 0] * ww).sum() / ww.sum()) / 180.0
    s = float((hsv[sel, 1] * ww).sum() / ww.sum()) / 255.0
    v = float((hsv[sel, 2] * ww).sum() / ww.sum()) / 255.0
    r, g, b = colorsys.hsv_to_rgb(h, max(s, 0.45), max(v, 0.6))
    return (round(r * 255), round(g * 255), round(b * 255))


def _vivid(c, smin: float, vmin: float) -> tuple:
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in c))
    r, g, b = colorsys.hsv_to_rgb(h, max(s, smin), max(v, vmin))
    return (round(r * 255), round(g * 255), round(b * 255))


def _aa(size: tuple, fn: Callable, ss: int = 3) -> Image.Image:
    """Anti-aliased 'L' mask: fn(draw, k) draws at k x resolution, then we downsample."""
    w, h = size
    m = Image.new("L", (w * ss, h * ss), 0)
    fn(ImageDraw.Draw(m), ss)
    return m.resize((w, h), Image.LANCZOS)


def _backdrop(W: int, H: int, st: StampStyle, accent: tuple) -> Image.Image:
    """Near-black background with a soft glow of the photo's accent colour (computed small, upscaled)."""
    w, h = max(8, W // 6), max(8, H // 6)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx / w) - 0.5) ** 2 + ((yy / h) - 0.42) ** 2)
    glow = np.clip(1 - d * 1.55, 0, 1) ** 2.2
    col = np.array(st.bg, np.float32) + glow[..., None] * (np.array(accent, np.float32) * 0.30)
    small = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
    return small.resize((W, H), Image.BICUBIC)


def _shadow(canvas: Image.Image, alpha: Image.Image, xy: tuple, blur: float, off: tuple, opacity: float):
    sh = Image.new("L", canvas.size, 0)
    sh.paste(alpha, (xy[0] + off[0], xy[1] + off[1]))
    sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * opacity))
    canvas.paste((0, 0, 0), (0, 0), sh)


def _cutout_layer(photo: Image.Image, fg: np.ndarray) -> Image.Image:
    rgba = photo.convert("RGBA")
    rgba.putalpha(Image.fromarray((np.clip(fg, 0, 1) * 255).astype(np.uint8)))
    return rgba


def _paste_cutout(canvas: Image.Image, photo: Image.Image, origin: tuple, fg: Optional[np.ndarray]):
    if fg is not None and fg.max() > 0:
        canvas.paste(photo, origin, Image.fromarray((np.clip(fg, 0, 1) * 255).astype(np.uint8)))


def _vtext(canvas: Image.Image, x: float, y: float, text: str, font, fill, tracking: float = 0.0):
    """Text rotated 90deg CCW (reads bottom->top). x = baseline x, y = where the text *starts* (bottom)."""
    w, h = int(_tw(font, text, tracking)) + 6, int(font.size * 1.6)
    tile = Image.new("RGBA", (w, h), (*fill[:3], 0))
    _draw(ImageDraw.Draw(tile), 2, h * 0.72, text, font, (*fill[:3], 255), tracking)
    rot = tile.rotate(90, expand=True, resample=Image.BICUBIC)
    canvas.paste(rot, (int(x - h * 0.72), int(y - rot.height)), rot)


def _ring_text(layer: Image.Image, c: tuple, radius: float, text: str, font, fill):
    n = len(text)
    t = int(font.size * 2)
    for i, ch in enumerate(text):
        a = -90 + 360 * i / n
        tile = Image.new("RGBA", (t, t), (*fill[:3], 0))
        ImageDraw.Draw(tile).text((t / 2, t / 2), ch, font=font, fill=(*fill[:3], 255), anchor="mm")
        tile = tile.rotate(-(a + 90), resample=Image.BICUBIC)
        x = c[0] + radius * math.cos(math.radians(a)) - t / 2
        y = c[1] + radius * math.sin(math.radians(a)) - t / 2
        layer.paste(tile, (int(x), int(y)), tile)


def _tagline(meta: StampMeta) -> str:
    return "  /  ".join(x for x in (meta.mark, meta.edition) if x).upper()


def _footer_items(meta: StampMeta) -> list:
    when = _when(meta)
    return [f"NO.{meta.serial:03d}", when.strftime("%m%d%Y"), (meta.code or "UNVERIFIED")[:10]]


# --------------------------------------------------------------------------
# 1) PANELS - the original poster
# --------------------------------------------------------------------------

def render_panels(raw, styled, fg, meta: StampMeta, st: StampStyle, margin) -> Image.Image:
    S = st.scale
    P = lambda v: v * S
    W, H = round(REF_W * S), round(REF_H * S)
    bx0, by0, bx1, by1 = (round(v * S) for v in PANELS.box)
    mL, mT, mR, mB = margin
    bw, bh = bx1 - bx0, by1 - by0
    ink = INK

    canvas = Image.new("RGB", (W, H), st.bg)
    photo = Image.fromarray(styled)

    frame = photo.crop((mL, mT, mL + bw, mT + bh))
    alpha = Image.new("L", frame.size, 255)
    ad = ImageDraw.Draw(alpha)
    gw = max(1, round(st.gutter_w * bw))
    for g in st.gutters:
        cx = round(g * bw)
        ad.rectangle([cx - gw // 2, 0, cx - gw // 2 + gw - 1, bh], fill=0)
    canvas.paste(frame, (bx0, by0), alpha)
    _paste_cutout(canvas, photo, (bx0 - mL, by0 - mT), fg)

    d = ImageDraw.Draw(canvas)
    box_w = PANELS.box[2] - PANELS.box[0]
    ux0, ux1 = PANELS.box[0], PANELS.box[2]

    title = meta.title.upper()
    tsize = _fit_size("display", title, P(box_w * 0.56), int(P(26)), int(P(92)))
    tw = _draw(d, P(ux0), P(815), title, get_font("display", tsize), ink)
    if meta.subtitle:
        sub = meta.subtitle.upper()
        ssize = min(int(tsize * 0.56), _fit_size("display", sub, tw, int(P(16)), 999))
        _draw(d, P(ux0), P(866), sub, get_font("display", ssize), ink)

    tf_small = get_font("text", int(P(14.5)))
    if meta.venue:
        vw = _draw(d, P(ux0), P(898), meta.venue.upper(), tf_small, ink, tracking=P(0.25))
        _plus(d, P(ux0) + vw + P(22), P(893), P(4), P(1), ink)
    if meta.city:
        _draw(d, P(ux0), P(917), meta.city.upper(), tf_small, ink, tracking=P(0.25))
    if meta.area:
        _draw(d, P(ux1), P(917), meta.area.upper(), get_font("bold", int(P(15.5))), ink, align="right")

    if meta.blurb:
        tf_tiny = get_font("text", int(P(7.2)))
        x0, indent, y = 660, 38, 843
        lines = _wrap(meta.blurb.upper(), tf_tiny, P(ux1 - x0), P(ux1 - x0 - indent), P(0.2))
        for i, ln in enumerate(lines[:6]):
            _draw(d, P(x0 + (indent if i else 0)), P(y + i * 10.5), ln, tf_tiny, ink, tracking=P(0.2))

    when = _when(meta)
    tf_tag = get_font("bold", int(P(8.5)))
    _draw(d, P(944), P(142), when.strftime("%b").upper(), tf_tag, ink)
    _draw(d, P(944), P(152), when.strftime("%Y"), tf_tag, ink)
    _plus(d, P(958), P(166), P(2.5), P(0.9), ink)

    tf_foot = get_font("text", int(P(7.8)))
    for x, txt in zip((660, 767, 884), _footer_items(meta)):
        _draw(d, P(x), P(968), txt, tf_foot, ink, tracking=P(0.4))
    if _tagline(meta):
        _draw(d, P(660), P(988), _tagline(meta), tf_foot, ink, tracking=P(0.6))
    return canvas


# --------------------------------------------------------------------------
# 2) POSTAGE - perforated stamp, postmark, cancel lines
# --------------------------------------------------------------------------

def _postmark(canvas: Image.Image, center: tuple, R: int, st: StampStyle, meta: StampMeta,
              color: tuple, angle: float):
    """Circular date-stamp + wavy cancel lines, drawn on a small layer, rotated, then pasted."""
    S = st.scale
    lw, lh = int(R * 2 + 330 * S), int(R * 2 + 50 * S)
    layer = Image.new("RGBA", (lw, lh), (*color, 0))
    c = (lw - R - int(10 * S), lh // 2)
    d = ImageDraw.Draw(layer)
    a = 215
    for rr, w in ((R, 3.2), (R - 27 * S, 1.8)):
        d.ellipse([c[0] - rr, c[1] - rr, c[0] + rr, c[1] + rr], outline=(*color, a), width=max(1, round(w * S)))
    place = (meta.venue or meta.city or meta.title).upper()[:16]
    ring = f"{place} * {_when(meta).strftime('%d %b %Y').upper()} * "
    _ring_text(layer, c, R - 13.5 * S, (ring * 3)[:30], get_font("bold", int(11.5 * S)), (*color, a))
    f = get_font("bold", int(12 * S))
    for txt, dy in (("VERIFIED", -5 * S), (f"NO.{meta.serial:03d}", 15 * S)):
        _draw(d, c[0] - _tw(f, txt, S * 1.2) / 2, c[1] + dy, txt, f, (*color, a), tracking=S * 1.2)
    for i in range(5):  # wavy cancellation lines running off the ring
        pts = [(x + 6 * S, c[1] - 44 * S + i * 22 * S + math.sin(x / (22 * S) + i) * 6 * S)
               for x in range(0, int(lw - 2 * R - 20 * S), max(2, int(4 * S)))]
        d.line(pts, fill=(*color, a), width=max(1, round(3 * S)), joint="curve")
    layer = layer.rotate(angle, center=c, resample=Image.BICUBIC)
    canvas.paste(layer, (int(center[0] - c[0]), int(center[1] - c[1])), layer)


def render_postage(raw, styled, fg, meta: StampMeta, st: StampStyle, margin) -> Image.Image:
    S = st.scale
    U = lambda v: round(v * S)
    W, H = U(REF_W), U(REF_H)
    acc = accent_color(raw)
    canvas = _backdrop(W, H, st, acc)

    px0, py0, px1, py1 = (U(v) for v in (150, 56, 975, 1042))
    pw, ph = px1 - px0, py1 - py0
    pitch, r = U(36), U(10.5)

    def perf(d, k):
        d.rectangle([0, 0, pw * k, ph * k], fill=255)
        nx, ny = max(2, round(pw / pitch)), max(2, round(ph / pitch))
        for i in range(nx + 1):
            for y in (0, ph):
                x = i * pw / nx
                d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=0)
        for j in range(ny + 1):
            for x in (0, pw):
                y = j * ph / ny
                d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=0)

    alpha = _aa((pw, ph), perf)
    _shadow(canvas, alpha, (px0, py0), U(16), (U(6), U(12)), 0.65)
    paper = _mix(acc, (247, 242, 229), 0.88)
    ink = _mix(acc, (22, 20, 26), 0.86)
    canvas.paste(Image.new("RGB", (pw, ph), paper), (px0, py0), alpha)

    d = ImageDraw.Draw(canvas)
    inset = U(26)
    d.rectangle([px0 + inset, py0 + inset, px1 - inset, py1 - inset], outline=ink, width=max(1, U(1.6)))

    bx0, by0, bx1, by1 = (U(v) for v in POSTAGE.box)
    mL, mT = margin[0], margin[1]
    photo = Image.fromarray(styled)
    canvas.paste(photo.crop((mL, mT, mL + (bx1 - bx0), mT + (by1 - by0))), (bx0, by0))
    d.rectangle([bx0 - U(5), by0 - U(5), bx1 + U(5), by1 + U(5)], outline=ink, width=max(1, U(2.5)))
    _paste_cutout(canvas, photo, (bx0 - mL, by0 - mT), fg)

    d = ImageDraw.Draw(canvas)
    L, R_ = POSTAGE.box[0], POSTAGE.box[2]
    _draw(d, U(L), U(98), "TAKEPART", get_font("bold", U(11)), ink, tracking=U(2.4))
    _draw(d, U(R_), U(98), "PROOF OF PRESENCE", get_font("text", U(9)), ink, tracking=U(1.5), align="right")

    title = meta.title.upper()
    tsize = _fit_size("display", title, U(430), U(32), U(92))
    tw = _draw(d, U(L), U(868), title, get_font("display", tsize), ink)
    if meta.subtitle:
        sub = meta.subtitle.upper()
        ssize = min(int(tsize * 0.5), _fit_size("display", sub, tw, U(14), 999))
        _draw(d, U(L), U(906), sub, get_font("display", ssize), ink)
    tf = get_font("text", U(12.5))
    if meta.venue:
        _draw(d, U(L), U(946), meta.venue.upper(), tf, ink, tracking=U(0.5))
    if meta.city:
        _draw(d, U(L), U(966), meta.city.upper(), tf, ink, tracking=U(0.5))

    _draw(d, U(R_), U(838), "NO.", get_font("bold", U(13)), ink, tracking=U(1), align="right")
    _draw(d, U(R_), U(930), f"{meta.serial:03d}", get_font("display", U(104)), ink, align="right")
    if meta.area:
        _draw(d, U(R_), U(966), meta.area.upper(), get_font("bold", U(12)), ink, align="right")

    tff = get_font("text", U(9))
    when = _when(meta)
    _draw(d, U(L), U(1008), when.strftime("%d.%m.%Y"), tff, ink, tracking=U(1.2))
    _draw(d, U(560), U(1008), (meta.code or "UNVERIFIED")[:10], tff, ink, tracking=U(1.2), align="right")
    if _tagline(meta):
        _draw(d, U(R_), U(1008), _tagline(meta), tff, ink, tracking=U(1.2), align="right")

    pm = (96, 28, 52)
    _postmark(canvas, (U(800), U(700)), U(88), st, meta, pm, 12)
    return canvas


# --------------------------------------------------------------------------
# 3) FILM - three treatments of one moment
# --------------------------------------------------------------------------

def render_film(raw, styled, fg, meta: StampMeta, st: StampStyle, margin) -> Image.Image:
    S = st.scale
    U = lambda v: round(v * S)
    W, H = U(REF_W), U(REF_H)
    acc = accent_color(raw)
    canvas = _backdrop(W, H, st, acc)

    sx0, sx1 = U(86), U(706)
    sw = sx1 - sx0
    film_col = (15, 14, 13)
    hole_x = (U(34), sw - U(34))
    hw, hh, pitch = U(24), U(34), U(58)

    def strip(d, k):
        d.rectangle([0, 0, sw * k, H * k], fill=255)
        y = U(14)
        while y < H:
            for hx in hole_x:
                d.rounded_rectangle([(hx - hw / 2) * k, y * k, (hx + hw / 2) * k, (y + hh) * k],
                                    radius=U(6) * k, fill=0)
            y += pitch

    salpha = _aa((sw, H), strip, ss=2)
    _shadow(canvas, salpha, (sx0, 0), U(18), (U(8), U(6)), 0.6)
    canvas.paste(Image.new("RGB", (sw, H), film_col), (sx0, 0), salpha)

    fx0, fw, fh = U(164), U(464), U(298)
    ys = [U(64), U(392), U(720)]
    h_, w_ = raw.shape[:2]

    def zoom(cx, cy, frac):
        cw, ch = int(w_ * frac), int(h_ * frac)
        x0 = int(np.clip(cx * w_ - cw / 2, 0, w_ - cw))
        y0 = int(np.clip(cy * h_ - ch / 2, 0, h_ - ch))
        return cv2.resize(raw[y0:y0 + ch, x0:x0 + cw], (fw, fh), interpolation=cv2.INTER_CUBIC)

    v2 = zoom(0.5, 0.5, 0.62)
    v3 = zoom(0.3, 0.35, 0.5)
    acc_stops = [(8, 8, 12), acc, (250, 246, 236)]
    f1 = Image.fromarray(styled)
    f2 = Image.fromarray(stylize(v2, replace(st, palette="noir", palette_stops=None, palette_mix=0.88,
                                              halftone=0.24, seed=st.seed + 1)))
    f3 = Image.fromarray(stylize(v3, replace(st, palette="none", palette_stops=acc_stops, palette_mix=0.82,
                                              seed=st.seed + 2)))
    d = ImageDraw.Draw(canvas)
    tag = get_font("bold", U(10.5))
    orange = (255, 150, 40)
    for i, (img, y) in enumerate(zip((f1, f2, f3), ys)):
        canvas.paste(img, (fx0, y))
        n = 11 + i * 2
        _draw(d, fx0 + U(2), y + fh + U(21), f"> {n}", tag, orange, tracking=U(1))
        _draw(d, fx0 + fw - U(2), y + fh + U(21), f"{n}A", tag, orange, tracking=U(1), align="right")
    _draw(d, fx0 + U(2), U(40), "TAKEPART 400", tag, orange, tracking=U(2))

    # right column: huge vertical title + details
    ink = INK
    title = meta.title.upper()
    tsize = _fit_size("display", title, U(900), U(34), U(124))
    tf = get_font("display", tsize)
    x_title = U(748) + int(tsize * 0.74)
    _vtext(canvas, x_title, U(1030), title, tf, ink)
    if meta.subtitle:
        sub = meta.subtitle.upper()
        ssz = min(int(tsize * 0.5), _fit_size("display", sub, _tw(tf, title), U(14), 999))
        _vtext(canvas, x_title + int(ssz * 0.95) + U(12), U(1030), sub, get_font("display", ssz), ink)

    d = ImageDraw.Draw(canvas)
    small = get_font("text", U(12))
    R_ = U(1092)
    when = _when(meta)
    _draw(d, R_, U(74), when.strftime("%b %Y").upper(), get_font("bold", U(13)), ink, tracking=U(1.2), align="right")
    _draw(d, R_, U(94), f"NO.{meta.serial:03d}", small, ink, tracking=U(1.4), align="right")
    if meta.venue:
        _draw(d, R_, U(958), meta.venue.upper(), small, ink, tracking=U(0.4), align="right")
    if meta.city:
        _draw(d, R_, U(978), meta.city.upper(), small, ink, tracking=U(0.4), align="right")
    if meta.area:
        _draw(d, R_, U(1000), meta.area.upper(), get_font("bold", U(12)), ink, align="right")
    _draw(d, R_, U(1024), (meta.code or "UNVERIFIED")[:10], get_font("text", U(9.5)), ink,
          tracking=U(1.4), align="right")
    if _tagline(meta):
        _draw(d, R_, U(1044), _tagline(meta), get_font("text", U(9.5)), orange, tracking=U(1.2), align="right")
    return canvas


# --------------------------------------------------------------------------
# 4) POLAROID - taped, tilted, a sticker on the corner
# --------------------------------------------------------------------------

def render_polaroid(raw, styled, fg, meta: StampMeta, st: StampStyle, margin) -> Image.Image:
    S = st.scale
    U = lambda v: round(v * S)
    W, H = U(REF_W), U(REF_H)
    acc = accent_color(raw)
    canvas = _backdrop(W, H, st, acc)

    cw, ch, pad = U(800), U(940), U(76)
    LW, LH = cw + 2 * pad, ch + 2 * pad
    card_col, ink = (245, 242, 235), (30, 28, 30)

    def card_alpha(w, h):
        return _aa((w, h), lambda d, k: d.rounded_rectangle([0, 0, w * k, h * k], radius=U(10) * k, fill=255))

    # ghost card behind
    ghost = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
    ghost.paste(Image.new("RGB", (cw, ch), _mix(acc, (30, 30, 34), 0.72)), (pad, pad), card_alpha(cw, ch))

    layer = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
    layer.paste(Image.new("RGB", (cw, ch), card_col), (pad, pad), card_alpha(cw, ch))

    wx0, wy0 = pad + U(40), pad + U(46)
    ww, wh = (U(v) for v in (POLAROID.box[2] - POLAROID.box[0], POLAROID.box[3] - POLAROID.box[1]))
    mL, mT = margin[0], margin[1]
    photo = Image.fromarray(styled)
    layer.paste(photo.crop((mL, mT, mL + ww, mT + wh)).convert("RGBA"), (wx0, wy0))
    ImageDraw.Draw(layer).rectangle([wx0, wy0, wx0 + ww, wy0 + wh], outline=(0, 0, 0, 60), width=max(1, U(2)))
    if fg is not None and fg.max() > 0:
        layer.alpha_composite(_cutout_layer(photo, fg), (wx0 - mL, wy0 - mT))

    d = ImageDraw.Draw(layer)
    bottom = wy0 + wh
    title = meta.title.upper()
    tsize = _fit_size("display", title, U(520), U(28), U(66))
    tw = _draw(d, wx0, bottom + U(86), title, get_font("display", tsize), ink)
    if meta.subtitle:
        sub = meta.subtitle.upper()
        ssz = min(int(tsize * 0.5), _fit_size("display", sub, tw, U(13), 999))
        _draw(d, wx0, bottom + U(124), sub, get_font("display", ssz), ink)
    small = get_font("text", U(12.5))
    line = "  ·  ".join(x for x in (meta.venue, meta.city) if x).upper()
    if line:
        _draw(d, wx0, bottom + U(158), line, small, ink, tracking=U(0.5))
    when = _when(meta)
    _draw(d, wx0 + ww, bottom + U(158), when.strftime("%d.%m.%y"), get_font("bold", U(12.5)), ink,
          tracking=U(1), align="right")

    # serial sticker overlapping the photo's bottom-right corner
    sr = U(66)
    sc = (wx0 + ww - U(28), bottom - U(12))
    stick = _vivid(acc, 0.65, 0.97)
    sm = _aa((sr * 2, sr * 2), lambda dd, k: dd.ellipse([0, 0, sr * 2 * k - 1, sr * 2 * k - 1], fill=255))
    sticker = Image.new("RGBA", (sr * 2, sr * 2), (0, 0, 0, 0))
    sticker.paste(Image.new("RGB", (sr * 2, sr * 2), stick), (0, 0), sm)
    sd = ImageDraw.Draw(sticker)
    sd.ellipse([U(6), U(6), sr * 2 - U(6), sr * 2 - U(6)], outline=ink, width=max(1, U(1.8)))
    sd.text((sr, sr - U(16)), "NO.", font=get_font("bold", U(14)), fill=ink, anchor="mm")
    sd.text((sr, sr + U(13)), f"{meta.serial:03d}", font=get_font("display", U(27)), fill=ink, anchor="mm")
    sticker = sticker.rotate(12, resample=Image.BICUBIC)
    layer.alpha_composite(sticker, (sc[0] - sr, sc[1] - sr))

    # tape
    tape_w, tape_h = U(190), U(56)
    tape = Image.new("RGBA", (tape_w, tape_h), (*_mix(acc, (255, 255, 255), 0.45), 175))
    td = ImageDraw.Draw(tape)
    for x in range(0, tape_w, U(6)):  # torn edges
        td.line([(x, 0), (x, U(3) + (x * 7) % U(4))], fill=(0, 0, 0, 0), width=U(3))
    tape = tape.rotate(-4, expand=True, resample=Image.BICUBIC)
    layer.alpha_composite(tape, (pad + cw // 2 - tape.width // 2, pad - tape.height // 2 + U(6)))

    # fit + tilt both layers, drop onto the canvas
    scale = min(1.0, (H * 0.97) / LH)
    def place(img, angle, dx=0, dy=0):
        im = img.resize((round(LW * scale), round(LH * scale)), Image.LANCZOS) if scale < 1 else img
        im = im.rotate(angle, expand=True, resample=Image.BICUBIC)
        xy = (W // 2 - im.width // 2 + dx, H // 2 - im.height // 2 + dy)
        return im, xy
    gim, gxy = place(ghost, 7, U(24), U(10))
    canvas.paste(gim, gxy, gim)
    mim, mxy = place(layer, -4)
    _shadow(canvas, mim.split()[3], mxy, U(20), (U(8), U(16)), 0.7)
    canvas.paste(mim, mxy, mim)

    dd = ImageDraw.Draw(canvas)
    tf = get_font("text", U(9))
    _draw(dd, U(40), U(1060), f"{(meta.code or 'UNVERIFIED')[:10]}   {_tagline(meta)}".strip(), tf, (160, 160, 158),
          tracking=U(1.4))
    return canvas


# --------------------------------------------------------------------------
# 5) TICKET - admit one, perforated stub, barcode from the stamp code
# --------------------------------------------------------------------------

def _barcode(d: ImageDraw.ImageDraw, x0: float, y0: float, w: float, h: float, seed: str, fill):
    bits = hashlib.sha256(seed.encode()).digest()
    widths = []
    for b in bits[:30]:
        widths += [1 + (b & 3) % 3, 1 + ((b >> 2) & 3) % 2, 1 + ((b >> 4) & 3) % 3, 1 + ((b >> 6) & 3) % 2]
    total = sum(widths) * 2
    k, x, bar = w / total, x0, True
    for wd in widths:
        if bar:
            d.rectangle([x, y0, x + wd * k * 2 - k * 0.4, y0 + h], fill=fill)
        x += wd * k * 2
        bar = not bar


def render_ticket(raw, styled, fg, meta: StampMeta, st: StampStyle, margin) -> Image.Image:
    S = st.scale
    U = lambda v: round(v * S)
    W, H = U(REF_W), U(REF_H)
    acc = accent_color(raw)
    canvas = _backdrop(W, H, st, acc)
    paper = _vivid(acc, 0.58, 0.96)
    ink = (24, 20, 26)

    tx0, ty0, tx1, ty1 = (U(v) for v in (135, 52, 990, 1046))
    tw, th = tx1 - tx0, ty1 - ty0
    perf_y = U(776) - ty0
    nr = U(30)

    def shape(d, k):
        d.rounded_rectangle([0, 0, tw * k, th * k], radius=U(26) * k, fill=255)
        for x in (0, tw):
            d.ellipse([(x - nr) * k, (perf_y - nr) * k, (x + nr) * k, (perf_y + nr) * k], fill=0)

    alpha = _aa((tw, th), shape)
    _shadow(canvas, alpha, (tx0, ty0), U(18), (U(6), U(14)), 0.65)
    ticket = Image.new("RGB", (tw, th), paper)
    stub = Image.new("RGB", (tw, th - perf_y), _mix(paper, (0, 0, 0), 0.07))
    ticket.paste(stub, (0, perf_y))
    canvas.paste(ticket, (tx0, ty0), alpha)

    d = ImageDraw.Draw(canvas)
    x = tx0 + U(46)
    while x < tx1 - U(46):  # dashed tear line
        d.line([(x, ty0 + perf_y), (x + U(9), ty0 + perf_y)], fill=ink, width=max(1, U(1.6)))
        x += U(17)

    bx0, by0, bx1, by1 = (U(v) for v in TICKET.box)
    mL, mT = margin[0], margin[1]
    photo = Image.fromarray(styled)
    canvas.paste(photo.crop((mL, mT, mL + (bx1 - bx0), mT + (by1 - by0))), (bx0, by0))
    d.rectangle([bx0, by0, bx1, by1], outline=ink, width=max(1, U(3)))
    _paste_cutout(canvas, photo, (bx0 - mL, by0 - mT), fg)

    d = ImageDraw.Draw(canvas)
    L, R_ = TICKET.box[0], TICKET.box[2]
    _draw(d, U(L), U(84), "ADMIT ONE", get_font("bold", U(15)), ink, tracking=U(3))
    _draw(d, U(R_), U(84), "PROOF OF PRESENCE", get_font("text", U(10)), ink, tracking=U(1.6), align="right")

    title = meta.title.upper()
    tsize = _fit_size("display", title, U(520), U(30), U(70))
    tw_ = _draw(d, U(L), U(704), title, get_font("display", tsize), ink)
    if meta.subtitle:
        sub = meta.subtitle.upper()
        ssz = min(int(tsize * 0.5), _fit_size("display", sub, tw_, U(13), 999))
        _draw(d, U(L), U(742), sub, get_font("display", ssz), ink)
    if meta.area:
        _draw(d, U(R_), U(704), meta.area.upper(), get_font("bold", U(14)), ink, align="right")
    small = get_font("text", U(12))
    cands = ["  ·  ".join(x for x in (meta.venue, meta.city) if x), meta.venue, meta.city]
    line = next((c.upper() for c in cands if c and _tw(small, c.upper(), U(0.4)) <= U(200)), "")
    if line:
        _draw(d, U(R_), U(742), line, small, ink, tracking=U(0.4), align="right")

    code = meta.code or "UNVERIFIED"
    _barcode(d, U(L), U(818), U(380), U(112), f"{code}{meta.serial}", ink)
    _draw(d, U(L), U(962), code[:10], get_font("text", U(12)), ink, tracking=U(5))
    _draw(d, U(R_), U(842), "NO.", get_font("bold", U(14)), ink, tracking=U(1.2), align="right")
    _draw(d, U(R_), U(938), f"{meta.serial:03d}", get_font("display", U(104)), ink, align="right")
    when = _when(meta)
    _draw(d, U(R_), U(972), when.strftime("%d %b %Y").upper(), get_font("bold", U(12.5)), ink,
          tracking=U(1.4), align="right")
    tf = get_font("text", U(9.5))
    _draw(d, U(L), U(1014), "TAKEPART  /  VALIDATED ON SITE", tf, ink, tracking=U(1.6))
    if _tagline(meta):
        _draw(d, U(R_), U(1014), _tagline(meta), tf, ink, tracking=U(1.6), align="right")
    return canvas


# --------------------------------------------------------------------------
# collector: the TakePart "sheet" - off-white poster, wordmark, doodle sticker, photo, graffiti caption
# --------------------------------------------------------------------------

COL_W, COL_H = 804, 1748          # units; same 402:874 proportion as the phone screen it was designed on
PAPER = (250, 249, 245)
RED = (196, 24, 28)
CAPTIONS = ("I WAS THERE. THE PHOTO PROVES IT.", "STAMPED. NOT STAGED.", "NO FILTER. NO FAKING. JUST BEING THERE.",
            "ASK ME ABOUT IT LATER.", "BRAGGING RIGHTS: OFFICIALLY OWNED.")


def _bez(p0, p1, p2, n=18):
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    return pts


def _flame(d, bx, by, h, lean, fill):
    """One flame tongue: base centre (bx, by), height h, leaning by `lean` (fraction of h)."""
    w = h * 0.26
    tip = (bx + lean * h, by - h)
    left = _bez((bx - w, by), (bx - w * 1.1, by - h * 0.55), tip)
    right = _bez(tip, (bx + w * 1.1, by - h * 0.5), (bx + w, by))
    d.polygon(left + right, fill=fill)


def _eye_logo(canvas: Image.Image, cx: float, cy: float, w: float, fill, ss: int = 4):
    """The TakePart eye: almond eye, iris, flame brow and lashes (drawn, not a font glyph)."""
    pad = int(w * 0.35)
    size = (int(w + 2 * pad), int(w * 0.95 + 2 * pad))
    big = Image.new("L", (size[0] * ss, size[1] * ss), 0)
    d = ImageDraw.Draw(big)
    k = ss
    ox, oy = size[0] / 2, size[1] * 0.64
    t = max(2, w * 0.05)

    def P(x, y):
        return ((ox + x * w) * k, (oy + y * w) * k)

    top = [P(*q) for q in _bez((-0.5, 0.0), (0.0, -0.36), (0.5, 0.0), 30)]
    bot = [P(*q) for q in _bez((-0.5, 0.0), (0.0, 0.30), (0.5, 0.0), 30)]
    d.line(top, fill=255, width=int(t * k), joint="curve")
    d.line(bot, fill=255, width=int(t * k), joint="curve")
    r = 0.15 * w * k
    c = P(0, -0.01)
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=255, width=int(t * k * 0.8))
    r2 = 0.075 * w * k
    d.ellipse([c[0] - r2, c[1] - r2, c[0] + r2, c[1] + r2], fill=255)
    hl = r2 * 0.45
    d.ellipse([c[0] + r2 * 0.1 - hl, c[1] - r2 * 0.75 - hl, c[0] + r2 * 0.1 + hl, c[1] - r2 * 0.75 + hl], fill=0)
    # flame brow
    for fx, fh, ln in ((-0.27, 0.27, -0.45), (0.0, 0.45, 0.05), (0.27, 0.27, 0.5)):
        bx, by = P(fx, -0.2 if fx == 0 else -0.14 - abs(fx) * 0.1)
        _flame(d, bx, by, fh * w * k, ln, 255)
    # lashes
    for i in range(7):
        a = math.radians(200 + i * 23.3)
        x0, y0 = P(0.5 * math.cos(a) * 0.98 * 1.0, 0.0 + 0.0)
        # lashes fan out of the lower lid
    for i in range(6):
        fx = -0.36 + i * 0.144
        y_lid = 0.30 * 4 * 0.25 * (1 - (2 * fx) ** 2) * 1.0  # bottom curve height at fx
        d.line([P(fx, y_lid * 0.96 + 0.015), P(fx * 1.08, y_lid * 0.96 + 0.15)], fill=255, width=int(t * k * 0.55))
    for i in range(4):
        fx = -0.44 + i * 0.29 if i < 2 else 0.15 + (i - 2) * 0.29
        d.line([P(fx, -0.07), P(fx * 1.12, -0.17)], fill=255, width=int(t * k * 0.5))
    mask = big.resize(size, Image.LANCZOS)
    layer = Image.new("RGB", size, fill)
    canvas.paste(layer, (int(cx - size[0] / 2), int(cy - oy)), mask)


def _wordmark(canvas: Image.Image, x: float, base_y: float, cap: float, fill):
    """TAK + stretched E + PRT. The E grows three long arms (the brand's 'equals' mark)."""
    d = ImageDraw.Draw(canvas)
    size = int(cap / 0.73)
    f = get_font("sheetx", size)
    adv = _draw(d, x, base_y, "TAK", f, fill, tracking=-size * 0.02)
    x += adv + size * 0.02
    ew = cap * 1.75
    t = cap * 0.2
    top = base_y - cap
    d.rectangle([x, top, x + t, base_y], fill=fill)              # spine
    for i in range(3):
        yy = top + i * (cap - t) / 2
        d.rectangle([x, yy, x + ew, yy + t], fill=fill)
    x += ew + size * 0.06
    _draw(d, x, base_y, "PRT", f, fill, tracking=-size * 0.02)


def _sticker_lighter(canvas, x, y, s, ink):
    layer = Image.new("RGBA", (int(s * 1.3), int(s * 1.45)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w = max(2, round(s * 0.045))
    bx, by = s * 0.42, s * 0.5
    d.rounded_rectangle([bx - s * 0.2, by - s * 0.12, bx + s * 0.2, by + s * 0.78], radius=s * 0.06, outline=ink, width=w)
    d.line([(bx - s * 0.2, by + s * 0.12), (bx + s * 0.2, by + s * 0.12)], fill=ink, width=w)
    d.rectangle([bx - s * 0.2, by - s * 0.12, bx + s * 0.2, by - s * 0.04], fill=ink)
    for i in range(4):
        d.line([(bx - s * 0.1, by + s * (0.26 + i * 0.1)), (bx + s * 0.1, by + s * (0.22 + i * 0.1))], fill=ink, width=max(1, w - 1))
    _flame(d, bx, by - s * 0.14, s * 0.46, 0.08, ink)
    _flame(d, bx + s * 0.1, by - s * 0.14, s * 0.26, 0.3, ink)
    for a in (-1.1, -0.7, 0.9):
        d.line([(bx + math.cos(a) * s * 0.36, by - s * 0.45 + math.sin(a) * s * 0.36),
                (bx + math.cos(a) * s * 0.46, by - s * 0.45 + math.sin(a) * s * 0.46)], fill=ink, width=max(1, w - 1))
    layer = layer.rotate(10, resample=Image.BICUBIC, expand=False)
    canvas.paste(layer, (int(x), int(y)), layer)


def _sticker_skull(canvas, x, y, s, ink):
    d = ImageDraw.Draw(canvas)
    w = max(2, round(s * 0.04))
    x1, y1 = x + s * 0.62, y + s * 0.86
    d.rectangle([x, y, x1, y1], outline=ink, width=w, fill=(255, 255, 255))
    cx, cy = (x + x1) / 2, y + s * 0.4
    d.ellipse([cx - s * 0.24, cy - s * 0.26, cx + s * 0.24, cy + s * 0.2], outline=ink, width=w)
    for ex in (-0.11, 0.11):
        ecx, ecy, er = cx + ex * s, cy - s * 0.03, s * 0.065
        d.ellipse([ecx - er, ecy - er, ecx + er, ecy + er], fill=ink)
        d.line([(ecx - er * 0.8, ecy - er * 0.8), (ecx + er * 0.8, ecy + er * 0.8)], fill=(255, 255, 255), width=max(1, w - 1))
        d.line([(ecx - er * 0.8, ecy + er * 0.8), (ecx + er * 0.8, ecy - er * 0.8)], fill=(255, 255, 255), width=max(1, w - 1))
    d.polygon([(cx, cy + s * 0.05), (cx - s * 0.03, cy + s * 0.11), (cx + s * 0.03, cy + s * 0.11)], fill=ink)
    jy = cy + s * 0.2
    zig = [(cx - s * 0.24 + i * s * 0.06, jy + (s * 0.07 if i % 2 else 0)) for i in range(9)]
    d.line(zig, fill=ink, width=w)
    d.line([(cx - s * 0.2, cy + s * 0.2), (cx - s * 0.2, cy + s * 0.34), (cx + s * 0.2, cy + s * 0.34), (cx + s * 0.2, cy + s * 0.2)], fill=ink, width=w)
    for ex in (-0.28, 0.28):  # ears: cat-like points
        d.polygon([(cx + ex * s, cy - s * 0.22), (cx + ex * s * 0.8, cy - s * 0.36), (cx + ex * s * 0.55, cy - s * 0.24)], outline=ink, width=w)


def _sticker_lock(canvas, x, y, s, ink):
    d = ImageDraw.Draw(canvas)
    w = max(2, round(s * 0.05))
    d.arc([x + s * 0.12, y, x + s * 0.5, y + s * 0.46], 180, 360, fill=ink, width=w)
    d.line([(x + s * 0.12, y + s * 0.23), (x + s * 0.12, y + s * 0.4)], fill=ink, width=w)
    d.line([(x + s * 0.5, y + s * 0.23), (x + s * 0.5, y + s * 0.4)], fill=ink, width=w)
    d.rounded_rectangle([x, y + s * 0.38, x + s * 0.62, y + s * 0.86], radius=s * 0.08, outline=ink, width=w, fill=(255, 255, 255))
    d.ellipse([x + s * 0.26, y + s * 0.52, x + s * 0.36, y + s * 0.62], fill=ink)
    d.line([(x + s * 0.31, y + s * 0.62), (x + s * 0.31, y + s * 0.74)], fill=ink, width=w)


STICKERS = {  # key -> (drawer, ink colour, two-line label)
    "first_fire": (_sticker_lighter, RED, ("FIRST", "FIRE")),
    "ear_damage": (_sticker_skull, (14, 14, 14), ("EAR", "DAMAGE")),
    "locked_in": (_sticker_lock, (14, 14, 14), ("LOCKED", "IN")),
}


def pick_sticker(meta: StampMeta) -> str:
    if meta.sticker in STICKERS:
        return meta.sticker
    if (meta.mark or "").upper() in ("FOUNDER", "PATHFINDER") or meta.serial <= 3:
        return "first_fire"
    return list(STICKERS)[int(hashlib.sha256((meta.code or meta.title).encode()).hexdigest(), 16) % len(STICKERS)]


def render_collector(raw, styled, fg, meta: StampMeta, st: StampStyle, margin) -> Image.Image:
    S = st.scale
    U = lambda v: round(v * S)
    W, H = U(COL_W), U(COL_H)
    canvas = Image.new("RGB", (W, H), PAPER)
    ink = (12, 12, 12)
    d = ImageDraw.Draw(canvas)
    L, R_ = 52, COL_W - 52

    _wordmark(canvas, U(L), U(206), U(38), ink)
    _eye_logo(canvas, U(R_ - 46), U(150), U(94), ink)

    key = pick_sticker(meta)
    draw_s, col, label = STICKERS[key]
    sx, sy, ss = U(L), U(296), U(190)
    draw_s(canvas, sx, sy, ss * (0.72 if key == 'first_fire' else 1.0), col)
    gf = get_font("graffiti", U(40))
    d = ImageDraw.Draw(canvas)
    for i, line in enumerate(label):
        _draw(d, sx + ss * 0.74, sy + ss * (0.36 + i * 0.26), line, gf, col)

    # photo: a plain rectangle, like the phone screen. The unstyled photo is used unless a palette is chosen.
    bx0, by0, bx1, by1 = (U(v) for v in COLLECTOR.box)
    src = styled if st.palette != "none" else raw
    photo = Image.fromarray(src)
    canvas.paste(photo.crop((0, 0, bx1 - bx0, by1 - by0)), (bx0, by0))
    d = ImageDraw.Draw(canvas)

    # info block
    title = (meta.title or "").upper()
    f_title = get_font("sheetx", _fit_size("sheetx", title, U(R_ - L - 190), U(22), U(40)))
    _draw(d, U(L), U(1286), title, f_title, ink, tracking=-U(0.4))
    sub = (meta.subtitle or "").upper()
    where = ", ".join(x for x in (meta.venue, meta.city.split(",")[0] if meta.city else "") if x).upper()
    line2 = sub if sub and sub != title else where
    f_s = get_font("sheet", U(16))
    _draw(d, U(L), U(1318), line2[:46], f_s, ink)
    f_m = get_font("sheet", U(15))
    _draw(d, U(L), U(1384), f"TIME : {meta.time_label or _when(meta).strftime('%H%M')}", f_m, ink)
    crowd = f"{meta.crowd or meta.serial} "
    xw = U(344)
    wd = _draw(d, xw, U(1384), crowd, f_m, ink)
    _draw(d, xw + wd, U(1384), "PARTICIPATED", get_font("sheetm", U(11)), ink)
    handle = (meta.handle or "TAKEPART").upper()
    _draw(d, U(R_), U(1286), handle[:14], get_font("sheetx", U(17)), ink, align="right", tracking=-U(0.3))
    _draw(d, U(R_), U(1316), f"#{meta.serial:04d}", get_font("sheetx", U(17)), ink, align="right")

    # graffiti caption, wrapped & centred
    cap = (meta.caption or "").strip().upper() or CAPTIONS[int(hashlib.sha256((meta.code or "x").encode()).hexdigest(), 16) % len(CAPTIONS)]
    gsize = U(60)
    gfont = get_font("graffiti", gsize)
    lines = _wrap(cap, gfont, U(640), U(640), 0)
    while len(lines) > 3 and gsize > U(34):
        gsize -= U(4)
        gfont = get_font("graffiti", gsize)
        lines = _wrap(cap, gfont, U(640), U(640), 0)
    lines = lines[:3]
    y = U(1500) if len(lines) == 3 else U(1530)
    for ln in lines:
        wln = _tw(gfont, ln)
        _draw(d, (W - wln) / 2, y, ln, gfont, ink)
        y += round(gsize * 1.08)

    # provenance footer (small, so the sheet still carries its proof)
    tf = get_font("sheetm", U(10.5))
    foot = f"TAKEPART  /  VALIDATED ON SITE  /  {(meta.code or 'UNVERIFIED')[:12]}  /  {_when(meta).strftime('%d %b %Y').upper()}"
    wf = _tw(tf, foot, U(1.0))
    _draw(d, (W - wf) / 2, U(1712), foot, tf, (120, 118, 112), tracking=U(1.0))
    if meta.edition:
        _draw(d, U(R_), U(1250), meta.edition, get_font("sheet", U(12)), RED, align="right")
    return canvas


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Frame:
    key: str
    label: str
    blurb: str
    box: tuple          # photo window in units (x0, y0, x1, y1); custom layouts only use its size
    margin: tuple       # breakout room around the window (units): left, top, right, bottom
    render: Callable
    breakout: bool = True
    canvas: tuple = (REF_W, REF_H)   # output size in units (w, h); the app uses it to size the card


PANELS = Frame("panels", "Panels", "Editorial poster. Your subject breaks the gutters.",
               (203, 160, 935, 718), (75, 40, 75, 0), render_panels)
POSTAGE = Frame("postage", "Postage", "Perforated stamp, hand-cancelled with a postmark.",
                (205, 124, 920, 772), (60, 50, 60, 0), render_postage)
FILM = Frame("film", "Film", "Three treatments of one moment on a 35mm strip.",
             (0, 0, 464, 298), (0, 0, 0, 0), render_film, breakout=False)
POLAROID = Frame("polaroid", "Polaroid", "Taped, tilted instant print with a serial sticker.",
                 (0, 0, 720, 720), (44, 70, 44, 0), render_polaroid)
TICKET = Frame("ticket", "Ticket", "Admit-one stub with a barcode cut from your stamp code.",
               (185, 98, 940, 640), (50, 46, 50, 0), render_ticket)

COLLECTOR = Frame("collector", "Collector", "The TakePart sheet: sticker, photo, handle and your own graffiti caption.",
                  (51, 487, 752, 1182), (0, 0, 0, 0), render_collector, breakout=False, canvas=(COL_W, COL_H))

FRAMES = {f.key: f for f in (COLLECTOR, PANELS, POSTAGE, FILM, POLAROID, TICKET)}


def list_frames() -> list:
    return [{"key": f.key, "label": f.label, "blurb": f.blurb, "aspect": round(f.canvas[0] / f.canvas[1], 4)}
            for f in FRAMES.values()]
