# Durable Technical Memory

## Virtual Resolutions
- `320x180` (16:9 widescreen retro): scales cleanly by 3x (960x540), 4x (1280x720), 6x (1920x1080). Best default for action, shooters, platformers, runners.
- `256x224` or `240x160`: authentic SNES/GBA proportion for top-down dungeons or arcade classics.
- `160x144`: Game Boy 4-shade micro games.

## Core Pixel-Art Defaults
- Tile sizes: `8x8` (micro/bullets), `16x16` (standard sprites/tiles), `24x24` or `32x32` (bosses).
- Outline rule: use the darkest tinted hue in the palette (e.g. `#1a1c2c` in Sweetie-16, `#1d2b53` in PICO-8), not pure `#000000`.
- Hit-feedback juice: 40-80ms hitstop, 2-4px integer screen shake decay, 1-frame white flash on damage, 6-12 tiny square pixel particles.
- Platformer feel constants (at `320x180`, 16px tiles): gravity `780 px/s^2`, jump velocity `-255 px/s`, coyote time `0.10 s`, jump buffer `0.12 s`, max fall `340 px/s`.

## Phaser 3 Pixel-Art Config
```js
const config = {
  type: Phaser.AUTO,
  width: 320,
  height: 180,
  backgroundColor: '#1a1c2c',
  pixelArt: true,
  antialias: false,
  roundPixels: true,
  scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH },
  physics: { default: 'arcade', arcade: { gravity: { y: 0 }, debug: false } },
  scene: [BootScene, TitleScene, GameScene, GameOverScene],
};
```
In Phaser 3, `this.textures.generate(key, { data: rows, pixelWidth: 1, palette: map })` creates crisp procedural textures directly from string arrays with zero external PNGs!

## Helper Scripts (`scripts/`)
- `scripts/scaffold_game.py` — generate a clean Canvas 2D or Phaser 3 starter project.
- `scripts/palette_tool.py` — list/export retro palettes (`pico8`, `sweetie16`, `gameboy`, `db16`, `endesga32`).
- `scripts/sprite_gen.py` — convert indexed JSON pixel matrices into lossless PNG sprite sheets (pure stdlib).
- `scripts/check_game.py` — syntax check (`node --check`), pixel-art config audit, asset check, and optional headless Chromium runtime smoke test.
