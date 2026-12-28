"""CLI for game-harness: validate, calc-ctx, run-game, evolve, export-opencode."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import BASE_HARNESS_DIR, REPO_ROOT, TASKS_DIR, get_settings
from .dory_client import DoryClient
from .opencode_export import export_opencode


def _cmd_validate(args: argparse.Namespace) -> int:
    from harness2.core import tree as ht
    from harness2.substrate.opencode import OPENCODE_SURFACE

    from .harness2_compat import apply_harness2_windows_patch

    apply_harness2_windows_patch()
    hdir = Path(args.harness).resolve()
    t = ht.read_tree(OPENCODE_SURFACE, hdir)
    census = ht.validate(OPENCODE_SURFACE, t, allow_subagents=True)
    print(f"VALID Harness² OPENCODE_SURFACE tree: {hdir}")
    print(json.dumps(census, indent=2))
    return 0


def _cmd_calc_ctx(args: argparse.Namespace) -> int:
    import importlib.util

    spec = importlib.util.spec_from_file_location("dory_context", REPO_ROOT / "scripts" / "dory_context.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["dory_context"] = mod
    spec.loader.exec_module(mod)
    return mod.main(args.extra)


def _cmd_run_game(args: argparse.Namespace) -> int:
    from .agent import GameAgent

    cfg = get_settings()
    client = DoryClient(
        base_url=args.base_url or cfg.base_url,
        api_key=cfg.api_key,
        model=args.model or cfg.model,
        temperature=cfg.temperature,
        top_p=cfg.top_p,
        enable_thinking=cfg.enable_thinking,
    )
    ok, info = client.health()
    if not ok:
        print(f"ERROR: Could not reach Dory2.0 server at {client.base_url}: {info}", file=sys.stderr)
        print("Start it first with scripts\\start-dory-server.ps1 on Windows.", file=sys.stderr)
        return 2

    agent = GameAgent(client, max_steps=args.max_steps)
    out = Path(args.out).resolve()
    res = agent.run(
        task_prompt=args.prompt,
        harness_dir=Path(args.harness).resolve(),
        workspace=out,
    )
    print(json.dumps({"ok": res.ok, "steps": res.steps, "wall_s": res.wall_s, "error": res.error}, indent=2))
    if res.final_text:
        print("\n" + res.final_text)
    return 0 if res.ok else 1


def _cmd_evolve(args: argparse.Namespace) -> int:
    from harness2.core.schedule import mode_token, run_domain

    from .adapter import PixelGameAdapter
    from .agent import GameAgent
    from .harness2_compat import apply_harness2_windows_patch
    from .proposer import DoryProposer

    apply_harness2_windows_patch()

    cfg = get_settings()
    runs_root = Path(args.runs_dir or cfg.runs_dir).resolve()
    solver_client = DoryClient(
        base_url=cfg.base_url,
        api_key=cfg.api_key,
        model=cfg.model,
        temperature=cfg.temperature,
        top_p=cfg.top_p,
        enable_thinking=cfg.enable_thinking,
    )
    imp_client = DoryClient(
        base_url=cfg.improver_base_url,
        api_key=cfg.improver_api_key,
        model=cfg.improver_model,
        temperature=cfg.temperature,
        top_p=cfg.top_p,
        enable_thinking=cfg.enable_thinking,
    )
    adapter = PixelGameAdapter(
        runs_root=runs_root,
        agent=GameAgent(solver_client, max_steps=args.max_steps),
        model_label=f"dory-local/{cfg.model}",
        base_harness_dir=Path(args.harness).resolve(),
        tasks_dir=TASKS_DIR,
        browser_smoke=not args.no_browser,
    )
    task_ids = [t for t in adapter.tasks() if args.domain == "all" or adapter.domain_of(t) == args.domain]
    if args.max_tasks > 0:
        task_ids = task_ids[: args.max_tasks]
    if not task_ids:
        print(f"No tasks matched domain={args.domain!r}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(json.dumps({"domain": args.domain, "mode": args.mode, "k": args.k, "tasks": task_ids}, indent=2))
        return 0

    proposer = DoryProposer(
        spec=adapter.spec.channels["proposer"],
        client=imp_client,
        audit_dir=runs_root / "proposer_audit",
    )
    domains = sorted({adapter.domain_of(t) for t in task_ids})
    summary = {}
    for dom in domains:
        dom_tasks = [t for t in task_ids if adapter.domain_of(t) == dom]
        summary[dom] = run_domain(
            dom,
            dom_tasks,
            args.k,
            adapter=adapter,
            prop=proposer,
            runs_root=runs_root,
            library_root=runs_root / "library" / f"k{args.k}",
            modes=(mode_token(args.mode),),
        )
    out_report = runs_root / "evolve_summary.json"
    out_report.parent.mkdir(parents=True, exist_ok=True)
    out_report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Harness² evolution finished. Report: {out_report}")
    return 0


def _cmd_export_opencode(args: argparse.Namespace) -> int:
    cfg = get_settings()
    out = export_opencode(
        Path(args.harness).resolve(),
        Path(args.out).resolve(),
        base_url=args.base_url or cfg.base_url,
        model_id=args.model or cfg.model,
        ctx_limit=args.ctx_size,
    )
    print(json.dumps(out, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="game-harness", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate a harness tree against Google Harness² OPENCODE_SURFACE.")
    p_val.add_argument("--harness", default=str(BASE_HARNESS_DIR))
    p_val.set_defaults(func=_cmd_validate)

    p_ctx = sub.add_parser("calc-ctx", help="Calculate max safe Dory2.0-4B context size.")
    p_ctx.add_argument("extra", nargs=argparse.REMAINDER)
    p_ctx.set_defaults(func=_cmd_calc_ctx)

    p_run = sub.add_parser("run-game", help="Generate a 2D pixel-art game with local Dory2.0-4B.")
    p_run.add_argument("prompt", help="Game description prompt.")
    p_run.add_argument("--out", default="output/game")
    p_run.add_argument("--harness", default=str(BASE_HARNESS_DIR))
    p_run.add_argument("--base-url", default=None)
    p_run.add_argument("--model", default=None)
    p_run.add_argument("--max-steps", type=int, default=24)
    p_run.set_defaults(func=_cmd_run_game)

    p_evo = sub.add_parser("evolve", help="Run Google Harness² Propose-Probe-Compose recursion on game tasks.")
    p_evo.add_argument("--domain", choices=("all", "canvas", "phaser"), default="all")
    p_evo.add_argument("--mode", choices=("parallel", "sequential"), default="sequential")
    p_evo.add_argument("--k", type=int, default=1)
    p_evo.add_argument("--max-tasks", type=int, default=0)
    p_evo.add_argument("--max-steps", type=int, default=24)
    p_evo.add_argument("--harness", default=str(BASE_HARNESS_DIR))
    p_evo.add_argument("--runs-dir", default=None)
    p_evo.add_argument("--no-browser", action="store_true")
    p_evo.add_argument("--dry-run", action="store_true")
    p_evo.set_defaults(func=_cmd_evolve)

    p_exp = sub.add_parser("export-opencode", help="Export harness tree + opencode.json for OpenCode CLI.")
    p_exp.add_argument("--harness", default=str(BASE_HARNESS_DIR))
    p_exp.add_argument("--out", default="output/opencode_project")
    p_exp.add_argument("--base-url", default=None)
    p_exp.add_argument("--model", default=None)
    p_exp.add_argument("--ctx-size", type=int, default=32768)
    p_exp.set_defaults(func=_cmd_export_opencode)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
