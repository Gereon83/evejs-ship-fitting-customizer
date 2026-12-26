"use strict";

const fs = require("node:fs");
const path = require("node:path");
const groups = new Set(require("../defs/classes.json").map(c => c.groupID));
const key = Symbol.for("local-ibis-slot-sync.attributes");
const dcbKey = Symbol.for("evejs.droneClassBalance.fighterExtension");
const racks = [[14,"High","high"],[13,"Mid","med"],[12,"Low","low"],[1137,"Rig","rig"]];
const fields = [
  ...racks.map(([id,label])=>[id,label+" Slots","",0,"rack"]),
  [11,"Powergrid","MW",0], [48,"CPU","tf",0],
  [263,"Shield","HP",1], [265,"Armor","HP",1], [9,"Hull","HP",1],
  [479,"Shield recharge","s",1,"time"],
  [482,"Capacitor","GJ",2], [55,"Capacitor recharge","s",2,"time"],
  [37,"Velocity","m/s",2], [4,"Mass","kg",2], [70,"Inertia modifier","x",2],
  [600,"Warp speed","AU/s",2,"warp"],
  [76,"Targeting range","km",3,"distance"], [564,"Scan resolution","mm",3],
  [192,"Locked targets","",3,"count"], [552,"Signature radius","m",3],
  [208,"Radar strength","",3,"sensor"], [209,"Ladar strength","",3,"sensor"],
  [210,"Magnetometric strength","",3,"sensor"], [211,"Gravimetric strength","",3,"sensor"],
  [38,"Cargo","m3",4], [283,"Drone bay","m3",4], [1271,"Drone bandwidth","Mbit/s",4],
  [2055,"Fighter bay","m3",4,"fighters"], ["squad","Squadron size","x",4,"squad"]
];
for(const [layer,ids] of [["Shield",[271,274,273,272]],["Armor",[267,270,269,268]],["Hull",[113,110,109,111]]])
  ids.forEach((id,i)=>fields.push([id,layer+" "+["EM","thermal","kinetic","explosive"][i],"%",1,"resist"]));
for(const [id,label] of [[2253,"ECM"],[2112,"Sensor dampening"],["tracking","Tracking disruption (extra)"],
    ["guidance","Guidance disruption (extra)"],[2114,"Target painting"],[2115,"Stasis webifier"],[2045,"Energy warfare"]])
  fields.push([id,label,"%",3,"resist"]);
fields.push([104,"Warp core strength","pts",3,"strength"]);
const allowed = new Map(fields.map(f => [String(f[0]),f]));
const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
const match = (p,s) => p && s?.singleton === 1 && s.categoryID === 6 &&
  p.owner === s.ownerID && p.type === s.typeID && groups.has(s.groupID);
const check = (condition,message) => { if (!condition) throw Error(message); };

function install(api) {
  const load = api.require;
  const file = path.join(api.paths.stateDir,"ship-attributes.json");
  const {writeAtomic} = require(path.join(api.paths.repoRoot,"mods/reverie-core/lib/atomicWrite"));
  let profiles = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file,"utf8")) : {};
  let preview;
  let nativeRigs;
  function rigBasis(type) {
    if(!nativeRigs){
      const {gameStoreDataDir}=require(path.join(api.paths.repoRoot,"mods/reverie-core/lib/paths"));
      const file=path.join(gameStoreDataDir,"shipDogmaAttributes","data.json");
      const types=JSON.parse(fs.readFileSync(file,"utf8")).shipAttributesByTypeID;
      nativeRigs=new Map();
      for(const [key,row] of Object.entries(types)){
        const base=row.attributes;
        if(base?.[1137]>0 && base[1137]===base[1154] && base[1132]>0)
          nativeRigs.set(Number(key),[base[1137],base[1132]]);
      }
    }
    return nativeRigs.get(type);
  }
  function save(next) {
    const bytes = JSON.stringify(next);
    writeAtomic(file,bytes);
    profiles = next;
  }
  function record(ship) {
    const p = preview?.id === ship?.itemID ? preview : profiles[ship?.itemID];
    return match(p,ship) ? p : null;
  }
  // DCB seeds missing capital bays after Dogma. Keep its tube and class
  // limits, and retain the fitted result for explicitly supplied bases.
  function bindFighters() {
    const ext = globalThis[dcbKey];
    if (!ext || ext.sfcBound) return;
    const {apply,squadron,describe} = ext;
    ext.apply = function(base,state,host,meta,id) {
      const values = record(host)?.values;
      if (!values || ![485,4594,30].includes(host.groupID) || id!==host.ownerID)
        return apply.call(this,base,state,host,meta,id);
      const input = {...state.attributes};
      apply.call(this,base,state,host,meta,id);
      for(const k of [283,1271,2055]){
        if(!own(values,k)) continue;
        if(k===2055 && !(state.attributes[2216]>0)) continue;
        const factor = k===2055 ? 1 : state.attributes[k]/200;
        state.attributes[k]=input[k]*factor;
        if(k===283) state.droneCapacity=state.attributes[k];
        if(k===2055) state.fighterCapacity=state.attributes[k];
      }
    };
    ext.squadron = function(native,host,id) {
      const size = record(host)?.values.squad;
      return size && host.ownerID===id && native>0 ? native*size : squadron.call(this,native,host,id);
    };
    ext.describe = function(host,id,snapshot) {
      const data = describe.call(this,host,id,snapshot);
      if (data.length && record(host)?.values.squad) data[4]=record(host).values.squad;
      return data;
    };
    ext.sfcBound = true;
    ext.sfcOriginalSquadron = squadron;
  }
  function bases(ship) {
    const p = record(ship);
    if (!p) return {};
    bindFighters();
    const result = {};
    for(const [k,v] of Object.entries(p.values)) if(allowed.has(k) && /^\d+$/.test(k)) result[k]=v;
    if(own(result,1137)){
      const native=rigBasis(ship.typeID);
      if(native){
        result[1154]=result[1137];
        result[1132]=native[1]*(result[1137]>native[0]?3:1);
      } else delete result[1137];
    }
    if(own(result,14)) result[101]=result[102]=result[14];
    return result;
  }
  function slots(type,id) {
    const p=preview?.id===id?preview:profiles[id];
    if(!p || p.type!==type || !racks.some(([k])=>own(p.values,k))) return null;
    const item=load("services/inventory/itemStore").findItemById(id);
    if(!match(p,item)) return null;
    const data=bases(item);
    return Object.fromEntries([12,13,14,101,102,1137,1154,1132].filter(k=>own(data,k)).map(k=>[k,data[k]]));
  }
  function committed(originals,rows,removed) {
    let next;
    for(const k of originals.keys()){
      if(!profiles[k]) continue;
      if(removed.has(k) || !match(profiles[k],rows.get(k))){
        next ||= {...profiles};
        delete next[k];
      }
    }
    if(next){
      try { save(next); }
      catch(err){ profiles=next; api.log.error("Ship profile cleanup failed: "+err.message); }
    }
  }
  function authenticate(session,id) {
    const loc=load("services/structure/structureLocation"), owner=Number(session?.characterID);
    const ship=owner>0 && load("services/character/characterState").getActiveShipRecord(owner);
    check(ship && Number.isSafeInteger(id) && id===ship.itemID && ship.ownerID===owner &&
      ship.categoryID===6 && ship.singleton===1 && groups.has(ship.groupID) &&
      !session._space && !session._transitionState && loc.isDockedSession(session) &&
      ship.locationID===Number(loc.getDockedLocationID(session)) &&
      load("services/chat/sessionRegistry").isRegisteredSession(session),
      "Select your own active ship while docked.");
    return ship;
  }
  function validate(current,next,ship,changes) {
    const store=load("services/inventory/itemStore");
    const contents=store.listContainerItems(null,ship.itemID,null);
    if(racks.some(([k])=>changes.has(String(k)))){
      const fit=load("services/fitting/liveFittingState");
      const occupied=new Set(contents.map(i=>i.flagID));
      const blocked=[];
      for(const [id,label,family] of racks){
        const flags=fit.SLOT_FAMILY_FLAGS[family];
        const count=Number(next.attributes[id]??0);
        flags.forEach((flag,i)=>{
          if(i>=count && occupied.has(flag)) blocked.push(label+" "+(i+1));
        });
      }
      for(const [kind,max] of [["turret",next.baseTurretSlots],["launcher",next.baseLauncherSlots]]){
        if(fit.getFittedEffectSlotsUsed(contents,kind+"Fitted")>max){
          const positions=fit.SLOT_FAMILY_FLAGS.high.flatMap((flag,i)=>
            contents.some(m=>m.flagID===flag && fit.getFittedEffectSlotsUsed([m],kind+"Fitted"))?[i+1]:[]);
          blocked.push(kind+" hardpoints (High "+positions.join(", ")+")");
        }
      }
      if(changes.has("1137")){
        const positions=[],flags=fit.SLOT_FAMILY_FLAGS.rig;
        let used=0;
        for(const item of contents){
          const i=flags.indexOf(item.flagID);
          if(i<0) continue;
          positions.push(i+1);
          used+=Number(fit.getTypeAttributeValue(item.typeID,"upgradeCost")??0);
        }
        used=Math.max(used,next.upgradeLoad);
        if(!Number.isFinite(used)||used>next.upgradeCapacity)
          blocked.push("Rig "+positions.join(", ")+" (Calibration "+used+"/"+next.upgradeCapacity+")");
      }
      check(!blocked.length,"Occupied positions: "+blocked.join(", ")+". Unfit first.");
    }
    for(const [output,used] of [["cpuOutput","cpuLoad"],["powerOutput","powerLoad"]])
      check(next[output]>=current[output] || next[output]>=next[used],"Insufficient "+output+" for fitted modules.");
    for(const [flag,capacity] of [[5,"cargoCapacity"],[87,"droneCapacity"],[158,"fighterCapacity"]]){
      if(next[capacity]>=current[capacity]) continue;
      const used=contents.filter(r=>r.flagID===flag).reduce((n,r)=>
        n+(flag===158?load("services/fighter/fighterRuntime").getFighterInventoryVolume(r):
          store.getInventoryItemUnitVolume(r)*(r.singleton?1:Number(r.stacksize??r.quantity))),0);
      check(used<=next[capacity]+1e-7,"Unload "+capacity+" before reducing it.");
    }
    if(changes.has("squad") || next.fighterCapacity<current.fighterCapacity)
      check(!contents.some(i=>i.flagID>=159 && i.flagID<=163),"Unload fighter tubes first.");
    const c=ship.conditionState||{};
    if(next.structureHP!==current.structureHP) check(!c.damage,"Repair hull damage first.");
    if(next.armorHP!==current.armorHP) check(!c.armorDamage,"Repair armor damage first.");
    if(next.shieldCapacity!==current.shieldCapacity) check((c.shieldCharge??1)>=1,"Wait for full shields first.");
  }

  // Settle elapsed dock time once with the OLD effective curve. The store
  // holds a ratio, while Dogma attribute 18 is an absolute amount in GJ.
  function commitProfile(next,ship,current,candidate,store) {
    const capacity=current.capacitorCapacity, limit=candidate.capacitorCapacity;
    const rate=current.capacitorRechargeRate;
    if(capacity===limit && rate===candidate.capacitorRechargeRate){
      save(next);
      return null;
    }
    const saved=ship.conditionState?.charge;
    check([capacity,limit,rate,candidate.capacitorRechargeRate].every(n=>Number.isFinite(n)&&n>0)
      && Number.isFinite(saved) && saved>=0 && saved<=1,"Invalid capacitor state.");
    const now=Date.now();
    const ratio=ship.dockedCapacitorStartedAtMs
      ? load("space/runtime/entityCapacitor").getDockedShipCapacitorRatio(ship,capacity,rate,now)
      : saved;
    const energy=capacity*ratio;
    const charge=capacity===limit?ratio:Math.min(energy,limit)/limit;
    check(Number.isFinite(charge)&&charge>=0&&charge<=1,"Invalid capacitor charge.");
    const started=charge<1?now:null;
    if(charge===saved && started===(ship.dockedCapacitorStartedAtMs??null)){
      save(next);
    } else {
      function writeCharge(value,time) {
        const result=store.updateShipItem(ship.itemID,row=>({
          ...row,conditionState:{...row.conditionState,charge:value},dockedCapacitorStartedAtMs:time
        }));
        check(result.success,"Could not save capacitor charge.");
      }
      // The item store and the atomic profile file are distinct. Keep the
      // lower capacity during the intermediate step and undo on write failure.
      if(limit>capacity){
        writeCharge(charge,started);
        try { save(next); }
        catch(error){ writeCharge(saved,ship.dockedCapacitorStartedAtMs??null); throw error; }
      } else {
        const previous=profiles;
        save(next);
        try { writeCharge(charge,started); }
        catch(error){ save(previous); throw error; }
      }
    }
    return {energy,charge,limit};
  }
  function execute(session,args) {
    const [id,payload]=args;
    const raw=Buffer.isBuffer(payload)?payload.toString("utf8"):payload;
    const ship=authenticate(session,Number(id)), owner=ship.ownerID;
    const fit=load("services/fitting/liveFittingState");
    const gm=load("services/dogma/gmDogmaOverrides");
    check(!Object.keys(gm.getAttributeOverrides(ship)).length,"Clear temporary staff overrides first.");
    const store=load("services/inventory/itemStore");
    const actual=store.findItemById(ship.itemID);
    check(actual && actual.locationID===ship.locationID && actual.ownerID===owner &&
      actual.typeID===ship.typeID && actual.singleton===1,"Ship changed. Reopen the editor.");
    bindFighters();
    const ext=globalThis[dcbKey];
    const previous=record(ship)?.values||{};
    const values={...previous};
    let state=fit.buildShipResourceState(owner,ship);
    const orig=globalThis[key].original(ship,fit);
    const defaults=fit.getShipSlotCounts(ship.typeID,state.fittedItems);
    const capital=[485,4594,30].includes(ship.groupID) && ext;
    const warpBase=Number(orig[1281])||1;
    const defs=fields.filter(([id,,, ,kind])=>
      (id!==1137 || !!rigBasis(ship.typeID)) &&
      (kind!=="sensor" || orig[id]>0) &&
      (!["fighters","squad"].includes(kind) || state.attributes[2216]>0) &&
      (kind!=="squad" || !!ext?.sfcOriginalSquadron));
    function scale(kind) {
      return kind==="strength"?-1:kind==="time"||kind==="distance"?1000:kind==="warp"?1/warpBase:1;
    }
    function show(v,kind) {
      return Number((kind==="resist"?100*(1-v):v/scale(kind)).toFixed(8));
    }
    const original=(k,kind)=>{
      if(kind==="rack")return defaults[racks.find(r=>r[0]===k)[2]];
      if(k==="tracking" || k==="guidance")return 1;
      if(k==="squad")return ext.sfcOriginalSquadron(1,ship,owner);
      if(capital && (k===283 || k===1271))return 200;
      if(capital && k===2055)return globalThis[key].defaultFighter(ship,fit);
      return Number(orig[k]??fit.getDogmaAttributeDefaultValue(k)??0);
    };
    if(raw!==undefined && raw!==null && raw!==""){
      check(typeof raw==="string" && raw.length<=8192,"Invalid request.");
      const patch=JSON.parse(raw);
      check(patch && typeof patch==="object" && !Array.isArray(patch),"Invalid fields.");
      if(patch.resetAll===true && Object.keys(patch).length===1){
        delete patch.resetAll;
        for(const k of Object.keys(previous))patch[k]=null;
      }
      const changes=new Set(Object.keys(patch));
      for(const k of changes){
        // A class option may have been disabled since the last edit.
        const def=patch[k]===null && own(previous,k)?allowed.get(k):defs.find(f=>String(f[0])===k);
        check(def,"Unsupported attribute.");
        const v=patch[k],kind=def[4];
        if(v===null){ delete values[k]; continue; }
        if(kind==="rack"){
          const max=k==="1137"?9:24;
          check(Number.isInteger(v)&&v>=0&&v<=max,def[1]+" must be an integer from 0 to "+max+".");
          values[k]=v;
          continue;
        }
        if(kind==="strength"){
          check(Number.isInteger(v)&&v>=0&&v<=255,"Warp core strength must be 0 to 255 points.");
          values[k]=-v;
          continue;
        }
        if(kind==="resist"){
          check(Number.isFinite(v)&&v>=0&&v<=100,"Resistance must be 0 to 100 percent.");
          values[k]=(100-v)/100;
          continue;
        }
        const n=v*scale(kind);
        check(Number.isFinite(v)&&n>=0.000001&&n<=1e12 &&
          (!["squad","count"].includes(kind) || (Number.isInteger(v)&&v<=(kind==="squad"?10:255))),
          "Invalid "+def[1]+" value.");
        values[k]=n;
      }
      const profile={id:ship.itemID,owner,type:ship.typeID,values};
      let candidate;
      try { preview=profile; candidate=fit.buildShipResourceState(owner,ship); }
      finally { preview=null; }
      validate(state,candidate,ship,changes);
      const runtime=load("_secondary/fitting/fittingRuntime");
      runtime.getShipFittingSnapshot(owner,ship);
      const next={...profiles};
      if(Object.keys(values).length)next[ship.itemID]=profile;
      else delete next[ship.itemID];
      const capacitor=commitProfile(next,actual,state,candidate,store);
      load("services/character/dogmaInvalidationVersion").bumpDogmaInvalidationVersion();
      load("services/character/locationDogmaVersion").noteLocationDogmaChanged(ship.itemID);
      load("services/character/characterState").syncShipFittingStateForSession(session,ship.itemID,{emitInventorySync:false});
      if(capacitor){
        // A fitting delta (482/55) does not carry the new charge (18).
        const updated=store.findItemById(ship.itemID);
        const when=Date.now();
        const ratio=updated.dockedCapacitorStartedAtMs
          ? load("space/runtime/entityCapacitor").getDockedShipCapacitorRatio(
              updated,capacitor.limit,candidate.capacitorRechargeRate,when)
          : capacitor.charge;
        load("space/runtime/attributeChangeNotification").notifyCapacitorChangeToSession(
          session,{itemID:ship.itemID,capacitorCapacity:capacitor.limit,capacitorChargeRatio:ratio},
          when,capacitor.energy);
      }
      state=fit.buildShipResourceState(owner,ship);
    }
    const rows=defs.map(([k,label,unit,tab,kind])=>{
      const base=original(k,kind);
      if(k==="tracking" || k==="guidance"){
        const effective=(state.attributes[2113]??1)*(values[k]??1);
        return [k,label,unit,tab,0,own(values,k)?show(values[k],kind):null,show(effective,kind)];
      }
      if(kind==="warp"){
        const speed=load("space/runtime/passiveDerivedState").resolveModifiedWarpSpeedAU(state);
        return [k,label,unit,tab,show(base,kind),own(values,k)?show(values[k],kind):null,speed];
      }
      const effective=k==="squad"?ext.squadron(1,ship,owner):state.attributes[k]??base;
      return [k,label,unit,tab,show(base,kind),own(values,k)?show(values[k],kind):null,show(effective,kind)];
    });
    const overrides=bases(ship);
    // Send actual bases for resets as well. Remaining hardpoints and rig load
    // are calculated by Dogma and must never become the new base.
    const slotBases=Object.fromEntries([14,13,12,102,101,1137,1154,1132]
      .map(k=>[k,overrides[k]??orig[k]??0]));
    return {id:ship.itemID,type:ship.typeID,rows,bases:overrides,slotBases,
      hidden:Object.keys(values).filter(k=>!rows.some(r=>String(r[0])===k))};
  }
  globalThis[key]={bases,slots,rigBasis,committed,
    eligible(type){
      const hull=load("services/inventory/itemTypeRegistry").resolveItemByTypeID(type);
      return hull?.categoryID===6 && groups.has(hull.groupID);
    },
    weapon(entity,guidance){
      const p=profiles[entity?.itemID];
      if(!p || entity.kind!=="ship" || entity.ownerID!==p.owner || entity.typeID!==p.type) return 1;
      return p.values[guidance?"guidance":"tracking"]??1;
    },
    original(ship,fit){return {...fit.getTypeDogmaAttributes(ship.typeID),...fit.sfcOriginal(ship)};},
    defaultFighter(ship,fit){
      try {preview={id:ship.itemID,owner:ship.ownerID,type:ship.typeID,values:{}};
        return fit.buildShipResourceState(ship.ownerID,ship).fighterCapacity;
      } finally {preview=null;}
    },
    call(session,args){
      try {return JSON.stringify(execute(session,args));}
      catch(e){return JSON.stringify({error:e.message});}
    }};
}
module.exports={install};
