---
name: phaser-pixel-game
description: Build crisp 2D pixel-art games using Phaser 3 with pixelArt config, procedural textures, Arcade physics, and clean scene transitions.
---
# Phaser 3 Pixel-Art Game Workflow

1. **Scaffold**: Run `python3 scripts/scaffold_game.py --engine phaser --out . --title "<Title>"` to get `index.html`, `style.css`, and `game.js` with `BootScene`, `TitleScene`, `GameScene`, and `GameOverScene`.
2. **Phaser pixel-art config**:
   - `pixelArt: true`, `antialias: false`, `roundPixels: true`.
   - `width: 320`, `height: 180` (or `256x224`), `scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH }`.
   - Keep `arcade.debug: false` and explicit gravity (`0` for top-down, `780` for platformers).
3. **Procedural pixel textures (offline-safe)**:
   - Use `this.textures.generate(key, { data: rows, pixelWidth: 1, palette })` inside `BootScene.create()` (no external PNG fetches required), OR generate a local sheet via `python3 scripts/sprite_gen.py` and load it with `this.load.spritesheet(...)`.
4. **Phaser bundle note**:
   - The scaffold checks for a local `./phaser.min.js` first and displays a clear in-page setup banner if missing; never fail silently with a blank screen.
   - If you add a CDN `<script>` tag, keep an offline fallback banner and document it in your summary.
5. **Camera & physics polish**:
   - Enable `this.cameras.main.roundPixels = true`.
   - Use `this.physics.add.staticGroup()` for walls/floors and call `refreshBody()` if scaling sprites.
   - Clamp velocity and reset transient timers in `init()` / `create()` so `this.scene.restart()` is 100% clean.
6. **Verify**: Run `python3 scripts/check_game.py .` and resolve every error before completing.
