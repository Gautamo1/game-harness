# Dusk Runner (Phaser 3)

Create a 2D pixel-art endless runner in **Phaser 3** at a `320x180` virtual resolution (`pixelArt: true`, `roundPixels: true`, `antialias: false`).

Requirements:
- Use `BootScene`, `TitleScene`, `GameScene`, and `GameOverScene`.
- Generate parallax pixel sky/hills/ground strips, animated hero frames, low obstacles, flying drones, and gem pickups procedurally with `this.textures.generate(...)` using the `pico8` or `sweetie16` palette.
- Controls: `Space`/`Up`/`W` to jump (with short double-jump or variable jump), `Down`/`S` to duck.
- Gradually ramp scroll speed while clamping spawn gaps so patterns remain fair and jumpable.
- Track distance, gems, and best run in `localStorage` (wrapped in `try/catch`).
- Include crisp pixel bursts, camera shake, and clean restart via `R`/`Enter`/`Space`.
- Reference local `phaser.min.js` with a visible fallback banner if absent.
