---
name: game-verification
description: Run automated syntax checks, pixel-art rendering audits, asset checks, and headless Chromium smoke tests on HTML5/JS games and fix defects.
---
# Game Verification Workflow

1. Run `python3 scripts/check_game.py .` (add `--json` when scripting or parsing details).
2. Read every `ERROR` and `WARN`:
   - **JS syntax error**: inspect the reported file and line number, patch with `edit_file`, re-run.
   - **Missing local asset**: either generate the missing PNG with `python3 scripts/sprite_gen.py` or fix the path.
   - **Blurry scaling warning**: add `ctx.imageSmoothingEnabled = false` + CSS `image-rendering: pixelated` (Canvas) or `pixelArt: true, roundPixels: true, antialias: false` (Phaser 3).
   - **Headless browser runtime error**: if Playwright + Chromium are available, `check_game.py` opens the game over a local HTTP server, checks for uncaught `pageerror` / `console.error`, confirms a non-blank `<canvas>`, presses `Enter`/`Space` and Arrow keys, and verifies the frame updates without crashing.
3. Re-run `python3 scripts/check_game.py .` after every fix until exit status is `0` and all blocking errors are gone.
