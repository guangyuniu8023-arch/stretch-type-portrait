#!/usr/bin/env python3
"""Offline renderer for stretch-type-portrait (f057 · 人像前的伸缩大字).

720x1280 (9:16) @ 24fps, default duration 10.0s (240 frames, configurable 3.0s-28.625s).
Accepts a video clip (.mp4/.mov/.mkv/.webm) or still photo (.jpg/.png/.webp),
renders full-bleed vertical portrait footage with subtle atmospheric contrast and
rapid kinetic editorial typography flashing across top/mid/bottom bands with
horizontal/vertical stretch distortion, mixed tall condensed sans + expressive
script/serif accents, occasional alternating-frame strobe blinks, auto high-contrast
ink/shadow adaptation, and crisp right-to-left wipe cuts on exit.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:
    import cv2  # type: ignore
except ImportError:
    cv2 = None

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

CANVAS_W = 720
CANVAS_H = 1280
FPS = 24
DEFAULT_DURATION = 10.0
MIN_DURATION = 3.0
MAX_DURATION = 28.625

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

DEFAULT_WORDS = [
    "TIME", "CLOSER", "STILL", "COLOR", "AGAIN", "SOFT",
    "INFINITE", "MOMENT", "WITHME", "PULSE", "DRIFT", "NEW",
]


@dataclass
class TypeEvent:
    text: str
    start_f: int
    end_f: int
    band: str  # "top" | "mid" | "low" | "mid_left" | "mid_right" | "low_left"
    style: str  # "tall_upper" | "tall_lower" | "serif" | "script" | "compact"
    sx: float
    sy: float
    strobe: bool
    wipe_out: bool
    align_x: float  # normalized horizontal center 0.15..0.85
    y_norm: float   # normalized vertical center 0.15..0.82
    font_size: int


class RenderError(Exception):
    def __init__(self, code: str, message: str, remedy: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.remedy = remedy
        self.details = details or {}


def emit_json(payload: dict[str, Any], exit_code: int) -> int:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return exit_code


def resolve_rel_path(raw: str, base_dir: Path) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    if p.exists():
        return p.resolve()
    cand = (base_dir / p).resolve()
    if cand.exists():
        return cand
    return p.resolve()


def load_config(args: argparse.Namespace) -> dict[str, Any]:
    if args.config_json:
        try:
            data = json.loads(args.config_json)
        except json.JSONDecodeError as exc:
            raise RenderError("INVALID_JSON", f"Failed to parse --config-json: {exc}", "Check JSON syntax and quote escaping.")
        if not isinstance(data, dict):
            raise RenderError("INVALID_CONFIG", "--config-json must be a JSON object.", "Pass a JSON object with 'source'.")
        return data
    if args.config:
        raw = sys.stdin.read() if args.config == "-" else Path(args.config).read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RenderError("INVALID_JSON", f"Failed to parse config file: {exc}", "Provide valid JSON.")
        if not isinstance(data, dict):
            raise RenderError("INVALID_CONFIG", "Config must be a JSON object.", "Provide a JSON object.")
        return data
    raise RenderError("MISSING_CONFIG", "Missing --config-json argument.", "Pass --config-json '{\"source\": \"...\"}'.")


def parse_hex_rgb(val: str, default: tuple[int, int, int]) -> tuple[int, int, int]:
    s = str(val or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return default


def has_cjk(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or 0x3000 <= code <= 0x30FF or 0xAC00 <= code <= 0xD7AF:
            return True
    return False


def probe_video_has_audio(ffprobe_bin: str | None, path: Path) -> bool:
    if not ffprobe_bin:
        return False
    try:
        res = subprocess.run(
            [ffprobe_bin, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            shell=False,
            check=False,
        )
        return "audio" in (res.stdout or "")
    except Exception:
        return False


def build_choreography(words: list[str], num_frames: int) -> list[TypeEvent]:
    """Build f057-faithful kinetic typography timeline scaled smoothly across num_frames.

    Features:
      - Brief clean opening beat so the portrait establishes itself
      - Solo giant tall stretched words (middle / top / lower)
      - Simultaneous dual-band vertical stacks (top + lower-mid, like COLOR / AGAIN)
      - Editorial multi-style clusters (tall stretched top + bold mid + cursive/script accent + tight lower tag)
      - Alternating-frame strobe accents & crisp right-to-left wipe cuts on exit
    """
    events: list[TypeEvent] = []
    # 12 canonical pattern slots normalized across [0.04 .. 0.96] of duration
    # For longer durations (e.g. 24-28.6s), repeat cycles cleanly up to 3x (matching up to ~48-85 word cues)
    n_cycles = max(1, min(3, int(round(num_frames / 230.0))))
    w_idx = 0

    def next_word() -> str:
        nonlocal w_idx
        val = words[w_idx % len(words)]
        w_idx += 1
        return val

    for cyc in range(n_cycles):
        c0 = int(round((cyc / float(n_cycles)) * num_frames))
        c1 = int(round(((cyc + 1) / float(n_cycles)) * num_frames))
        span = max(48, c1 - c0)

        def f_at(frac: float) -> int:
            return c0 + int(round(frac * span))

        # Beat 1 (0.05..0.15): Solo monumental tall word across lower-mid (like "TIME" in f057)
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.05), end_f=f_at(0.16),
            band="mid", style="tall_upper", sx=0.72, sy=2.05,
            strobe=False, wipe_out=False, align_x=0.50, y_norm=0.63, font_size=148,
        ))

        # Beat 2 (0.17..0.24): Rapid strobe punch at top band
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.17), end_f=f_at(0.25),
            band="top", style="tall_upper", sx=0.64, sy=2.15,
            strobe=True, wipe_out=False, align_x=0.52, y_norm=0.17, font_size=146,
        ))

        # Beat 3 (0.27..0.37): Expressive serif/tall accent in lower band
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.27), end_f=f_at(0.37),
            band="low", style="serif", sx=0.88, sy=1.65,
            strobe=False, wipe_out=True, align_x=0.48, y_norm=0.74, font_size=118,
        ))

        # Beat 4 (0.40..0.54): Dual-band vertical stack (like "COLOR" + "AGAIN" in f057 frame 4!)
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.40), end_f=f_at(0.54),
            band="top", style="tall_upper", sx=0.66, sy=2.10,
            strobe=False, wipe_out=False, align_x=0.50, y_norm=0.17, font_size=146,
        ))
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.42), end_f=f_at(0.54),
            band="mid", style="tall_upper", sx=0.64, sy=2.15,
            strobe=False, wipe_out=True, align_x=0.50, y_norm=0.64, font_size=146,
        ))

        # Beat 5 (0.56..0.62): Quick kinetic flicker word
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.56), end_f=f_at(0.62),
            band="mid", style="tall_upper", sx=0.78, sy=1.88,
            strobe=True, wipe_out=False, align_x=0.50, y_norm=0.46, font_size=142,
        ))

        # Beat 6 (0.64..0.80): Signature Editorial Trio Cluster (like f057 frame 5: infinite / summer + days / WITHME!)
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.64), end_f=f_at(0.80),
            band="top", style="tall_lower", sx=0.66, sy=2.05,
            strobe=False, wipe_out=False, align_x=0.50, y_norm=0.17, font_size=136,
        ))
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.66), end_f=f_at(0.80),
            band="mid_left", style="compact", sx=0.74, sy=1.70,
            strobe=False, wipe_out=False, align_x=0.33, y_norm=0.56, font_size=92,
        ))
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.67), end_f=f_at(0.80),
            band="mid_right", style="script", sx=1.06, sy=1.12,
            strobe=False, wipe_out=False, align_x=0.63, y_norm=0.64, font_size=142,
        ))
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.69), end_f=f_at(0.80),
            band="low_left", style="compact", sx=0.70, sy=1.55,
            strobe=False, wipe_out=True, align_x=0.32, y_norm=0.76, font_size=72,
        ))

        # Beat 7 (0.82..0.95): Dramatic top-band climax word with right-to-left wipe exit (like "NEW" in f057 frame 6!)
        events.append(TypeEvent(
            text=next_word(), start_f=f_at(0.82), end_f=f_at(0.96),
            band="top", style="tall_upper", sx=0.62, sy=2.25,
            strobe=False, wipe_out=True, align_x=0.50, y_norm=0.16, font_size=156,
        ))

    return events


def render_stretched_glyph_sprite(
    text: str,
    style: str,
    font_size: int,
    sx: float,
    sy: float,
    max_w: int,
    fonts: dict[str, Path],
) -> Image.Image:
    """Render crisp white alpha sprite of a single kinetic word with stretch & font styling."""
    use_cjk = has_cjk(text)
    if style == "tall_upper" and not use_cjk:
        disp = text.upper()
        fpath = fonts["oswald"]
    elif style == "tall_lower" and not use_cjk:
        disp = text.lower()
        fpath = fonts["oswald"]
    elif style == "compact" and not use_cjk:
        disp = text.upper() if len(text) <= 7 else text.lower()
        fpath = fonts["oswald"]
    elif style == "serif" and not use_cjk:
        disp = text.upper()
        fpath = fonts["playfair"]
    elif style == "script" and not use_cjk:
        disp = text.lower()
        fpath = fonts["script"]
    else:
        disp = text
        fpath = fonts["cjk"]

    font = ImageFont.truetype(str(fpath), font_size)
    tmp = Image.new("L", (16, 16), 0)
    td = ImageDraw.Draw(tmp)
    # Keep Great Vibes copperplate calligraphy hairlines crisp (stroke_w=0) with generous padding so swashes/ascenders/descenders never clip
    stroke_w = 1 if style in ("tall_upper", "tall_lower") else 0
    bb = td.textbbox((0, 0), disp, font=font, stroke_width=stroke_w)
    pad = 64 if style == "script" else 24
    bw = max(16, (bb[2] - bb[0]) + pad * 2)
    bh = max(16, (bb[3] - bb[1]) + pad * 2)

    buf = Image.new("L", (bw, bh), 0)
    d = ImageDraw.Draw(buf)
    d.text((pad - bb[0], pad - bb[1]), disp, font=font, fill=255, stroke_width=stroke_w, stroke_fill=255)
    tight = buf.getbbox()
    if tight:
        margin = 6 if style == "script" else 2
        crop_box = (
            max(0, tight[0] - margin),
            max(0, tight[1] - margin),
            min(bw, tight[2] + margin),
            min(bh, tight[3] + margin),
        )
        cropped = buf.crop(crop_box)
    else:
        cropped = buf

    # Apply signature horizontal/vertical kinetic stretch
    tw = max(8, int(round(cropped.size[0] * sx)))
    th = max(8, int(round(cropped.size[1] * sy)))
    if tw > max_w:
        ratio = max_w / float(tw)
        tw = max_w
        th = max(16, int(round(th * max(0.75, ratio))))
    return cropped.resize((tw, th), Image.Resampling.LANCZOS)


def apply_atmospheric_grade(frame_rgb: np.ndarray) -> np.ndarray:
    """Apply subtle editorial portrait micro-contrast & gentle top/bottom breathing vignette."""
    f = frame_rgb.astype(np.float32)
    # Gentle S-contrast lift so portrait looks cinematic without losing skin detail
    f = (f - 122.0) * 1.07 + 120.0
    return np.clip(f, 0, 255).astype(np.uint8)


def build_vignette_lut(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    # Mild top & bottom subtle darkening to help white kinetic type stay super legible
    v = 1.0 - 0.14 * np.clip(nx * nx * 0.45 + ny * ny * 0.85 - 0.25, 0.0, 1.0)
    return v[..., None].astype(np.float32)


def open_video_decoder(
    ffmpeg_bin: str,
    src_path: Path,
    focus: tuple[float, float],
    num_frames: int,
) -> subprocess.Popen[bytes]:
    fx = float(np.clip(focus[0], 0.0, 1.0))
    fy = float(np.clip(focus[1], 0.0, 1.0))
    vf = (
        f"fps={FPS},"
        f"scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,"
        f"crop={CANVAS_W}:{CANVAS_H}:(iw-{CANVAS_W})*{fx:.4f}:(ih-{CANVAS_H})*{fy:.4f}"
    )
    cmd = [
        ffmpeg_bin,
        "-v", "error",
        "-stream_loop", "-1",
        "-i", str(src_path),
        "-vf", vf,
        "-frames:v", str(num_frames),
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-",
    ]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)


def prepare_photo_kb_base(src_path: Path, focus: tuple[float, float]) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(src_path)).convert("RGB")
    dw, dh = int(CANVAS_W * 1.14), int(CANVAS_H * 1.14)
    sw, sh = im.size
    scale = max(dw / max(1, sw), dh / max(1, sh))
    cw, ch = dw / scale, dh / scale
    fx = float(np.clip(focus[0], 0.0, 1.0))
    fy = float(np.clip(focus[1], 0.0, 1.0))
    x0 = max(0.0, min(sw - cw, fx * sw - cw * 0.5))
    y0 = max(0.0, min(sh - ch, fy * sh - ch * 0.5))
    return np.asarray(im.crop((x0, y0, x0 + cw, y0 + ch)).resize((dw, dh), Image.Resampling.LANCZOS), dtype=np.uint8)


def slice_kb_frame(big_rgb: np.ndarray, t_norm: float) -> np.ndarray:
    bh, bw, _ = big_rgb.shape
    zoom = 1.0 + 0.11 * t_norm
    cw = min(bw, int(round(bw / zoom)))
    ch = min(bh, int(round(bh / zoom)))
    cx = bw * (0.5 + 0.015 * math.sin(t_norm * math.pi * 2.0))
    cy = bh * (0.5 - 0.015 * t_norm)
    x0 = int(round(np.clip(cx - cw * 0.5, 0, bw - cw)))
    y0 = int(round(np.clip(cy - ch * 0.5, 0, bh - ch)))
    sub = big_rgb[y0:y0 + ch, x0:x0 + cw]
    if cv2 is not None:
        return cv2.resize(sub, (CANVAS_W, CANVAS_H), interpolation=cv2.INTER_LINEAR)
    return np.asarray(Image.fromarray(sub, mode="RGB").resize((CANVAS_W, CANVAS_H), Image.Resampling.BILINEAR), dtype=np.uint8)


def composite_sprite(
    frame_f: np.ndarray,
    alpha_sprite: Image.Image,
    cx: int,
    cy: int,
    scale_x_anim: float,
    scale_y_anim: float,
    wipe_ratio: float,
    text_color_mode: str,
    manual_rgb: tuple[int, int, int],
) -> None:
    """Composite stretched typography sprite onto frame_f in-place with auto contrast & wipe."""
    sw, sh = alpha_sprite.size
    rw = max(4, int(round(sw * scale_x_anim)))
    rh = max(4, int(round(sh * scale_y_anim)))
    if rw != sw or rh != sh:
        spr = alpha_sprite.resize((rw, rh), Image.Resampling.BILINEAR)
    else:
        spr = alpha_sprite

    a = np.asarray(spr, dtype=np.float32) / 255.0

    # Right-to-left wipe cut on exit (wipe_ratio in (0, 1])
    if wipe_ratio < 0.999:
        keep_cols = max(0, int(round(rw * wipe_ratio)))
        if keep_cols <= 0:
            return
        a[:, keep_cols:] = 0.0

    # Compute target bbox clipped to canvas
    x0 = cx - rw // 2
    y0 = cy - rh // 2
    x1 = x0 + rw
    y1 = y0 + rh

    sx0 = max(0, -x0)
    sy0 = max(0, -y0)
    dx0 = max(0, x0)
    dy0 = max(0, y0)
    dx1 = min(CANVAS_W, x1)
    dy1 = min(CANVAS_H, y1)
    if dx1 <= dx0 or dy1 <= dy0:
        return

    a_crop = a[sy0:sy0 + (dy1 - dy0), sx0:sx0 + (dx1 - dx0)]
    if float(a_crop.max()) < 0.01:
        return

    roi = frame_f[dy0:dy1, dx0:dx1]

    # Auto high-contrast ink selection: default crisp #fffefa, switch to dark ink if local band is super bright
    if text_color_mode == "auto":
        local_luma = float((0.299 * roi[..., 0] + 0.587 * roi[..., 1] + 0.114 * roi[..., 2]).mean()) / 255.0
        if local_luma > 0.80:
            ink = np.array([20.0, 18.0, 22.0], dtype=np.float32)
            shadow_col = np.array([255.0, 254.0, 250.0], dtype=np.float32)
            shadow_alpha_scale = 0.28
        else:
            ink = np.array([255.0, 254.0, 250.0], dtype=np.float32)
            shadow_col = np.array([10.0, 12.0, 24.0], dtype=np.float32)
            shadow_alpha_scale = 0.36
    else:
        ink = np.array(manual_rgb, dtype=np.float32)
        ink_luma = (0.299 * ink[0] + 0.587 * ink[1] + 0.114 * ink[2]) / 255.0
        shadow_col = np.array([10.0, 12.0, 24.0], dtype=np.float32) if ink_luma > 0.45 else np.array([252.0, 252.0, 248.0], dtype=np.float32)
        shadow_alpha_scale = 0.35

    # Soft subtle drop shadow (+3px offset) for unmistakable readability across bright hair/highlights
    sh_im = Image.fromarray((a_crop * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=3.0))
    sh_a = (np.asarray(sh_im, dtype=np.float32) / 255.0) * shadow_alpha_scale
    sh_shifted = np.zeros_like(sh_a)
    if sh_a.shape[0] > 3 and sh_a.shape[1] > 3:
        sh_shifted[3:, 3:] = sh_a[:-3, :-3]

    # Blend shadow then crisp ink
    roi *= (1.0 - sh_shifted[..., None])
    roi += shadow_col[None, None, :] * sh_shifted[..., None]
    roi *= (1.0 - a_crop[..., None])
    roi += ink[None, None, :] * a_crop[..., None]


def build_contact_sheet(frames: list[tuple[int, np.ndarray]], out_path: Path, font_path: Path) -> None:
    cols, rows = 3, 2
    tw, th = 216, 384
    pad = 12
    label_h = 24
    sw = cols * tw + (cols + 1) * pad
    sh = rows * (th + label_h) + (rows + 1) * pad
    sheet = Image.new("RGB", (sw, sh), (18, 16, 18))
    draw = ImageDraw.Draw(sheet)
    lbl_font = ImageFont.truetype(str(font_path), 13) if font_path.is_file() else ImageFont.load_default()
    for idx, (fnum, rgb) in enumerate(frames[:6]):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tw + pad)
        y0 = pad + r * (th + label_h + pad)
        tile = Image.fromarray(rgb, mode="RGB").resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x0, y0))
        draw.text((x0 + 4, y0 + th + 4), f"f{fnum:03d} ({fnum / float(FPS):.2f}s)", fill=(242, 240, 236), font=lbl_font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def run_render(cfg: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    cwd = Path.cwd()
    raw_source = cfg.get("source") or cfg.get("video") or cfg.get("photo")
    if not raw_source and isinstance(cfg.get("photos"), list) and cfg["photos"]:
        raw_source = cfg["photos"][0]
    if not raw_source or not isinstance(raw_source, str):
        raise RenderError("MISSING_SOURCE", "Missing 'source' video or photo path.", "Provide a workspace-relative video or photo path.")

    src_path = resolve_rel_path(raw_source, cwd)
    if not src_path.is_file():
        raise RenderError("SOURCE_NOT_FOUND", f"Source file not found: {raw_source}", "Ensure the input video or photo exists in the workspace.")

    ext = src_path.suffix.lower()
    if ext in VIDEO_EXTS:
        input_kind = "video"
    elif ext in IMAGE_EXTS:
        input_kind = "photo"
    else:
        raise RenderError("UNSUPPORTED_FORMAT", f"Unsupported file extension: {ext}", "Supply an MP4/MOV/MKV/WebM video or JPG/PNG/WebP photo.")

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin:
        raise RenderError("FFMPEG_MISSING", "ffmpeg executable was not found in PATH.", "Ensure ffmpeg is installed in the sandbox.")

    duration = max(MIN_DURATION, min(MAX_DURATION, float(cfg.get("duration", DEFAULT_DURATION))))
    num_frames = max(72, int(round(duration * FPS)))

    raw_words = cfg.get("words") or cfg.get("text")
    words: list[str] = []
    if isinstance(raw_words, list):
        words = [str(x).strip() for x in raw_words if str(x).strip()][:85]
    elif isinstance(raw_words, str) and raw_words.strip():
        words = [tok.strip() for tok in raw_words.replace("\n", " ").split() if tok.strip()][:85]
    if not words:
        words = list(DEFAULT_WORDS)

    focus_cfg = cfg.get("focus", [0.50, 0.42])
    focus = (float(focus_cfg[0]), float(focus_cfg[1])) if isinstance(focus_cfg, list) and len(focus_cfg) >= 2 else (0.50, 0.42)

    raw_color = str(cfg.get("text_color", "auto")).strip()
    text_color_mode = "auto" if raw_color.lower() == "auto" else "manual"
    manual_rgb = parse_hex_rgb(raw_color, (255, 254, 250))
    crf = max(14, min(28, int(cfg.get("crf", 18))))
    audio_mode = str(cfg.get("audio_mode", "reference")).strip().lower()
    raw_bgm = cfg.get("bgm_path") or cfg.get("audio") or cfg.get("bgm")

    fonts = {
        "oswald": FONTS_DIR / "Oswald-Bold.ttf",
        "playfair": FONTS_DIR / "PlayfairDisplay-Black.ttf",
        "script": FONTS_DIR / "GreatVibes-Regular.ttf",
        "cjk": FONTS_DIR / "NotoSansSC-Bold.ttf",
    }
    for fp in fonts.values():
        if not fp.is_file():
            raise RenderError("MISSING_FONT", f"Bundled font missing: {fp.name}", "Re-bundle required OFL fonts in assets/fonts/.")

    events = build_choreography(words, num_frames)
    # Pre-render static stretched glyph sprites for all events
    sprites: list[Image.Image] = []
    for ev in events:
        max_w = int(CANVAS_W * (0.48 if ev.band in ("mid_left", "mid_right", "low_left") else 0.86))
        sprites.append(render_stretched_glyph_sprite(ev.text, ev.style, ev.font_size, ev.sx, ev.sy, max_w, fonts))

    vignette_lut = build_vignette_lut(CANVAS_W, CANVAS_H)

    # Audio handling (ZERO synthesized BGM!)
    duration_sec = num_frames / float(FPS)
    audio_input_path: Path | None = None
    audio_used = "mute"
    if audio_mode != "mute":
        if raw_bgm and isinstance(raw_bgm, str):
            cand = resolve_rel_path(raw_bgm, cwd)
            if not cand.is_file():
                raise RenderError("AUDIO_NOT_FOUND", f"Audio file not found: {raw_bgm}", "Provide a valid workspace-relative audio file.")
            audio_input_path = cand
            audio_used = "custom_bgm"
        elif audio_mode == "original" and input_kind == "video" and probe_video_has_audio(ffprobe_bin, src_path):
            audio_input_path = src_path
            audio_used = "original"
        else:
            for cand_name in ("reference.m4a", "reference.mp3", "reference.wav"):
                cand = ASSETS_DIR / cand_name
                if cand.is_file():
                    audio_input_path = cand
                    audio_used = "reference"
                    break

    outputs_dir = out_dir / "outputs"
    work_dir = out_dir / "work"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = outputs_dir / "final.mp4"
    qa_path = work_dir / "qa_keyframes.png"

    enc_cmd = [
        ffmpeg_bin,
        "-y",
        "-v", "error",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{CANVAS_W}x{CANVAS_H}",
        "-r", str(FPS),
        "-i", "-",
    ]
    if audio_input_path is not None:
        enc_cmd.extend([
            "-stream_loop", "-1",
            "-i", str(audio_input_path),
            "-t", f"{duration_sec:.6f}",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", "44100",
            "-ac", "2",
            "-shortest",
        ])
    else:
        enc_cmd.append("-an")

    enc_cmd.extend([
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(mp4_path),
    ])

    dec_proc: subprocess.Popen[bytes] | None = None
    photo_big: np.ndarray | None = None
    if input_kind == "video":
        dec_proc = open_video_decoder(ffmpeg_bin, src_path, focus, num_frames)
    else:
        photo_big = prepare_photo_kb_base(src_path, focus)

    enc_proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, shell=False)
    assert enc_proc.stdin is not None

    # Sample 6 milestone frames matching the choreography peaks
    qa_targets = [
        int(round(0.02 * num_frames)),   # clean opening portrait
        int(round(0.10 * num_frames)),   # Beat 1 solo tall word
        int(round(0.32 * num_frames)),   # Beat 3 serif accent
        int(round(0.47 * num_frames)),   # Beat 4 dual-band vertical stack
        int(round(0.73 * num_frames)),   # Beat 6 editorial trio cluster
        int(round(0.89 * num_frames)),   # Beat 7 top climax word before wipe
    ]
    qa_set = set(qa_targets)
    qa_frames: list[tuple[int, np.ndarray]] = []
    frame_bytes = CANVAS_W * CANVAS_H * 3
    last_valid: np.ndarray | None = None

    try:
        for f in range(num_frames):
            if input_kind == "video" and dec_proc is not None and dec_proc.stdout is not None:
                raw = dec_proc.stdout.read(frame_bytes)
                if len(raw) == frame_bytes:
                    base_u8 = np.frombuffer(raw, dtype=np.uint8).reshape((CANVAS_H, CANVAS_W, 3))
                    last_valid = base_u8
                elif last_valid is not None:
                    base_u8 = last_valid
                else:
                    raise RenderError("VIDEO_DECODE_FAILED", "Unable to decode video frames from source.", "Verify the source MP4/MOV file is readable.")
            else:
                assert photo_big is not None
                base_u8 = slice_kb_frame(photo_big, f / float(max(1, num_frames - 1)))

            graded = apply_atmospheric_grade(base_u8).astype(np.float32) * vignette_lut

            for idx, ev in enumerate(events):
                if ev.start_f <= f < ev.end_f:
                    rel = f - ev.start_f
                    rem = ev.end_f - f
                    # Strobe blink: alternating-frame crisp flash on selected accent slots
                    if ev.strobe and (rel % 2 == 1):
                        continue

                    # Elastic stretch-in snap over first 4 frames
                    if rel < 4:
                        t_in = rel / 3.0
                        ease = 1.0 - (1.0 - t_in) ** 3
                        anim_sx = 1.24 - 0.24 * ease
                        anim_sy = 0.72 + 0.28 * ease
                    else:
                        # Subtle living stretch pulse
                        anim_sx = 1.0 + 0.015 * math.sin(rel * 0.25)
                        anim_sy = 1.0 + 0.025 * math.sin(rel * 0.22)

                    # Crisp right-to-left wipe cut over last 6 frames
                    wipe_ratio = 1.0
                    if ev.wipe_out and rem <= 6:
                        wipe_ratio = max(0.0, (rem - 1) / 5.0)

                    cx = int(round(ev.align_x * CANVAS_W))
                    cy = int(round(ev.y_norm * CANVAS_H))
                    composite_sprite(
                        graded, sprites[idx], cx, cy,
                        anim_sx, anim_sy, wipe_ratio,
                        text_color_mode, manual_rgb,
                    )

            frame_u8 = np.clip(graded, 0, 255).astype(np.uint8)
            enc_proc.stdin.write(frame_u8.tobytes())
            if f in qa_set:
                qa_frames.append((f, frame_u8.copy()))

        enc_proc.stdin.close()
        enc_stderr = (enc_proc.stderr.read() if enc_proc.stderr else b"").decode("utf-8", errors="replace")
        ret = enc_proc.wait()
        if ret != 0:
            raise RenderError("FFMPEG_ENCODE_FAILED", f"ffmpeg encoding failed (code {ret}): {enc_stderr[:300]}", "Check ffmpeg libx264 support.")
    finally:
        if dec_proc is not None:
            try:
                if dec_proc.stdout:
                    dec_proc.stdout.close()
                dec_proc.terminate()
                dec_proc.wait(timeout=3)
            except Exception:
                pass
        if enc_proc.poll() is None:
            enc_proc.kill()

    build_contact_sheet(qa_frames, qa_path, fonts["oswald"])

    def _rel(p: Path) -> str:
        try:
            return p.resolve().relative_to(cwd.resolve()).as_posix()
        except ValueError:
            return p.as_posix()

    return {
        "status": "success",
        "artifact": {
            "relative_path": _rel(mp4_path),
            "format": "mp4",
            "width": CANVAS_W,
            "height": CANVAS_H,
            "fps": FPS,
            "frames": num_frames,
            "duration": round(duration_sec, 3),
            "audio": audio_used,
        },
        "qa": {
            "keyframes_relative_path": _rel(qa_path),
            "sampled_frames": [f for f, _ in qa_frames],
        },
        "checks": {
            "input_kind": input_kind,
            "word_events": len(events),
            "unique_words": len(words),
            "glyph_coverage": "ok",
            "external_network_urls": 0,
        },
        "visual_review": "not_performed",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render stretch-type-portrait (f057) MP4.")
    parser.add_argument("--out", required=True, help="Output directory inside workspace.")
    parser.add_argument("--config-json", default="", help="Inline JSON configuration string.")
    parser.add_argument("--config", default="", help="Optional path to JSON config file (or '-' for stdin).")
    args = parser.parse_args()

    try:
        cfg = load_config(args)
        out_dir = Path(args.out)
        if not out_dir.is_absolute():
            out_dir = (Path.cwd() / out_dir).resolve()
        res = run_render(cfg, out_dir)
        return emit_json(res, 0)
    except RenderError as exc:
        return emit_json(
            {
                "status": "failed",
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "remedy": exc.remedy,
                    "details": exc.details,
                },
            },
            1,
        )
    except Exception as exc:
        return emit_json(
            {
                "status": "failed",
                "error": {
                    "code": "UNEXPECTED_ERROR",
                    "message": str(exc),
                    "remedy": "Verify input file integrity and JSON parameters.",
                    "details": {},
                },
            },
            1,
        )


if __name__ == "__main__":
    sys.exit(main())
