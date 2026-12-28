"""Tool-calling execution loop wrapping a Harness² c1..c8 tree around Dory2.0-4B."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .dory_client import DoryClient, strip_thinking

ALWAYS_ON_FILES = (
    "systemprompt.md",
    "guardrails.md",
    "LongTermMEMORY.md",
    "tool_descriptions/tool_guidance.md",
)


def _safe_resolve(workspace: Path, rel_path: str) -> Path:
    ws = workspace.resolve()
    target = (ws / rel_path).resolve()
    if target != ws and ws not in target.parents:
        raise ValueError(f"Path escapes workspace: {rel_path}")
    return target


def _list_skills(harness_dir: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    sdir = harness_dir / "skills"
    if not sdir.is_dir():
        return out
    for p in sorted(sdir.glob("*/SKILL.md")):
        out[p.parent.name] = p
    return out


def _list_subagents(harness_dir: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    adir = harness_dir / "sub_agents"
    if not adir.is_dir():
        return out
    for p in sorted(adir.glob("*/AGENT.md")):
        out[p.parent.name] = p
    return out


def build_system_prompt(harness_dir: Path) -> str:
    sections: list[str] = []
    for rel in ALWAYS_ON_FILES:
        p = harness_dir / rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                sections.append(txt)
    skills = _list_skills(harness_dir)
    if skills:
        lines = [f"- `{name}`" for name in sorted(skills)]
        sections.append("# Available Skills (`load_skill`)\n" + "\n".join(lines))
    subs = _list_subagents(harness_dir)
    if subs:
        lines = [f"- `{name}`" for name in sorted(subs)]
        sections.append("# Available Subagents (`delegate_subagent`)\n" + "\n".join(lines))
    return "\n\n---\n\n".join(sections)


def tool_schemas() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List files inside the game workspace.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a text file inside the workspace.",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string", "description": "Relative file path"}},
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": "Create or overwrite a text file inside the workspace.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Replace an exact substring in an existing workspace file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "old": {"type": "string"},
                        "new": {"type": "string"},
                    },
                    "required": ["path", "old", "new"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_command",
                "description": "Run a shell command inside the workspace (e.g. python3 scripts/check_game.py .).",
                "parameters": {
                    "type": "object",
                    "properties": {"command": {"type": "string"}},
                    "required": ["command"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "load_skill",
                "description": "Load a Harness² skill markdown guide by name.",
                "parameters": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "delegate_subagent",
                "description": "Run a focused subagent (e.g. pixel_artist or qa_reviewer) in its own clean context.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "prompt": {"type": "string"},
                    },
                    "required": ["name", "prompt"],
                },
            },
        },
    ]


@dataclass
class AgentResult:
    ok: bool
    final_text: str
    steps: int
    wall_s: float
    trajectory_lines: list[str] = field(default_factory=list)
    error: str = ""


class GameAgent:
    """Executes a 2D pixel-art game task under one Harness² c1..c8 tree."""

    def __init__(self, client: DoryClient, *, max_steps: int = 24, cmd_timeout: int = 45):
        self.client = client
        self.max_steps = max_steps
        self.cmd_timeout = cmd_timeout

    def _stage_scripts(self, harness_dir: Path, workspace: Path) -> None:
        src = harness_dir / "scripts"
        if not src.is_dir():
            return
        dst = workspace / "scripts"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)

    def _dispatch_tool(
        self,
        name: str,
        args: dict[str, Any],
        *,
        workspace: Path,
        harness_dir: Path,
    ) -> str:
        skills = _list_skills(harness_dir)
        subs = _list_subagents(harness_dir)

        if name == "list_files":
            rels = sorted(
                p.relative_to(workspace).as_posix()
                for p in workspace.rglob("*")
                if p.is_file()
            )
            return "\n".join(rels) if rels else "(empty workspace)"

        if name == "read_file":
            p = _safe_resolve(workspace, str(args.get("path", "")))
            if not p.is_file():
                return f"ERROR: file not found: {args.get('path')}"
            text = p.read_text(encoding="utf-8", errors="replace")
            return text[:20_000]

        if name == "write_file":
            rel = str(args.get("path", ""))
            content = str(args.get("content", ""))
            p = _safe_resolve(workspace, rel)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            note = f"Wrote {rel} ({len(content)} chars)."
            if rel.endswith((".js", ".html")):
                if "getContext" in content and "imageSmoothingEnabled" not in content:
                    note += "\n[pixel_guard] WARNING: missing `imageSmoothingEnabled = false`."
                if "new Phaser.Game" in content and ("pixelArt" not in content or "roundPixels" not in content):
                    note += "\n[pixel_guard] WARNING: Phaser config missing `pixelArt: true` / `roundPixels: true`."
            return note

        if name == "edit_file":
            rel = str(args.get("path", ""))
            old = str(args.get("old", ""))
            new = str(args.get("new", ""))
            p = _safe_resolve(workspace, rel)
            if not p.is_file():
                return f"ERROR: file not found: {rel}"
            text = p.read_text(encoding="utf-8", errors="replace")
            if old not in text:
                return f"ERROR: target substring not found in {rel}"
            updated = text.replace(old, new, 1)
            p.write_text(updated, encoding="utf-8")
            return f"Edited {rel} (1 replacement)."

        if name == "run_command":
            import re
            import sys

            cmd = str(args.get("command", "")).strip()
            if not cmd:
                return "ERROR: empty command"
            if sys.platform == "win32":
                cmd = re.sub(r"^python3(?=\s)", lambda _m: f'"{sys.executable}"', cmd)
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=self.cmd_timeout,
            )
            out = (proc.stdout + "\n" + proc.stderr).strip()
            return f"exit={proc.returncode}\n{out[:12_000]}"

        if name == "load_skill":
            sname = str(args.get("name", "")).strip()
            if sname not in skills:
                return f"ERROR: unknown skill {sname!r}. Available: {sorted(skills)}"
            return skills[sname].read_text(encoding="utf-8", errors="replace")

        if name == "delegate_subagent":
            aname = str(args.get("name", "")).strip()
            prompt = str(args.get("prompt", "")).strip()
            if aname not in subs:
                return f"ERROR: unknown subagent {aname!r}. Available: {sorted(subs)}"
            sys_txt = subs[aname].read_text(encoding="utf-8", errors="replace")
            reply = self.client.chat(
                [
                    {"role": "system", "content": sys_txt},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=2048,
            )
            return strip_thinking(reply.content)

        return f"ERROR: unknown tool {name!r}"

    def run(
        self,
        *,
        task_prompt: str,
        harness_dir: Path,
        workspace: Path,
    ) -> AgentResult:
        t0 = time.monotonic()
        workspace.mkdir(parents=True, exist_ok=True)
        self._stage_scripts(harness_dir, workspace)
        sys_prompt = build_system_prompt(harness_dir)
        tools = tool_schemas()

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": task_prompt},
        ]
        traj: list[str] = [f"[ACTION] Start task with harness={harness_dir.name}"]
        final_text = ""

        try:
            for step in range(1, self.max_steps + 1):
                reply = self.client.chat(messages, tools=tools, max_tokens=4096)
                cleaned = strip_thinking(reply.content)
                if not reply.tool_calls:
                    final_text = cleaned
                    traj.append(f"[OBSERVATION] Final message (step {step}): {cleaned[:1500]}")
                    return AgentResult(
                        ok=True,
                        final_text=final_text,
                        steps=step,
                        wall_s=round(time.monotonic() - t0, 2),
                        trajectory_lines=traj,
                    )

                messages.append(
                    {
                        "role": "assistant",
                        "content": cleaned,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in reply.tool_calls
                        ],
                    }
                )
                for tc in reply.tool_calls:
                    arg_preview = json.dumps(tc.arguments)[:400]
                    traj.append(f"[ACTION] {tc.name}({arg_preview})")
                    try:
                        obs = self._dispatch_tool(
                            tc.name,
                            tc.arguments,
                            workspace=workspace,
                            harness_dir=harness_dir,
                        )
                    except Exception as exc:
                        obs = f"ERROR: {type(exc).__name__}: {exc}"
                        traj.append(f"[ERROR] {obs[:800]}")
                    else:
                        traj.append(f"[OBSERVATION] {obs[:2000]}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": obs,
                        }
                    )
            return AgentResult(
                ok=False,
                final_text=final_text,
                steps=self.max_steps,
                wall_s=round(time.monotonic() - t0, 2),
                trajectory_lines=traj,
                error=f"Reached max_steps={self.max_steps}",
            )
        except Exception as exc:
            traj.append(f"[ERROR] {type(exc).__name__}: {exc}")
            return AgentResult(
                ok=False,
                final_text=final_text,
                steps=len([ln for ln in traj if ln.startswith("[ACTION]")]),
                wall_s=round(time.monotonic() - t0, 2),
                trajectory_lines=traj,
                error=str(exc),
            )
