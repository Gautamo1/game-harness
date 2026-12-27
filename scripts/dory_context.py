#!/usr/bin/env python3
"""Exact memory & max-context calculator for NVIDIA-Nemotron-Labs-Dory2.0-4B GGUF.

Architecture constants (from the Dory2.0-4B config and GGUF header):
  - 52 physical layers: 14 input, 24 shared recurrent, 14 output.
  - 6 full-attention layers total: 2 input, 3 recurrent, 1 output.
    (Remaining attention layers are Gated DeltaProduct linear-attention layers
     with fixed-size recurrent state that does NOT grow with context length.)
  - Full-attention KV geometry: 8 KV heads x 128 head_dim.
  - Max trained/validated context length: 262,144 tokens (256K).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

GIB = 1024**3
MIB = 1024**2

MAX_MODEL_CTX = 262_144
DEFAULT_Q4_K_M_BYTES = int(2.76 * 1_000_000_000)  # ~2.57 GiB (community Q4_K_M)

INPUT_ATTN_LAYERS = 2
RECURRENT_ATTN_LAYERS = 3
OUTPUT_ATTN_LAYERS = 1
KV_HEADS = 8
HEAD_DIM = 128

# Effective bytes per scalar element for K/V cache types in ggml/llama.cpp.
# f16 = 2 bytes; q8_0 = 34 bytes per 32-value block; q4_0 = 18 bytes per 32-value block.
KV_BYTES_PER_ELEM: dict[str, float] = {
    "f16": 2.0,
    "bf16": 2.0,
    "q8_0": 34.0 / 32.0,
    "q4_0": 18.0 / 32.0,
}

STANDARD_CTX_LADDER = (
    4096,
    8192,
    16384,
    24576,
    32768,
    49152,
    65536,
    98304,
    131072,
    196608,
    262144,
)


@dataclass(frozen=True)
class HardwareInfo:
    gpu_name: str | None
    vram_total_gib: float
    vram_free_gib: float
    ram_total_gib: float
    ram_free_gib: float
    detection_note: str


@dataclass(frozen=True)
class ContextPlan:
    model_path: str
    weights_gib: float
    loops: int
    kv_mode: str
    kv_type: str
    active_attn_layers: int
    kv_kib_per_token: float
    overhead_gib: float
    headroom_gib: float
    mode: str  # "gpu_full", "hybrid_cpu_gpu", or "cpu_only"
    n_gpu_layers: int
    budget_gib: float
    max_ctx_exact: int
    recommended_ctx: int
    estimated_kv_gib: float
    estimated_total_gib: float
    notes: list[str]
    suggested_flags: list[str]


def effective_attn_layers(loops: int, kv_mode: str) -> int:
    if loops < 1 or loops > 4:
        raise ValueError(f"Dory2.0 supports loop counts 1..4, got {loops}")
    if kv_mode == "last_loop":
        return INPUT_ATTN_LAYERS + RECURRENT_ATTN_LAYERS + OUTPUT_ATTN_LAYERS
    if kv_mode == "per_loop":
        return INPUT_ATTN_LAYERS + (RECURRENT_ATTN_LAYERS * loops) + OUTPUT_ATTN_LAYERS
    raise ValueError(f"kv_mode must be 'last_loop' or 'per_loop', got {kv_mode!r}")


def kv_bytes_per_token(loops: int, kv_mode: str, kv_type: str) -> float:
    if kv_type not in KV_BYTES_PER_ELEM:
        raise ValueError(f"Unsupported kv_type {kv_type!r}; choose from {sorted(KV_BYTES_PER_ELEM)}")
    layers = effective_attn_layers(loops, kv_mode)
    # 2 tensors per layer (K and V)
    return layers * 2 * KV_HEADS * HEAD_DIM * KV_BYTES_PER_ELEM[kv_type]


def detect_nvidia_gpu() -> tuple[str | None, float, float]:
    nvsmi = shutil.which("nvidia-smi")
    if not nvsmi:
        return None, 0.0, 0.0
    try:
        proc = subprocess.run(
            [
                nvsmi,
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None, 0.0, 0.0
    best: tuple[str | None, float, float] = (None, 0.0, 0.0)
    for line in proc.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            continue
        try:
            total_gib = float(parts[1]) / 1024.0
            free_gib = float(parts[2]) / 1024.0
        except ValueError:
            continue
        if total_gib > best[1]:
            best = (parts[0], total_gib, free_gib)
    return best


def detect_system_ram() -> tuple[float, float]:
    if platform.system() == "Windows":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
            return stat.ullTotalPhys / GIB, stat.ullAvailPhys / GIB
    try:
        meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
        vals: dict[str, int] = {}
        for line in meminfo.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                tok = v.strip().split()[0]
                if tok.isdigit():
                    vals[k.strip()] = int(tok) * 1024
        total = vals.get("MemTotal", 0) / GIB
        avail = vals.get("MemAvailable", vals.get("MemFree", 0)) / GIB
        if total > 0:
            return total, avail
    except OSError:
        pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        total = (pages * page_size) / GIB
        return total, total * 0.6
    except (AttributeError, ValueError, OSError):
        return 0.0, 0.0


def detect_hardware() -> HardwareInfo:
    name, vram_t, vram_f = detect_nvidia_gpu()
    ram_t, ram_f = detect_system_ram()
    note = "Detected NVIDIA GPU + RAM" if name else "No NVIDIA GPU detected; using system RAM"
    return HardwareInfo(
        gpu_name=name,
        vram_total_gib=round(vram_t, 2),
        vram_free_gib=round(vram_f, 2),
        ram_total_gib=round(ram_t, 2),
        ram_free_gib=round(ram_f, 2),
        detection_note=note,
    )


def snap_ctx(exact_tokens: int) -> int:
    if exact_tokens <= 0:
        return 0
    capped = min(exact_tokens, MAX_MODEL_CTX)
    best = 0
    for step in STANDARD_CTX_LADDER:
        if step <= capped:
            best = step
    if best > 0:
        return best
    # Below 4096, round down to a multiple of 512.
    return max(512, (capped // 512) * 512) if capped >= 512 else capped


def compute_plan(
    *,
    model_path: str,
    weights_gib: float | None = None,
    loops: int = 4,
    kv_mode: str = "last_loop",
    kv_type: str = "f16",
    vram_gib: float | None = None,
    ram_gib: float | None = None,
    overhead_gib: float = 1.0,
    headroom_gib: float = 0.75,
    batch_size: int = 512,
    use_free_mem: bool = False,
) -> ContextPlan:
    p = Path(model_path)
    if weights_gib is None:
        if p.is_file():
            weights_gib = p.stat().st_size / GIB
        else:
            weights_gib = DEFAULT_Q4_K_M_BYTES / GIB

    hw = detect_hardware()
    eff_vram = (
        vram_gib
        if vram_gib is not None
        else (hw.vram_free_gib if use_free_mem and hw.vram_free_gib > 0 else hw.vram_total_gib)
    )
    eff_ram = (
        ram_gib
        if ram_gib is not None
        else (hw.ram_free_gib if use_free_mem and hw.ram_free_gib > 0 else hw.ram_total_gib)
    )

    bpt = kv_bytes_per_token(loops, kv_mode, kv_type)
    notes: list[str] = []
    if not p.is_file():
        notes.append(
            f"Model file not found on this machine; assuming Q4_K_M size ~{weights_gib:.2f} GiB."
        )
    if kv_mode == "last_loop":
        notes.append(
            "last_loop keeps KV cache fixed at 6 attention layers (~24 KiB/token f16) "
            "even at 4 loops, matching the 1-loop memory footprint."
        )
    else:
        notes.append(
            f"per_loop stores separate KV caches per recurrent pass ({effective_attn_layers(loops, kv_mode)} "
            f"layers at K={loops}), using {effective_attn_layers(loops, kv_mode)/6:.2f}x more KV memory than last_loop."
        )

    # Decide execution mode: full GPU offload vs hybrid vs CPU-only
    if use_free_mem and vram_gib is None and hw.vram_free_gib > 0 and overhead_gib == 1.0 and headroom_gib == 0.75:
        # nvidia-smi memory.free already excludes desktop/WDDM allocations; reserve only GDP state + buffers + safety margin
        overhead_gib = 0.70
        headroom_gib = 0.25
    if eff_vram > 0 and eff_vram <= 4.5 and batch_size > 256:
        batch_size = 256

    min_gpu_fit = weights_gib + overhead_gib + headroom_gib + (4096 * bpt / GIB)
    if eff_vram >= min_gpu_fit:
        mode = "gpu_full"
        n_gpu_layers = 999
        budget_gib = eff_vram
        avail_for_kv = eff_vram - weights_gib - overhead_gib - headroom_gib
    elif eff_vram >= 2.0 and eff_ram > 0:
        mode = "hybrid_cpu_gpu"
        # Estimate partial GPU layers conservatively; KV stays budget-limited by RAM + spare VRAM
        n_gpu_layers = max(1, min(52, int((eff_vram - 1.2) / max(weights_gib / 52.0, 0.01))))
        budget_gib = eff_ram * 0.75
        avail_for_kv = (eff_ram * 0.75) - weights_gib - overhead_gib - headroom_gib
        notes.append(
            f"GPU VRAM ({eff_vram:.1f} GiB) is too tight for full offload + KV cache; "
            f"suggesting partial offload (-ngl {n_gpu_layers}) or switching to --kv-type q8_0 / last_loop."
        )
    else:
        mode = "cpu_only"
        n_gpu_layers = 0
        cpu_budget = eff_ram * 0.75 if eff_ram > 0 else 8.0
        budget_gib = cpu_budget
        avail_for_kv = cpu_budget - weights_gib - overhead_gib - headroom_gib
        notes.append("Running CPU-only (slow at 4 loops). Prefer a GPU build (CUDA/Vulkan) if available.")

    if avail_for_kv <= 0:
        exact_ctx = 0
        rec_ctx = 0
        est_kv = 0.0
        notes.append("Insufficient memory budget for weights + overhead + KV cache.")
    else:
        exact_ctx = min(MAX_MODEL_CTX, int((avail_for_kv * GIB) / bpt))
        rec_ctx = snap_ctx(exact_ctx)
        est_kv = (rec_ctx * bpt) / GIB

    est_total = weights_gib + est_kv + overhead_gib
    flags = [
        "-m",
        model_path,
        "--alias",
        "dory",
        "--host",
        "127.0.0.1",
        "--port",
        "8080",
        "-ngl",
        str(n_gpu_layers),
        "--ctx-size",
        str(rec_ctx),
        "--parallel",
        "1",
        "--batch-size",
        str(batch_size),
        "--ubatch-size",
        str(batch_size),
        "--cache-type-k",
        kv_type,
        "--cache-type-v",
        kv_type,
        "--flash-attn",
        "on",
        "--no-context-shift",
        "--jinja",
        "--reasoning",
        "on",
        "--temp",
        "1.0",
        "--top-p",
        "0.95",
        "--top-k",
        "0",
        "--min-p",
        "0",
        "--repeat-penalty",
        "1",
        "--override-kv",
        f"dory2.num_loops=int:{loops},dory2.recurrent_kv_cache_mode=str:{kv_mode}",
    ]

    return ContextPlan(
        model_path=model_path,
        weights_gib=round(weights_gib, 3),
        loops=loops,
        kv_mode=kv_mode,
        kv_type=kv_type,
        active_attn_layers=effective_attn_layers(loops, kv_mode),
        kv_kib_per_token=round(bpt / 1024.0, 2),
        overhead_gib=round(overhead_gib, 2),
        headroom_gib=round(headroom_gib, 2),
        mode=mode,
        n_gpu_layers=n_gpu_layers,
        budget_gib=round(budget_gib, 2),
        max_ctx_exact=exact_ctx,
        recommended_ctx=rec_ctx,
        estimated_kv_gib=round(est_kv, 3),
        estimated_total_gib=round(est_total, 3),
        notes=notes,
        suggested_flags=flags,
    )


def format_reference_table(weights_gib: float = DEFAULT_Q4_K_M_BYTES / GIB, loops: int = 4) -> str:
    rows = []
    header = (
        f"Dory2.0-4B Q4_K_M (~{weights_gib:.2f} GiB weights) at K={loops} loops "
        f"(assumes ~1.0 GiB runtime buffers + 0.75 GiB OS/display headroom)"
    )
    rows.append(header)
    rows.append("-" * len(header))
    rows.append(
        f"{'VRAM/RAM':<10} | {'last_loop f16':<15} | {'last_loop q8_0':<15} | "
        f"{'per_loop f16':<15} | {'per_loop q8_0':<15}"
    )
    rows.append("-" * 80)
    for cap in (4, 6, 8, 12, 16, 24, 32):
        cols = []
        for mode, ktype in (
            ("last_loop", "f16"),
            ("last_loop", "q8_0"),
            ("per_loop", "f16"),
            ("per_loop", "q8_0"),
        ):
            p = compute_plan(
                model_path="NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf",
                weights_gib=weights_gib,
                loops=loops,
                kv_mode=mode,
                kv_type=ktype,
                vram_gib=float(cap),
                ram_gib=float(cap),
            )
            label = f"{p.recommended_ctx // 1024}K ({p.recommended_ctx})" if p.recommended_ctx else "does not fit"
            if p.mode != "gpu_full" and p.recommended_ctx:
                label = "partial/CPU"
            cols.append(f"{label:<15}")
        rows.append(f"{cap} GiB     | " + " | ".join(cols))
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute max safe context for Dory2.0-4B GGUF.")
    parser.add_argument(
        "--model",
        default=r"C:\Users\kumar\Desktop\NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf",
        help="Path to GGUF file (size measured if present locally).",
    )
    parser.add_argument("--weights-gib", type=float, default=None, help="Override GGUF size in GiB.")
    parser.add_argument("--loops", type=int, default=4, choices=(1, 2, 3, 4))
    parser.add_argument("--kv-mode", default="last_loop", choices=("last_loop", "per_loop"))
    parser.add_argument("--kv-type", default="f16", choices=tuple(KV_BYTES_PER_ELEM))
    parser.add_argument("--vram-gib", type=float, default=None, help="Override GPU VRAM in GiB.")
    parser.add_argument("--ram-gib", type=float, default=None, help="Override system RAM in GiB.")
    parser.add_argument("--overhead-gib", type=float, default=1.0, help="GDP state + compute buffers.")
    parser.add_argument("--headroom-gib", type=float, default=0.75, help="Safety margin for OS/desktop.")
    parser.add_argument("--use-free-mem", action="store_true", help="Use currently free VRAM/RAM.")
    parser.add_argument("--table", action="store_true", help="Print the 4-32 GiB reference table.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args(argv)

    if args.table:
        w = args.weights_gib if args.weights_gib is not None else DEFAULT_Q4_K_M_BYTES / GIB
        print(format_reference_table(weights_gib=w, loops=args.loops))
        return 0

    plan = compute_plan(
        model_path=args.model,
        weights_gib=args.weights_gib,
        loops=args.loops,
        kv_mode=args.kv_mode,
        kv_type=args.kv_type,
        vram_gib=args.vram_gib,
        ram_gib=args.ram_gib,
        overhead_gib=args.overhead_gib,
        headroom_gib=args.headroom_gib,
        use_free_mem=args.use_free_mem,
    )
    if args.json:
        print(json.dumps(asdict(plan), indent=2))
        return 0

    print(f"Model:            {plan.model_path} ({plan.weights_gib:.2f} GiB)")
    print(f"Loops / KV mode:  K={plan.loops} / {plan.kv_mode} ({plan.active_attn_layers} attn layers)")
    print(f"KV cache type:    {plan.kv_type} ({plan.kv_kib_per_token:.2f} KiB/token)")
    print(f"Placement mode:   {plan.mode} (-ngl {plan.n_gpu_layers})")
    print(f"Memory budget:    {plan.budget_gib:.2f} GiB (overhead {plan.overhead_gib:.2f} + headroom {plan.headroom_gib:.2f})")
    print(f"Max exact ctx:    {plan.max_ctx_exact:,} tokens")
    print(f"Recommended ctx:  {plan.recommended_ctx:,} tokens ({plan.estimated_kv_gib:.2f} GiB KV, {plan.estimated_total_gib:.2f} GiB total)")
    for note in plan.notes:
        print(f"Note: {note}")
    print("\nSuggested llama-server command:")
    quoted = " ".join(f'"{a}"' if " " in a or "," in a or ":" in a else a for a in plan.suggested_flags)
    print(f"  llama-server {quoted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
