"use strict";

const fs = require("node:fs");
const path = require("node:path");

const policy = require("./policy");

function build(ctx) {
  // Core also composes disabled packages to preserve custom item types.
  if (!fs.existsSync(path.join(__dirname, "..", "loader.js"))) return {};

  // Core resolves manifest conflicts before it checks disabled loaders.
  // Check the actual loader state so an installed, disabled probe is harmless.
  const catalog = ctx.require("reverie-core", "lib/catalog.js");
  const mods = catalog.discover(path.resolve(__dirname, "../.."));
  if (mods.some(mod => mod.enabled && mod.id.toLowerCase() === "local-ibis-slot-poc")) {
    throw new Error("Disable Ibis Slot Test before enabling Ibis Slot Sync");
  }

  // Refuse to publish the extra positions when a competing mod owns the flag
  // or a Docker image no longer has every required insertion point.
  const active = mods.filter(mod => mod.enabled);
  const conflicts = ctx.require("reverie-core", "lib/claims.js").check(active).errors;
  const conflict = conflicts.find(message => message.includes(ctx.mod.id) && message.startsWith("flags "));
  if (conflict) throw new Error(conflict);
  const paths = ctx.require("reverie-core", "lib/paths.js");
  if (paths.inContainer) {
    const self = active.find(mod => mod.id === ctx.mod.id);
    if (!self?.reverie?.files?.length) throw new Error("Ibis server edits missing");
    const edits = ctx.require("reverie-core", "lib/edits.js");
    const result = edits.resolveMod(self, paths.repoRoot);
    if (result.errors.length) throw new Error(result.errors.join(", "));
  }

  const config = JSON.parse(fs.readFileSync(path.join(__dirname, "config.json"), "utf8").replace(/^\uFEFF/, ""));
  return policy.compose(ctx, config);
}

module.exports = { build };
