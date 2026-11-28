<div align="center">

# Plugin Installer for Fenn

**Browse, inspect, update, and 1-click install live community and official plugins from fenn.click directly inside Fenn.**

[![Version](https://img.shields.io/badge/Version-1.1.0-7C5CFF?style=flat-square)](#versioning)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?style=flat-square&logo=windows)](https://fenn.click)
[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(stdlib%20only)-2EA043?style=flat-square)](#quick-start)
[![Fenn](https://img.shields.io/badge/Fenn-0.6.1%2B%20Taskbar%20%2B%20Notch-7C5CFF?style=flat-square)](https://fenn.click)
[![Licence](https://img.shields.io/badge/Licence-MIT-lightgrey?style=flat-square)](LICENSE)

[Features](#why-install-plugin-installer) · [Surfaces](#what-makes-it-click) · [Customisation](#granular-customisation) · [Quick start](#quick-start) · [Privacy](#privacy--security-guarantees) · [Versioning](#versioning) · [Architecture](#architecture--tests)

<br/>

![Plugin Installer storefront, detail view, settings, and schema safety showcase](assets/showcase.svg)

</div>

> **Acknowledgements:** [Antigravity](https://antigravity.google) was used to assist with the development of this plugin and to generate the demonstration images in this README for public showcase.

---

## Why install Plugin Installer?

Fenn ships its built-in installed plugins manager inside the notch, while discovering and installing new plugins normally sends you out to your browser. **Plugin Installer** brings the live [fenn.click/plugins](https://fenn.click/plugins) marketplace directly onto your desktop with zero static catalogue bundling and zero external `pip` dependencies.

<table>
<tr>
<td width="50%">

### Always Live, Zero Rebuilds
Queries `fenn.click`'s live Convex catalogue (`plugins:listApproved` and `plugins:getBySlug`) so newly approved plugins, ratings, badges (`Pick`, `New`, `Updated`), and version bumps appear automatically.

</td>
<td width="50%">

### Native 1-Click Installs & Updates
Scans `%APPDATA%\Fenn\plugins` to match installed marketplace and sideloaded plugins, flags pending updates, and launches Fenn's own `fenn://install?...` installer.

</td>
</tr>
<tr>
<td width="50%">

### Strict Schema Drift Safety Gate
Validates live payload structures before exposing install links. If `fenn.click` changes its plugin handling, it displays `Website plugin handling changed: await update to this plugin`.

</td>
<td width="50%">

### Inspect Before You Install
Dedicated detail view surfaces rating and 7-day install metrics, `Runtime & Manifest` specs (`plugin.toml`, `run`, `mode`, `size`), `Setup & Notes`, changelog history, and related plugins.

</td>
</tr>
<tr>
<td width="50%">

### Full Notch & Taskbar Parity
Switch cleanly between Notch (`Store`, `Installed`, `Updates`, `Settings`) and the `440x460` Taskbar popup with pinned search, hover spotlight, and synced right-click actions.

</td>
<td width="50%">

### Zero Idle Overhead
100% event-driven (`0%` CPU at rest). Syncs live on startup, manual refresh, or configurable stale threshold (`5m`, `10m`, `30m`, `Manual`) with no polling loops.

</td>
</tr>
</table>

<div align="center">

![Small, Wide, Large Notch tiles, Taskbar pill, and 440x460 Popup layouts](assets/tiles.svg)

</div>

---

## What makes it click

| Surface / Feature | Details |
| :--- | :--- |
| **Notch Tiles** (`small`, `wide`, `large`) | Glanceable live catalogue count, green update indicator when an installed plugin falls behind `fenn.click`, and resize-aware spotlight rows on `large`. |
| **Notch Tabs** (`Store`, `Installed`, `Updates`, `Settings`) | Searchable live marketplace with Category, Surface (`All`, `Notch`, `Taskbar`), and Sort (`Popular`, `Trending`, `Top Rated`, `Installs`, `Newest`, `A-Z`) filters, full local plugin visibility including sideloaded folders, and Settings toggles. |
| **Inspect Before Install** | Dedicated detail page showing rating and install counts, `Runtime & Manifest` (`plugin.toml`, `run`, `mode`, `size`, stars, licence), `Setup & Notes`, changelog history, and related author plugins. |
| **Taskbar Pill, Hover Preview & Popup** | Customisable pill styles (`Standard`, `Updates only`, `Minimal`), resize-aware hover preview, `440x460` popup with pinned search and quick tabs, and matching right-click context actions. |
| **Keyboard Shortcut** | Press `Ctrl+Alt+I` (`ctrl+alt+KeyI`) from anywhere to open Plugin Installer straight onto the Notch store. |

---

## Granular customisation

Every setting is persisted in `FENN_DATA_DIR/settings.json` and available from the Notch **Settings** tab (with quick shortcuts from the Taskbar popup and right-click menu):

- **Updates & Live Sync**: Toggle `Check installed plugins for live updates`, toggle `Auto-sync live catalogue when opening Store surfaces`, and pick an auto-sync threshold (`5m`, `10m`, `30m`, or `Manual`).
- **Taskbar Integration**: Toggle `Show Plugin Installer on Fenn taskbar`, toggle `Only show taskbar icon when updates are available` (enabled by default so the taskbar stays clean until updates are ready), and switch pill styles between `Standard`, `Updates only` (default), and `Minimal`.
- **Privacy & Cache**: Toggle `Load developer avatars from GitHub and fenn.click`, inspect cached counts and plugins directory path, trigger `Sync Now`, open `%APPDATA%\Fenn\plugins`, or `Clear Cache`.

<details>
<summary><strong>How live catalogue sync, deep-link installation, and schema checking work</strong></summary>

1. **Catalogue & Detail Endpoint**: Calls `POST https://famous-eel-422.eu-west-1.convex.cloud/api/query` using `"plugins:listApproved"` (`{}`) for catalogue summaries and `"plugins:getBySlug"` (`{"slug": "<slug>"}`) for manifest metadata (`toml`, `run`, `mode`, `size`, `versions`, `more`).
2. **Forward-Compatible Schema Validation**: New categories or newly added Phosphor icons degrade safely (`Other` category or category fallback icon) so newly published community plugins keep working with zero rebuilds. Missing structural fields (`slug`, `name`, `description`, `stats`, non-JSON, Convex `"error"` status, or HTTP `400/404/422`) raise `SchemaMismatchError` and show `"Website plugin handling changed: await update to this plugin"`.
3. **Deep-Link Protocol (`fenn://install`)**:
   - Community plugins: `fenn://install?repo=<owner>/<name>&id=<slug>&ref=<commit_or_branch>[&path=<repoPath>]`
   - Official examples: `fenn://install?example=<slug>`
   Opening that URI invokes Fenn's own confirmation dialogue and installer.
4. **Local Install Matching**: Parses `plugin.toml` manifests inside `%APPDATA%\Fenn\plugins` (and any `FENN_PLUGIN_PATH` entries) using `tomllib` (Python 3.11+) or a lightweight stdlib parser (Python 3.8-3.10), comparing semantic versions cleanly.

</details>

<div align="center">

![Live Convex fetch, Schema Gate, and fenn://install flow](assets/flows.svg)

</div>

---

## Quick start

Requires **Windows 10/11**, [**Fenn**](https://fenn.click) (`0.6.1+` for taskbar support), and **Python 3.8+** (`python` on `PATH` or Fenn's bundled runtime). Zero `pip install` needed.

### Install into Fenn

```powershell
git clone https://github.com/oscard-06/fenn-plugin_installer.git "$env:APPDATA\Fenn\plugins\plugin-installer"
```

Reload plugins in Fenn (or restart Fenn), then click the **Plugin Installer** tile in the Notch, click the taskbar pill, or press `Ctrl+Alt+I`.

### Live development workflow

Point Fenn directly to your local checkout via a directory junction and enable **Plugin dev mode** in Fenn so edits reload within a second:

```powershell
New-Item -ItemType Junction -Path "$env:APPDATA\Fenn\plugins\plugin-installer" -Target "<path-to-this-repo>"
```

---

## Privacy & security guarantees

- **Local files read**: Scans `plugin.toml` manifests inside `%APPDATA%\Fenn\plugins` and `FENN_PLUGIN_PATH` solely to match installed plugin IDs and versions locally.
- **Minimal network surface**: Outbound HTTPS requests go only to `famous-eel-422.eu-west-1.convex.cloud` (approved marketplace listings and manifests) and, unless disabled in Settings, `avatars.githubusercontent.com` / `fenn.click` for public creator avatars.
- **Local-only storage**: Preferences (`settings.json`), short-term offline catalogue fallback (`catalog.json`), and avatar thumbnails remain inside `%APPDATA%\Fenn\plugin-data\plugin-installer\` (`FENN_DATA_DIR`) and can be cleared anytime from Settings.
- **Native install confirmation**: Every install delegates to Fenn's own confirmation dialogue via `fenn://install?...`.

---

## Versioning

`1.0.0` marks the **initial public GitHub release**. Releases follow `MAJOR.MINOR.PATCH` Semantic Versioning:

| Digit | Release type | When it increments |
| :--- | :--- | :--- |
| **`MAJOR`** (`X.0.0`) | **Breaking release** | Incompatible changes to saved settings schemas, Fenn manifest requirements, or marketplace handling needing manual intervention. |
| **`MINOR`** (`1.X.0`) | **Feature release** | Backwards-compatible new store filters, customisation controls, surface enhancements, or non-breaking improvements. |
| **`PATCH`** (`1.0.X`) | **Maintenance / fix release** | Backwards-compatible bug fixes, upstream schema adjustments, visual refinements, and documentation updates. |

---

## Architecture & tests

> Interactive module map (click any node on GitHub to open its source file):

```mermaid
%% Generated by https://gitdiagram.com/oscard-06/fenn-plugin_installer
flowchart TD

subgraph group_runtime["Plugin runtime"]
  node_main["Event coordinator<br/>[main.py]"]
  node_fenn_helper["Fenn plugin API<br/>[fenn.py]"]
end

subgraph group_marketplace["Marketplace data"]
  node_marketplace_client["Live catalogue client<br/>[marketplace.py]"]
  node_local_scan["Installed plugin scan<br/>[marketplace.py]"]
  node_avatar_cache[("Avatar cache<br/>[marketplace.py]")]
end

subgraph group_domain["Plugin domain"]
  node_controller["Store controller<br/>[state.py]"]
  node_models["Models and validation<br/>[models.py]"]
  node_settings[("Settings and catalogue cache<br/>[state.py]")]
  node_snapshot["Store snapshot<br/>[models.py]"]
  node_install_link["Fenn install link<br/>[models.py]"]
end

subgraph group_surfaces["Fenn surfaces"]
  node_tile["Notch tiles<br/>[views.py]"]
  node_notch_page["Notch tabs and detail<br/>[views.py]"]
  node_taskbar["Taskbar pill and preview<br/>[views.py]"]
  node_popup["Taskbar popup<br/>[views.py]"]
end

node_user(("Fenn user"))
node_host(("Fenn host"))
node_catalogue_service[("Convex marketplace")]
node_plugin_files[("Plugin directories")]

node_user -->|"uses"| node_host
node_host -->|"starts plugin"| node_main
node_main -->|"registers handlers"| node_fenn_helper
node_main -->|"creates and queries"| node_controller
node_main -->|"fetches catalogue and detail"| node_marketplace_client
node_marketplace_client -->|"queries live API"| node_catalogue_service
node_marketplace_client -->|"parses responses"| node_models
node_controller -->|"scans installs"| node_local_scan
node_local_scan -->|"reads manifests"| node_plugin_files
node_controller -->|"loads and saves"| node_settings
node_controller -->|"uses cached avatars"| node_avatar_cache
node_main -->|"fetches avatars"| node_avatar_cache
node_controller -->|"uses domain models"| node_models
node_controller -->|"builds snapshot"| node_snapshot
node_main -->|"requests snapshot"| node_snapshot
node_main -->|"renders tile"| node_tile
node_main -->|"renders page"| node_notch_page
node_main -->|"renders bar and preview"| node_taskbar
node_main -->|"renders popup"| node_popup
node_tile -->|"builds Fenn UI"| node_fenn_helper
node_notch_page -->|"builds Fenn UI"| node_fenn_helper
node_taskbar -->|"builds Fenn UI"| node_fenn_helper
node_popup -->|"builds Fenn UI"| node_fenn_helper
node_fenn_helper -->|"sends views and receives events"| node_host
node_main -->|"requests install URI"| node_controller
node_controller -->|"builds install link"| node_install_link
node_main -->|"opens install link"| node_host

click node_main "https://github.com/oscard-06/fenn-plugin_installer/blob/main/main.py"
click node_fenn_helper "https://github.com/oscard-06/fenn-plugin_installer/blob/main/fenn.py"
click node_controller "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/state.py"
click node_models "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/models.py"
click node_marketplace_client "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/marketplace.py"
click node_local_scan "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/marketplace.py"
click node_avatar_cache "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/marketplace.py"
click node_settings "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/state.py"
click node_snapshot "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/models.py"
click node_tile "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/views.py"
click node_notch_page "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/views.py"
click node_taskbar "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/views.py"
click node_popup "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/views.py"
click node_install_link "https://github.com/oscard-06/fenn-plugin_installer/blob/main/plugin_installer/models.py"

classDef toneNeutral fill:#f8fafc,stroke:#334155,stroke-width:1.5px,color:#0f172a
classDef toneBlue fill:#dbeafe,stroke:#2563eb,stroke-width:1.5px,color:#172554
classDef toneAmber fill:#fef3c7,stroke:#d97706,stroke-width:1.5px,color:#78350f
classDef toneMint fill:#dcfce7,stroke:#16a34a,stroke-width:1.5px,color:#14532d
classDef toneRose fill:#ffe4e6,stroke:#e11d48,stroke-width:1.5px,color:#881337
classDef toneIndigo fill:#e0e7ff,stroke:#4f46e5,stroke-width:1.5px,color:#312e81
classDef toneTeal fill:#ccfbf1,stroke:#0f766e,stroke-width:1.5px,color:#134e4a
class node_main,node_fenn_helper,node_user toneBlue
class node_marketplace_client,node_local_scan,node_avatar_cache,node_catalogue_service,node_plugin_files toneAmber
class node_controller,node_models,node_settings,node_snapshot,node_install_link toneMint
class node_tile,node_notch_page,node_taskbar,node_popup toneRose
class node_host toneIndigo
```

<details>
<summary><strong>Project file breakdown & test command</strong></summary>

```text
plugin-installer/
├── plugin.toml              # Manifest, live mode, 640x480 page, [taskbar] sizing, Ctrl+Alt+I
├── fenn.py                  # Official zero-dependency Fenn Python helper (Protocol v1)
├── main.py                  # Event loop, background sync workers, settings & deep-link handlers
├── LICENSE                  # MIT Licence
├── assets/                  # Showcase, tile/popup, and live-flow SVG visuals
├── plugin_installer/
│   ├── __init__.py          # Package exports
│   ├── models.py            # Dataclasses, strict schema validation, sorting & URI builder
│   ├── marketplace.py       # Convex REST client, avatar cache & local plugin.toml scanner
│   ├── state.py             # StoreController: settings, cache, filters, install diff & schema gate
│   └── views.py             # Notch tiles/tabs/settings/detail & taskbar pill/menu/preview/popup
└── tests/
    └── test_plugin.py       # Unit, settings & renderer invariant tests (stdlib unittest)
```

```powershell
python -m unittest discover -s tests -v
```

</details>

<div align="center">

Licensed under the [MIT Licence](LICENSE). Built with pure Python stdlib for [Fenn](https://fenn.click).

</div>
