"""Tests for scripts/dory_context.py and scripts/patch_chat_template.py."""

from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_kv_bytes_matches_dory2_architecture():
    ctx = _load("scripts/dory_context.py", "dory_context_test")
    # last_loop: 6 full-attn layers * 2 (KV) * 8 heads * 128 dim * 2B (f16) = 24 KiB
    assert ctx.kv_bytes_per_token(1, "last_loop", "f16") == 24 * 1024
    assert ctx.kv_bytes_per_token(4, "last_loop", "f16") == 24 * 1024
    # per_loop K=2: (2 + 6 + 1) = 9 layers -> 36 KiB
    assert ctx.kv_bytes_per_token(2, "per_loop", "f16") == 36 * 1024
    # per_loop K=4: (2 + 12 + 1) = 15 layers -> 60 KiB (2.5x last_loop)
    assert ctx.kv_bytes_per_token(4, "per_loop", "f16") == 60 * 1024


def test_compute_plan_4_loops_vram_tiers():
    ctx = _load("scripts/dory_context.py", "dory_context_test2")
    p8 = ctx.compute_plan(
        model_path="NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf",
        loops=4,
        kv_mode="last_loop",
        kv_type="f16",
        vram_gib=8.0,
        ram_gib=16.0,
    )
    assert p8.mode == "gpu_full"
    assert p8.n_gpu_layers == 999
    assert p8.recommended_ctx >= 65536
    assert "--override-kv" in p8.suggested_flags
    assert "dory2.num_loops=int:4,dory2.recurrent_kv_cache_mode=str:last_loop" in p8.suggested_flags

    p16_per = ctx.compute_plan(
        model_path="NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf",
        loops=4,
        kv_mode="per_loop",
        kv_type="f16",
        vram_gib=16.0,
        ram_gib=32.0,
    )
    assert p16_per.kv_kib_per_token == 60.0
    assert p16_per.recommended_ctx >= 131072


def test_patch_chat_template_from_synthetic_gguf(tmp_path: Path):
    pt = _load("scripts/patch_chat_template.py", "patch_template_test")
    raw_tpl = (
        "header "
        "{%- set args_value = args_value | tojson | safe if args_value is mapping or "
        "(args_value is sequence and args_value is not string) else args_value | string %}"
        " footer"
    )
    key = b"tokenizer.chat_template"
    val = raw_tpl.encode("utf-8")
    gguf_bytes = (
        b"GGUF"
        + struct.pack("<IQQ", 3, 0, 1)
        + struct.pack("<Q", len(key))
        + key
        + struct.pack("<I", 8)  # T_STRING
        + struct.pack("<Q", len(val))
        + val
    )
    gguf_path = tmp_path / "mini.gguf"
    gguf_path.write_bytes(gguf_bytes)

    extracted = pt.extract_template_from_gguf(gguf_path)
    patched, changed = pt.patch_template(extracted)
    assert changed is True
    assert "args_value | string if args_value is string else args_value | tojson | safe" in patched
    # Idempotent
    _, changed_again = pt.patch_template(patched)
    assert changed_again is False
