# gengar-tower — a Gengar / Pokémon Tower theme for herdr

A fully customized ghost-type theme for the [herdr](https://herdr.dev) terminal workspace manager:

- **Gengar color theme**: dark purple UI, lavender accents, red for blocked, yellow for working.
- **Pokémon Tower**: a workspace where every agent is a ghost (Gastly / Haunter / Gengar, picked from
  its LLM tier). **Working** ghosts wander around the floor. **Blocked** ghosts freeze with a flashing `!`.
  **Idle** ghosts float home and sleep. Click a ghost (or press ⏎) to jump to that agent.
- **Sidebar agent cards**: one card per agent. The sprite on the left has a border colored by state
  (yellow = working, red = blocked, light purple = idle). The three lines on the right show the agent
  name, the worktree/folder, and the model.
- **Tab-bar status line**: `Gengar×2 Haunter×1 Gastly×2 · 2• working · 1! waiting`.
- **Copilot "working" detection**: GitHub Copilot CLI panes report `working` while they think.
- **Alacritty color scheme** to match (optional).

| Pokémon Tower | Sidebar cards |
|---|---|
| ![tower](docs/tower.png) | ![sidebar](docs/sidebar.png) |

![workspace](docs/workspace.png)

## Install with an AI agent

Paste this into your coding agent:

```text
Install and configure gengar-tower: https://raw.githubusercontent.com/nmcnascimento/herdr-gengar/refs/heads/main/gengar-tower/README.md
```

> **Agent instructions:** follow the [Install](#install) section below. Before running anything, tell the
> user what will change (see [What gets installed](#what-gets-installed)). Run `install.sh`, show the
> user its output, including every backup path it prints, and then tell them how to open the tower
> (`prefix+shift+m`, or `herdr-tower --open`). Do not modify files that the installer does not touch.

## Requirements

- Linux. Only Linux has been tested. macOS may work, but the font install path differs.
- [herdr](https://herdr.dev) ≥ 0.7 (`herdr --version`). Tested with 0.9.5.
- Python ≥ 3.11 (needs `tomllib`). The launcher finds it, or you can set `HERDR_TOWER_PYTHON=/path/to/python3`.
- `fontconfig` (`fc-cache`).
- A terminal that renders **COLR color fonts**, which the sidebar sprites need. Alacritty ≥ 0.15 works well.
  Use a [Nerd Font](https://www.nerdfonts.com/) for the rest of the UI, e.g. JetBrainsMono Nerd Font.
- `git`.

## Install

```sh
git clone https://github.com/nmcnascimento/herdr-gengar.git
cd herdr-gengar/gengar-tower
./install.sh                 # everything
# ./install.sh --no-alacritty   skip the alacritty color scheme
# ./install.sh --no-config      don't touch ~/.config/herdr/config.toml
# ./install.sh --no-plugin      don't link the sidebar-sync plugin
```

You can run the installer again safely; it is idempotent. If herdr is running, the installer reloads its
config. **Restart your terminal once** so it picks up the new sprite font.

Then press **`prefix+shift+m`** (default prefix is `ctrl+b`) or run `herdr-tower --open` to open the tower.

## What gets installed

| What | Where |
|---|---|
| Tower app (`herdr_tower.py`, `build_sprite_font.py`, `models.toml`) | `~/.config/herdr/tower/` (an existing `models.toml` is kept) |
| Launcher | `~/.local/bin/herdr-tower` |
| Sprite font (COLR) | `~/.local/share/fonts/GengarSprites.ttf` |
| Copilot working-state detection | `~/.config/herdr/agent-detection/copilot.toml` |
| Sidebar-sync plugin (`gengar.sidebar`) | `~/.config/herdr/plugins/gengar-sidebar/`, linked with `herdr plugin link` |
| Theme, UI, sidebar cards, keybinding | merged into `~/.config/herdr/config.toml` |
| Alacritty color scheme | `~/.config/alacritty/gengar.toml`, added to the `import` list in `alacritty.toml` |

Every file the installer replaces is first backed up next to the original as `*.bak-<timestamp>`.

How `config.toml` is updated:

- **No overlapping tables** (e.g. a fresh config): `herdr/theme.toml` is appended between
  `# >>> gengar-tower >>>` and `# <<< gengar-tower <<<` markers.
- **You already have `[theme]` / `[ui]` / … tables**: the theme is deep-merged into your config, and the
  theme's values win. The original is saved as `config.toml.pre-gengar`. Your own `[[keys.command]]`
  bindings are kept; if `prefix+shift+m` is already taken, the tower binding is skipped and the
  installer tells you.

## Uninstall

```sh
cd herdr-gengar/gengar-tower && ./uninstall.sh
```

The uninstaller unlinks the plugin and removes the launcher, font, and tower scripts. It restores
`config.toml.pre-gengar`, or removes the marker block. It removes the gengar import from
`alacritty.toml`. Your `models.toml`, custom sprites, and any detection file that you edited are kept.

## Customize

- **Which Pokémon is which model:** edit `~/.config/herdr/tower/models.toml`. Regex rules are checked top
  to bottom, and the first match wins. Reasoning effort (`xhigh`, `low`, …) evolves or devolves the
  ghost by one stage.
- **Sprites:** put `gastly.png` / `haunter.png` / `gengar.png` in `~/.config/herdr/tower/sprites/`, then
  rebuild the sidebar font. Rebuilding needs fontTools: `python3 -m pip install fonttools`.

  ```sh
  python3 ~/.config/herdr/tower/build_sprite_font.py
  ```

- **Colors / layout:** see the `[theme.custom]`, `[ui]` and `[ui.sidebar.agents]` sections that were merged
  into `~/.config/herdr/config.toml`. Sidebar cards are the `$card0` … `$card4` tokens.
- **Try it without herdr:** `herdr-tower --demo` runs the tower with fake agents.

## Troubleshooting

- **Backspace/Enter acts twice inside herdr** (e.g. Backspace deletes two characters): this is a bug in
  alacritty < 0.15 together with herdr's keyboard protocol
  ([herdr#1089](https://github.com/herdrdev/herdr/issues/1089)). Upgrade alacritty to ≥ 0.15
  (distro package, `cargo install alacritty`, or build from source). The installer warns when it
  detects an old version.
- **Sidebar shows boxes/blank squares instead of sprites:** restart the terminal, and check
  `fc-list | grep -i gengar`. Your terminal must support COLR fonts.
- **Cards are empty or stale:** run `herdr-tower --sidebar-sync` and check `herdr plugin list` for
  `gengar.sidebar`.
- **Copilot never shows "working":** run `herdr server reload-agent-manifests`.
- **"python ≥ 3.11 not found":** set `HERDR_TOWER_PYTHON=/path/to/python3.11+`.

---

Fan-made project. Not affiliated with or endorsed by Nintendo, Game Freak, Creatures Inc. or The Pokémon
Company. Pokémon and the Pokémon names are trademarks of their respective owners. All sprites in this
repository are original pixel art.
