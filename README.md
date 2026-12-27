# game-harness

Google **[Harness²](https://github.com/google-research/harness2)** recursive agent harness tuned for **NVIDIA Nemotron-Labs Dory2.0-4B (`Q4_K_M`, 4 loops)** to create crisp **2D pixel-art HTML5/JS games** (Vanilla **Canvas 2D** and **Phaser 3**).

## 1. Max Context for `Dory2.0-4B-Q4_K_M.gguf` at 4 Loops

Dory2.0-4B has **52 physical layers** (14 input, 24 shared recurrent, 14 output), and only **6 full-attention layers** grow the KV cache (`2` input + `3` shared + `1` output; 8 KV heads × 128 head dim). The rest are Gated DeltaProduct (GDP) linear-attention layers with a fixed-size state independent of context length.

With **4 loops (`dory2.num_loops=int:4`)**:
- **`last_loop` KV cache (recommended):** `24 KiB/token` in `f16` (~`12.75 KiB/token` in `q8_0`) — keeps KV memory flat at the 1-loop footprint.
- **`per_loop` KV cache:** `60 KiB/token` in `f16` (`2.5×` larger — only worth it with generous VRAM).

Planning estimates assuming `~2.57 GiB` (`2.76 GB`) `Q4_K_M` weights + `1.0 GiB` runtime buffers + `0.75 GiB` OS/display headroom:

| VRAM / RAM | `last_loop` `f16` | `last_loop` `q8_0` | `per_loop` `f16` (K=4) | `per_loop` `q8_0` (K=4) |
|---|---:|---:|---:|---:|
| **6 GiB** | 64K | 128K | 24K | 48K |
| **8 GiB** | 128K | 256K | 48K | 96K |
| **12 GiB** | 256K | 256K | 128K | 192K |
| **16 GiB** | 256K | 256K | 192K | 256K |
| **24 GiB+** | 256K | 256K | 256K | 256K |

Check the exact numbers **on your Windows PC** (auto-detects GPU VRAM via `nvidia-smi` and system RAM, and measures your actual `.gguf` file):

```powershell
python scripts\dory_context.py --model "C:\Users\kumar\Desktop\NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf" --loops 4 --kv-mode last_loop
python scripts\dory_context.py --table --loops 4
```

To force a specific hardware budget:
```powershell
python scripts\dory_context.py --vram-gib 8 --ram-gib 16 --loops 4 --kv-mode last_loop --kv-type f16
```

## 2. Running Dory2.0-4B on Windows (`llama.cpp-dory`)

Mainline `llama.cpp`, Ollama, and LM Studio may not yet support the `dory2` architecture (`ggml-org/llama.cpp#32766`). Build the pinned fork branch documented on NVIDIA's model card:

```powershell
# CUDA (NVIDIA GPU + CUDA Toolkit + MSVC)
powershell -ExecutionPolicy Bypass -File scripts\build-llama-dory.ps1 -Backend cuda

# Or Vulkan / CPU
powershell -ExecutionPolicy Bypass -File scripts\build-llama-dory.ps1 -Backend vulkan
powershell -ExecutionPolicy Bypass -File scripts\build-llama-dory.ps1 -Backend cpu
```

Then start the server for `C:\Users\kumar\Desktop\NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf` at **4 loops** and **auto-detected max safe context**:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-dory-server.ps1 `
  -ModelPath "C:\Users\kumar\Desktop\NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf" `
  -Loops 4 `
  -KvMode last_loop `
  -KvType f16
```

Notes:
- **Chat-template tool-call fix:** `start-dory-server.ps1` automatically calls `scripts/patch_chat_template.py` to extract `tokenizer.chat_template` from your GGUF and patch the `args_value` serialization line that breaks tool calls under `llama.cpp`'s `minja` Jinja engine.
- **Quantization tip:** In community Q4 quants, check that `loop_*` conditioning tensors and `ssm_alpha`/`ssm_beta` projections weren't crushed to Q4_K (keeping them at Q8_0 costs `<75 MiB`).
- **Endpoint:** `http://127.0.0.1:8080/v1` with model alias `dory`, recommended sampling `temp=1.0`, `top_p=0.95`.

## 3. Install `game-harness` with Google `harness2`

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[harness2,dev]"
copy .env.example .env
```

Validate the base Harness² `c1..c8` tree:

```powershell
game-harness validate
```

## 4. Generate Games & Evolve the Harness with Harness²

### Generate a single game right away
```powershell
game-harness run-game "Create a 2D pixel-art dungeon platformer in Canvas 2D with sweetie16 palette" --out output\dungeon
```

### Run Google Harness² recursive improvement (`Propose-Probe-Compose`)
```powershell
# Preview tasks
game-harness evolve --domain all --mode sequential --k 1 --dry-run

# Run sequential refinement (DEPTH) on Canvas tasks using local Dory2.0-4B
game-harness evolve --domain canvas --mode sequential --k 1

# Run parallel exploration (WIDTH) on Phaser 3 tasks
game-harness evolve --domain phaser --mode parallel --k 2
```

Adopted harnesses and `EXPERIENCE.md` lessons are saved under `runs/library/k<K>/<domain>/`.

### Export to OpenCode CLI
```powershell
game-harness export-opencode --harness harness_base --out output\opencode_project --ctx-size 32768
```

## 5. Harness² Base Tree (`harness_base/`, `c1..c8`)

| Component | Path | Purpose |
|---|---|---|
| `c1` | `systemprompt.md` | Lean build→verify workflow tuned for Dory2.0-4B |
| `c2` | `guardrails.md` | Pixel-art crispness, state hygiene, offline asset rules, triggers |
| `c3` | `LongTermMEMORY.md` | Virtual resolutions, Phaser 3 config, physics feel constants |
| `c4` | `tool_descriptions/tool_guidance.md` | Focused edit/verify tool guidance |
| `c5` | `sub_agents/{pixel_artist,qa_reviewer}/AGENT.md` | Isolated sprite-matrix & QA review subagents |
| `c6` | `skills/{canvas-pixel-game,phaser-pixel-game,pixel-sprites-and-palettes,game-verification}/SKILL.md` | On-demand workflows |
| `c7` | `scripts/{scaffold_game,palette_tool,sprite_gen,check_game}.py` | Stdlib scaffolder, palettes, lossless PNG generator, verifier |
| `c8` | `plugin/pixel_guard.ts` | OpenCode tool-loop guard for blurry scaling & external assets |

For Phaser 3 games, drop a local `phaser.min.js` next to the generated `index.html` for 100% offline play; the scaffold shows a clean setup banner if it is missing.

## 6. Running Tests

```powershell
pytest -q
```
