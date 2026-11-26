# Instructions for AI agents

This repository contains herdr (TUI) themes and plugins. Each top-level folder is a self-contained
bundle with its own `README.md`, `install.sh` and `uninstall.sh`.

When a user asks you to install a bundle (for example `gengar-tower`):

1. Read `<bundle>/README.md`, especially **Requirements** and **What gets installed**.
2. Check the requirements (`herdr --version`, a Python ≥ 3.11, `fc-cache`) and tell the user about any
   that are missing.
3. Tell the user which files will be created or changed. Ask before continuing if they opted out of
   something (e.g. they don't use alacritty → `--no-alacritty`).
4. Clone the repo if needed, then run `<bundle>/install.sh` with the agreed flags. Never hand-edit
   `~/.config/herdr/config.toml` instead; the installer merges it safely and makes a backup.
5. Report the installer output, including every backup path and warning. Remind the user to restart
   their terminal for the font, and tell them how to open the feature (see the bundle README).

To remove a bundle, run `<bundle>/uninstall.sh`.
