"""Reproducible QORVEX brand asset and Windows .ico generator (stdlib only).

Generates:
- Precision Q vector SVGs (dark/light primary, dark/light horizontal lockup, flat-gold symbol)
- Anti-aliased PNGs (256px, 48px, 32px, 16px)
- Multi-resolution Windows icon (`assets/qorvex/qorvex.ico`) using flat Champagne Gold (#C6A66B)
  on Midnight Navy (#0B1324) with no metallic gradients.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

NAVY = (11, 19, 36, 255)        # #0B1324
SURFACE = (20, 34, 56, 255)     # #142238
GOLD = (198, 166, 107, 255)     # #C6A66B
SILVER = (230, 232, 237, 255)   # #E6E8ED
TRANSPARENT = (0, 0, 0, 0)


def _encode_png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _encode_ico(png_frames: list[tuple[int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(png_frames))
    offset = 6 + 16 * len(png_frames)
    entries = bytearray()
    body = bytearray()
    for size, data in png_frames:
        dim = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        body.extend(data)
        offset += len(data)
    return header + bytes(entries) + bytes(body)


def _blend(bg: tuple[int, int, int, int], fg: tuple[int, int, int, int], alpha: float) -> tuple[int, int, int, int]:
    a = max(0.0, min(1.0, alpha))
    return (
        int(round(bg[0] * (1 - a) + fg[0] * a)),
        int(round(bg[1] * (1 - a) + fg[1] * a)),
        int(round(bg[2] * (1 - a) + fg[2] * a)),
        255 if bg[3] == 255 else int(round(255 * a)),
    )


def _dist_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _render_precision_q_png(size: int) -> bytes:
    """Rasterize flat-gold Precision Q on Midnight Navy rounded badge with 4x4 supersampling."""
    buf = bytearray(size * size * 4)
    cx = cy = size * 0.5
    r_outer = size * 0.31
    r_inner = size * 0.19
    badge_r = size * 0.45
    corner = size * 0.11
    tail_ax, tail_ay = cx + size * 0.08, cy + size * 0.08
    tail_bx, tail_by = cx + size * 0.31, cy + size * 0.31
    tail_half = max(1.0, size * 0.055)
    ring_w = (r_outer - r_inner) * 0.5
    ring_mid = (r_outer + r_inner) * 0.5

    samples = (0.125, 0.375, 0.625, 0.875)
    for y in range(size):
        for x in range(size):
            in_badge_hits = 0
            gold_hits = 0
            for sy in samples:
                py = y + sy
                for sx in samples:
                    px = x + sx
                    # Rounded square SDF for badge
                    dx = max(abs(px - cx) - (badge_r - corner), 0.0)
                    dy = max(abs(py - cy) - (badge_r - corner), 0.0)
                    if math.hypot(dx, dy) <= corner:
                        in_badge_hits += 1
                    # Precision Q ring + diagonal tail
                    d_ring = abs(math.hypot(px - cx, py - cy) - ring_mid)
                    d_tail = _dist_segment(px, py, tail_ax, tail_ay, tail_bx, tail_by)
                    if d_ring <= ring_w or d_tail <= tail_half:
                        gold_hits += 1

            idx = (y * size + x) * 4
            if in_badge_hits == 0 and gold_hits == 0:
                buf[idx : idx + 4] = bytes(TRANSPARENT)
            else:
                bg_a = in_badge_hits / 16.0
                fg_a = gold_hits / 16.0
                r, g, b, _ = _blend(NAVY, GOLD, fg_a)
                a = int(round(max(bg_a, fg_a) * 255))
                buf[idx : idx + 4] = bytes((r, g, b, a))
    return _encode_png(size, size, bytes(buf))


def _svg_precision_q_mark(cx: float, cy: float, scale: float, stroke_hex: str) -> str:
    r = 34 * scale
    sw = 10 * scale
    tx1, ty1 = cx + 8 * scale, cy + 8 * scale
    tx2, ty2 = cx + 36 * scale, cy + 36 * scale
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" '
        f'stroke="{stroke_hex}" stroke-width="{sw:.1f}"/>\n'
        f'  <line x1="{tx1:.1f}" y1="{ty1:.1f}" x2="{tx2:.1f}" y2="{ty2:.1f}" '
        f'stroke="{stroke_hex}" stroke-width="{sw:.1f}" stroke-linecap="square"/>'
    )


def generate_assets(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # 1. Simplified flat-gold Q symbol
    sym_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">\n'
        f'  {_svg_precision_q_mark(64, 60, 1.0, "#C6A66B")}\n'
        "</svg>\n"
    )
    p = output_dir / "qorvex_symbol_gold.svg"
    p.write_text(sym_svg, encoding="utf-8")
    written.append(p)

    # 2. Primary dark & light logos
    for variant, bg_hex, fg_hex, sub_hex in (
        ("dark", "#0B1324", "#E6E8ED", "#C6A66B"),
        ("light", "#F5F7FA", "#0B1324", "#9A7B42"),
    ):
        primary = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220">\n'
            f'  <rect width="320" height="220" rx="16" fill="{bg_hex}"/>\n'
            f'  {_svg_precision_q_mark(160, 74, 1.05, "#C6A66B")}\n'
            f'  <text x="160" y="152" text-anchor="middle" font-family="Manrope, Segoe UI, sans-serif" '
            f'font-size="28" font-weight="600" letter-spacing="2.2" fill="#C6A66B">QORVEX</text>\n'
            f'  <text x="160" y="176" text-anchor="middle" font-family="Manrope, Segoe UI, sans-serif" '
            f'font-size="9.5" font-weight="500" letter-spacing="1.6" fill="{sub_hex}">AUTONOMOUS TRADING SYSTEM</text>\n'
            "</svg>\n"
        )
        p = output_dir / f"qorvex_logo_primary_{variant}.svg"
        p.write_text(primary, encoding="utf-8")
        written.append(p)

        horiz = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 96">\n'
            f'  <rect width="420" height="96" rx="10" fill="{bg_hex}"/>\n'
            f'  {_svg_precision_q_mark(52, 46, 0.68, "#C6A66B")}\n'
            f'  <text x="102" y="47" font-family="Manrope, Segoe UI, sans-serif" '
            f'font-size="24" font-weight="600" letter-spacing="1.8" fill="#C6A66B">QORVEX</text>\n'
            f'  <text x="102" y="66" font-family="Manrope, Segoe UI, sans-serif" '
            f'font-size="9" font-weight="500" letter-spacing="1.5" fill="{sub_hex}">AUTONOMOUS TRADING SYSTEM</text>\n'
            "</svg>\n"
        )
        p_h = output_dir / f"qorvex_lockup_horizontal_{variant}.svg"
        p_h.write_text(horiz, encoding="utf-8")
        written.append(p_h)

    # 3. PNGs + Windows .ico
    frames: list[tuple[int, bytes]] = []
    for sz in (256, 48, 32, 16):
        png_bytes = _render_precision_q_png(sz)
        frames.append((sz, png_bytes))
        png_path = output_dir / f"qorvex_icon_{sz}.png"
        png_path.write_bytes(png_bytes)
        written.append(png_path)

    ico_path = output_dir / "qorvex.ico"
    ico_path.write_bytes(_encode_ico(frames))
    written.append(ico_path)
    return written


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    out = generate_assets(root / "assets" / "qorvex")
    print(f"Generated {len(out)} QORVEX brand assets in assets/qorvex/")
