#!/usr/bin/env python3
"""Extract and patch the Dory2.0 Jinja chat template for llama.cpp tool calling.

Reads `tokenizer.chat_template` straight from a local GGUF file (v2/v3) or from a
downloaded `chat_template.jinja` file, replaces the `args_value` serialization
branch that breaks tool calls under llama.cpp's minja Jinja engine, and writes
the patched template to disk for `--chat-template-file`.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path
from typing import BinaryIO

GGUF_MAGIC = b"GGUF"

# GGUF value type IDs (spec v2/v3)
T_UINT8, T_INT8, T_UINT16, T_INT16, T_UINT32, T_INT32 = 0, 1, 2, 3, 4, 5
T_FLOAT32, T_BOOL, T_STRING, T_ARRAY = 6, 7, 8, 9
T_UINT64, T_INT64, T_FLOAT64 = 10, 11, 12

SCALAR_SIZES = {
    T_UINT8: 1,
    T_INT8: 1,
    T_UINT16: 2,
    T_INT16: 2,
    T_UINT32: 4,
    T_INT32: 4,
    T_FLOAT32: 4,
    T_BOOL: 1,
    T_UINT64: 8,
    T_INT64: 8,
    T_FLOAT64: 8,
}

# Matches NVIDIA's original args_value serialization line in Dory2.0 chat_template.jinja
_OLD_ARGS_RE = re.compile(
    r"\{%-?\s*set\s+args_value\s*=\s*args_value\s*\|\s*tojson\s*\|\s*safe\s+if\s+"
    r"args_value\s+is\s+mapping\s+or\s+\(\s*args_value\s+is\s+sequence\s+and\s+"
    r"args_value\s+is\s+not\s+string\s*\)\s+else\s+args_value\s*\|\s*string\s*-?%\}"
)

_FIXED_ARGS_LINE = (
    "{%- set args_value = args_value | string if args_value is string "
    "else args_value | tojson | safe %}"
)


def _read_str(f: BinaryIO) -> str:
    (length,) = struct.unpack("<Q", f.read(8))
    return f.read(length).decode("utf-8", errors="replace")


def _skip_value(f: BinaryIO, vtype: int) -> None:
    if vtype in SCALAR_SIZES:
        f.seek(SCALAR_SIZES[vtype], 1)
    elif vtype == T_STRING:
        (length,) = struct.unpack("<Q", f.read(8))
        f.seek(length, 1)
    elif vtype == T_ARRAY:
        elem_type, count = struct.unpack("<IQ", f.read(12))
        if elem_type in SCALAR_SIZES:
            f.seek(SCALAR_SIZES[elem_type] * count, 1)
        else:
            for _ in range(count):
                _skip_value(f, elem_type)
    else:
        raise ValueError(f"Unsupported GGUF metadata type id: {vtype}")


def extract_template_from_gguf(gguf_path: Path) -> str:
    with gguf_path.open("rb") as f:
        magic = f.read(4)
        if magic != GGUF_MAGIC:
            raise ValueError(f"{gguf_path} is not a GGUF file (magic={magic!r})")
        version, _tensor_count, kv_count = struct.unpack("<IQQ", f.read(20))
        if version not in (2, 3):
            raise ValueError(f"Unsupported GGUF version {version} (expected 2 or 3)")
        for _ in range(kv_count):
            key = _read_str(f)
            (vtype,) = struct.unpack("<I", f.read(4))
            if key == "tokenizer.chat_template" and vtype == T_STRING:
                return _read_str(f)
            _skip_value(f, vtype)
    raise KeyError(f"`tokenizer.chat_template` not found in {gguf_path}")


def patch_template(template: str) -> tuple[str, bool]:
    patched, count = _OLD_ARGS_RE.subn(_FIXED_ARGS_LINE, template)
    return patched, count > 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract/patch Dory2.0 chat template for llama.cpp.")
    parser.add_argument("input", type=Path, help="Local .gguf or .jinja file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("dory2_chat_template_fixed.jinja"),
        help="Output path for the patched Jinja template.",
    )
    args = parser.parse_args(argv)

    if args.input.suffix.lower() == ".gguf":
        raw = extract_template_from_gguf(args.input)
    else:
        raw = args.input.read_text(encoding="utf-8")

    patched, changed = patch_template(raw)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(patched, encoding="utf-8")
    if changed:
        print(f"Patched args_value tool-call serialization and wrote {args.output}")
    else:
        print(
            f"Pattern not found (template may already be patched); wrote extracted template to {args.output}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
