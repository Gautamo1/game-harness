#!/usr/bin/env python3
"""Scaffold a crisp 2D pixel-art HTML5/JS starter game (Vanilla Canvas or Phaser 3)."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

STYLE_CSS = """* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

html, body {
  width: 100%;
  height: 100%;
  background: #141622;
  color: #f4f4f4;
  font-family: "Courier New", monospace;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

#game-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 100vw;
  height: 100vh;
}

canvas {
  image-rendering: -moz-crisp-edges;
  image-rendering: -webkit-crisp-edges;
  image-rendering: pixelated;
  image-rendering: crisp-edges;
  background: #1a1c2c;
  box-shadow: 0 0 0 2px #333c57;
}

.setup-banner {
  max-width: 480px;
  padding: 16px;
  border: 2px solid #ef7d57;
  background: #1a1c2c;
  color: #f4f4f4;
  line-height: 1.5;
  text-align: center;
}
"""


def canvas_html(title: str) -> str:
    safe = html.escape(title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe}</title>
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div id="game-wrap">
    <canvas id="game" width="320" height="180" tabindex="0"></canvas>
  </div>
  <script src="game.js"></script>
</body>
</html>
"""


def canvas_js(title: str, width: int, height: int) -> str:
    return f"""(() => {{
  "use strict";

  const TITLE = {json.dumps(title)};
  const VW = {width};
  const VH = {height};
  const STEP = 1 / 60;

  const PALETTE = {{
    ".": null,
    k: "#1a1c2c",
    w: "#f4f4f4",
    c: "#73eff7",
    b: "#41a6f6",
    g: "#38b764",
    y: "#ffcd75",
    o: "#ef7d57",
    r: "#b13e53",
    s: "#333c57",
    m: "#94b0c2",
  }};

  const HERO_FRAMES = [
    [
      "..kkkk..",
      ".kcccck.",
      "kcwwccwk",
      "kcccccck",
      ".kbkkbk.",
      ".kbbbbk.",
      ".ky..yk.",
      ".kk..kk.",
    ],
    [
      "..kkkk..",
      ".kcccck.",
      "kcwwccwk",
      "kcccccck",
      ".kbkkbk.",
      ".kbbbbk.",
      "ky....yk",
      "kk....kk",
    ],
  ];

  const COIN_FRAME = [
    ".kkkk.",
    "kyyyyk",
    "kywwyk",
    "kyyyyk",
    "koyyok",
    ".kkkk.",
  ];

  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d", {{ alpha: false }});
  ctx.imageSmoothingEnabled = false;

  const buffer = document.createElement("canvas");
  buffer.width = VW;
  buffer.height = VH;
  const bctx = buffer.getContext("2d", {{ alpha: false }});
  bctx.imageSmoothingEnabled = false;

  function resizeDisplay() {{
    const scale = Math.max(1, Math.floor(Math.min(window.innerWidth / VW, window.innerHeight / VH)));
    canvas.width = VW * scale;
    canvas.height = VH * scale;
    ctx.imageSmoothingEnabled = false;
  }}
  window.addEventListener("resize", resizeDisplay);
  resizeDisplay();

  function cacheSprite(rows) {{
    const c = document.createElement("canvas");
    c.width = rows[0].length;
    c.height = rows.length;
    const g = c.getContext("2d");
    g.imageSmoothingEnabled = false;
    for (let y = 0; y < rows.length; y++) {{
      for (let x = 0; x < rows[y].length; x++) {{
        const col = PALETTE[rows[y][x]];
        if (col) {{
          g.fillStyle = col;
          g.fillRect(x, y, 1, 1);
        }}
      }}
    }}
    return c;
  }}

  const heroSprites = HERO_FRAMES.map(cacheSprite);
  const coinSprite = cacheSprite(COIN_FRAME);

  let audioCtx = null;
  function beep(freqStart, freqEnd, dur, type = "square") {{
    try {{
      if (!audioCtx) {{
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (Ctx) audioCtx = new Ctx();
      }}
      if (!audioCtx || audioCtx.state === "suspended") {{
        audioCtx?.resume?.().catch(() => {{}});
      }}
      if (!audioCtx) return;
      const now = audioCtx.currentTime;
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freqStart, now);
      osc.frequency.exponentialRampToValueAtTime(Math.max(20, freqEnd), now + dur);
      gain.gain.setValueAtTime(0.08, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + dur);
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start(now);
      osc.stop(now + dur);
    }} catch (_err) {{
      // Audio is optional in headless environments.
    }}
  }}

  const keys = new Set();
  const justPressed = new Set();
  window.addEventListener("keydown", (e) => {{
    if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"].includes(e.code)) {{
      e.preventDefault();
    }}
    if (!keys.has(e.code)) justPressed.add(e.code);
    keys.add(e.code);
  }});
  window.addEventListener("keyup", (e) => {{
    keys.delete(e.code);
  }});

  let state = "TITLE";
  let score = 0;
  let timeLeft = 30;
  let animTime = 0;
  let shake = 0;
  let player = {{ x: 156, y: 86, speed: 92 }};
  let coins = [];
  let particles = [];

  function spawnCoin() {{
    coins.push({{
      x: 16 + Math.floor(Math.random() * (VW - 32)),
      y: 24 + Math.floor(Math.random() * (VH - 40)),
    }});
  }}

  function spawnBurst(x, y, color, count = 8) {{
    for (let i = 0; i < count; i++) {{
      const a = (Math.PI * 2 * i) / count;
      const sp = 25 + Math.random() * 40;
      particles.push({{
        x, y,
        vx: Math.cos(a) * sp,
        vy: Math.sin(a) * sp,
        life: 0.25,
        color,
      }});
    }}
  }}

  function resetGame() {{
    score = 0;
    timeLeft = 30;
    shake = 0;
    player = {{ x: (VW - 8) / 2, y: (VH - 8) / 2, speed: 92 }};
    coins = [];
    particles = [];
    for (let i = 0; i < 4; i++) spawnCoin();
  }}

  function update(dt) {{
    animTime += dt;
    if (shake > 0) shake = Math.max(0, shake - dt * 18);

    if (state === "TITLE") {{
      if (justPressed.has("Enter") || justPressed.has("Space")) {{
        resetGame();
        state = "PLAYING";
        beep(330, 660, 0.12);
      }}
      justPressed.clear();
      return;
    }}

    if (state === "GAME_OVER") {{
      if (justPressed.has("KeyR") || justPressed.has("Enter") || justPressed.has("Space")) {{
        resetGame();
        state = "PLAYING";
        beep(280, 560, 0.1);
      }}
      justPressed.clear();
      return;
    }}

    let dx = 0;
    let dy = 0;
    if (keys.has("ArrowLeft") || keys.has("KeyA")) dx -= 1;
    if (keys.has("ArrowRight") || keys.has("KeyD")) dx += 1;
    if (keys.has("ArrowUp") || keys.has("KeyW")) dy -= 1;
    if (keys.has("ArrowDown") || keys.has("KeyS")) dy += 1;
    if (dx !== 0 && dy !== 0) {{
      dx *= 0.7071;
      dy *= 0.7071;
    }}

    player.x = Math.max(4, Math.min(VW - 12, player.x + dx * player.speed * dt));
    player.y = Math.max(16, Math.min(VH - 12, player.y + dy * player.speed * dt));

    for (let i = coins.length - 1; i >= 0; i--) {{
      const c = coins[i];
      if (
        player.x < c.x + 6 &&
        player.x + 8 > c.x &&
        player.y < c.y + 6 &&
        player.y + 8 > c.y
      ) {{
        coins.splice(i, 1);
        score += 10;
        shake = 2;
        spawnBurst(c.x + 3, c.y + 3, "#ffcd75");
        beep(660, 990, 0.08, "triangle");
        spawnCoin();
      }}
    }}

    for (let i = particles.length - 1; i >= 0; i--) {{
      const p = particles[i];
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.life -= dt;
      if (p.life <= 0) particles.splice(i, 1);
    }}

    timeLeft -= dt;
    if (timeLeft <= 0) {{
      timeLeft = 0;
      state = "GAME_OVER";
      beep(200, 80, 0.25);
    }}
    justPressed.clear();
  }}

  function draw() {{
    const ox = shake > 0 ? ((Math.random() * 2 - 1) * shake) | 0 : 0;
    const oy = shake > 0 ? ((Math.random() * 2 - 1) * shake) | 0 : 0;

    bctx.fillStyle = "#1a1c2c";
    bctx.fillRect(0, 0, VW, VH);

    // Subtle pixel grid floor
    bctx.fillStyle = "#22253a";
    for (let y = 16; y < VH; y += 16) {{
      for (let x = 0; x < VW; x += 16) {{
        if (((x + y) / 16) % 2 === 0) bctx.fillRect(x, y, 16, 16);
      }}
    }}

    bctx.save();
    bctx.translate(ox, oy);

    for (const c of coins) {{
      const bob = Math.round(Math.sin(animTime * 6 + c.x) * 1);
      bctx.drawImage(coinSprite, c.x | 0, (c.y + bob) | 0);
    }}

    const frame = heroSprites[Math.floor(animTime * 8) % heroSprites.length];
    bctx.drawImage(frame, player.x | 0, player.y | 0);

    for (const p of particles) {{
      bctx.fillStyle = p.color;
      bctx.fillRect(p.x | 0, p.y | 0, 2, 2);
    }}

    bctx.restore();

    // Top HUD bar
    bctx.fillStyle = "#141622";
    bctx.fillRect(0, 0, VW, 14);
    bctx.fillStyle = "#f4f4f4";
    bctx.font = "8px monospace";
    bctx.textBaseline = "top";
    bctx.fillText(`SCORE: ${{score}}`, 6, 3);
    bctx.fillText(`TIME: ${{Math.ceil(timeLeft)}}`, VW - 58, 3);

    if (state === "TITLE") {{
      bctx.fillStyle = "rgba(20, 22, 34, 0.82)";
      bctx.fillRect(0, 0, VW, VH);
      bctx.fillStyle = "#ffcd75";
      bctx.textAlign = "center";
      bctx.fillText(TITLE, VW / 2, VH / 2 - 22);
      bctx.fillStyle = "#f4f4f4";
      bctx.fillText("ARROWS / WASD TO MOVE", VW / 2, VH / 2 - 4);
      bctx.fillStyle = "#73eff7";
      bctx.fillText("PRESS ENTER OR SPACE", VW / 2, VH / 2 + 12);
      bctx.textAlign = "left";
    }} else if (state === "GAME_OVER") {{
      bctx.fillStyle = "rgba(20, 22, 34, 0.85)";
      bctx.fillRect(0, 0, VW, VH);
      bctx.fillStyle = "#ef7d57";
      bctx.textAlign = "center";
      bctx.fillText("TIME UP!", VW / 2, VH / 2 - 18);
      bctx.fillStyle = "#f4f4f4";
      bctx.fillText(`FINAL SCORE: ${{score}}`, VW / 2, VH / 2 - 2);
      bctx.fillStyle = "#73eff7";
      bctx.fillText("PRESS R / ENTER TO RESTART", VW / 2, VH / 2 + 14);
      bctx.textAlign = "left";
    }}

    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(buffer, 0, 0, VW, VH, 0, 0, canvas.width, canvas.height);
  }}

  let last = performance.now();
  let acc = 0;
  function loop(now) {{
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    acc += dt;
    while (acc >= STEP) {{
      update(STEP);
      acc -= STEP;
    }}
    draw();
    requestAnimationFrame(loop);
  }}

  resetGame();
  requestAnimationFrame(loop);
}})();
"""


def phaser_html(title: str) -> str:
    safe = html.escape(title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe}</title>
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div id="game-wrap"></div>
  <!-- Place local phaser.min.js alongside index.html for fully offline play -->
  <script src="phaser.min.js"></script>
  <script>
    if (!window.Phaser) {{
      const wrap = document.getElementById("game-wrap");
      wrap.innerHTML = '<div class="setup-banner"><h2>Phaser 3 Missing</h2><p>Copy <code>phaser.min.js</code> into this folder for offline pixel-art play.</p></div>';
    }}
  </script>
  <script src="game.js"></script>
</body>
</html>
"""


def phaser_js(title: str, width: int, height: int) -> str:
    return f"""(() => {{
  "use strict";

  if (!window.Phaser) return;

  const TITLE = {json.dumps(title)};
  const VW = {width};
  const VH = {height};

  const PALETTE = {{
    ".": null,
    k: "#1a1c2c",
    w: "#f4f4f4",
    c: "#73eff7",
    b: "#41a6f6",
    y: "#ffcd75",
    o: "#ef7d57",
  }};

  class BootScene extends Phaser.Scene {{
    constructor() {{ super("BootScene"); }}
    create() {{
      this.textures.generate("hero", {{
        data: [
          "..kkkk..",
          ".kcccck.",
          "kcwwccwk",
          "kcccccck",
          ".kbkkbk.",
          ".kbbbbk.",
          ".ky..yk.",
          ".kk..kk.",
        ],
        pixelWidth: 1,
        palette: PALETTE,
      }});
      this.textures.generate("gem", {{
        data: [
          ".kkkk.",
          "kyyyyk",
          "kywwyk",
          "kyyyyk",
          "koyyok",
          ".kkkk.",
        ],
        pixelWidth: 1,
        palette: PALETTE,
      }});
      this.scene.start("TitleScene");
    }}
  }}

  class TitleScene extends Phaser.Scene {{
    constructor() {{ super("TitleScene"); }}
    create() {{
      this.cameras.main.roundPixels = true;
      this.add.text(VW / 2, VH / 2 - 24, TITLE, {{
        fontFamily: "monospace",
        fontSize: "12px",
        color: "#ffcd75",
      }}).setOrigin(0.5);
      this.add.text(VW / 2, VH / 2, "ARROWS / WASD TO MOVE", {{
        fontFamily: "monospace",
        fontSize: "8px",
        color: "#f4f4f4",
      }}).setOrigin(0.5);
      this.add.text(VW / 2, VH / 2 + 16, "PRESS ENTER OR SPACE", {{
        fontFamily: "monospace",
        fontSize: "8px",
        color: "#73eff7",
      }}).setOrigin(0.5);

      const start = () => this.scene.start("GameScene");
      this.input.keyboard.once("keydown-ENTER", start);
      this.input.keyboard.once("keydown-SPACE", start);
      this.input.once("pointerdown", start);
    }}
  }}

  class GameScene extends Phaser.Scene {{
    constructor() {{ super("GameScene"); }}
    init() {{
      this.score = 0;
      this.timeLeft = 30;
    }}
    create() {{
      this.cameras.main.roundPixels = true;
      this.cursors = this.input.keyboard.createCursorKeys();
      this.input.keyboard.addCapture(["UP", "DOWN", "LEFT", "RIGHT", "SPACE"]);
      this.wasd = this.input.keyboard.addKeys("W,A,S,D");

      this.player = this.physics.add.sprite(VW / 2, VH / 2, "hero");
      this.player.setCollideWorldBounds(true);

      this.gems = this.physics.add.group();
      for (let i = 0; i < 4; i++) this.spawnGem();

      this.physics.add.overlap(this.player, this.gems, (_p, gem) => {{
        gem.destroy();
        this.score += 10;
        this.scoreText.setText(`SCORE: ${{this.score}}`);
        this.cameras.main.shake(60, 0.01);
        this.spawnGem();
      }});

      this.scoreText = this.add.text(6, 4, "SCORE: 0", {{
        fontFamily: "monospace",
        fontSize: "8px",
        color: "#f4f4f4",
      }});
      this.timerText = this.add.text(VW - 56, 4, "TIME: 30", {{
        fontFamily: "monospace",
        fontSize: "8px",
        color: "#f4f4f4",
      }});
    }}
    spawnGem() {{
      const x = Phaser.Math.Between(16, VW - 16);
      const y = Phaser.Math.Between(22, VH - 16);
      this.gems.create(x, y, "gem");
    }}
    update(_time, delta) {{
      const dt = Math.min(delta / 1000, 0.05);
      let vx = 0;
      let vy = 0;
      if (this.cursors.left.isDown || this.wasd.A.isDown) vx -= 1;
      if (this.cursors.right.isDown || this.wasd.D.isDown) vx += 1;
      if (this.cursors.up.isDown || this.wasd.W.isDown) vy -= 1;
      if (this.cursors.down.isDown || this.wasd.S.isDown) vy += 1;
      const len = Math.hypot(vx, vy) || 1;
      this.player.setVelocity((vx / len) * 95, (vy / len) * 95);

      this.timeLeft -= dt;
      this.timerText.setText(`TIME: ${{Math.max(0, Math.ceil(this.timeLeft))}}`);
      if (this.timeLeft <= 0) {{
        this.scene.start("GameOverScene", {{ score: this.score }});
      }}
    }}
  }}

  class GameOverScene extends Phaser.Scene {{
    constructor() {{ super("GameOverScene"); }}
    create(data) {{
      this.cameras.main.roundPixels = true;
      this.add.text(VW / 2, VH / 2 - 18, "TIME UP!", {{
        fontFamily: "monospace",
        fontSize: "12px",
        color: "#ef7d57",
      }}).setOrigin(0.5);
      this.add.text(VW / 2, VH / 2, `FINAL SCORE: ${{data.score ?? 0}}`, {{
        fontFamily: "monospace",
        fontSize: "8px",
        color: "#f4f4f4",
      }}).setOrigin(0.5);
      this.add.text(VW / 2, VH / 2 + 16, "PRESS R / ENTER TO RESTART", {{
        fontFamily: "monospace",
        fontSize: "8px",
        color: "#73eff7",
      }}).setOrigin(0.5);

      const restart = () => this.scene.start("GameScene");
      this.input.keyboard.once("keydown-R", restart);
      this.input.keyboard.once("keydown-ENTER", restart);
      this.input.keyboard.once("keydown-SPACE", restart);
    }}
  }}

  new Phaser.Game({{
    type: Phaser.AUTO,
    parent: "game-wrap",
    width: VW,
    height: VH,
    backgroundColor: "#1a1c2c",
    pixelArt: true,
    antialias: false,
    roundPixels: true,
    scale: {{
      mode: Phaser.Scale.FIT,
      autoCenter: Phaser.Scale.CENTER_BOTH,
    }},
    physics: {{
      default: "arcade",
      arcade: {{ gravity: {{ y: 0 }}, debug: false }},
    }},
    scene: [BootScene, TitleScene, GameScene, GameOverScene],
  }});
}})();
"""


def scaffold(engine: str, out_dir: Path, title: str, width: int, height: int) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    style_path = out_dir / "style.css"
    style_path.write_text(STYLE_CSS, encoding="utf-8")
    written.append(style_path)

    html_path = out_dir / "index.html"
    js_path = out_dir / "game.js"
    if engine == "canvas":
        html_path.write_text(canvas_html(title), encoding="utf-8")
        js_path.write_text(canvas_js(title, width, height), encoding="utf-8")
    elif engine == "phaser":
        html_path.write_text(phaser_html(title), encoding="utf-8")
        js_path.write_text(phaser_js(title, width, height), encoding="utf-8")
    else:
        raise ValueError(f"Unsupported engine {engine!r}; choose 'canvas' or 'phaser'")
    written.extend([html_path, js_path])
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold a 2D pixel-art HTML5/JS game.")
    parser.add_argument("--engine", default="canvas", choices=("canvas", "phaser"))
    parser.add_argument("--out", type=Path, default=Path("."))
    parser.add_argument("--title", default="Pixel Quest")
    parser.add_argument("--width", type=int, default=320)
    parser.add_argument("--height", type=int, default=180)
    args = parser.parse_args(argv)

    files = scaffold(args.engine, args.out, args.title, args.width, args.height)
    print(f"Scaffolded {args.engine} pixel-art game ({args.width}x{args.height}):")
    for f in files:
        print(f"  - {f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
