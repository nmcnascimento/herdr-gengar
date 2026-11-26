#!/usr/bin/env bash
# 👻 Remove the Gengar / Pokémon Tower theme installed by install.sh.
# Restores config.toml from config.toml.pre-gengar when that backup exists.
set -uo pipefail

CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
HERDR_DIR="$CONF/herdr"
HERDR_CONFIG="${HERDR_CONFIG_PATH:-$HERDR_DIR/config.toml}"
BIN_DIR="$HOME/.local/bin"
FONT_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/fonts"
ALAC_DIR="$CONF/alacritty"
HERDR="$(command -v herdr || echo "$BIN_DIR/herdr")"
STAMP="$(date +%Y%m%d-%H%M%S)"
say() { printf '👻 %s\n' "$*"; }

# `plugin unlink` needs a running server; `plugin uninstall` also works offline for linked plugins.
{ "$HERDR" plugin unlink gengar.sidebar || "$HERDR" plugin uninstall gengar.sidebar; } >/dev/null 2>&1 && say "removed plugin gengar.sidebar"
rm -rf "$HERDR_DIR/plugins/gengar-sidebar"

if [ -e "$HERDR_CONFIG.pre-gengar" ]; then
  cp -p "$HERDR_CONFIG" "$HERDR_CONFIG.gengar-$STAMP" 2>/dev/null
  mv "$HERDR_CONFIG.pre-gengar" "$HERDR_CONFIG"
  say "restored $HERDR_CONFIG (themed one saved as $(basename "$HERDR_CONFIG").gengar-$STAMP)"
elif [ -e "$HERDR_CONFIG" ] && grep -q '^# >>> gengar-tower >>>' "$HERDR_CONFIG"; then
  cp -p "$HERDR_CONFIG" "$HERDR_CONFIG.gengar-$STAMP"
  sed -i '/^# >>> gengar-tower >>>/,/^# <<< gengar-tower <<</d' "$HERDR_CONFIG"
  say "removed the theme block from $HERDR_CONFIG"
fi

rm -f "$BIN_DIR/herdr-tower" "$FONT_DIR/GengarSprites.ttf"
rm -rf "$HERDR_DIR/tower/__pycache__"
rm -f "$HERDR_DIR/tower/herdr_tower.py" "$HERDR_DIR/tower/build_sprite_font.py"
say "removed herdr-tower and the Gengar Sprites font (kept $HERDR_DIR/tower/models.toml and sprites/)"
command -v fc-cache >/dev/null && fc-cache -f "$FONT_DIR" >/dev/null 2>&1

# Only remove the detection override if it is still ours.
HERE="$(cd "$(dirname "$0")" && pwd)"
if cmp -s "$HERE/herdr/agent-detection/copilot.toml" "$HERDR_DIR/agent-detection/copilot.toml"; then
  rm -f "$HERDR_DIR/agent-detection/copilot.toml"
  say "removed the Copilot detection override (herdr falls back to its built-in one)"
fi

if [ -e "$ALAC_DIR/alacritty.toml" ] && grep -q 'gengar\.toml' "$ALAC_DIR/alacritty.toml"; then
  cp -p "$ALAC_DIR/alacritty.toml" "$ALAC_DIR/alacritty.toml.bak-$STAMP"
  for py in /usr/bin/python3 python3; do command -v "$py" >/dev/null && break; done
  "$py" - "$ALAC_DIR/alacritty.toml" <<'PYEOF'
import re, sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read()
t = re.sub(r'[ \t]*["\'][^"\'\n]*/gengar\.toml["\'][ \t]*,?[ \t]*(#[^\n]*)?\n?', "", t)
t = re.sub(r",(\s*)\]", r"\1]", t)
open(p, "w", encoding="utf-8").write(t)
PYEOF
  say "removed the gengar.toml import from alacritty.toml (backup: alacritty.toml.bak-$STAMP)"
fi
rm -f "$ALAC_DIR/gengar.toml"

"$HERDR" server reload-config >/dev/null 2>&1 && "$HERDR" server reload-agent-manifests >/dev/null 2>&1
say "done — restart your terminal to drop the font"
