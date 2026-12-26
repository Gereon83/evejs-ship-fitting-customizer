"use strict";

const path = require("node:path");
const { ids } = require("../defs/policy");
const { racks, rig } = require("../defs/slots.json");
const manifest = require("../evejs-launcher.mod.json");
const SHIPS = "shipDogmaAttributes";

// Never start a new GameStore owner by loading game modules in a worker.
function loaded(api, relativePath) {
  const entry = require.cache[path.join(api.paths.srcRoot, relativePath)];
  return entry?.loaded ? entry.exports : null;
}

const rigFlags = [...rig.native,rig.extra];
const families = new Map(rigFlags.map(f=>[f,"rig"]));
for (const {family,native,claims} of racks) {
  for (let i=0; i<8; i++) families.set(native+i, family);
  for (const block of claims) {
    const [lo, hi] = Array.isArray(block) ? block : [block,block];
    for (let f=lo; f<=hi; f++) families.set(f, family);
  }
}

// Never move or delete inventory during a settings change. Reject entry before
// the pilot session is initialised, including when a hull loses its override.
function blocked(ownerID, inventory, fit, registry) {
  const items = inventory.listItemsMatching(m => m.ownerID === ownerID && families.has(m.flagID));
  const ships = new Map();
  for (const module of items) {
    const id = module.locationID;
    if (!ships.has(id)) {
      const ship = inventory.findItemById(id);
      const type = ship && registry.resolveItemByTypeID(ship.typeID);
      ships.set(id, type?.categoryID === 6 ? {ship, fitted: fit.listFittedItems(ownerID,id)} : null);
    }
    const entry = ships.get(id);
    if (!entry) continue;
    const family = families.get(module.flagID);
    if (family === "rig" && entry.load === undefined) {
      entry.load = entry.fitted.filter(m=>rigFlags.includes(m.flagID)).reduce((n,m)=>
        n + Number(fit.getTypeAttributeValue(m.typeID,"upgradeCost") ?? 0),0);
      const capacity = Number(globalThis[Symbol.for("local-ibis-slot-sync.attributes")]?.slots(entry.ship.typeID,id)?.[1132]
        ?? fit.getShipBaseAttributeValue(entry.ship.typeID,"upgradeCapacity"));
      if (!Number.isFinite(entry.load) || !Number.isFinite(capacity) || entry.load > capacity)
        return "Ship " + id + " exceeds calibration (" + entry.load + "/" + capacity +
          "). Restore previous rig settings. No rigs removed.";
    }
    const available = fit.getSlotFlagsForFamily(family,entry.ship.typeID,entry.fitted,id);
    if (!available.includes(module.flagID)) {
      // The ordered rack includes native slots and non-contiguous claims (e.g. High 9).
      const rack = [...families.keys()].filter(flag => families.get(flag) === family);
      const label = {high:"High", med:"Mid", low:"Low", rig:"Rig"}[family];
      return "Ship " + id + " (type " + entry.ship.typeID + ") has occupied flag " + module.flagID +
        " (" + label + " " + (rack.indexOf(module.flagID) + 1) + ", available: " + available.length +
        "). Restore previous slot settings, then unfit before reducing slots.";
    }
  }
  return null;
}

function invalidSavedSlot(fitting, flag, type, quantity, fit) {
  if (!families.has(flag)) return false;
  const state = globalThis[Symbol.for("reverie.core")]?.typeLayer?.read();
  const data = state?.active && state.layer.clientData?.[manifest.id];
  const family = families.get(flag);
  const configured = data?.[family === "rig" ? "rigs" : "ships"]?.[fitting.shipTypeID];
  // Templates have a type but no inventory identity. Check the physical
  // envelope here. The concrete target is validated again by live fitting.
  const profiles = globalThis[Symbol.for("local-ibis-slot-sync.attributes")];
  const personal = profiles?.eligible(fitting.shipTypeID);
  if (!personal && !configured) return family === "rig" ? rigFlags.indexOf(flag) >= 3 : flag > 34;
  if (family === "rig") {
    const basis = personal && profiles.rigBasis(fitting.shipTypeID);
    if (personal && !basis) return true;
    const rows = fitting.fitData.filter(row => rigFlags.includes(row[1]));
    const size = fit.getShipBaseAttributeValue(fitting.shipTypeID,"rigSize");
    if (rows.some(([typeID])=>fit.getTypeAttributeValue(typeID,"rigSize") !== size)) return true;
    const load = rows.reduce((n,[typeID])=>n + Number(fit.getTypeAttributeValue(typeID,"upgradeCost") ?? 0),0);
    if (!Number.isFinite(load) || load > (personal ? basis[1]*3 : configured[1])) return true;
  }
  if (quantity !== 1 || fit.getRequiredSlotFamily(type) !== family) return true;
  if (fitting.fitData.filter(row => row[1] === flag).length !== 1) return true;
  if (personal) return false;
  const parts = fitting.fitData.filter(row => row[1] >= 125 && row[1] <= 128)
    .map(([typeID,flagID]) => ({typeID,flagID,categoryID:32}));
  return !fit.getSlotFlagsForFamily(family,fitting.shipTypeID,parts).includes(flag);
}

// The inventory row and the charge tuple are different client identities.
// Retire only a moved high-slot charge for which the source is now empty.
function notifyUnfit(session, owner, changes, helper) {
  if (!owner || !Array.isArray(changes) || typeof session?.sendNotification !== "function") return;
  const emitted = new Set();
  for (const change of changes) {
    const old = change?.previousData || change?.previousState;
    const item = change?.item;
    if (old?.categoryID !== 8 || old.ownerID !== owner || families.get(old.flagID) !== "high" ||
        !item || item.itemID !== old.itemID ||
        (item.flagID === old.flagID && item.locationID === old.locationID)) continue;
    const {locationID:ship, flagID:flag, typeID} = old;
    const quantity = Number(old.stacksize ?? old.quantity);
    const key = ship + ":" + flag;
    if (!ship || !typeID || !(quantity > 0) || emitted.has(key)) continue;
    const dogma = helper();
    const next = dogma._captureChargeStateSnapshot(owner,ship,flag);
    if (next.typeID || next.quantity) continue;
    dogma._notifyChargeQuantityTransition(session,owner,ship,flag,{typeID,quantity},next);
    emitted.add(key);
  }
}

function patches(api) {
  if(api.paths?.stateDir) require("./attributes").install(api);
  let notifier;
  globalThis[Symbol.for("local-ibis-slot-sync.unfit")] = (session,owner,changes) =>
    notifyUnfit(session,owner,changes,() => {
      if (!notifier) {
        const Dogma = require(path.join(api.paths.srcRoot, "services/dogma/dogmaService"));
        notifier = new Dogma();
      }
      return notifier;
    });
  const key = Symbol.for("local-ibis-slot-sync.guard");
  globalThis[key] = blocked;
  globalThis[Symbol.for("local-ibis-slot-sync.saved")] = invalidSavedSlot;
  api.hooks.on("data.staticTable", (payload, { tableName }) => {
    if (tableName !== SHIPS) return;
    const state = globalThis[Symbol.for("reverie.core")]?.typeLayer?.read();
    if (!state?.active || process.env.REVERIE_TYPE_LAYER === "server") return;
    const layer = state.layer;
    if (!layer.mods.some(mod => mod.id === manifest.id && mod.version === manifest.version)) return;
    const ships = { ...payload.shipAttributesByTypeID };
    const plan = layer.clientData?.[manifest.id]?.ships;
    if (!plan) return;
    const edits = new Map(layer.typeEdits.map(e => [e.typeID,e.dogma]));
    const rigs = layer.clientData[manifest.id].rigs || {};
    for (const type of new Set([...Object.keys(plan), ...Object.keys(rigs)])) {
      const fields = plan[type] ? ids.slice() : [];
      const counts = plan[type] ? plan[type].slice() : [];
      if (rigs[type]) {
        const [n,capacity] = rigs[type];
        fields.push(1137,1154,1132);
        counts.push(n,n,capacity);
      }
      const edit = edits.get(Number(type));
      const attrs = { ...ships[type]?.attributes };
      for (const [i,id] of fields.entries()) {
        const value = edit?.setAttributes?.[id] ?? attrs[id] ?? 0;
        if (!ships[type] || value !== counts[i] || edit?.removeAttributes?.includes(id)) {
          api.log.error("Conflicting ship rack edit for " + type);
          return;
        }
        if (edit?.setAttributes?.[id] !== undefined) attrs[id] = value;
      }
      ships[type] = { ...ships[type], attributes: attrs };
    }
    return { ...payload, shipAttributesByTypeID: ships };
  });

  // Client Data can supply its ledger after the first Docker boot. Core 0.6.3
  // clears typeDogma then, but not the previously cached ship table.
  api.patch("services/_shared/referenceData", "clearReferenceCache", {
    prefix(_ctx, args) {
      const tables = args[0] === "typeDogma" ? [args[0]] : args[0];
      if (Array.isArray(tables) && tables.includes("typeDogma") && !tables.includes(SHIPS)) {
        args[0] = [...tables, SHIPS];
      }
    },
    postfix(_ctx, _result, [tables]) {
      if (tables && !(Array.isArray(tables) && tables.includes("typeDogma"))) return;
      // A graph built before ledger delivery still holds the original type
      // table. Drop it and make cached per-ship snapshots rebuild on next use.
      loaded(api, "services/dogma/evaluator/staticData.js")?.clearRuntimeDogmaStaticData();
      loaded(api, "services/character/dogmaInvalidationVersion.js")?.bumpDogmaInvalidationVersion();
    },
  });
}

module.exports = { patches, blocked, invalidSavedSlot, notifyUnfit };
