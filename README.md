# EvEJS Ship Fitting Customizer (SFC)

Ship Fitting Customizer is an unofficial community mod for offline EvEJS. It extends configurable fitting capacity, adds a docked per-ship attribute editor, and provides optional visual weapon mounting positions for selected player ships.

**0.9.2-beta — public beta.** This is a beta, not a stable release. Known limitations are listed below. More ship profiles will be added over time.

## Features

- Configurable high, mid and low slots (0–24 each) and turret/launcher hardpoints, globally, per ship class or per individual owned ship while docked.
- Configurable rig slots (0–9 for ships with native rig slots), including individual docked edits. Adding rigs beyond the native limit increases calibration to three times the native value.
- Five-tab **Customize Ship Attributes** editor for base fitting resources, defense, damage resistances, capacitor, navigation, targeting, electronic warfare, cargo, drones and supported fighter attributes. Values are stored per ship, not globally per ship type.
- Changes affecting occupied positions, installed rigs or fitting capacity are rejected when unsafe. No automatic module or rig removal.
- Improved extended fitting simulation and grouped-module shortcuts, plus a corrected capacitor-capacity change that preserves actual energy up to the new capacity.
- Extended fitting UI and combat HUD.
- Optional expanded visual weapon mounting on supported active player ships. This affects presentation, not weapon damage or actual fitting limits.

## Requirements

| Component | Tested version |
|---|---|
| EvEJS Classic, Docker backend | 261223.2 |
| EVE client | 24.02 / build 3724492 |
| [EvEJS Launcher](https://github.com/V0nCleef/evejs-launcher) | Docker installation; manifest minimum 1.0.113 |
| [Reverie Core](https://github.com/reverieblade/reverie-mods/tree/main/reverie-core) | 0.6.3 (required) |
| [Reverie Client Data](https://github.com/reverieblade/reverie-mods/tree/main/reverie-client) | 0.1.4 (required) |

SFC **does not work without both required Reverie mods**. Install and enable them first from the [Reverie releases](https://github.com/reverieblade/reverie-mods/releases). Reverie's Holds and Bays 0.2.5 and Reverie's Data 0.1.1 were present in the tested environment but are not required by SFC. Other builds and mod combinations are not yet qualified.

## Installation

[Download the beta ZIP from Releases](https://github.com/Gereon83/evejs-ship-fitting-customizer/releases/tag/v0.9.2-beta).

1. Close the client, launcher and server and back up your EvEJS installation, configuration, and Docker world data. Use a separate test instance where possible.
2. Install and enable Reverie Core, followed by Reverie Client Data.
3. Open the launcher and add the release ZIP via **Mods** → **Add ZIP**. For an update, replace the existing SFC with the same mod ID `local-ibis-slot-sync` using the launcher’s update workflow. Never enable two SFC copies. Preserve your existing configuration and profiles. The packaged loader is disabled until enabled in the launcher.
4. Review the fitting limits before starting. As in the previous public beta, the supplied global defaults are 24 high, 24 mid, 24 low and 9 rigs (rig-capable hulls); native/class values can be selected in the launcher. To use additional visual mounts, enable **Visual mount limits** in the experimental display settings (off by default).
5. Select **Apply & Recreate Server**, then start the client through the launcher. Enable weapon models in the client's graphics settings.

## New: docked ship editor

After the one-time Apply & Recreate Server and client restart, dock your active owned ship and open Fitting → **Customize Ship Attributes**. The editor displays original, personal and effective values across five tabs.

- Under **Resources & Fitting**, set individual high/mid/low slots (0–24) and rig slots (0–9 where supported). Zero is a valid value. The individual value takes priority over class, global and native values.
- **Apply** saves changes together; **Cancel** discards pending edits. Clear a value or use **Reset Attribute**, then Apply, to restore the current default. **Reset All** clears personal overrides when applied.
- Reductions that would invalidate occupied slots, fitted rigs, offline modules, ammunition or weapon groups are rejected. Turret and launcher hardpoints share the effective high-slot capacity. The existing visual weapon-mount ceilings do not change.
- The editor only applies to your active owned docked ship. The simulation of the current ship uses its personal attributes; generic simulations use defaults. Saved fits do not store ship IDs.
- Capacitor capacity can now be changed while partly charged when docked. Actual energy is preserved up to the new maximum; the fitting window's stability percentage is not the instantaneous charge level.
- Some fighter/squad attributes depend on a compatible optional fighter extension. SFC does not bundle that extension; compatibility with arbitrary third-party versions is not established.

## Updating, disabling and downgrading

Back up the world and SFC data before updates. Personal profiles reside in the Docker data volume under `local-ibis-slot-sync/ship-attributes.json`. Preserve them with the world backup. Before disabling, removing, or reverting to a version before 0.9.0, reset all personal attribute profiles in the docked editor and Apply; resolve incompatible fitted modules and saved fittings first. Before reverting to 0.9.1, clear all individual slot overrides (including zero) and resolve incompatible fittings. The launcher helper is designed to reject unsafe changes; never bypass those checks. If rollback is refused, keep the present version and restore from a verified backup if needed. A direct upgrade/downgrade path from every older release has not been practically qualified.

## Ships with additional visual weapon mounting stations

The following are **visual station ceilings**, including native stations, with compatible modules and sufficient fitting slots. They are not a promise that every possible loadout is visible. The four individually developed profiles are listed separately from the 54 mapped ship types across 21 additional hull profiles. Further ships will follow.

### Individual profiles

| Ship | Native + added | Maximum |
|---|---:|---:|
| Orthrus | 6 + 4 | 10 |
| Rokh | 8 + 8 | 16 |
| Chimera | 6 + 14 | 20 |
| Phoenix | 3 + 21 | 24 |

Orthrus extra mounts are experimental and restricted to uniform 125mm Railgun I or 250mm Railgun I fittings. Phoenix uses only its three native stations for XL weapons. The remaining stations use supported S/M/L modules. Rokh mixed railgun, blaster and launcher mounting has passed the practical v0.8.18 test. The Ibis uses native mount selection, not extra mounting stations.

### Additional hull profiles and variants

| Ships | Maximum visual stations |
|---|---:|
| Apocalypse, Apocalypse Imperial Issue, Apocalypse Navy Issue | 16 |
| Armageddon, Armageddon Imperial Issue, Armageddon Navy Issue, Bhaalgorn, Redeemer | 16 |
| Abaddon | 16 |
| Chemosh, Revelation | 24 |
| Machariel | 16 |
| Raven, Raven Navy Issue, Raven State Issue | 15 |
| Rattlesnake, Scorpion, Scorpion Navy Issue, Widow | 16 |
| Gila, Moa, Eagle, Chameleon | 11 |
| Caracal, Caracal Navy Issue | 7 |
| Blackbird, Falcon, Rook | 10 |
| Dominix, Dominix Navy Issue, Sin | 15 |
| Megathron, Megathron Federate Issue, Megathron Navy Issue, Vindicator | 17 |
| Hyperion | 17 |
| Moros, Vehement, Moros Navy Issue, Hubris | 24 |
| Typhoon, Typhoon Fleet Issue, Panther | 16 |
| Tempest, Tempest Fleet Issue, Tempest Tribal Issue, Vargur | 16 |
| Maelstrom | 16 |
| Naglfar, Naglfar Fleet Issue, Valravn | 24 |
| Barghest | 16 |
| Nestor | 16 |
| Leshak | 13 |

These 54 ship types have mapped visual profiles and static checks. They have not all been tested in-game. Community testing of ships and mixed fittings is particularly welcome. Unlisted ships retain native visual mount behaviour.

## Known issues

- The previous fitting simulation and grouped-shortcut issues have been addressed in the local development series, including automated client simulation tests. Community testing with varied module combinations is welcome; confirm actual fitted behaviour.
- The per-ship fitting-slot changes passed 22 technical criteria and 11 in-game acceptance checks on the stated Classic build. The attribute editor, damage resistances and electronic warfare were technically checked; practical testing of all individual fields and EWAR interactions is still incomplete.
- This beta is intended for offline test worlds. Some reductions, special ship classes, third-party mod combinations and rollback scenarios have constraints. Test on a backup before using valuable ships.
- Some visual profiles and third-party mod combinations still require practical testing. Additional functional modules beyond the visual ceiling do not receive a separate visible model.

## Feedback and contributions

Report reproducible issues through [Issues](https://github.com/Gereon83/evejs-ship-fitting-customizer/issues) and discuss suggestions in [Discussions](https://github.com/Gereon83/evejs-ship-fitting-customizer/discussions). Include ship, fitting, versions, other mods, and steps to reproduce. Remove sensitive information from logs. Do not attach game binaries, proprietary assets, or personal save data.

SFC is a fan-made mod for offline EvEJS. The Reverie framework is developed by [reverieblade](https://github.com/reverieblade/reverie-mods). EVE Online and its game assets belong to CCP Games. This project is not affiliated with or endorsed by CCP Games.

The root Python scripts are the readable source; the release ZIP compacts indentation and removes comments to fit the Reverie login-script size budget. The reproducible package builder verifies Python AST equivalence. Run `python -B tools/package.py` from the source checkout to build a disabled-loader ZIP alongside the repository.

The SFC source code is licensed under the GNU Affero General Public License v3.0 (AGPL-3.0-only). See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md). Third-party software and game assets are not bundled.\n
