"""End-to-end smoke test running Google Harness²'s real run_domain() recursion with PixelGameAdapter."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from harness2.core.proposer import Reply
from harness2.core.schedule import run_domain

from game_harness.adapter import PixelGameAdapter

ROOT = Path(__file__).resolve().parent.parent


def _load_scaffolder():
    spec = importlib.util.spec_from_file_location(
        "scaffold_mod_smoke", ROOT / "harness_base" / "scripts" / "scaffold_game.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scaffold_mod_smoke"] = mod
    spec.loader.exec_module(mod)
    return mod


class _FakeAgent:
    def __init__(self):
        self.scaffolder = _load_scaffolder()
        self.calls = 0

    def run(self, *, task_prompt: str, harness_dir: Path, workspace: Path):
        from game_harness.agent import AgentResult

        self.calls += 1
        engine = "phaser" if "Phaser" in task_prompt else "canvas"
        self.scaffolder.scaffold(engine, workspace, "Smoke Pixel", 320, 180)
        return AgentResult(
            ok=True,
            final_text="Scaffolded and verified.",
            steps=2,
            wall_s=0.1,
            trajectory_lines=[f"[ACTION] scaffold_game.py --engine {engine}"],
        )


class _DeterministicProposer:
    def __init__(self, spec):
        self.spec = spec
        self._calls: list[Reply] = []

    def call(self, mission: str, context_dir: Path | str, label: str, **kwargs) -> Reply:
        ctx = Path(context_dir)
        workspace = None
        if label.startswith("select."):
            cands = sorted((ctx / "candidates").glob("*.md"))
            chosen = cands[0].stem
            text = f"<why>Clean pixel-art config and passing syntax checks.</why>\n```choice\n{chosen}\n```"
        elif label.startswith("experience."):
            text = (
                "<edits>\ncomponent: guardrails.md\ncandidates: inv1\n"
                "change: clarified integer camera rounding\n"
                "observed: game passed verification cleanly\n"
                "verdict: helped\n</edits>\n\n"
                "<experience>\ncue: When building Canvas 2D pixel games\n"
                "lesson: Always snap draw coordinates and keep imageSmoothingEnabled=false.\n"
                "evidence: Verified clean rendering in the probe rollout.\n"
                "confidence: high\n</experience>"
            )
        else:
            workspace = ctx / "harness"
            g = workspace / "guardrails.md"
            if g.is_file() and "Smoke note:" not in g.read_text(encoding="utf-8"):
                g.write_text(
                    g.read_text(encoding="utf-8")
                    + "\n- Smoke note: always verify integer scale factor >= 1.\n",
                    encoding="utf-8",
                )
            text = "<notes>Added integer scale safety reminder.</notes>"
        reply = Reply(label=label, text=text, ok=True, attempts=1, channel="opencode", workspace=workspace)
        self._calls.append(reply)
        return reply


def test_real_harness2_sequential_and_parallel(tmp_path: Path):
    runs_root = tmp_path / "runs"
    agent = _FakeAgent()
    adapter = PixelGameAdapter(
        runs_root=runs_root,
        agent=agent,
        browser_smoke=False,
    )
    prop = _DeterministicProposer(adapter.spec.channels["proposer"])

    res = run_domain(
        "canvas",
        ["canvas/space-invaders-mini"],
        1,
        adapter=adapter,
        prop=prop,
        runs_root=runs_root,
        library_root=tmp_path / "library" / "k1",
        modes=("seq", "agg"),
    )
    assert res["failed"] == 0, json.dumps(res, indent=2)
    assert res["done"] == 1
    assert agent.calls >= 4
    # Persistent Harness² library should have recorded EXPERIENCE.md
    exp_files = list((tmp_path / "library").rglob("EXPERIENCE.md"))
    assert len(exp_files) >= 1
