# Coin Dash Platformer (Canvas 2D)

Create a compact 2D pixel-art side-view platformer in **Vanilla HTML5 Canvas 2D** at a `320x180` virtual resolution with `16x16` tiles.

Requirements:
- Use the `db16` or `sweetie16` palette.
- Crisp 2-frame run animation, idle frame, and jump silhouette for the hero.
- Responsive jump feel with coyote time (`~0.10s`) and jump buffering (`~0.12s`), plus variable jump height when releasing early.
- Tile-based level layout with solid platforms, collectible spinning coins, patrolling slime enemy (2 frames), and spike hazards.
- Reaching the exit flag/portal advances or completes the stage; falling or hitting hazards costs a life (3 lives).
- Pixel particles, short hitstop/shake, Web Audio SFX, and `TITLE -> PLAYING -> GAME_OVER/WIN` states with instant restart.
- Zero external asset URLs.
