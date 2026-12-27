"""Stdlib OpenAI-compatible client tailored for local Dory2.0-4B llama-server.

Handles:
  - Dory2.0 recommended sampling defaults (temperature=1.0, top_p=0.95).
  - Stripping `<think>...</think>` blocks from text/history to keep 4-loop context lean.
  - Parsing BOTH standard OpenAI JSON `tool_calls` AND Dory2.0/qwen3_coder XML
    `<tool_call><function=NAME><parameter=K>V</parameter></function></tool_call>`
    blocks when llama-server runs without a patched template/parser.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

_THINK_RE = re.compile(r"<think>.*?</think>", re.S)
_TOOL_CALL_BLOCK_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)
_FUNC_RE = re.compile(r"<function=([^>\s]+)\s*>(.*?)</function>", re.S)
_PARAM_RE = re.compile(r"<parameter=([^>\s]+)\s*>(.*?)</parameter>", re.S)


def strip_thinking(text: str) -> str:
    """Remove completed <think>...</think> segments; trim leading whitespace."""
    return _THINK_RE.sub("", text).strip()


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ChatReply:
    content: str
    reasoning: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


def _coerce_param(raw_val: str) -> Any:
    val = raw_val.strip("\r\n")
    stripped = val.strip()
    if stripped in ("true", "false"):
        return stripped == "true"
    if stripped == "null":
        return None
    if stripped.startswith(("{", "[")) and stripped.endswith(("}", "]")):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
    if re.fullmatch(r"-?\d+", stripped):
        try:
            return int(stripped)
        except ValueError:
            pass
    return val


def parse_xml_tool_calls(text: str) -> tuple[str, list[ToolCall]]:
    """Extract Dory2.0/qwen3_coder XML <tool_call> tags if present."""
    calls: list[ToolCall] = []
    for idx, match in enumerate(_TOOL_CALL_BLOCK_RE.finditer(text)):
        block = match.group(1)
        fmatch = _FUNC_RE.search(block)
        if not fmatch:
            continue
        fname = fmatch.group(1).strip()
        body = fmatch.group(2)
        args: dict[str, Any] = {}
        for pmatch in _PARAM_RE.finditer(body):
            pname = pmatch.group(1).strip()
            pval = pmatch.group(2)
            # Strip at most one leading/trailing newline introduced by the XML layout
            if pval.startswith("\n"):
                pval = pval[1:]
            if pval.endswith("\n"):
                pval = pval[:-1]
            args[pname] = _coerce_param(pval)
        calls.append(ToolCall(id=f"xml_call_{idx}", name=fname, arguments=args))
    cleaned = _TOOL_CALL_BLOCK_RE.sub("", text).strip()
    return cleaned, calls


class DoryClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "local-no-key",
        model: str = "dory",
        temperature: float = 1.0,
        top_p: float = 0.95,
        enable_thinking: bool = True,
        timeout: int = 600,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.top_p = top_p
        self.enable_thinking = enable_thinking
        self.timeout = timeout

    def health(self) -> tuple[bool, str]:
        url = f"{self.base_url}/models"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return resp.status == 200, body[:300]
        except Exception as exc:
            return False, str(exc)

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 4096,
        temperature: float | None = None,
        top_p: float | None = None,
        enable_thinking: bool | None = None,
    ) -> ChatReply:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": self.temperature if temperature is None else temperature,
            "top_p": self.top_p if top_p is None else top_p,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        think = self.enable_thinking if enable_thinking is None else enable_thinking
        payload["chat_template_kwargs"] = {"enable_thinking": think}

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"llama-server HTTP {exc.code}: {err_body[:600]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach {self.base_url}/chat/completions ({exc.reason}). "
                "Start Dory2.0 llama-server with scripts/start-dory-server.ps1 first."
            ) from exc

        choice = (raw.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or ""

        if "<think>" in content and "</think>" in content and not reasoning:
            matches = _THINK_RE.findall(content)
            reasoning = "\n".join(m.removeprefix("<think>").removesuffix("</think>").strip() for m in matches)
            content = strip_thinking(content)

        calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args_raw = fn.get("arguments", "{}")
            if isinstance(args_raw, str):
                try:
                    args = json.loads(args_raw) if args_raw.strip() else {}
                except json.JSONDecodeError:
                    args = {"_raw": args_raw}
            elif isinstance(args_raw, dict):
                args = args_raw
            else:
                args = {}
            calls.append(
                ToolCall(
                    id=str(tc.get("id") or f"call_{len(calls)}"),
                    name=str(fn.get("name") or ""),
                    arguments=args,
                )
            )

        if not calls and "<tool_call>" in content:
            content, calls = parse_xml_tool_calls(content)

        return ChatReply(content=content, reasoning=reasoning, tool_calls=calls, raw=raw)
