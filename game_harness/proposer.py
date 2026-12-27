"""Local Dory2.0-4B Proposer implementing Google Harness²'s Proposer interface.

Allows `harness2.core.recursion` (`Propose-Probe-Compose`), `selection`, and
`library` reflection to run 100% locally against `llama-server` without Vertex AI.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from harness2.core.proposer import Reply
from harness2.core.spec import ChannelSpec

from .dory_client import DoryClient, strip_thinking

_PROPOSER_SYS = """\
You are a Harness² recursive harness optimizer.
You receive a mission and a summary of files in `context/`.
Respond ONLY using the requested output format.
- When editing the harness tree (`harness/`), use the provided tools (`list_files`, `read_file`, `write_file`, `edit_file`) inside `context/`, then end with `<notes>...</notes>`.
- When asked to pick a candidate (`select.*`), end with `<why>...</why>` followed by a fenced `choice` block naming the chosen anonymous ID.
- When asked for reflection (`experience.*`), output `<edits>...</edits>` and either `<experience>...</experience>` or `NO_ENTRY`.
"""


def _safe_ctx(ctx: Path, rel: str) -> Path:
    root = ctx.resolve()
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"Path escapes context_dir: {rel}")
    return target


def _proposer_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List files inside the Harness² context directory.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a file inside context/ (e.g. harness/guardrails.md or rollouts/base.md).",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": "Write or overwrite a file under harness/ inside context/.",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                    "required": ["path", "content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Replace an exact substring in a file under harness/ inside context/.",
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
    ]


@dataclass
class DoryProposer:
    spec: ChannelSpec
    client: DoryClient
    max_steps: int = 16
    audit_dir: Path | None = None
    _calls: list[Reply] = field(default_factory=list)

    def _dispatch(self, ctx: Path, name: str, args: dict[str, Any]) -> str:
        if name == "list_files":
            files = sorted(p.relative_to(ctx).as_posix() for p in ctx.rglob("*") if p.is_file())
            return "\n".join(files[:200]) if files else "(empty)"
        if name == "read_file":
            p = _safe_ctx(ctx, str(args.get("path", "")))
            if not p.is_file():
                return f"ERROR: missing {args.get('path')}"
            return p.read_text(encoding="utf-8", errors="replace")[:16_000]
        if name == "write_file":
            rel = str(args.get("path", "")).replace("\\", "/")
            if not rel.startswith("harness/"):
                return "ERROR: only files under `harness/` may be modified."
            p = _safe_ctx(ctx, rel)
            p.parent.mkdir(parents=True, exist_ok=True)
            content = str(args.get("content", ""))
            p.write_text(content, encoding="utf-8")
            return f"Wrote {rel} ({len(content)} chars)."
        if name == "edit_file":
            rel = str(args.get("path", "")).replace("\\", "/")
            if not rel.startswith("harness/"):
                return "ERROR: only files under `harness/` may be modified."
            p = _safe_ctx(ctx, rel)
            if not p.is_file():
                return f"ERROR: missing {rel}"
            txt = p.read_text(encoding="utf-8", errors="replace")
            old = str(args.get("old", ""))
            if old not in txt:
                return f"ERROR: target text not found in {rel}"
            p.write_text(txt.replace(old, str(args.get("new", "")), 1), encoding="utf-8")
            return f"Edited {rel}."
        return f"ERROR: unknown tool {name!r}"

    def call(
        self,
        mission: str,
        context_dir: Path | str,
        label: str,
        **kwargs: Any,
    ) -> Reply:
        t0 = time.monotonic()
        ctx = Path(context_dir).resolve()
        allow_writes = not (label.startswith("select.") or label.startswith("experience."))
        tools = _proposer_tools() if allow_writes else [t for t in _proposer_tools() if t["function"]["name"] in ("list_files", "read_file")]

        listing = "\n".join(
            sorted(p.relative_to(ctx).as_posix() for p in ctx.rglob("*") if p.is_file())[:120]
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": _PROPOSER_SYS},
            {
                "role": "user",
                "content": f"# Context Files\n```\n{listing}\n```\n\n{mission}",
            },
        ]

        final_text = ""
        error = ""
        ok = False
        try:
            for _step in range(self.max_steps):
                reply = self.client.chat(messages, tools=tools, max_tokens=4096)
                cleaned = strip_thinking(reply.content)
                if not reply.tool_calls:
                    final_text = cleaned
                    ok = True
                    break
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
                    try:
                        obs = self._dispatch(ctx, tc.name, tc.arguments)
                    except Exception as exc:
                        obs = f"ERROR: {exc}"
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": obs,
                        }
                    )
            else:
                error = f"Proposer reached max_steps={self.max_steps}"
        except Exception as exc:
            error = str(exc)

        workspace = (ctx / "harness") if (allow_writes and (ctx / "harness").is_dir()) else None
        r = Reply(
            label=label,
            text=final_text,
            ok=ok,
            wall_s=round(time.monotonic() - t0, 2),
            attempts=1,
            channel="opencode",
            error=error,
            workspace=workspace,
        )
        self._calls.append(r)
        if self.audit_dir is not None:
            self.audit_dir.mkdir(parents=True, exist_ok=True)
            (self.audit_dir / f"{label}.json").write_text(
                json.dumps(
                    {
                        "label": label,
                        "ok": r.ok,
                        "wall_s": r.wall_s,
                        "error": r.error,
                        "text": r.text,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        return r
