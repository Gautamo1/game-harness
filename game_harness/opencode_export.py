"""Export a Harness² c1..c8 tree into an OpenCode project configured for Dory2.0-4B."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .agent import ALWAYS_ON_FILES


def export_opencode(
    harness_dir: Path,
    out_dir: Path,
    *,
    base_url: str = "http://127.0.0.1:8080/v1",
    model_id: str = "dory",
    ctx_limit: int = 32768,
) -> dict[str, str]:
    harness_dir = harness_dir.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Compose AGENTS.md from c1..c4 always-on files
    parts = []
    for rel in ALWAYS_ON_FILES:
        p = harness_dir / rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                parts.append(txt)
    agents_md = out_dir / "AGENTS.md"
    agents_md.write_text("\n\n---\n\n".join(parts) + "\n", encoding="utf-8")

    # 2. Copy skills, sub_agents, plugins, scripts into OpenCode layout
    oc = out_dir / ".opencode"
    for src_name, dst_name in (
        ("skills", "skills"),
        ("sub_agents", "agent"),
        ("plugin", "plugins"),
    ):
        src = harness_dir / src_name
        dst = oc / dst_name
        if dst.exists():
            shutil.rmtree(dst)
        if src.is_dir():
            shutil.copytree(src, dst)

    scripts_src = harness_dir / "scripts"
    scripts_dst = out_dir / "scripts"
    if scripts_dst.exists():
        shutil.rmtree(scripts_dst)
    if scripts_src.is_dir():
        shutil.copytree(scripts_src, scripts_dst)

    # 3. Write opencode.json pointing straight at local llama.cpp-dory server
    opencode_cfg = {
        "$schema": "https://opencode.ai/config.json",
        "model": f"dory-local/{model_id}",
        "provider": {
            "dory-local": {
                "npm": "@ai-sdk/openai-compatible",
                "name": "Dory2.0-4B (local llama.cpp)",
                "options": {
                    "baseURL": base_url.rstrip("/"),
                    "apiKey": "local-no-key",
                },
                "models": {
                    model_id: {
                        "name": "NVIDIA Nemotron-Labs Dory2.0-4B (Q4_K_M, 4 loops)",
                        "limit": {
                            "context": ctx_limit,
                            "output": min(8192, max(2048, ctx_limit // 4)),
                        },
                    }
                },
            }
        },
        "instructions": ["AGENTS.md"],
    }
    cfg_path = out_dir / "opencode.json"
    cfg_path.write_text(json.dumps(opencode_cfg, indent=2) + "\n", encoding="utf-8")

    return {
        "agents_md": str(agents_md),
        "opencode_json": str(cfg_path),
        "opencode_dir": str(oc),
        "scripts_dir": str(scripts_dst),
    }
