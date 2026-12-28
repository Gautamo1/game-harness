"""Google Harness² BenchmarkAdapter for 2D pixel-art HTML5/JS games."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

from harness2.core import tree as ht
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec
from harness2.substrate.opencode import OPENCODE_SURFACE, OpencodeSubstrate

from .agent import GameAgent
from .config import BASE_HARNESS_DIR, TASKS_DIR
from .harness2_compat import apply_harness2_windows_patch


def _load_verifier(script_path: Path):
    spec = importlib.util.spec_from_file_location("check_game_mod", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load verifier script: {script_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PixelGameAdapter:
    """Connects our 2D pixel-art game tasks & verifier directly to Google Harness²."""

    def __init__(
        self,
        *,
        runs_root: Path,
        agent: GameAgent | None = None,
        model_label: str = "dory-local/dory",
        base_harness_dir: Path = BASE_HARNESS_DIR,
        tasks_dir: Path = TASKS_DIR,
        browser_smoke: bool = True,
    ):
        apply_harness2_windows_patch()
        self.substrate = OpencodeSubstrate()
        self._agent = agent
        self._base_dir = Path(base_harness_dir).resolve()
        self._tasks_dir = Path(tasks_dir).resolve()
        self._browser_smoke = browser_smoke

        channel = ChannelSpec("opencode", model_label, steps=24, timeout=1800)
        self.spec = BenchSpec(
            name="pixel-games",
            runs_root=Path(runs_root).resolve(),
            install_mode="workspace_config",
            allow_subagents=True,
            domain_word="engine",
            prompts=BenchPrompts(
                work="build crisp, playable 2D pixel-art HTML5/JS games using Vanilla Canvas 2D or Phaser 3",
                domain_word="engine",
                inv_levers=(
                    "Tighten workflow order, syntax verification, restart state hygiene, "
                    "delta-time clamping, input preventDefault, and concise tool guidance."
                ),
                dom_levers=(
                    "Improve pixel-art crispness rules, palette contrast, indexed sprite matrices, "
                    "Phaser 3 pixelArt/roundPixels setup, Canvas 2D offscreen sprite caching, "
                    "and Web Audio chiptune recipes."
                ),
                yardstick=(
                    "A game that launches cleanly in a browser with sharp integer-scaled pixels, "
                    "responsive controls, clear title/play/game-over/restart states, cohesive retro art, "
                    "and zero syntax or runtime errors."
                ),
                deliverable_word="game",
                selection_checks=(
                    "Check JS syntax cleanliness, pixel-art scaling flags, completeness of core "
                    "game loop and controls, restart reset safety, and visual polish in the code."
                ),
            ),
            channels={"proposer": channel, "selector": channel},
            leak_globs=("expected_*", "solution*"),
        )
        self._verifier = _load_verifier(self._base_dir / "scripts" / "check_game.py")

    def tasks(self, split: str = "all") -> list[str]:
        found = sorted(
            p.parent.relative_to(self._tasks_dir).as_posix()
            for p in self._tasks_dir.glob("*/*/TASK.md")
        )
        return found

    def domain_of(self, task_id: str) -> str:
        # e.g. "canvas/space-invaders-mini" -> "canvas"
        return task_id.split("/", 1)[0]

    def task_prompt(self, task_id: str) -> str:
        p = self._tasks_dir / task_id / "TASK.md"
        if not p.is_file():
            raise FileNotFoundError(f"Missing task prompt: {p}")
        return p.read_text(encoding="utf-8")

    def task_files(self, task_id: str) -> Path | None:
        return None

    def base_harness(self) -> Path:
        return self._base_dir

    def validate_tree(self, harness: ht.Tree) -> None:
        # First let Harness² validate OPENCODE_SURFACE invariants (c1..c8, caps, skills, refs)
        ht.validate(OPENCODE_SURFACE, harness, allow_subagents=True)
        # Domain-specific invariant: keep our verifier & scaffolder intact
        for req in ("scripts/check_game.py", "scripts/scaffold_game.py"):
            if req not in harness:
                raise ValueError(f"PixelGameAdapter requires {req} in the harness tree.")

    def execute(
        self,
        task_id: str,
        harness_dir: Path | None,
        run_id: str,
        *,
        timeout: int | None = None,
    ) -> Path:
        if self._agent is None:
            raise RuntimeError("No GameAgent attached to PixelGameAdapter.execute().")
        run_dir = self.spec.runs_root / "rollouts" / run_id
        game_dir = run_dir / "game"
        game_dir.mkdir(parents=True, exist_ok=True)
        active_harness = Path(harness_dir) if harness_dir is not None else self._base_dir

        res = self._agent.run(
            task_prompt=self.task_prompt(task_id),
            harness_dir=active_harness,
            workspace=game_dir,
        )
        verify = self._verifier.verify_game(game_dir, browser_smoke=self._browser_smoke)

        traj_lines = list(res.trajectory_lines)
        traj_lines.append(
            f"[OBSERVATION] check_game.py ok={verify['ok']} engine={verify['engine']} "
            f"errors={len(verify['errors'])} warnings={len(verify['warnings'])}"
        )
        for err in verify["errors"]:
            traj_lines.append(f"[ERROR] {err}")
        (run_dir / "trajectory.md").write_text("\n".join(traj_lines) + "\n", encoding="utf-8")
        (run_dir / "verify.json").write_text(json.dumps(verify, indent=2), encoding="utf-8")
        (run_dir / "agent.json").write_text(
            json.dumps(
                {
                    "ok": res.ok,
                    "steps": res.steps,
                    "wall_s": res.wall_s,
                    "error": res.error,
                    "final_text": res.final_text,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return run_dir

    def delivered(self, run_dir: Path) -> bool:
        return (run_dir / "game" / "index.html").is_file()

    def trajectory(self, run_dir: Path, *, obs_trunc: int = 50_000) -> str:
        p = run_dir / "trajectory.md"
        if not p.is_file():
            return ""
        return p.read_text(encoding="utf-8", errors="replace")[:obs_trunc]

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        gdir = run_dir / "game"
        if not gdir.is_dir():
            return {}
        out: dict[str, str] = {}
        for p in sorted(gdir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(gdir).as_posix()
            if rel.startswith("scripts/") or p.suffix.lower() not in (".html", ".css", ".js", ".json", ".md"):
                continue
            out[rel] = p.read_text(encoding="utf-8", errors="replace")[:20_000]
        return out

    def deliverable_text(self, run_dir: Path) -> str:
        files = self.deliverable_files(run_dir)
        parts = [f"### {name}\n```\n{body}\n```" for name, body in files.items()]
        return "\n\n".join(parts)

    def score(self, run_dir: Path, task_id: str) -> dict[str, Any] | None:
        vpath = run_dir / "verify.json"
        if not vpath.is_file():
            return None
        v = json.loads(vpath.read_text(encoding="utf-8"))
        # Deterministic quality heuristic (0.0 .. 1.0) post-selection only
        val = 1.0 if v.get("ok") else 0.0
        if val > 0:
            penalty = min(0.3, 0.05 * len(v.get("warnings") or []))
            val = round(val - penalty, 3)
        return {
            "passed": bool(v.get("ok")),
            "score": val,
            "engine": v.get("engine"),
            "errors": v.get("errors", []),
            "warnings": v.get("warnings", []),
        }
