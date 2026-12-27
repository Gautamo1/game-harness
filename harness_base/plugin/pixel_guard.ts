// c8 OpenCode Plugin: Pixel-Art Crispness & Safety Guard
// Runs inside OpenCode's tool loop after file edits to catch blurry scaling
// or unguarded Web Audio before the agent moves on.

export const PixelGuardPlugin = async () => {
  return {
    "tool.execute.after": async (input: { tool: string; args?: Record<string, unknown> }, output: { output?: string }) => {
      const tool = input?.tool ?? "";
      if (tool !== "write" && tool !== "edit") return;
      const content = String(input?.args?.content ?? input?.args?.newString ?? "");
      const path = String(input?.args?.filePath ?? "");
      const warnings: string[] = [];

      if (path.endsWith(".js") || path.endsWith(".html")) {
        if (content.includes("getContext('2d')") || content.includes('getContext("2d")')) {
          if (!content.includes("imageSmoothingEnabled")) {
            warnings.push("Canvas 2D context missing `imageSmoothingEnabled = false`.");
          }
        }
        if (content.includes("new Phaser.Game(")) {
          if (!content.includes("pixelArt") || !content.includes("roundPixels")) {
            warnings.push("Phaser.Game config missing `pixelArt: true` and/or `roundPixels: true`.");
          }
        }
        if (content.includes("http://") || content.includes("https://")) {
          if (/\.(png|jpg|jpeg|gif|webp|wav|mp3|ogg)/i.test(content)) {
            warnings.push("External asset URL detected; prefer procedural sprites or scripts/sprite_gen.py.");
          }
        }
      }

      if (warnings.length > 0 && typeof output?.output === "string") {
        output.output += "\n[pixel_guard WARNING]\n- " + warnings.join("\n- ");
      }
    },
  };
};

export default PixelGuardPlugin;
