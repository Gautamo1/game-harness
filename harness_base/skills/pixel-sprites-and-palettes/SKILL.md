---
name: pixel-sprites-and-palettes
description: Design cohesive retro palettes, crisp 8x8/16x16 indexed pixel-art sprites, animation frames, tilemaps, and procedural chiptune sound effects.
---
# Pixel Sprites, Palettes & Chiptune SFX

1. **Pick a curated palette**: Run `python3 scripts/palette_tool.py --list` or `python3 scripts/palette_tool.py --name sweetie16 --format js`.
   - Background: lowest-luminance cool color (e.g. `#1a1c2c`).
   - Outlines: same dark hue (never pure `#000000` unless Game Boy monochrome).
   - Interactive entities: high saturation & contrast against floor/sky tiles.
   - Hazards/pickups: distinct hue ramp (warm amber/crimson for danger, cyan/gold for collectibles).
2. **Indexed sprite matrix rules**:
   - Every row string inside a frame MUST be the exact same character width.
   - Use `"."` for transparent pixels.
   - Favor clean readable silhouettes first, then add 1 highlight shade (top-left light source) and 1 shadow shade.
   - Give moving characters at least 2 animation frames (e.g. leg stride or wing flap toggle every 120-160ms).
3. **Optional lossless PNG sprite sheet**:
   - Write a JSON spec with `"tile_w"`, `"tile_h"`, `"palette"`, and `"sprites"` (dict of name -> list of frames) and run:
     `python3 scripts/sprite_gen.py spec.json -o assets/sprites.png --meta assets/sprites.json`
4. **Web Audio chiptune SFX recipes** (unlock inside `try/catch` on first key/click):
   - **Jump**: square wave sweep `220Hz -> 520Hz` over `0.11s`.
   - **Coin/Pickup**: two-note triangle/square blip `660Hz (0.05s) -> 990Hz (0.09s)`.
   - **Laser/Shoot**: sawtooth drop `720Hz -> 140Hz` over `0.09s`.
   - **Hit/Explosion**: short filtered noise burst (`0.12s-0.25s`) or low square `150Hz -> 42Hz`.
