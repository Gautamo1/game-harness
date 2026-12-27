#!/usr/bin/env python3
"""Curated retro pixel-art palette tool (stdlib only)."""

from __future__ import annotations

import argparse
import json

PALETTES: dict[str, dict[str, str]] = {
    "pico8": {
        "black": "#000000",
        "dark_blue": "#1d2b53",
        "dark_purple": "#7e2553",
        "dark_green": "#008751",
        "brown": "#ab5236",
        "dark_gray": "#5f574f",
        "light_gray": "#c2c3c7",
        "white": "#fff1e8",
        "red": "#ff004d",
        "orange": "#ffa300",
        "yellow": "#ffec27",
        "green": "#00e436",
        "blue": "#29adff",
        "indigo": "#83769c",
        "pink": "#ff77a8",
        "peach": "#ffccaa",
    },
    "sweetie16": {
        "ink": "#1a1c2c",
        "plum": "#5d275d",
        "crimson": "#b13e53",
        "orange": "#ef7d57",
        "gold": "#ffcd75",
        "lime": "#a7f070",
        "green": "#38b764",
        "teal": "#257179",
        "navy": "#29366f",
        "blue": "#3b5dc9",
        "sky": "#41a6f6",
        "cyan": "#73eff7",
        "white": "#f4f4f4",
        "silver": "#94b0c2",
        "slate": "#566c86",
        "charcoal": "#333c57",
    },
    "gameboy": {
        "darkest": "#0f380f",
        "dark": "#306230",
        "light": "#8bac0f",
        "lightest": "#9bbc0f",
    },
    "db16": {
        "ink": "#140c1c",
        "maroon": "#442434",
        "steel": "#30346d",
        "gray": "#4e4a4e",
        "brown": "#854c30",
        "forest": "#346524",
        "red": "#d04648",
        "stone": "#757161",
        "blue": "#597dce",
        "orange": "#d27d2c",
        "silver": "#8595a1",
        "green": "#6daa2c",
        "peach": "#d2aa99",
        "sky": "#6dc2ca",
        "gold": "#dad45e",
        "cream": "#deeed6",
    },
    "endesga32": {
        "rust": "#be4a2f",
        "orange": "#d77643",
        "sand": "#ead4aa",
        "tan": "#e4a672",
        "brown": "#b86f50",
        "umber": "#733e39",
        "mahogany": "#3e2731",
        "crimson": "#a22633",
        "red": "#e43b44",
        "coral": "#f77622",
        "amber": "#feae34",
        "yellow": "#fee761",
        "lime": "#63c74d",
        "green": "#3e8948",
        "pine": "#265c42",
        "deep_teal": "#193c3e",
        "void": "#181425",
        "midnight": "#262b44",
        "slate": "#3a4466",
        "steel": "#5a6988",
        "ash": "#8b9bb4",
        "white": "#ffffff",
        "mist": "#c0cbdc",
        "ice": "#2ce8f5",
        "azure": "#0099db",
        "blue": "#124e89",
        "magenta": "#ff0044",
        "purple": "#68386c",
        "violet": "#b55088",
        "pink": "#f6757a",
        "blush": "#e8b796",
        "clay": "#c28569",
    },
}


def relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect and export retro pixel-art palettes.")
    parser.add_argument("--list", action="store_true", help="List available palette names.")
    parser.add_argument("--name", default="sweetie16", choices=sorted(PALETTES))
    parser.add_argument("--format", default="json", choices=("json", "js", "css"))
    args = parser.parse_args(argv)

    if args.list:
        for name, colors in sorted(PALETTES.items()):
            print(f"{name} ({len(colors)} colors)")
        return 0

    pal = PALETTES[args.name]
    if args.format == "json":
        print(json.dumps({"name": args.name, "colors": pal}, indent=2))
    elif args.format == "js":
        print(f"export const PALETTE_NAME = {json.dumps(args.name)};")
        print(f"export const PALETTE = {json.dumps(pal, indent=2)};")
    elif args.format == "css":
        lines = [":root {"]
        for k, v in pal.items():
            lines.append(f"  --pal-{k.replace('_', '-')}: {v};")
        lines.append("}")
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
