---
name: canvas-pixel-game
description: Build crisp, zero-dependency 2D pixel-art games using HTML5 Canvas 2D with virtual resolution, fixed timestep, procedural sprites, and Web Audio SFX.
---
# Canvas 2D Pixel-Art Game Workflow

1. **Scaffold**: Run `python3 scripts/scaffold_game.py --engine canvas --out . --title "<Title>"` to get `index.html`, `style.css`, and `game.js` preconfigured for a `320x180` virtual pixel buffer scaled crisply with `image-rendering: pixelated` and `imageSmoothingEnabled = false`.
2. **Palette & sprites**: Store a single palette dictionary and compact indexed-character sprite arrays (e.g. `8x8` or `16x16` rows). Pre-render each sprite frame once onto an offscreen canvas at startup (`cacheSprite(rows, palette)`) instead of calling `fillRect` per pixel every frame.
3. **Fixed-timestep loop**:
   - Compute `dt = Math.min((now - last) / 1000, 0.05)`.
   - Accumulate `acc += dt` and step `update(STEP)` while `acc >= STEP` (`STEP = 1 / 60`).
   - Draw in integer coordinates (`x | 0`, `y | 0`) onto the `320x180` canvas.
4. **State machine**: `state = 'TITLE' | 'PLAYING' | 'GAME_OVER'` (plus optional `'WIN'` / `'PAUSED'`). Reset all timers, entity arrays, particle pools, score, and player velocity in `resetGame()`.
5. **Input hygiene**: Track `keys` map in `keydown`/`keyup`, call `e.preventDefault()` on Arrow keys and `Space`, and include a one-shot `justPressed` set so jumping/shooting/restarting feels crisp.
6. **Juice & audio**: Add 40-80ms hitstop, 2-4px decaying integer screen shake, tiny square pixel particles, and a safe `playTone(freq, dur, type)` helper wrapping `AudioContext` creation in `try/catch`.
7. **Verify**: Run `python3 scripts/check_game.py .` and resolve every error before completing.
