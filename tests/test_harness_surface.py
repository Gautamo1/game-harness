"""Validate harness_base/ directly against Google Harness²'s real OPENCODE_SURFACE."""

from __future__ import annotations

from pathlib import Path

from harness2.core import tree as ht
from harness2.substrate.opencode import OPENCODE_SURFACE

from game_harness.adapter import PixelGameAdapter
from game_harness.opencode_export import export_opencode

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "harness_base"


def test_base_harness_passes_harness2_validation():
    t = ht.read_tree(OPENCODE_SURFACE, BASE)
    census = ht.validate(OPENCODE_SURFACE, t, allow_subagents=True)
    # Keep always-on lean for Dory2.0-4B 4-loop context budget
    assert census["always_on_chars"] < 10_000
    assert census["skills"] == 4
    assert census["sub_agents"] == 2
    assert census["scripts"] == 4
    assert census["plugins"] == 1


def test_adapter_validates_tree_and_discovers_tasks(tmp_path: Path):
    adapter = PixelGameAdapter(runs_root=tmp_path / "runs", browser_smoke=False)
    t = ht.read_tree(OPENCODE_SURFACE, BASE)
    adapter.validate_tree(t)

    tasks = adapter.tasks()
    assert "canvas/space-invaders-mini" in tasks
    assert "canvas/platformer-coin-dash" in tasks
    assert "phaser/dungeon-roguelike-lite" in tasks
    assert "phaser/endless-pixel-runner" in tasks
    assert adapter.domain_of("canvas/space-invaders-mini") == "canvas"
    assert adapter.domain_of("phaser/dungeon-roguelike-lite") == "phaser"


def test_opencode_export(tmp_path: Path):
    out = tmp_path / "oc"
    info = export_opencode(BASE, out, base_url="http://127.0.0.1:8080/v1", model_id="dory", ctx_limit=65536)
    assert Path(info["agents_md"]).is_file()
    assert Path(info["opencode_json"]).is_file()
    assert (out / ".opencode" / "skills" / "canvas-pixel-game" / "SKILL.md").is_file()
    assert (out / ".opencode" / "agent" / "pixel_artist" / "AGENT.md").is_file()
    assert (out / ".opencode" / "plugins" / "pixel_guard.ts").is_file()
    assert (out / "scripts" / "check_game.py").is_file()
