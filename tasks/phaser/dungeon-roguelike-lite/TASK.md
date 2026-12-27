# Crypt Key Mini (Phaser 3)

Create a top-down 2D pixel-art dungeon room game in **Phaser 3** at a `320x180` virtual resolution (`pixelArt: true`, `roundPixels: true`, `antialias: false`).

Requirements:
- Use `BootScene`, `TitleScene`, `GameScene`, and `GameOverScene`.
- Generate all pixel sprites and floor/wall tiles procedurally with `this.textures.generate(...)` using the `sweetie16` or `endesga32` palette (no external image fetches).
- Player moves in 4/8 directions with `WASD`/Arrows and can swing a short pixel sword (`Space` or `J`) to defeat patrolling bats/slimes.
- Collect a golden key to unlock the exit door; clear 3 handcrafted room layouts with rising enemy counts.
- Include invulnerability frames on hit, camera shake, crisp HUD hearts + keys + room counter, and instant restart on game over or victory.
- Keep `phaser.min.js` referenced locally with a clear offline setup banner if the bundle file is not present.
