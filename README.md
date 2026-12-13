> Compatibility build **2.7.5** targets **Endstone 0.11.17 / BDS 1.26.70.3**, protocol **2259**. Use the matching **BlockData 0.6.11**, **Enchantment 1.1.9** and **WorldChunks 0.3.6** bundles where applicable. API level remains **0.11**. Preserve configuration and player data; historical validation below refers to its original builds.

<!-- endstone-professional-header:start -->
<p align="center">
  <img src="docs/assets/banner.svg" width="100%" alt="Endstone Daily Login &mdash; Daily login rewards plugin for Endstone Minecraft Bedrock servers">
</p>

<p align="center">
  <a href="https://github.com/TheNINJALLO/endstone-daily-login/actions/workflows/wheel-release.yml"><img alt="Build" src="https://img.shields.io/github/actions/workflow/status/TheNINJALLO/endstone-daily-login/wheel-release.yml?branch=main&amp;style=for-the-badge&amp;logo=githubactions&amp;logoColor=white&amp;label=Build"></a>
  <a href="https://github.com/TheNINJALLO/endstone-daily-login/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/TheNINJALLO/endstone-daily-login?display_name=tag&amp;style=for-the-badge&amp;label=Release"></a>
</p>

<p align="center">
  <img alt="Endstone 0.11.17" src="https://img.shields.io/badge/Endstone-0.11.17-52b7a8?style=flat-square">
  <img alt="API 0.11" src="https://img.shields.io/badge/API-0.11-63b8ff?style=flat-square">
  <img alt="BDS 1.26.65.1" src="https://img.shields.io/badge/BDS-1.26.65.1-8b7dff?style=flat-square">
  <img alt="Python >=3.11" src="https://img.shields.io/badge/Python-%3E=3.11-3776AB?style=flat-square&amp;logo=python&amp;logoColor=white">
</p>

<p align="center">
  <strong>Daily login rewards plugin for Endstone Minecraft Bedrock servers.</strong>
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> &bull;
  <a href="#how-to-use">How to use</a> &bull;
  <a href="#commands-and-permissions">Commands</a> &bull;
  <a href="#install">Install</a> &bull;
  <a href="https://github.com/TheNINJALLO/endstone-daily-login/releases">Releases</a>
</p>

## Overview

Daily login rewards plugin for Endstone Minecraft Bedrock servers. This release is aligned with Endstone 0.11.14 and Minecraft Bedrock Dedicated Server 1.26.52.3, and is distributed as a Python wheel for direct installation in an Endstone server.

## What it does

- Tracks consecutive logins and grants configurable daily rewards.
- Supports in-game administration, entity interaction, and an optional web dashboard.
- Stores reward and claim state persistently so players cannot claim the same day twice.

## How to use

1. Start once, then configure the reward calendar and optional interaction entity in the plugin data folder or admin form.
2. Set `ENDSTONE_DAILY_LOGIN_WEB_PASSWORD` before enabling the web dashboard; leave the dashboard disabled when it is not needed.
3. Operators open `/dailylogin` (aliases `/dl` and `/dailyreward`) to administer rewards; normal claims occur through the configured login/interaction flow.

## Commands and permissions

| Command / usage | What it does | Access |
|---|---|---|
| `/dailylogin`<br><sub>Aliases: `/dl`, `/dailyreward`</sub> | Open daily login admin panel | `dailylogin.admin` |

## Compatibility

| Component | Supported version |
|---|---|
| Endstone | `0.11.14` |
| Endstone API | `0.11` |
| Bedrock Dedicated Server | `1.26.52.3` |
| Python | `>=3.11` |
| Plugin release | `v2.7.3` |

## Install

Download the wheel from the matching GitHub release:

```bash
gh release download v2.7.3 --repo TheNINJALLO/endstone-daily-login --pattern "*.whl"
```

Copy the downloaded wheel into the server's `plugins/` directory, remove any older wheel for the same plugin, and restart Endstone.

> [!IMPORTANT]
> Use Endstone `0.11.14` with BDS `1.26.52.3`. Back up worlds and plugin data before upgrading a production server.

## Configuration and secrets

Runtime databases, logs, local `.env` files, server directories, and root `config.toml` files are excluded from source releases. When an example configuration is provided, copy it locally and keep live tokens, passwords, webhook URLs, and server identifiers out of Git.

## Release automation

Every `v*` tag runs [the wheel release workflow](.github/workflows/wheel-release.yml), builds the package in a clean GitHub runner, stores the wheel as a workflow artifact, and attaches it to the matching GitHub release.
<!-- endstone-professional-header:end -->

---

## Project guide

A daily login rewards plugin for Minecraft Bedrock Edition servers running Endstone.

Originally ported from the JavaScript Daily Login 2.7 by LEEFY.

## Features

- **Daily Login Rewards**: Players receive rewards for logging in daily
- **Streak Tracking**: Tracks consecutive login days with streak bonuses
- **Multiple Reward Types**:
  - Money (via scoreboard objectives)
  - Items (with enchantment support)
  - Structures (spawned at player location)
- **Entity Interaction**: Configure NPCs/entities with tags to open the claim menu
- **Web Dashboard**: Configure rewards and view player stats via web UI (port 25689)
- **Admin Panel**: In-game configuration via compass item

## Installation

1. Build the wheel:
   ```bash
   py -3.11 -m build
   ```
2. Copy the `.whl` file from `dist/` to your Endstone server's `plugins/` folder
3. Restart the server

## Configuration

### In-Game
- Hold a **compass** and right-click to open the admin panel (requires OP)
- Hold a **stick** and right-click to open the claim menu (configurable)

### Entity Interaction
To set up an NPC that opens the claim menu:
1. Spawn any entity (e.g., armor stand, villager)
2. Add the tag: `/tag @e[type=armor_stand,c=1] add daily_login`
3. Configure the interaction type in admin panel:
   - **Hit**: Open menu when player punches the entity
   - **Interact**: Open menu when player right-clicks the entity
   - **Both**: Either action works

### Web Dashboard
Set a unique dashboard password before starting Endstone, then access the web UI at `http://your-server-ip:25689`:

```bash
export ENDSTONE_DAILY_LOGIN_WEB_PASSWORD="replace-with-a-long-random-password"
```

The dashboard remains disabled when `ENDSTONE_DAILY_LOGIN_WEB_PASSWORD` is unset.

An unset dashboard password is informational. If port `25689` is occupied, the dashboard logs a warning while daily rewards remain enabled. Stopping or reloading the plugin closes its dashboard listener before another start.

### Saved data and startup recovery

Player data is saved by atomically replacing complete JSON files. The previous complete save is kept as `daily_login_data.json.bak` beside the main file. Startup accepts Windows JSON encodings and recovers the backup if the main file is unreadable. Recovery is reported in the server log.

If both files are unreadable, Daily Login stops loading and reports the exact paths. The original files remain untouched; restore a valid save before restarting the plugin. It does not silently reset players' claims and streaks.

## Commands

| Command | Description | Permission |
|---------|-------------|------------|
| `/dailylogin` | Open admin panel | `dailylogin.admin` |
| `/dl` | Alias for dailylogin | `dailylogin.admin` |

## Requirements

- Endstone 0.11.9+
- Python 3.10+

## License

MIT
