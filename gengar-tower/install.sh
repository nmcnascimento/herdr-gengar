#!/usr/bin/env bash
# 👻 Gengar / Pokémon Tower theme for the herdr TUI — installer.
# Safe to re-run. Anything it replaces is backed up next to the original.
#
# usage: ./install.sh [--no-alacritty] [--no-config] [--no-plugin]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
HERDR_DIR="$CONF/herdr"
HERDR_CONFIG="${HERDR_CONFIG_PATH:-$HERDR_DIR/config.toml}"
BIN_DIR="$HOME/.local/bin"
FONT_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/fonts"
ALAC_DIR="$CONF/alacritty"
STAMP="$(date +%Y%m%d-%H%M%S)"
DO_ALAC=1 DO_CONFIG=1 DO_PLUGIN=1

for a in "$@"; do
  case "$a" in
    --no-alacritty) DO_ALAC=0 ;;
    --no-config) DO_CONFIG=0 ;;
    --no-plugin) DO_PLUGIN=0 ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say()  { printf '\033[38;2;180;140;232m👻\033[0m %s\n' "$*"; }
warn() { printf '\033[38;2;255;213;107m⚠\033[0m  %s\n' "$*" >&2; }
die()  { printf '\033[38;2;255;59;92m✖\033[0m  %s\n' "$*" >&2; exit 1; }

# Copy $1 to $2; if $2 exists with different content, keep it as $2.bak-<stamp>.
put() {
  local src="$1" dst="$2"
  mkdir -p "$(dirname "$dst")"
  if [ -e "$dst" ] && ! cmp -s "$src" "$dst"; then
    cp -p "$dst" "$dst.bak-$STAMP"
    warn "backed up $dst -> $dst.bak-$STAMP"
  fi
  cp "$src" "$dst"
}

# ── requirements ────────────────────────────────────────────────
[ "$(uname -s)" = Linux ] || warn "only tested on Linux; continuing anyway"
HERDR="$(command -v herdr || true)"
[ -z "$HERDR" ] && [ -x "$BIN_DIR/herdr" ] && HERDR="$BIN_DIR/herdr"
[ -n "$HERDR" ] || die "herdr not found — install it first: https://herdr.dev"
PY=""
for py in "${HERDR_TOWER_PYTHON:-}" /usr/bin/python3 python3; do
  [ -n "$py" ] && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && { PY="$py"; break; }
done
[ -n "$PY" ] || die "Python >= 3.11 is required (it uses tomllib)"
say "herdr: $("$HERDR" --version 2>/dev/null || echo '?')   python: $("$PY" -V)"

# ── Pokémon Tower app + launcher ────────────────────────────────
mkdir -p "$HERDR_DIR/tower/sprites"
put "$HERE/tower/herdr_tower.py" "$HERDR_DIR/tower/herdr_tower.py"
put "$HERE/tower/build_sprite_font.py" "$HERDR_DIR/tower/build_sprite_font.py"
chmod +x "$HERDR_DIR/tower/herdr_tower.py"
if [ -e "$HERDR_DIR/tower/models.toml" ]; then
  say "kept your existing tower/models.toml (new default: $HERE/tower/models.toml)"
else
  cp "$HERE/tower/models.toml" "$HERDR_DIR/tower/models.toml"
fi
put "$HERE/bin/herdr-tower" "$BIN_DIR/herdr-tower"
chmod +x "$BIN_DIR/herdr-tower"
say "installed herdr-tower -> $BIN_DIR/herdr-tower"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) warn "$BIN_DIR is not in PATH (the theme calls it by full path, so herdr still works)";; esac

# ── sidebar sprite font ─────────────────────────────────────────
put "$HERE/fonts/GengarSprites.ttf" "$FONT_DIR/GengarSprites.ttf"
if command -v fc-cache >/dev/null; then fc-cache -f "$FONT_DIR" >/dev/null 2>&1 || true
else warn "fc-cache not found; log out/in so the 'Gengar Sprites' font is picked up"; fi
say "installed font 'Gengar Sprites' -> $FONT_DIR/GengarSprites.ttf"

# ── Copilot CLI working-state detection ─────────────────────────
put "$HERE/herdr/agent-detection/copilot.toml" "$HERDR_DIR/agent-detection/copilot.toml"
say "installed agent detection override -> $HERDR_DIR/agent-detection/copilot.toml"

# ── herdr plugin (instant card updates) ─────────────────────────
if [ "$DO_PLUGIN" = 1 ]; then
  PLUG="$HERDR_DIR/plugins/gengar-sidebar"
  put "$HERE/plugin/herdr-plugin.toml" "$PLUG/herdr-plugin.toml"
  if "$HERDR" plugin list 2>/dev/null | grep -q '^- gengar\.sidebar '; then
    say "plugin gengar.sidebar already linked"
  else
    "$HERDR" plugin link "$PLUG" >/dev/null && say "linked herdr plugin gengar.sidebar"
  fi
fi

# ── herdr config ────────────────────────────────────────────────
if [ "$DO_CONFIG" = 1 ]; then
  "$PY" "$HERE/merge_config.py" "$HERE/herdr/theme.toml" "$HERDR_CONFIG" "$HERDR_CONFIG.pre-gengar"
fi

# ── alacritty colors (+ version check) ──────────────────────────
if [ "$DO_ALAC" = 1 ] && { [ -d "$ALAC_DIR" ] || command -v alacritty >/dev/null; }; then
  put "$HERE/alacritty/gengar.toml" "$ALAC_DIR/gengar.toml"
  AT="$ALAC_DIR/alacritty.toml"
  AV="$(alacritty --version 2>/dev/null | awk '{print $2}')"  || AV=""
  vge() { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n1)" = "$2" ]; }
  if [ -e "$AT" ] && grep -q 'gengar\.toml' "$AT"; then
    say "alacritty already imports gengar.toml"
  else
    [ -e "$AT" ] && cp -p "$AT" "$AT.bak-$STAMP"
    "$PY" - "$AT" "$ALAC_DIR/gengar.toml" "${AV:-0.15.0}" <<'PYEOF'
import os, re, sys, tomllib
path, theme, ver = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
cfg = tomllib.loads(text)
new_style = tuple(int(x) for x in re.findall(r"\d+", ver)[:2]) >= (0, 14)
entry = theme.replace(os.path.expanduser("~"), "~", 1)
# Later imports win, so gengar.toml goes last. The import array is rewritten (inline comments in it are dropped).
old = (cfg.get("general") or {}).get("import") if new_style else cfg.get("import")
if old is None and not new_style:
    old = (cfg.get("general") or {}).get("import")
arr = "import = [\n" + "".join(f'    "{x}",\n' for x in (old or []) + [entry]) + "]"
pat = re.compile(r"^import\s*=\s*\[.*?\]", re.M | re.S)
if old is not None:
    # first `import = [...]` belongs to the right place: top level (old style) or [general] (new style)
    start = text.index("[general]") if new_style or "general" in cfg and "import" in cfg["general"] else 0
    m = pat.search(text, start)
    text = text[:m.start()] + arr + text[m.end():]
elif new_style and "general" in cfg:
    text = re.sub(r"^\[general\][ \t]*$", "[general]\n" + arr, text, count=1, flags=re.M)
elif new_style:
    text = text.rstrip() + ("\n\n" if text.strip() else "") + "[general]\n" + arr + "\n"
else:
    text = arr + "\n\n" + text
tomllib.loads(text)
open(path, "w", encoding="utf-8").write(text)
PYEOF
    say "alacritty: imported gengar.toml in $AT"
  fi
  if [ -n "$AV" ] && ! vge "$AV" 0.15.0; then
    warn "alacritty $AV is older than 0.15: inside herdr, Backspace/Enter/Delete will fire TWICE"
    warn "(herdr issue #1089). Upgrade alacritty to >= 0.15 — see README 'Troubleshooting'."
  fi
  say "alacritty: also set the font to a Nerd Font (e.g. JetBrainsMono Nerd Font) for the icons"
fi

# ── apply to a running herdr ────────────────────────────────────
if "$HERDR" server reload-config >/dev/null 2>&1; then
  "$HERDR" server reload-agent-manifests >/dev/null 2>&1 || true
  "$BIN_DIR/herdr-tower" --sidebar-sync >/dev/null 2>&1 || true
  say "reloaded the running herdr server"
fi

cat <<EOF

👻 Done! Next steps:
  • Restart your terminal so it loads the 'Gengar Sprites' font (sidebar cards).
  • Start herdr, then press prefix+shift+m (or run: herdr-tower --open) for the Pokémon Tower.
  • Undo everything with: $HERE/uninstall.sh
EOF
