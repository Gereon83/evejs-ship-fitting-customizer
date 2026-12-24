"use strict";

// Real player hull groups for this build. No pods, shuttles or entities.
const groups = new Set(require("./classes.json").map(g => g.groupID));
const keys = ["high", "mid", "low"];
const ids = [14,13,12,102,101];
const modifiers = [1374,1375,1376,1368,1369];
const object = value => value !== null && typeof value === "object" && !Array.isArray(value);
const has = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);

function values(row, path, inherit) {
  if (!object(row)) throw new Error("Expected an object at " + path);
  const result = {};
  for (const [key, n] of Object.entries(row)) {
    if (!keys.includes(key) && !(inherit && key === "rig")) throw new Error("Invalid rack at " + path + "." + key);
    if (inherit && n === inherit) continue;
    if (!Number.isInteger(n) || n < 0 || n > (key === "rig" ? 9 : 24))
      throw new Error("Invalid slot count at " + path + "." + key);
    result[key] = n;
  }
  return result;
}

function compose(ctx, config) {
  if (!object(config) || Object.keys(config).some(k => !["global","classes","ships","archiveModels","visualMounts"].includes(k)))
    throw new Error("Unknown configuration key");
  const {global: base = {}, classes = {}, ships: legacy = {}, archiveModels = false} = config;
  if (has(config,"visualMounts") && typeof config.visualMounts !== "boolean")
    throw new Error("Expected boolean visualMounts");
  const defaults = values(base, "global", "native");
  if (!object(legacy) || !object(classes) || typeof archiveModels !== "boolean")
    throw new Error("Expected classes and ships objects and boolean archiveModels");
  const overrides = new Map();
  for (const [group, row] of Object.entries(classes)) {
    if (!groups.has(Number(group)) || String(Number(group)) !== group)
      throw new Error("Unknown ship class " + group);
    overrides.set(Number(group), values(row, "classes." + group, "global"));
  }
  const pending = new Set(archiveModels ? [] : Object.keys(legacy));
  const ships = {}, rigs = {}, strategic = new Map(), typeEdits = [];
  const types = ctx.itemTypes();
  for (const hull of types) {
    const { typeID, groupID } = hull;
    if (hull.categoryID !== 6 || !hull.published || !groups.has(groupID)) continue;
    const attrs = ctx.typeDogma(typeID)?.attributes;
    if (!attrs || (groupID !== 963 && !ids.slice(0,3).some(id => attrs[id] > 0))) continue;
    const wanted = { ...defaults, ...overrides.get(groupID) };
    const rig = wanted.rig;
    delete wanted.rig;
    // Never apply a per-model exception behind a visible class value.
    // Preserve the original map even when the owner elects to retire it.
    if (pending.delete(String(typeID))) {
      const old = legacy[typeID];
      const conflict = old === null ? Object.keys(wanted).length > 0 :
        Object.entries(values(old, "ships." + typeID)).some(([key,n]) => wanted[key] !== n);
      if (conflict) {
        throw new Error("0.4.0 model conflict: " + hull.name + " (" + typeID + "), class " +
          hull.groupName + " (" + groupID + "). In Configure match the old slots or explicitly " +
          "ignore old model overrides under Upgrade from 0.4.0. No entries were deleted.");
      }
    }
    const rigAttrs = {};
    // Read the unmodified build values on each composition. Never scale a live value.
    if (rig !== undefined && attrs[1137] > 0 && attrs[1154] > 0) {
      const calibration = attrs[1132] * (rig > attrs[1137] ? 3 : 1);
      if (!Number.isSafeInteger(calibration) || calibration <= 0 || attrs[1154] !== attrs[1137])
        throw new Error("Unexpected native rig limits on " + typeID);
      rigs[typeID] = [rig,calibration];
      Object.assign(rigAttrs,{1137:rig,1154:rig,1132:calibration});
    }
    if (!Object.keys(wanted).length) {
      if (rigs[typeID]) typeEdits.push({typeID,dogma:{setAttributes:rigAttrs}});
      continue;
    }
    const high = wanted.high ?? attrs[14] ?? 0;
    const setAttributes = { ...rigAttrs, 102:high, 101:high };
    for (const [i,key] of keys.entries()) {
      if (has(wanted,key)) setAttributes[ids[i]] = wanted[key];
    }
    if (groupID === 963) strategic.set(typeID, setAttributes);
    ships[typeID] = ids.map(id => setAttributes[id] ?? attrs[id] ?? 0);
    typeEdits.push({typeID, dogma:{setAttributes}});
  }
  if (pending.size) throw new Error("Unknown or ineligible ship override: " + [...pending].join(","));
  // Strategic cruisers normally add slots through exclusive subsystems.
  // With inherited highs each contributing subsystem must also add both hardpoint kinds.
  for (const part of types) {
    if (part.categoryID !== 32 || !part.published) continue;
    const dogma = ctx.typeDogma(part.typeID);
    const attrs = dogma?.attributes;
    const parent = strategic.get(attrs?.[1380]);
    if (!parent) continue;
    const setAttributes = {};
    for (const [i,id] of ids.slice(0,3).entries()) {
      if (has(parent,id) && attrs[modifiers[i]]) setAttributes[modifiers[i]] = 0;
    }
    const delta = has(parent,14) ? 0 : (attrs[1374] ?? 0);
    for (const key of [1368,1369]) {
      if ((attrs[key] ?? 0) !== delta) setAttributes[key] = delta;
    }
    const edit = {setAttributes};
    if (delta && !dogma.effects?.includes(3773)) edit.addEffects = [3773];
    if (Object.keys(setAttributes).length || edit.addEffects) typeEdits.push({typeID:part.typeID,dogma:edit});
  }
  const clientData = { ships, rigs };
  if (config.visualMounts === true) clientData.visualMounts = true;
  return { typeEdits, clientData };
}
module.exports = { compose, ids };
