"""Tests for c7 helper scripts: scaffold_game, sprite_gen, palette_tool, check_game."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "harness_base" / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_palette_tool():
    pt = _load("palette_tool")
    assert "sweetie16" in pt.PALETTES
    assert "pico8" in pt.PALETTES
    assert pt.relative_luminance("#f4f4f4") > pt.relative_luminance("#1a1c2c")


def test_sprite_gen_emits_valid_png(tmp_path: Path):
    sg = _load("sprite_gen")
    spec = {
        "tile_w": 4,
        "tile_h": 4,
        "palette": {".": None, "k": "#1a1c2c", "y": "#ffcd75"},
        "sprites": {
            "coin": [
                [".kk.", "kyyk", "kyyk", ".kk."],
                ["..k.", ".ky.", ".ky.", "..k."],
            ]
        },
    }
    png_bytes, meta = sg.build_spritesheet(spec)
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert meta["sheet_w"] == 8
    assert meta["sheet_h"] == 4
    out_png = tmp_path / "sheet.png"
    out_png.write_bytes(png_bytes)
    # Cross-check with Pillow if installed
    try:
        from PIL import Image

        img = Image.open(out_png)
        assert img.size == (8, 4)
        assert img.mode == "RGBA"
    except ImportError:
        pass


def test_scaffold_and_verify_canvas_game(tmp_path: Path):
    sc = _load("scaffold_game")
    ck = _load("check_game")
    gdir = tmp_path / "canvas_game"
    sc.scaffold("canvas", gdir, "Star Test", 320, 180)
    res = ck.verify_game(gdir, browser_smoke=True)
    assert res["ok"] is True, res
    assert res["engine"] == "canvas2d"
    assert res["errors"] == []


def test_scaffold_and_verify_phaser_game(tmp_path: Path):
    sc = _load("scaffold_game")
    ck = _load("check_game")
    gdir = tmp_path / "phaser_game"
    sc.scaffold("phaser", gdir, "Crypt Test", 320, 180)
    res = ck.verify_game(gdir, browser_smoke=True)
    assert res["ok"] is True, res
    assert res["engine"] == "phaser3"
    assert res["errors"] == []


def test_check_game_catches_blurry_canvas(tmp_path: Path):
    ck = _load("check_game")
    gdir = tmp_path / "bad_canvas"
    gdir.mkdir()
    (gdir / "index.html").write_text(
        '<!DOCTYPE html><html><body><canvas id="c"></canvas><script src="game.js"></script></body></html>',
        encoding="utf-8",
    )
    (gdir / "game.js").write_text(
        'const ctx = document.getElementById("c").getContext("2d"); ctx.fillRect(0, 0, 10, 10);',
        encoding="utf-8",
    )
    res = ck.verify_game(gdir, browser_smoke=False)
    assert res["ok"] is False
    assert any("imageSmoothingEnabled" in e for e in res["errors"])


def test_xml_tool_call_parser():
    from game_harness.dory_client import parse_xml_tool_calls, strip_thinking

    raw = (
        "<think>Let me write the file.</think>\n"
        "<tool_call>\n"
        "<function=write_file>\n"
        "<parameter=path>\ngame.js\n</parameter>\n"
        "<parameter=content>\nconsole.log('hi');\n</parameter>\n"
        "</function>\n"
        "</tool_call>"
    )
    no_think = strip_thinking(raw)
    cleaned, calls = parse_xml_tool_calls(no_think)
    assert cleaned == ""
    assert len(calls) == 1
    assert calls[0].name == "write_file"
    assert calls[0].arguments["path"] == "game.js"
    assert calls[0].arguments["content"] == "console.log('hi');"
