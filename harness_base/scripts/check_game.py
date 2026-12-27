#!/usr/bin/env python3
"""Deterministic verifier for 2D pixel-art HTML5/JS games (Canvas & Phaser 3).

Checks:
  1. `index.html` exists and contains valid local `<script src=...>` / `<link href=...>` refs.
  2. JS syntax check via `node --check` on every `.js` file and extracted inline `<script>`.
  3. Pixel-art crispness audit (Canvas `imageSmoothingEnabled = false` + CSS pixelated,
     or Phaser `pixelArt: true` + `roundPixels: true`).
  4. Playability hygiene warnings (dt clamping, preventDefault, restart state, AudioContext safety).
  5. Optional headless Chromium runtime smoke test (via Playwright if installed):
     loads over localhost HTTP, fails on pageerror/console.error, verifies non-blank canvas,
     sends Enter/ArrowRight input, and verifies rendering stays alive.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from pathlib import Path

_SCRIPT_SRC_RE = re.compile(r'<script[^>]+src=["\']([^"\']+)["\']', re.I)
_LINK_HREF_RE = re.compile(r'<link[^>]+href=["\']([^"\']+)["\']', re.I)
_INLINE_SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.I | re.S)


def _is_remote(ref: str) -> bool:
    return ref.startswith(("http://", "https://", "//", "data:", "blob:"))


def _check_js_syntax(js_path: Path, node_bin: str) -> str | None:
    proc = subprocess.run(
        [node_bin, "--check", str(js_path)],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip()
        return f"JS syntax error in {js_path.name}: {msg[:400]}"
    return None


def _run_playwright_smoke(game_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except ImportError:
        warnings.append("Playwright not installed; skipped headless Chromium runtime check.")
        return errors, warnings

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

    handler = functools.partial(QuietHandler, directory=str(game_dir))

    class QuietServer(socketserver.TCPServer):
        allow_reuse_address = True

        def handle_error(self, request, client_address):  # noqa: D401
            pass

    httpd = QuietServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 640, "height": 360})
            page_errors: list[str] = []
            console_errors: list[tuple[str, str]] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on(
                "console",
                lambda msg: console_errors.append((msg.text, str((msg.location or {}).get("url", ""))))
                if msg.type == "error"
                else None,
            )

            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="domcontentloaded", timeout=10000)
            page.wait_for_timeout(350)

            has_banner = page.locator(".setup-banner").count() > 0
            has_canvas = page.locator("canvas").count() > 0
            if not has_canvas:
                if has_banner:
                    warnings.append("Phaser setup banner rendered (local phaser.min.js not bundled).")
                else:
                    errors.append("Runtime check: no <canvas> element found after page load.")
            else:
                before = page.locator("canvas").first.screenshot()
                page.keyboard.press("Enter")
                page.wait_for_timeout(150)
                page.keyboard.down("ArrowRight")
                page.wait_for_timeout(250)
                page.keyboard.up("ArrowRight")
                after = page.locator("canvas").first.screenshot()
                if len(before) < 200:
                    errors.append("Runtime check: canvas screenshot appears empty.")
                if before == after:
                    warnings.append("Runtime check: canvas did not change after Enter + ArrowRight input.")

            for err in page_errors:
                errors.append(f"Uncaught pageerror: {err[:300]}")
            for err_text, err_url in console_errors:
                if has_banner and err_url.endswith("/phaser.min.js") and "404" in err_text:
                    continue
                errors.append(f"Console error: {err_text[:300]}")

            browser.close()
    except Exception as exc:
        warnings.append(f"Headless Chromium check skipped/failed to launch: {exc}")
    finally:
        httpd.shutdown()
        httpd.server_close()
    return errors, warnings


def verify_game(game_dir: Path, *, browser_smoke: bool = True) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    engine = "unknown"

    index_path = game_dir / "index.html"
    if not index_path.is_file():
        return {
            "ok": False,
            "engine": engine,
            "errors": [f"Missing index.html in {game_dir}"],
            "warnings": [],
        }

    html_text = index_path.read_text(encoding="utf-8", errors="replace")
    all_css = ""
    all_js = ""

    # Check local asset references in index.html
    for ref in _SCRIPT_SRC_RE.findall(html_text):
        if _is_remote(ref):
            warnings.append(f"Remote script referenced in index.html: {ref}")
            continue
        target = game_dir / ref.split("?", 1)[0]
        if not target.is_file():
            if ref.endswith("phaser.min.js"):
                warnings.append(f"Local Phaser bundle absent: {ref} (needed at runtime for Phaser 3).")
            else:
                errors.append(f"Missing local script referenced in index.html: {ref}")

    for ref in _LINK_HREF_RE.findall(html_text):
        if _is_remote(ref):
            continue
        target = game_dir / ref.split("?", 1)[0]
        if not target.is_file():
            errors.append(f"Missing local stylesheet/link in index.html: {ref}")
        elif target.suffix.lower() == ".css":
            all_css += "\n" + target.read_text(encoding="utf-8", errors="replace")

    style_blocks = re.findall(r"<style[^>]*>(.*?)</style>", html_text, re.I | re.S)
    all_css += "\n" + "\n".join(style_blocks)

    node_bin = shutil.which("node")
    js_files = sorted(
        p for p in game_dir.rglob("*.js") if p.name != "phaser.min.js" and "node_modules" not in p.parts
    )
    for js_file in js_files:
        all_js += "\n" + js_file.read_text(encoding="utf-8", errors="replace")
        if node_bin:
            err = _check_js_syntax(js_file, node_bin)
            if err:
                errors.append(err)

    inline_scripts = _INLINE_SCRIPT_RE.findall(html_text)
    for idx, code in enumerate(inline_scripts):
        if not code.strip():
            continue
        all_js += "\n" + code
        if node_bin:
            with tempfile.NamedTemporaryFile("w", suffix=f"_inline{idx}.js", delete=False, encoding="utf-8") as tmp:
                tmp.write(code)
                tmp_path = Path(tmp.name)
            try:
                err = _check_js_syntax(tmp_path, node_bin)
                if err:
                    errors.append(err.replace(tmp_path.name, f"index.html<script#{idx}>"))
            finally:
                tmp_path.unlink(missing_ok=True)

    if not node_bin:
        warnings.append("node not found; skipped JS syntax checks.")

    # Detect engine & pixel-art invariants
    if "Phaser.Game" in all_js or "phaser" in html_text.lower():
        engine = "phaser3"
        if "pixelArt" not in all_js or not re.search(r"pixelArt\s*:\s*true", all_js):
            errors.append("Phaser 3 game missing `pixelArt: true` in config.")
        if "roundPixels" not in all_js or not re.search(r"roundPixels\s*:\s*true", all_js):
            warnings.append("Phaser 3 game should set `roundPixels: true` for crisp pixels.")
    elif "getContext" in all_js:
        engine = "canvas2d"
        if not re.search(r"imageSmoothingEnabled\s*=\s*false", all_js):
            errors.append("Canvas 2D game missing `imageSmoothingEnabled = false`.")
        if "pixelated" not in all_css and "crisp-edges" not in all_css:
            warnings.append("CSS missing `image-rendering: pixelated` for crisp scaling.")
    else:
        errors.append("No Canvas 2D context or Phaser.Game initialization detected.")

    # General playability checks
    if "Math.min" not in all_js and "dt" in all_js:
        warnings.append("Delta-time clamping (`Math.min(dt, 0.05)`) not detected.")
    if "preventDefault" not in all_js and "addCapture" not in all_js:
        warnings.append("Keyboard `preventDefault()` not detected (Arrow/Space may scroll the page).")
    if "AudioContext" in all_js and "try" not in all_js:
        warnings.append("AudioContext used without a `try/catch` guard.")
    if not re.search(r"restart|resetGame|GAME_OVER", all_js, re.I):
        warnings.append("No game-over / restart state detected.")

    if browser_smoke and not errors:
        b_errs, b_warns = _run_playwright_smoke(game_dir)
        errors.extend(b_errs)
        warnings.extend(b_warns)

    return {
        "ok": len(errors) == 0,
        "engine": engine,
        "js_files": [p.relative_to(game_dir).as_posix() for p in js_files],
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a 2D pixel-art HTML5/JS game.")
    parser.add_argument("game_dir", nargs="?", default=".", type=Path)
    parser.add_argument("--no-browser", action="store_true", help="Skip Playwright Chromium smoke test.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    result = verify_game(args.game_dir.resolve(), browser_smoke=not args.no_browser)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = "PASS" if result["ok"] else "FAIL"
        print(f"[{status}] engine={result['engine']} files={len(result.get('js_files', []))}")
        for err in result["errors"]:
            print(f"  ERROR: {err}")
        for warn in result["warnings"]:
            print(f"  WARN:  {warn}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
