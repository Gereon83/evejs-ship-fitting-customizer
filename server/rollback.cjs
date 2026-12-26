"use strict";

// Launcher 1.0.113 stops the selected Docker project before these actions.
// Inspect its persistent store without starting GameStore or loading any mods.
const fs = require("node:fs");
const path = require("node:path");
const { DatabaseSync } = require("node:sqlite");
const { rig } = require("../defs/slots.json");

function check(root) {
  const profiles = path.join(root,"..","local-ibis-slot-sync","ship-attributes.json");
  if (fs.existsSync(profiles) && Object.keys(JSON.parse(fs.readFileSync(profiles,"utf8"))).length)
    return "Reset all custom ship attributes first.";
  const dbFile = path.join(root,"gamestore.sqlite");
  if (!fs.existsSync(dbFile)) throw new Error("GameStore not found");
  const db = new DatabaseSync(dbFile,{readOnly:true});
  try {
    const flags = [...rig.native,rig.extra].join(",");
    const rows = db.prepare(`SELECT 'Ship ' || s.item_id label, s.type_id hull, r.type_id rig, r.flag_id flag
      FROM inventory_items r JOIN inventory_items s ON s.item_id=r.location_id
      WHERE (s.category_id=6 OR s.category_id IS NULL) AND r.flag_id IN (${flags})
      UNION ALL
      SELECT 'Saved fitting ' || s.row_id, s.ship_type_id, r.type_id, r.flag_id
      FROM saved_fitting_entries r JOIN saved_fitting_records s ON s.row_id=r.parent_id
      WHERE r.flag_id IN (${flags})`).all();
    if (rows.length) {
      const read = name => JSON.parse(fs.readFileSync(path.join(root,"data",name,"data.json"),"utf8"));
      const ships = read("shipDogmaAttributes").shipAttributesByTypeID;
      const dogma = read("typeDogma").typesByTypeID;
      const loads = new Map();
      for (const {label,hull,rig:moduleID,flag} of rows) {
        const attrs = ships[hull].attributes;
        const cost = dogma[moduleID].attributes[1153];
        const load = (loads.get(label) || 0) + cost;
        if (!(rig.native.slice(0,attrs[1137] || 0).includes(flag) && Number.isFinite(load) && load <= attrs[1132]))
          return label + " exceeds native rig slots or calibration. Keep the mod enabled. Check fittings and backup before removing rigs.";
        loads.set(label,load);
      }
    }
    return null;
  } finally {
    db.close();
  }
}

function reply(request) {
  let error;
  try {
    if (!["prepare_disable","prepare_remove"].includes(request.action) ||
        request.runtime.backend!=="docker" || request.mod.id!=="local-ibis-slot-sync")
      throw new Error("Invalid action");
    error = check(path.join(request.runtime.dataRoot,"gameStore"));
  } catch {
    error = "Cannot verify native rig limits in the selected GameStore. Keep the mod enabled and check the offline backup.";
  }
  return {protocol:request.protocol,requestId:request.requestId,success:!error,
    state:error?"blocked":"ready",message:error || "Rig rollback check passed.",restartRequired:[]};
}

if (require.main===module) {
  const result=reply(JSON.parse(fs.readFileSync(0,"utf8")));
  console.log("EVEJS_MOD_HELPER_RESULT="+JSON.stringify(result));
}
module.exports={check,reply};
