"""Cross-platform compatibility helpers for Google Harness² on Windows.

Upstream `google-research/harness2` targets POSIX and uses `str(p.relative_to(d))`
in `harness2.core.tree.read_tree` and `write_tree`. On Windows that emits backslash
keys (e.g. `scripts\\check_game.py`), which breaks regex checks against forward-slash
surface paths and `_check_script_refs()` (`scripts/check_game.py`).
"""

from __future__ import annotations

from pathlib import Path

_PATCHED = False


def read_tree_posix(surface, d: Path | str, *, rejected: list[str] | None = None) -> dict[str, str]:
    """Drop-in replacement for `harness2.core.tree.read_tree` using POSIX forward slashes."""
    from harness2.core import tree as ht

    root = Path(d)
    out: dict[str, str] = {}
    if not root.is_dir():
        return out
    stubs = ht._stub_paths(surface)
    for p in sorted(root.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(root).as_posix()
        if rel in stubs:
            continue
        if not ht.is_allowed(surface, rel):
            if rejected is not None:
                rejected.append(rel)
            continue
        out[rel] = p.read_text(encoding="utf-8", errors="replace")
    return out


def write_tree_posix(surface, tree: dict[str, str], dest: Path | str, *, stubs: bool = True) -> Path:
    """Drop-in replacement for `harness2.core.tree.write_tree` using POSIX forward slashes."""
    from harness2.core import tree as ht

    out_dir = Path(dest)
    out_dir.mkdir(parents=True, exist_ok=True)
    stub_set = ht._stub_paths(surface)
    for p in sorted(out_dir.rglob("*"), reverse=True):
        if not p.is_file():
            continue
        rel = p.relative_to(out_dir).as_posix()
        if ht.is_allowed(surface, rel) or rel in stub_set:
            p.unlink()
    for a in surface.always_on:
        p = out_dir / a
        p.parent.mkdir(parents=True, exist_ok=True)
        if a not in tree and not p.exists():
            p.write_text("", encoding="utf-8")
    for rel, content in tree.items():
        p = out_dir / ht.normalize_rel(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    if stubs:
        for rel, body in surface.stubs:
            p = out_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_text(body, encoding="utf-8")
    return out_dir


def apply_harness2_windows_patch() -> None:
    """Idempotently patch `harness2.core.tree.{read_tree,write_tree}` to emit POSIX keys."""
    global _PATCHED
    if _PATCHED:
        return
    from harness2.core import tree as ht

    ht.read_tree = read_tree_posix
    ht.write_tree = write_tree_posix
    _PATCHED = True
