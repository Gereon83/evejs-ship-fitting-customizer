# EvEJS Ship Fitting Customizer (SFC)

Ship Fitting Customizer is an unofficial community mod for offline EvEJS. It extends configurable fitting capacity and adds visual weapon mounting positions to selected player ships.

**0.8.18-beta — public beta.** This is a beta, not a stable release. Known limitations are listed below. More ship profiles will be added over time.

## Features

- Configurable high, mid and low slots (0–24 each) and turret/launcher hardpoints, globally or per ship class.
- Configurable rig slots (0–9 for ships with native rig slots). Adding rigs beyond the native limit increases calibration to three times the native value.
- Extended fitting UI and combat HUD.
- Optional expanded visual weapon mounting on supported active player ships. This affects presentation, not weapon damage or actual fitting limits.

## Requirements

| Component | Tested version |
|---|---|
| EvEJS Classic, Docker backend | 261223.2 |
| EVE client | 24.02 / build 3724492 |
| [EvEJS Launcher](https://github.com/V0nCleef/evejs-launcher) | Docker installation |
| [Reverie Core](https://github.com/reverieblade/reverie-mods/tree/main/reverie-core) | 0.6.3 (required) |
| [Reverie Client Data](https://github.com/reverieblade/reverie-mods/tree/main/reverie-client) | 0.1.4 (required) |

SFC **does not work without both required Reverie mods**. Install and enable them first from the [Reverie releases](https://github.com/reverieblade/reverie-mods/releases). Reverie's Holds and Bays 0.2.5 and Reverie's Data 0.1.1 were present in the tested environment but are not required by SFC. Other builds and mod combinations are not yet qualified.

## Installation

[Download the beta ZIP from Releases](https://github.com/Gereon83/evejs-ship-fitting-customizer/releases/tag/v0.8.18-beta).

1. Back up your stopped EvEJS world and configuration. Use a separate test instance where possible.
2. Install and enable Reverie Core, followed by Reverie Client Data.
3. In the launcher, open **Mods** → **Add ZIP**, select the SFC release ZIP and enable the mod.
4. Configure the fitting limits. To use additional visual mounts, enable **Visual mount limits** in the experimental display settings (off by default).
5. Select **Apply & Recreate Server**, then start the client through the launcher. Enable weapon models in the client's graphics settings.

Install only one SFC version at a time; its historical mod ID is `local-ibis-slot-sync`. Do not install or enable the former Ibis Slot Test alongside it. Users upgrading an existing SFC install should use the appropriate offline upgrade procedure, especially when extended slots contain items. Never reduce fitting limits or remove the mod while extra positions are occupied. Removing rigs can destroy them. A complete world backup is the safe rollback path.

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

- **SFC BUG007 — fitting simulation incomplete.** Preview/simulation results do not yet fully reflect the extended fitting configuration. Verify your actual fitted ship rather than relying on the simulator alone. This remains open in 0.8.18-beta.
- Some visual profiles and third-party mod combinations still require practical testing. Additional functional modules beyond the visual ceiling do not receive a separate visible model.

## Feedback and contributions

Report reproducible issues through [Issues](https://github.com/Gereon83/evejs-ship-fitting-customizer/issues) and discuss suggestions in [Discussions](https://github.com/Gereon83/evejs-ship-fitting-customizer/discussions). Include ship, fitting, versions, other mods, and steps to reproduce. Remove sensitive information from logs. Do not attach game binaries, proprietary assets, or personal save data.

SFC is a fan-made mod for offline EvEJS. The Reverie framework is developed by [reverieblade](https://github.com/reverieblade/reverie-mods). EVE Online and its game assets belong to CCP Games. This project is not affiliated with or endorsed by CCP Games.

The SFC source code is licensed under the GNU Affero General Public License v3.0 (AGPL-3.0-only). See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md). Third-party software and game assets are not bundled.\n