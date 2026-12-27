"""Environment and default settings for local Dory2.0-4B + Harness² runs."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_HARNESS_DIR = REPO_ROOT / "harness_base"
TASKS_DIR = REPO_ROOT / "tasks"


def load_dotenv(path: Path | None = None) -> None:
    env_path = path or (REPO_ROOT / ".env")
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            os.environ.setdefault(key, val)


load_dotenv()


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    num_loops: int
    kv_cache_mode: str
    model_path: str
    temperature: float
    top_p: float
    enable_thinking: bool
    improver_base_url: str
    improver_api_key: str
    improver_model: str
    runs_dir: Path


def get_settings() -> Settings:
    base_url = os.environ.get("DORY_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/")
    api_key = os.environ.get("DORY_API_KEY", "local-no-key")
    model = os.environ.get("DORY_MODEL", "dory")
    imp_url = (os.environ.get("IMPROVER_BASE_URL") or base_url).rstrip("/")
    imp_key = os.environ.get("IMPROVER_API_KEY") or api_key
    imp_model = os.environ.get("IMPROVER_MODEL") or model
    runs_dir = Path(os.environ.get("GAME_HARNESS_RUNS_DIR", "runs"))
    if not runs_dir.is_absolute():
        runs_dir = (REPO_ROOT / runs_dir).resolve()
    return Settings(
        base_url=base_url,
        api_key=api_key,
        model=model,
        num_loops=int(os.environ.get("DORY_NUM_LOOPS", "4")),
        kv_cache_mode=os.environ.get("DORY_KV_CACHE_MODE", "last_loop"),
        model_path=os.environ.get(
            "DORY_MODEL_PATH",
            r"C:\Users\kumar\Desktop\NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf",
        ),
        temperature=float(os.environ.get("DORY_TEMPERATURE", "1.0")),
        top_p=float(os.environ.get("DORY_TOP_P", "0.95")),
        enable_thinking=os.environ.get("DORY_ENABLE_THINKING", "1").lower() not in ("0", "false", "no"),
        improver_base_url=imp_url,
        improver_api_key=imp_key,
        improver_model=imp_model,
        runs_dir=runs_dir,
    )
