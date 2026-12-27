#!/usr/bin/env python3
"""Pure-stdlib indexed pixel-art sprite-sheet generator (emits lossless RGBA PNG).

Input JSON schema:
{
  "tile_w": 16,
  "tile_h": 16,
  "palette": { ".": null, "k": "#1a1c2c", "w": "#f4f4f4", "r": "#b13e53" },
  "sprites": {
    "player": [
      ["..kk..", "..."],   // frame 0: tile_h rows, each tile_w chars
      ["..kk..", "..."]    // frame 1
    ]
  }
}
"""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from pathlib import Path


def parse_hex_rgba(value: str | None) -> tuple[int, int, int, int]:
    if value is None or value == "" or value.lower() == "transparent":
        return (0, 0, 0, 0)
    h = value.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) == 6:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)
    if len(h) == 8:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16))
    raise ValueError(f"Invalid hex color: {value!r}")


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def encode_rgba_png(width: int, height: int, pixels: bytes) -> bytes:
    if len(pixels) != width * height * 4:
        raise ValueError("Pixel buffer size mismatch")
    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type None
        raw.extend(pixels[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def build_spritesheet(spec: dict) -> tuple[bytes, dict]:
    tile_w = int(spec["tile_w"])
    tile_h = int(spec["tile_h"])
    if tile_w <= 0 or tile_h <= 0:
        raise ValueError("tile_w and tile_h must be positive integers")

    palette_raw = spec["palette"]
    palette = {k: parse_hex_rgba(v) for k, v in palette_raw.items()}
    palette.setdefault(".", (0, 0, 0, 0))

    sprites: dict[str, list[list[str]]] = spec["sprites"]
    if not sprites:
        raise ValueError("spec.sprites must contain at least one sprite")

    max_frames = max(len(frames) for frames in sprites.values())
    if max_frames <= 0:
        raise ValueError("Every sprite must have at least one frame")

    width = max_frames * tile_w
    height = len(sprites) * tile_h
    buf = bytearray(width * height * 4)

    meta: dict[str, dict] = {}
    for row_idx, (name, frames) in enumerate(sprites.items()):
        if not frames:
            raise ValueError(f"Sprite {name!r} has no frames")
        coords = []
        for col_idx, frame in enumerate(frames):
            if len(frame) != tile_h:
                raise ValueError(
                    f"Sprite {name!r} frame {col_idx}: expected {tile_h} rows, got {len(frame)}"
                )
            ox = col_idx * tile_w
            oy = row_idx * tile_h
            for y, row_str in enumerate(frame):
                if len(row_str) != tile_w:
                    raise ValueError(
                        f"Sprite {name!r} frame {col_idx} row {y}: expected width {tile_w}, got {len(row_str)}"
                    )
                for x, ch in enumerate(row_str):
                    if ch not in palette:
                        raise ValueError(
                            f"Sprite {name!r} frame {col_idx} ({x},{y}): unknown palette key {ch!r}"
                        )
                    r, g, b, a = palette[ch]
                    idx = ((oy + y) * width + (ox + x)) * 4
                    buf[idx] = r
                    buf[idx + 1] = g
                    buf[idx + 2] = b
                    buf[idx + 3] = a
            coords.append({"x": ox, "y": oy, "w": tile_w, "h": tile_h})
        meta[name] = {"row": row_idx, "frames": coords}

    return encode_rgba_png(width, height, bytes(buf)), {
        "sheet_w": width,
        "sheet_h": height,
        "tile_w": tile_w,
        "tile_h": tile_h,
        "sprites": meta,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a PNG sprite sheet from indexed JSON matrices.")
    parser.add_argument("spec", type=Path, help="Input JSON sprite specification.")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output PNG path.")
    parser.add_argument("--meta", type=Path, default=None, help="Optional atlas metadata JSON path.")
    args = parser.parse_args(argv)

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    png_bytes, meta = build_spritesheet(spec)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(png_bytes)
    if args.meta is not None:
        args.meta.parent.mkdir(parents=True, exist_ok=True)
        args.meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Wrote {args.output} ({meta['sheet_w']}x{meta['sheet_h']} px, {len(meta['sprites'])} sprites)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
