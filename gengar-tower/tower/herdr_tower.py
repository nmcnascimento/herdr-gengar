#!/usr/bin/env python3
"""herdr-tower — a haunted Pokémon-Tower floor where every herdr agent is a ghost.

Gastly / Haunter / Gengar is chosen from the agent's model tier (see models.toml).
Status: working = wanders around the floor (leaving an ectoplasm trail) + "•••",
blocked = freezes on the spot + flashing "!", done = floats home + sparkles + "★",
idle = floats home and sleeps + "Zzz", unknown = "?".  Click a ghost (or ⏎) to jump to it.
Rendering pauses while the tower's workspace/tab is not on screen.

Usage:
  herdr-tower                 run the landing page (inside a herdr pane)
  herdr-tower --open          open/focus the "Pokémon Tower" workspace running it
  herdr-tower --status-line   one-line summary for herdr's tab_bar_right (+ sidebar card sync)
  herdr-tower --sidebar-sync  publish the sidebar agent cards ($card0..$card4 tokens)
  herdr-tower --demo          run with fake agents (no herdr needed)
  herdr-tower --snapshot WxH  print one rendered frame and exit (testing)

All sprites are original pixel art.  Drop gastly.png / haunter.png / gengar.png
(8-bit RGB/RGBA/palette PNG) in ~/.config/herdr/tower/sprites/ to override them
(then re-run build_sprite_font.py so the sidebar cards pick them up too).

Sidebar cards: each agent gets $card0..$card4 tokens (state-colored border, mini
sprite, name / worktree / model), drawn with glyphs from the "Gengar Sprites"
color font built by build_sprite_font.py.  The gengar.sidebar herdr plugin syncs
them on agent events; --status-line re-syncs every 5s as a safety net.
"""
import glob
import json
import math
import os
import random
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
import tomllib
import tty
import unicodedata
import zlib

HOME = os.path.expanduser("~")
CONF_DIR = os.path.join(HOME, ".config", "herdr", "tower")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.join(HOME, ".cache")), "herdr-tower")
CACHE_FILE = os.path.join(CACHE_DIR, "cache.json")
SESSION_DIR = os.path.join(HOME, ".copilot", "session-state")
HERDR = os.environ.get("HERDR_BIN_PATH") or shutil.which("herdr") or os.path.join(HOME, ".local", "bin", "herdr")
SELF = os.path.join(HOME, ".local", "bin", "herdr-tower")
WORKSPACE_LABEL = "Pokémon Tower"
META_SOURCE = "herdr-tower"
TIERS = ["Gastly", "Haunter", "Gengar"]
FPS = 10


def hexc(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def add(a, b, w):
    return (min(255, int(a[0] + b[0] * w)), min(255, int(a[1] + b[1] * w)), min(255, int(a[2] + b[2] * w)))


def mul(c, f):
    return (max(0, min(255, int(c[0] * f))), max(0, min(255, int(c[1] * f))), max(0, min(255, int(c[2] * f))))


def noise(x, y, s=0):
    n = (x * 374761393 + y * 668265263 + s * 982451653) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


# ── palette ──────────────────────────────────────────────────────────
C = {k: hexc(v) for k, v in {
    "void": "#0a0510", "night": "#1a0f24", "ink": "#2a1839", "text": "#ece4f5", "sub": "#b9a7cf",
    "dim": "#8a72a3", "lav": "#b48ce8", "mauve": "#9b6cd4", "shadow": "#3a2152", "haze": "#4e2d6e",
    "red": "#ff3b5c", "gold": "#ffd56b", "green": "#8be9b0", "blue": "#8fa8ff", "teal": "#6fd6d6",
    "peach": "#ff9e64", "paper": "#f4eefc", "fog": "#9c86c4",
    "brick": "#291838", "mortar": "#140a1d", "tile_a": "#2c1e3e", "tile_b": "#33234a", "grout": "#1b1128",
    "stone": "#6c6380", "stone_d": "#4a4358", "stone_k": "#18101f", "sky": "#0f0b24", "moon": "#f2e6b8",
    "candle": "#e8dcc0", "brass": "#8a6f3a",
}.items()}
TIER_COLOR = {"Gengar": C["lav"], "Haunter": C["mauve"], "Gastly": C["blue"]}
STATUS_COLOR = {"blocked": C["red"], "working": C["gold"], "done": C["green"], "idle": C["dim"], "unknown": C["sub"]}

# ── original sprites ('.' = transparent) ─────────────────────────────
SPRITES = {
    "Gengar": dict(
        rows=[
            ".KK...KK...KK.",
            ".KLK.KPPK.KLK.",
            ".KLPKPPPPKPLK.",
            ".KPPPPPPPPPPK.",
            "KPPRRPPPPRRPPK",
            "KPRSRRPPRRSRPK",
            "KLPPRPPPPRPPPK",
            "KLMWWWWWWWWMPK",
            "KPPMWMWMWMWMPK",
            ".KPPMMMMMMMPK.",
            "KPKpPPPPPPpKPK",
            ".KKppppppppKK.",
            "..KPPK..KPPK..",
            "..KKK....KKK..",
        ],
        pal={"K": "#150b1e", "P": "#6f4a9c", "p": "#553a7a", "L": "#9270c4", "R": "#ff3b5c",
             "S": "#ffe3e8", "W": "#f4eefc", "M": "#2a0f20"},
        eyes="RS", body="P", blink={"R": "#ffffff", "S": "#ff3b5c"},
    ),
    "Haunter": dict(
        rows=[
            "..K........K..",
            "..KK.K..K.KK..",
            "..KPKPKKPKPK..",
            ".KPPPPPPPPPPK.",
            "KPPIIPPPPIIPPK",
            "KPIIEIPPIEIIPK",
            "KPPIIPPPPIIPPK",
            "KPMWWWWWWWWMPK",
            ".KPMWTTTTWMPK.",
            "..KPMMTTMMPK..",
            "...KPPPPPPK...",
            "....KpPPpK....",
            ".....KppK.....",
            "......KK......",
        ],
        pal={"K": "#150b1e", "P": "#7d5aad", "p": "#5e4288", "I": "#f4eefc", "E": "#2a0f20",
             "W": "#f4eefc", "M": "#3a0f2a", "T": "#ff6f9a"},
        eyes="IE", body="P", blink={"E": "#ff3b5c"},
        hand=["K.K.", "KPKK", "KPPK", ".KK."],
    ),
    "Gastly": dict(
        rows=[
            "....hhhhhh....",
            "..hhgggggghh..",
            ".hgg.KKKK.ggh.",
            "hgg.KBBBBK.ggh",
            "hg.KBbBBBBK.gh",
            "hgKBIIBBIIBKgh",
            "hgKBIEBBEIBKgh",
            "hgKBBBBBBBBKgh",
            "hgKBMWWWWMBKgh",
            "hg.KBMMMMBK.gh",
            "hgg.KKBBKK.ggh",
            ".hgg..KK..ggh.",
            "..hhgggggghh..",
            "....hhhhhh....",
        ],
        pal={"K": "#0d0812", "B": "#241433", "b": "#3d2557", "I": "#f4eefc", "E": "#1a0f24",
             "W": "#f4eefc", "M": "#3a0f2a", "g": ("#9a6fd0", 0.75), "h": ("#c4a0f0", 0.42)},
        eyes="IE", body="B", blink={"E": "#ff3b5c"}, gas="gh",
    ),
}
GRAVE = ["..KKK..", ".KSSSK.", "KSSsSSK", "KSsssSK", "KSSsSSK", "KSSSSSK", "KSSSSSK", "KKKKKKK"]
GRAVE_PAL = {"K": C["stone_k"], "S": C["stone"], "s": C["stone_d"]}


def _prep_sprite(spec):
    w = max(len(r) for r in spec["rows"])
    rows = [r.ljust(w, ".") for r in spec["rows"]]
    pal = {}
    for k, v in spec["pal"].items():
        pal[k] = (hexc(v[0]), v[1]) if isinstance(v, tuple) else (hexc(v), 1.0)
    eyes, body = spec["eyes"], spec["body"]
    closed = []
    for y, r in enumerate(rows):
        out = []
        for x, ch in enumerate(r):
            if ch in eyes:
                below = rows[y + 1][x] if y + 1 < len(rows) else "."
                out.append("K" if below not in eyes else body)
            else:
                out.append(ch)
        closed.append("".join(out))
    spec.update(rows=rows, closed=closed, pal_c=pal, w=w, h=len(rows),
                blink_c={k: hexc(v) for k, v in spec.get("blink", {}).items()})
    return spec


for _s in SPRITES.values():
    _prep_sprite(_s)


# ── optional PNG overrides (stdlib decoder: 8-bit, non-interlaced) ────
def load_png(path, max_w=16, max_h=14):
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, plte, trns = 8, b"", None, None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ, chunk = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            w, h, bd, ct, _, _, il = struct.unpack(">IIBBBBB", chunk)
        elif typ == b"PLTE":
            plte = chunk
        elif typ == b"tRNS":
            trns = chunk
        elif typ == b"IDAT":
            idat += chunk
    if bd != 8 or il or ct not in (0, 2, 3, 4, 6):
        raise ValueError("unsupported PNG (need 8-bit, non-interlaced)")
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    raw, stride, i = zlib.decompress(idat), w * bpp, 0
    prev, pix = bytearray(stride), []
    for _ in range(h):
        f = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        row = []
        for x in range(w):
            o = x * bpp
            if ct == 6:
                row.append(tuple(line[o:o + 4]))
            elif ct == 2:
                row.append((line[o], line[o + 1], line[o + 2], 255))
            elif ct == 3:
                k = line[o]
                alpha = trns[k] if trns and k < len(trns) else 255
                row.append((plte[k * 3], plte[k * 3 + 1], plte[k * 3 + 2], alpha))
            elif ct == 4:
                row.append((line[o], line[o], line[o], line[o + 1]))
            else:
                row.append((line[o], line[o], line[o], 255))
        pix.append(row)
    s = min(1.0, max_w / w, max_h / h)
    nw, nh = max(1, int(w * s)), max(1, int(h * s))
    return [[pix[min(h - 1, int(y / s))][min(w - 1, int(x / s))] for x in range(nw)] for y in range(nh)]


CUSTOM = {}
for _name in TIERS:
    _p = os.path.join(CONF_DIR, "sprites", _name.lower() + ".png")
    if os.path.exists(_p):
        try:
            CUSTOM[_name] = load_png(_p)
        except Exception as e:  # keep built-in sprite on any decode error
            sys.stderr.write(f"herdr-tower: ignoring {_p}: {e}\n")


def sprite_pixels(poke):
    """Pixel grid of (rgb, alpha) or None for a tier, honoring PNG overrides."""
    if poke in CUSTOM:
        return [[(p[:3], 1.0) if p[3] >= 128 else None for p in row] for row in CUSTOM[poke]]
    s = SPRITES[poke]
    return [[s["pal_c"].get(ch) for ch in row] for row in s["rows"]]


# ── sidebar cards: glyphs come from the "Gengar Sprites" color font ──
# (build_sprite_font.py bakes colors into Supplementary PUA-B codepoints)
CARD_SOURCE = "herdr-tower-cards"
CARD_TOKENS = [f"card{i}" for i in range(5)]
CARD_STATES = ["working", "blocked", "idle", "done", "unknown"]
CARD_BORDER = {"working": "#ffd56b", "blocked": "#ff3b5c", "idle": "#c9a8f5", "done": "#8be9b0", "unknown": "#6c6380"}
# "vl"/"bll" are the left edge drawn LEFT_SHIFT cells further left (into herdr's 2-col indent
# of rows 2+) so the card sits centered; icon tiles are likewise drawn ICON_SHIFT cells left.
BORDER_PIECES = ["v", "h", "tl", "tr", "bl", "br", "vl", "bll"]
LEFT_SHIFT, ICON_SHIFT = 2, 1
ICON_COLS, ICON_ROWS = 5, 3
GLYPH_BORDER_BASE, GLYPH_ICON_BASE = 0x100000, 0x100100
PAD = "\u2800"  # braille blank: survives herdr's whitespace trimming


def border_cp(state, piece):
    return GLYPH_BORDER_BASE + CARD_STATES.index(state) * 16 + BORDER_PIECES.index(piece)


def icon_cp(poke, r, c):
    return GLYPH_ICON_BASE + TIERS.index(poke) * 32 + r * ICON_COLS + c

# ── herdr / model data ───────────────────────────────────────────────
def herdr_json(args, timeout=4):
    out = subprocess.run([HERDR, *args], capture_output=True, text=True, timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout).strip() or f"herdr {' '.join(args)} failed")
    return json.loads(out.stdout).get("result", {})


def load_rules():
    path = os.path.join(CONF_DIR, "models.toml")
    try:
        with open(path, "rb") as f:
            cfg = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        cfg = {}
    tiers = [(t["pokemon"], [re.compile(p, re.I) for p in t.get("match", [])])
             for t in cfg.get("tier", []) if t.get("pokemon") in TIERS]
    return {"default": cfg.get("default", "Gastly"), "tiers": tiers, "effort": cfg.get("effort", {})}


def tier_for(model, effort, rules):
    if not model:
        return rules["default"], True
    base = None
    for poke, pats in rules["tiers"]:
        if any(p.search(model) for p in pats):
            base = poke
            break
    unknown = base is None
    idx = TIERS.index(base or rules["default"]) + int(rules["effort"].get((effort or "").lower(), 0))
    return TIERS[max(0, min(len(TIERS) - 1, idx))], unknown


NEW_MODEL = re.compile(rb'"newModel":"([^"]+)"')
EFFORT = re.compile(rb'"reasoningEffort":"([^"]+)"')
CUR_MODEL = re.compile(rb'"currentModel":"([^"]+)"')


class Cache:
    """Incremental per-file model scan, persisted on disk."""

    def __init__(self):
        try:
            with open(CACHE_FILE) as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault("files", {})
        self.dirty = False

    def scan(self, path):
        try:
            size = os.path.getsize(path)
        except OSError:
            return None
        ent = self.d["files"].get(path)
        if ent is None or size < ent["off"]:
            ent = {"off": 0, "model": None, "effort": None, "cur": None}
        if size > ent["off"]:
            with open(path, "rb") as f:
                f.seek(ent["off"])
                buf = f.read(size - ent["off"])
            end = buf.rfind(b"\n") + 1
            for line in buf[:end].split(b"\n"):
                if b'"session.model_change"' in line:
                    m = NEW_MODEL.search(line)
                    if m:
                        e = EFFORT.search(line)
                        ent["model"] = m.group(1).decode()
                        ent["effort"] = e.group(1).decode() if e else None
                elif b'"currentModel"' in line:
                    m = CUR_MODEL.search(line)
                    if m:
                        ent["cur"] = m.group(1).decode()
            ent["off"] += end
            self.d["files"][path] = ent
            self.dirty = True
        return ent

    def save(self):
        if not self.dirty:
            return
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = CACHE_FILE + f".{os.getpid()}"
        with open(tmp, "w") as f:
            json.dump(self.d, f)
        os.replace(tmp, CACHE_FILE)
        self.dirty = False


def _proc_info(pane):
    try:
        return herdr_json(["pane", "process-info", "--pane", pane]).get("process_info", {})
    except Exception:
        return {}


def resolve_model(a, cache):
    """Return (model, effort) for an agent from its Copilot session log, else from argv."""
    paths = []
    s = a.get("agent_session") or {}
    if s.get("value") and "copilot" in (s.get("agent", "") + s.get("source", "")):
        p = os.path.join(SESSION_DIR, s["value"], "events.jsonl")
        if os.path.exists(p):
            paths = [p]
    info = None
    if not paths:
        info = _proc_info(a["pane_id"])
        pids = {p.get("pid") for p in info.get("foreground_processes", [])}
        pids.add(info.get("foreground_process_group_id"))
        locks = [l for pid in pids if pid for l in glob.glob(os.path.join(SESSION_DIR, "*", f"inuse.{pid}.lock"))]
        cands = [os.path.join(os.path.dirname(l), "events.jsonl") for l in locks]
        paths = sorted((p for p in cands if os.path.exists(p)), key=os.path.getmtime, reverse=True)[:1]
    for p in paths:
        ent = cache.scan(p)
        if ent and (ent["model"] or ent["cur"]):
            return ent["model"] or ent["cur"], ent["effort"]
    if info is None:
        info = _proc_info(a["pane_id"])
    for proc in info.get("foreground_processes", []):
        argv = proc.get("argv") or []
        for i, arg in enumerate(argv):
            if arg in ("--model", "-m") and i + 1 < len(argv):
                return argv[i + 1], None
            if arg.startswith("--model="):
                return arg.split("=", 1)[1], None
    return None, None


def short_model(model, effort):
    if not model:
        return "unknown model"
    m = re.sub(r"^(claude|anthropic|openai)[-/]", "", model)
    return f"{m} {effort}" if effort else m


def agent_name(a, ws):
    if a.get("name"):
        return a["name"]
    title = re.sub(r"\s+-\s+GitHub Copilot$", "", a.get("terminal_title_stripped") or "").strip()
    if title:
        return title
    return ws.get(a.get("workspace_id"), ("", 0))[0] or a.get("pane_id", "?")


def collect(cache, rules, report=True):
    seq = time.time_ns()  # taken before reading state, so a late stale sync can't win
    agents = herdr_json(["agent", "list"]).get("agents", [])
    try:
        wsl = herdr_json(["workspace", "list"]).get("workspaces", [])
    except Exception:
        wsl = []
    ws = {w["workspace_id"]: (w.get("label", ""), w.get("number", 0)) for w in wsl}
    ghosts = []
    for a in agents:
        model, effort = resolve_model(a, cache)
        poke, unknown = tier_for(model, effort, rules)
        status = a.get("agent_status") or "unknown"
        ghosts.append({
            "pane": a["pane_id"], "name": agent_name(a, ws), "status": status if status in STATUS_COLOR else "unknown",
            "model": model, "effort": effort, "pokemon": poke, "unknown": unknown,
            "ws": ws.get(a.get("workspace_id"), ("", 0))[0], "ws_num": ws.get(a.get("workspace_id"), ("", 0))[1],
            "agent": a.get("agent") or "agent", "cwd": a.get("foreground_cwd") or a.get("cwd"),
            "tokens": a.get("tokens") or {},
        })
    ghosts.sort(key=lambda g: (g["ws_num"], g["pane"]))
    if report:
        sync_cards(ghosts, seq)
    cache.save()
    return ghosts


def worktree_label(cwd):
    """Linked-worktree checkout folder, else repo folder, else the folder itself (~ for home)."""
    if not cwd:
        return "?"
    here = p = os.path.realpath(cwd)
    while True:
        if os.path.exists(os.path.join(p, ".git")):
            return os.path.basename(p) or p
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return "~" if here == os.path.realpath(HOME) else (os.path.basename(here) or here)


def _cw(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def fit(text, width):
    """Clip/pad text to an exact display width, ending in an ellipsis when clipped."""
    text = re.sub(r"[\x00-\x1f\x7f]", "", text or "")
    if sum(map(_cw, text)) > width:
        out, used = [], 0
        for ch in text:
            if used + _cw(ch) > width - 1:
                break
            out.append(ch)
            used += _cw(ch)
        text = "".join(out).rstrip() + "…"
    return text + " " * (width - sum(map(_cw, text)))


def card_width():
    """Card width that fits herdr's sidebar: rows 2+ are indented 2 cols, and a scrollbar may take 1."""
    try:
        with open(os.environ.get("HERDR_CONFIG_PATH") or os.path.join(HOME, ".config", "herdr", "config.toml"), "rb") as f:
            sw = int(tomllib.load(f).get("ui", {}).get("sidebar_width", 26))
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        sw = 26
    return max(16, sw - 5)


def card_tokens(g, width):
    st = g["status"] if g["status"] in CARD_STATES else "unknown"
    b = {p: chr(border_cp(st, p)) for p in BORDER_PIECES}
    tw = width - ICON_COLS - 3
    lines = [g["name"], worktree_label(g.get("cwd")), short_model(g["model"], g["effort"])]
    rows = [b["tl"] + b["h"] * width + b["tr"]]  # row 1 starts 2 cols left of rows 2+
    for r in range(ICON_ROWS):
        icon = "".join(chr(icon_cp(g["pokemon"], r, c)) for c in range(ICON_COLS))
        rows.append(b["vl"] + icon + fit(lines[r], tw) + " " + b["v"])
    rows.append(b["bll"] + b["h"] * (width - 2) + b["br"])
    return dict(zip(CARD_TOKENS, rows))


def sync_cards(ghosts, seq):
    """Publish $card0..$card4 for every agent whose card changed."""
    width = card_width()
    for g in ghosts:
        want, have = card_tokens(g, width), g.get("tokens") or {}
        try:
            if any(have.get(k) != v for k, v in want.items()):
                args = [HERDR, "pane", "report-metadata", g["pane"], "--source", CARD_SOURCE, "--seq", str(seq)]
                for k, v in want.items():
                    args += ["--token", f"{k}={v}"]
                subprocess.run(args, capture_output=True, timeout=3)
            legacy = [k for k in ("pokemon", "model") if k in have]  # pre-card tokens
            if legacy:
                args = [HERDR, "pane", "report-metadata", g["pane"], "--source", META_SOURCE]
                for k in legacy:
                    args += ["--clear-token", k]
                subprocess.run(args, capture_output=True, timeout=3)
        except Exception:
            continue


def cmd_sidebar_sync():
    try:
        collect(Cache(), load_rules())
    except Exception as e:
        sys.exit(f"herdr-tower: sidebar sync failed: {e}")


DEMO = [
    {"pane": "demo:1", "name": "arch-planner", "status": "working", "model": "claude-opus-5.5", "effort": "high"},
    {"pane": "demo:2", "name": "arch-reviewer", "status": "blocked", "model": "claude-sonnet-5.5", "effort": "medium"},
    {"pane": "demo:3", "name": "mf4-planner", "status": "done", "model": "gpt-6-sol", "effort": None},
    {"pane": "demo:4", "name": "mf4-reviewer", "status": "idle", "model": "claude-haiku-5.5", "effort": None},
    {"pane": "demo:5", "name": "scout", "status": "working", "model": "gemini-3.8-flash", "effort": None},
    {"pane": "demo:6", "name": "mystery", "status": "unknown", "model": None, "effort": None},
]


def demo_ghosts(rules):
    out = []
    for i, d in enumerate(DEMO):
        poke, unknown = tier_for(d["model"], d["effort"], rules)
        out.append(dict(d, pokemon=poke, unknown=unknown, ws=f"demo {i // 2 + 1}", ws_num=i // 2, agent="copilot"))
    return out


# ── scene rendering ──────────────────────────────────────────────────
SLOT_W, SLOT_H = 20, 11
SPEED, HOME_SPEED = 9.0, 12.0  # px/s (half-block pixels)
BOX_H = 4


class Scene:
    def __init__(self):
        self.key = None
        self.mot, self.last_t = {}, None

    def motion(self, lay, ghosts, t, W):
        """Working ghosts wander the floor, blocked ones freeze in place, the rest float home."""
        dt = 0.0 if self.last_t is None else min(0.25, max(0.0, t - self.last_t))
        self.last_t = t
        xmin, xmax = 1.0, float(W - SLOT_W - 1)
        ymin, ymax = lay["top"] * 2.0, (lay["bottom"] - SLOT_H) * 2.0
        cur = {}
        for gi, (cx, cy) in lay["slots"].items():
            key = ghosts[gi]["pane"]
            m = self.mot.get(key) or dict(x=float(cx), y=cy * 2.0, vx=0.0, vy=0.0, tx=None, ty=None,
                                         face=1, trail=[], tt=0.0, rng=random.Random(key))
            m.update(gi=gi, hx=float(cx), hy=cy * 2.0, st=ghosts[gi]["status"])
            cur[key] = m
        self.mot = cur
        ms = list(cur.values())
        for m in ms:
            st = m["st"]
            if st == "blocked":
                m["vx"] = m["vy"] = 0.0
            elif st == "working" and xmax > xmin and ymax >= ymin:
                if m["tx"] is None or math.hypot(m["tx"] - m["x"], m["ty"] - m["y"]) < 2:
                    best, bd = None, -1.0
                    for _ in range(10):
                        tx, ty = m["rng"].uniform(xmin, xmax), m["rng"].uniform(ymin, ymax)
                        d = min([math.hypot((o["x"] - tx) / SLOT_W, (o["y"] - ty) / (SLOT_H * 2)) for o in ms if o is not m] or [9])
                        if d > bd:
                            best, bd = (tx, ty), d
                    m["tx"], m["ty"] = best
                dx, dy = m["tx"] - m["x"], m["ty"] - m["y"]
                d = math.hypot(dx, dy) or 1.0
                wob = math.sin(t * 1.3 + m["gi"] * 2.1) * 0.35
                dvx, dvy = dx / d * SPEED - dy / d * SPEED * wob, dy / d * SPEED * 0.6 + dx / d * SPEED * wob * 0.6
                for o in ms:  # keep a little personal space
                    if o is m:
                        continue
                    ox, oy = m["x"] - o["x"], m["y"] - o["y"]
                    if abs(ox) < SLOT_W and abs(oy) < SLOT_H * 2:
                        k = (1 - abs(ox) / SLOT_W) * (1 - abs(oy) / (SLOT_H * 2)) * 45
                        dvx += math.copysign(k, ox or (m["gi"] - o["gi"]))
                        dvy += math.copysign(k * 0.6, oy or 1)
                        if k > 12:
                            m["tx"] = None  # bumped into someone: wander elsewhere
                f = min(1.0, dt * 2.5)
                m["vx"] += (dvx - m["vx"]) * f
                m["vy"] += (dvy - m["vy"]) * f
                if m["tx"] is None:
                    m["tx"], m["ty"] = m["x"], m["y"]
            else:
                m["tx"] = None
                dx, dy = m["hx"] - m["x"], m["hy"] - m["y"]
                d = math.hypot(dx, dy)
                if d < 0.6:
                    m["x"], m["y"], m["vx"], m["vy"] = m["hx"], m["hy"], 0.0, 0.0
                else:
                    sp = min(HOME_SPEED, d * 2.5)
                    m["vx"], m["vy"] = dx / d * sp, dy / d * sp
            m["x"] = min(max(m["x"] + m["vx"] * dt, min(xmin, m["hx"])), max(xmax, m["hx"]))
            m["y"] = min(max(m["y"] + m["vy"] * dt, min(ymin, m["hy"])), max(ymax, m["hy"]))
            if abs(m["vx"]) > 1.5:
                m["face"] = 1 if m["vx"] > 0 else -1
            m["tt"] += dt
            if m["tt"] >= 0.15:
                m["tt"] = 0.0
                if st == "working" and math.hypot(m["vx"], m["vy"]) > 1:
                    m["trail"] = (m["trail"] + [(m["x"], m["y"])])[-9:]
                elif m["trail"]:
                    m["trail"].pop(0)
        return sorted(ms, key=lambda m: m["y"])

    def layout(self, cols, rows, n, page):
        wall_rows = 5 if rows >= 26 else 3
        top, bottom = wall_rows, rows - BOX_H
        area_w, area_h = cols - 2, bottom - top
        if area_w < SLOT_W - 4 or area_h < SLOT_H:
            return None
        gc, gr = max(1, area_w // SLOT_W), max(1, area_h // SLOT_H)
        cap = gc * gr
        pages = max(1, math.ceil(n / cap))
        page = min(page, pages - 1)
        shown = list(range(page * cap, min(n, (page + 1) * cap)))
        used_r = max(1, math.ceil(len(shown) / gc)) if shown else 1
        used_c = min(gc, len(shown)) if shown else 1
        ox = 1 + (area_w - used_c * SLOT_W) // 2
        oy = top + (area_h - used_r * SLOT_H) // 2
        slots = {}
        for k, gi in enumerate(shown):
            r, c = divmod(k, gc)
            j = round((noise(gi, 3, 11) - 0.5) * 2)
            slots[gi] = (ox + c * SLOT_W + j, oy + r * SLOT_H)
        return dict(wall_rows=wall_rows, top=top, bottom=bottom, gc=gc, cap=cap, pages=pages, page=page, slots=slots)

    def background(self, W, H, wall_h, floor_end, slots):
        key = (W, H, wall_h, floor_end, tuple(sorted(slots.values())))
        if key == self.key:
            return
        self.key = key
        px = [C["night"]] * (W * H)
        for y in range(H):
            row = y * W
            for x in range(W):
                if y < wall_h:
                    if y == 0:
                        col = C["mortar"]
                    elif y == wall_h - 1:
                        col = C["haze"]
                    else:
                        off = 5 if (y // 3) % 2 else 0
                        col = C["mortar"] if y % 3 == 0 or (x + off) % 10 == 0 else mul(C["brick"], 0.9 + noise(x // 10, y // 3, 1) * 0.25)
                else:
                    fy = y - wall_h
                    if x % 8 == 0 or fy % 8 == 0:
                        col = C["grout"]
                    else:
                        tx, ty = x // 8, fy // 8
                        col = C["tile_a"] if (tx + ty) % 2 else C["tile_b"]
                        col = mul(col, 0.94 + noise(x, y, 2) * 0.1)
                        if noise(tx, ty, 5) < 0.12 and (x % 8) - (fy % 8) == int(noise(tx, ty, 6) * 4) - 1:
                            col = C["grout"]
                px[row + x] = col
        # windows with a night sky (+ one moon)
        self.candles = []
        win_x = list(range(14, W - 12, 48)) if wall_h >= 8 else []
        for k, wx in enumerate(win_x):
            for yy in range(2, wall_h - 2):
                for xx in range(wx, wx + 9):
                    edge = xx in (wx, wx + 8) or yy == wall_h - 3
                    if yy == 2 and xx in (wx, wx + 1, wx + 7, wx + 8):
                        continue
                    if yy == 2 or edge:
                        px[yy * W + xx] = C["haze"]
                    else:
                        px[yy * W + xx] = C["text"] if noise(xx, yy, 9) > 0.93 else C["sky"]
            if k == 0 and wall_h >= 9:
                for dy, row in enumerate((".MM", "MM.", "MM.", ".MM")):
                    for dx, ch in enumerate(row):
                        if ch == "M":
                            px[(3 + dy) * W + wx + 3 + dx] = C["moon"]
        for k, cx in enumerate(range(6, W - 4, 24)):
            if any(wx - 2 <= cx <= wx + 10 for wx in win_x) or wall_h < 6:
                continue
            for yy in (wall_h - 4, wall_h - 3, wall_h - 2):
                px[yy * W + cx] = C["candle"]
            for xx in (cx - 1, cx, cx + 1):
                px[(wall_h - 1) * W + xx] = C["brass"]
            ghostfire = k % 2 == 1
            glow = []
            r = 14
            for yy in range(max(0, wall_h - 6 - r), min(floor_end, wall_h - 6 + r)):
                for xx in range(max(0, cx - r * 2), min(W, cx + r * 2)):
                    d = math.hypot((xx - cx) / 2.0, yy - (wall_h - 6)) / r
                    if d < 1:
                        glow.append((yy * W + xx, (1 - d) ** 2 * 0.22))
            self.candles.append((cx, wall_h - 6, ghostfire, glow, noise(cx, 1, 4) * 6.28))
        # stairs going up (top-right corner of the floor)
        sx0 = W - 14
        for yy in range(wall_h, min(floor_end, wall_h + 10)):
            for xx in range(sx0, W - 2):
                step = (yy - wall_h) // 2
                px[yy * W + xx] = mul(C["stone"], 0.55 + 0.08 * (5 - step)) if (yy - wall_h) % 2 == 0 else mul(C["stone_d"], 0.6)
        # gravestones, kept away from ghost slots
        occupied = [((sx - 1), (sy * 2) - 2, sx + SLOT_W, (sy + SLOT_H) * 2) for sx, sy in slots.values()]
        for gy in range(wall_h + 6, floor_end - 10, 13):
            for gx in range(3, W - 10, 15):
                if noise(gx, gy, 7) > 0.33:
                    continue
                if any(x0 <= gx + 7 and gx <= x1 and y0 <= gy + 9 and gy <= y1 for x0, y0, x1, y1 in occupied):
                    continue
                for xx in range(gx - 1, gx + 8):
                    if 0 <= xx < W and gy + 8 < H:
                        px[(gy + 8) * W + xx] = mix(px[(gy + 8) * W + xx], C["void"], 0.6)
                for yy, row in enumerate(GRAVE):
                    for xx, ch in enumerate(row):
                        if ch != ".":
                            px[(gy + yy) * W + gx + xx] = GRAVE_PAL[ch]
        # vignette
        for y in range(H):
            dy = (y - H / 2) / (H / 2)
            for x in range(W):
                dx = (x - W / 2) / (W / 2)
                f = 1 - 0.38 * (dx * dx * 0.55 + dy * dy * 0.75)
                px[y * W + x] = mul(px[y * W + x], max(0.45, f))
        # bake the steady part of the candle glow; only the bright core flickers per frame
        baked = []
        for cx, cy, ghostfire, glow, ph in self.candles:
            gcol = C["blue"] if ghostfire else C["peach"]
            for i, w in glow:
                px[i] = add(px[i], gcol, w * 0.6)
            baked.append((cx, cy, ghostfire, [(i, w) for i, w in glow if w > 0.05], ph))
        self.candles = baked
        self.bg = px

    def render(self, cols, rows, ghosts, sel, page, t, flash=None):
        W, H = cols, rows * 2
        lay = self.layout(cols, rows, len(ghosts), page)
        if lay is None:
            return self.render_list(cols, rows, ghosts, sel, flash), None
        wall_h = lay["wall_rows"] * 2
        floor_end = lay["bottom"] * 2
        self.background(W, H, wall_h, floor_end, lay["slots"])
        px = list(self.bg)
        # candles + glow
        for cx, cy, ghostfire, glow, ph in self.candles:
            flick = 0.75 + 0.25 * math.sin(t * 9 + ph) * math.sin(t * 3.7 + ph * 2)  # 0.5..1.0
            gcol = C["blue"] if ghostfire else C["peach"]
            for i, w in glow:
                px[i] = add(px[i], gcol, w * (flick - 0.6))
            core = C["text"] if ghostfire else C["gold"]
            px[cy * W + cx] = mix(gcol, core, 0.5 + 0.5 * flick)
            px[(cy - 1) * W + cx + (1 if math.sin(t * 6 + ph) > 0.6 else 0)] = mix(gcol, C["night"], 0.3 * (1 - flick))
            px[(cy + 1) * W + cx] = core
        # drifting fog
        sx = [math.sin(x * 0.09 + t * 0.6) for x in range(W)]
        sy = [math.sin(y * 0.23 - t * 0.4) for y in range(H)]
        sd = [math.sin(k * 0.05 + t * 0.25) for k in range(W + H)]
        fog = C["fog"]
        for y in range(wall_h, floor_end):
            row, syy = y * W, sy[y]
            for x in range(W):
                f = sx[x] + syy + sd[x + y]
                if f > 1.25:
                    i = row + x
                    px[i] = mix(px[i], fog, min(0.2, (f - 1.25) * 0.16))
        # ghosts (drawn back-to-front so lower ones overlap upper ones)
        boxes, labels = [], []
        for m in self.motion(lay, ghosts, t, W):
            gi = m["gi"]
            ax, ay = int(round(m["x"])), int(round(m["y"]))
            boxes.append((gi, (ax, ay // 2, ax + SLOT_W - 1, ay // 2 + SLOT_H - 1)))
            labels.append((gi == sel, self.draw_ghost(px, W, H, ghosts[gi], gi, ax, ay, t, gi == sel, m)))
        labels = [lab for _, lab in sorted(labels, key=lambda x: x[0])]
        cells = to_cells(px, W, rows)
        put = lambda *a, **k: put_text(cells, px, W, rows, *a, **k)
        # header on the wall
        title = " \U000f02a0 POKéMON TOWER \U000f02a0 "
        trow = 0 if lay["wall_rows"] < 5 else 1
        tx = (W - len(title)) // 2
        put(trow, tx, title, C["lav"], bold=True)
        counts = {p: sum(1 for g in ghosts if g["pokemon"] == p) for p in TIERS}
        stat = "  ".join(f"{p}×{counts[p]}" for p in reversed(TIERS) if counts[p]) or "no ghosts"
        floor = f" {lay['page'] + 1}F "
        put(0, 1, floor, C["gold"], bold=True)
        if trow or W - len(stat) - 2 > tx + len(title):
            put(0, W - len(stat) - 2, f" {stat} ", C["sub"])
        for lab in labels:
            for (r, x, text, fg, bg, bold) in lab:
                put(r, x, text, fg, bg=bg, bold=bold)
        self.dialog(cells, px, W, rows, ghosts, sel, lay, t, flash)
        return cells, dict(lay, boxes=boxes[::-1])

    def draw_ghost(self, px, W, H, g, gi, ax, ay, t, selected, m):
        poke, st = g["pokemon"], g["status"]
        spec = SPRITES[poke]
        custom = CUSTOM.get(poke)
        sw, sh = (len(custom[0]), len(custom)) if custom else (spec["w"], spec["h"])
        ph = noise(gi, 1, 3) * 6.28
        moving = math.hypot(m["vx"], m["vy"]) > 1
        bob = {"working": math.sin(t * 6 + ph) * 1.2, "idle": math.sin(t * 1.1 + ph) * 0.6,
               "done": math.sin(t * 2 + ph) * 1.0, "blocked": 0.0}.get(st, math.sin(t * 1.5 + ph) * 0.8)
        drift = 0 if st in ("blocked", "working") or moving else round(math.sin(t * 0.35 + ph))
        ox = ax + (SLOT_W - sw) // 2 + drift
        base_y = ay + 2 + (14 - sh) // 2
        oy = base_y + round(-abs(bob) if st == "working" else bob)
        floor_y = ay + 16
        mcx = ax + SLOT_W // 2 + drift
        tint = TIER_COLOR[poke]
        # ectoplasm trail left behind while wandering
        for k, (tx, ty) in enumerate(m["trail"]):
            a = 0.12 + 0.3 * (k + 1) / len(m["trail"])
            cxp, cyp = int(tx) + SLOT_W // 2, int(ty) + 2 + sh // 2 + 3
            for dx, dy, w in ((0, 0, 1.0), (1, 0, 0.5), (-1, 0, 0.5), (0, 1, 0.4)):
                xx, yy = cxp + dx, cyp + dy
                if 0 <= xx < W and 0 <= yy < H:
                    px[yy * W + xx] = mix(px[yy * W + xx], tint, a * w)
        # shadow + selection ring
        lift = max(0.0, base_y - oy) / 3
        rx, ry = 5 - lift, 1.3
        for yy in range(int(floor_y - 3), int(floor_y + 4)):
            for xx in range(int(mcx - 9), int(mcx + 10)):
                if not (0 <= xx < W and 0 <= yy < H):
                    continue
                d = ((xx - mcx) / rx) ** 2 + ((yy - floor_y) / ry) ** 2
                i = yy * W + xx
                if d < 1:
                    px[i] = mix(px[i], C["void"], 0.55)
                if selected:
                    rd = ((xx - mcx) / 8.5) ** 2 + ((yy - floor_y) / 1.7) ** 2
                    if 0.68 < rd < 1.18:
                        px[i] = mix(px[i], C["lav"], 0.55 + 0.35 * math.sin(t * 5))
        flip = m["face"] < 0
        if custom:
            dim = 0.65 if st == "idle" else 1.0
            for y, row in enumerate(custom):
                for x, (r, gg, b, a) in enumerate(row[::-1] if flip else row):
                    xx, yy = ox + x, oy + y
                    if a >= 128 and 0 <= xx < W and 0 <= yy < H:
                        px[yy * W + xx] = mul((r, gg, b), dim)
        else:
            rows = spec["closed"] if st == "idle" or (st != "blocked" and noise(gi, int(t * 2), 8) < 0.03) else spec["rows"]
            pal = spec["pal_c"]
            blink = spec["blink_c"] if st == "blocked" and int(t * 4) % 2 else {}
            gas = spec.get("gas", "")
            for y, row in enumerate(rows):
                yy = oy + y
                if not 0 <= yy < H:
                    continue
                for x, ch in enumerate(row[::-1] if flip else row):
                    if ch == ".":
                        continue
                    xx = ox + x
                    if not 0 <= xx < W:
                        continue
                    col, a = pal[ch]
                    if ch in blink:
                        col = blink[ch]
                    if ch in gas:
                        a *= 0.55 + 0.45 * math.sin((0 if st == "blocked" else t * 5) + (x + y) * 0.9 + ph)
                        if a < 0.08:
                            continue
                    i = yy * W + xx
                    px[i] = col if a >= 1 else mix(px[i], col, a)
            if "hand" in spec:
                hb = 0.0 if st == "blocked" else math.sin(t * (6 if moving else 3) + ph + 1.5) * 1.2
                for side, hx in ((0, ox - 3), (1, ox + sw - 1)):
                    hy = oy + 6 + round(hb if side else -hb)
                    for y, row in enumerate(spec["hand"]):
                        for x, ch in enumerate(row[::-1] if side else row):
                            xx, yy = hx + x, hy + y
                            if ch != "." and 0 <= xx < W and 0 <= yy < H:
                                px[yy * W + xx] = pal[ch][0]
        if st == "done":
            for k in range(3):
                ang = t * 2 + k * 2.09
                sxp, syp = int(mcx + math.cos(ang) * 10), int(oy + sh / 2 + math.sin(ang) * 6)
                tw = C["gold"] if (int(t * 4) + k) % 2 else C["text"]
                for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                    if 0 <= sxp + dx < W and 0 <= syp + dy < H:
                        px[(syp + dy) * W + sxp + dx] = tw if (dx, dy) == (0, 0) else mix(tw, C["gold"], 0.5)
        # speech bubble (cell overlay) + tail pixel
        lab = []
        cy = ay // 2
        emote = {"blocked": "!", "working": "•" * (1 + int(t * 3) % 3), "done": "\uf005",
                 "idle": "z" + "Z" * (int(t * 1.5) % 3), "unknown": "?"}.get(st, "?")
        if g.get("unknown") and st != "blocked":
            emote = "?" if st == "unknown" else emote + "?"
        brow = cy - (1 if st == "idle" and int(t * 1.5) % 3 == 2 else 0)
        bx = ox + sw - 3
        tail_y = (brow + 1) * 2
        if 0 <= tail_y < H and 0 <= bx + 1 < W:
            px[tail_y * W + bx + 1] = C["paper"]
        fg = STATUS_COLOR.get(st, C["sub"])
        if st == "blocked" and int(t * 4) % 2:
            fg = C["paper"]
            bubble = C["red"]
        else:
            bubble = C["paper"]
        lab.append((brow, bx - 1, "\ue0b6", bubble, None, False))
        lab.append((brow, bx, f" {emote} ", fg if st != "idle" else C["haze"], bubble, True))
        lab.append((brow, bx + len(emote) + 2, "\ue0b4", bubble, None, False))
        # name + model labels
        name = g["name"]
        maxw = SLOT_W - 4
        if len(name) > maxw:
            name = name[: maxw - 1] + "…"
        nx = ax + (SLOT_W - len(name)) // 2
        nrow = cy + 9
        if selected:
            lab.append((nrow, nx - 2, "▶ " + name + " ", C["text"], C["haze"], True))
        else:
            lab.append((nrow, nx, name, tint, None, True))
        eff = {"medium": "med", "minimal": "min"}.get(g["effort"] or "", g["effort"])
        sub = short_model(g["model"], eff)
        if len(sub) + len(poke) + 3 <= SLOT_W - 2:
            sub = f"{poke} · {sub}"
        if len(sub) > SLOT_W - 2:
            sub = sub[: SLOT_W - 3] + "…"
        lab.append((nrow + 1, ax + (SLOT_W - len(sub)) // 2, sub, C["dim"] if not selected else C["sub"], None, False))
        return lab

    def dialog(self, cells, px, W, rows, ghosts, sel, lay, t, flash):
        top = rows - BOX_H
        bg, fg, border = C["paper"], C["ink"], C["haze"]
        inner = W - 4
        hint = " ←↑↓→ select · enter/click jump · tab floor · r refresh · q quit "
        lines = ["╭" + "─" * (W - 4) + "╮", "", "", "╰" + "─" * (W - 4) + "╯"]
        if len(hint) < W - 8:
            pos = W - 4 - len(hint) - 2
            lines[3] = "╰" + "─" * pos + hint + "──╯"
        for r, l in enumerate(lines):
            if l:
                put_text(cells, px, W, rows, top + r, 1, l, border, bg=C["night"], bold=False)
            else:
                put_text(cells, px, W, rows, top + r, 1, "│", border, bg=C["night"])
                put_text(cells, px, W, rows, top + r, 2, " " * (W - 4), fg, bg=bg)
                put_text(cells, px, W, rows, top + r, W - 2, "│", border, bg=C["night"])
        if flash:
            l1, l2, c1 = flash, "", C["mauve"]
        elif not ghosts:
            l1, l2, c1 = "The tower is quiet… no agents are haunting this floor.", "Start an agent in any pane and it will appear here!", fg
        else:
            g = ghosts[sel]
            verb = {"blocked": "is BLOCKED and needs you!", "working": "is working hard…", "done": "has finished its task!",
                    "idle": "is fast asleep. Zzz…", "unknown": "is acting mysterious…"}[g["status"]]
            l1 = f"{g['pokemon'].upper()} {g['name']} {verb}"
            l2 = f"{short_model(g['model'], g['effort'])} · {g['ws'] or g['pane']} · {g['pane']}"
            if lay["pages"] > 1:
                l2 += f" · floor {lay['page'] + 1}/{lay['pages']} (tab)"
            c1 = STATUS_COLOR[g["status"]] if g["status"] in ("blocked",) else fg
        put_text(cells, px, W, rows, top + 1, 3, l1[:inner - 2], c1, bg=bg, bold=True)
        put_text(cells, px, W, rows, top + 2, 3, l2[:inner - 4], C["haze"], bg=bg)
        if int(t * 2) % 2:
            put_text(cells, px, W, rows, top + 2, W - 4, "▼", C["red"], bg=bg)

    def render_list(self, cols, rows, ghosts, sel, flash):
        cells = [(" ", C["text"], C["night"], False)] * (cols * rows)
        put_text(cells, None, cols, rows, 0, 0, " POKéMON TOWER "[:cols], C["lav"], bg=C["night"], bold=True)
        for k, g in enumerate(ghosts[: rows - 2]):
            mark = "▶" if k == sel else " "
            s = f"{mark} {g['pokemon'][:7]:7} {g['status'][:7]:7} {g['name']}"
            put_text(cells, None, cols, rows, k + 1, 0, s[:cols], STATUS_COLOR[g["status"]] if k == sel else TIER_COLOR[g["pokemon"]],
                     bg=C["haze"] if k == sel else C["night"], bold=k == sel)
        if flash:
            put_text(cells, None, cols, rows, rows - 1, 0, flash[:cols], C["gold"], bg=C["night"])
        return cells


def to_cells(px, W, rows):
    cells = [None] * (W * rows)
    for r in range(rows):
        top, bot = 2 * r * W, (2 * r + 1) * W
        for x in range(W):
            a, b = px[top + x], px[bot + x]
            cells[r * W + x] = (" ", a, a, False) if a == b else ("▀", a, b, False)
    return cells


def put_text(cells, px, W, rows, r, x, text, fg, bg=None, bold=False):
    if not 0 <= r < rows:
        return
    for ch in text:
        if 0 <= x < W:
            if bg is None:
                if px is not None:
                    a, b = px[2 * r * W + x], px[(2 * r + 1) * W + x]
                    cbg = mul(mix(a, b, 0.5), 0.45)
                else:
                    cbg = cells[r * W + x][2]
            else:
                cbg = bg
            cells[r * W + x] = (ch, fg, cbg, bold)
        x += 1


class Term:
    def __init__(self):
        self.prev, self.size = None, None
        self.fd = sys.stdin.fileno()

    def __enter__(self):
        self.old = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        self.w("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[?1000h\x1b[?1003h\x1b[?1006h\x1b[?1004h\x1b[2J")
        return self

    def __exit__(self, *exc):
        self.w("\x1b[?1004l\x1b[?1006l\x1b[?1003l\x1b[?1000l\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def w(self, s):
        os.write(sys.stdout.fileno(), s.encode())

    def draw(self, cells, cols, rows):
        if self.size != (cols, rows):
            self.prev, self.size = None, (cols, rows)
            self.w("\x1b[0m\x1b[2J")
        self.w(frame_ansi(cells, cols, self.prev))
        self.prev = cells


def frame_ansi(cells, cols, prev=None):
    out = ["\x1b[?2026h"]
    pos, cfg, cbg, cb = -1, None, None, None
    for i, c in enumerate(cells):
        if prev is not None and prev[i] == c:
            continue
        if i != pos:
            y, x = divmod(i, cols)
            out.append(f"\x1b[{y + 1};{x + 1}H")
        ch, fg, bg, b = c
        if b != cb:
            out.append("\x1b[1m" if b else "\x1b[22m")
            cb = b
        if fg != cfg and ch != " ":
            out.append("\x1b[38;2;%d;%d;%dm" % fg)
            cfg = fg
        if bg != cbg:
            out.append("\x1b[48;2;%d;%d;%dm" % bg)
            cbg = bg
        out.append(ch)
        pos = i + 1
    out.append("\x1b[0m\x1b[?2026l")
    return "".join(out)


INPUT = re.compile(rb"\x1b\[<(\d+);(\d+);(\d+)([Mm])|\x1b\[([ABCDZIO])|\x1bO([ABCD])|\x1b|.", re.S)


class App:
    def __init__(self, demo=False):
        self.demo, self.rules, self.cache = demo, load_rules(), Cache()
        self.ghosts, self.err, self.sel, self.page = [], None, 0, 0
        self.flash, self.flash_until = None, 0
        self.lock, self.wake, self.stop = threading.Lock(), threading.Event(), False
        self.scene, self.lay = Scene(), None
        self.sel_pane = None
        self.my_pane, self.visible = os.environ.get("HERDR_PANE_ID"), True

    def on_screen(self):
        """Is our pane's workspace + tab the one being shown? (no point animating otherwise)"""
        if not self.my_pane:
            return True
        try:
            pane = herdr_json(["pane", "get", self.my_pane], timeout=2).get("pane", {})
            ws = herdr_json(["workspace", "list"], timeout=2).get("workspaces", [])
            w = next((w for w in ws if w.get("workspace_id") == pane.get("workspace_id")), None)
            return w is None or bool(w.get("focused") and w.get("active_tab_id") == pane.get("tab_id"))
        except Exception:
            return True

    def poll(self):
        k = 0
        while not self.stop:
            if k % 3 == 0:
                try:
                    g = demo_ghosts(self.rules) if self.demo else collect(self.cache, self.rules)
                    with self.lock:
                        self.ghosts, self.err = g, None
                        if self.sel_pane:
                            idx = next((k for k, x in enumerate(g) if x["pane"] == self.sel_pane), None)
                            if idx is not None:
                                self.sel = idx
                        self.sel = min(self.sel, max(0, len(g) - 1))
                except Exception as e:
                    with self.lock:
                        self.err = str(e)
            self.visible = self.on_screen()
            k += 1
            if self.wake.wait(0.5):
                k = 0
            self.wake.clear()

    def say(self, msg, secs=2.5):
        self.flash, self.flash_until = msg, time.monotonic() + secs

    def select(self, idx):
        if self.ghosts:
            self.sel = max(0, min(len(self.ghosts) - 1, idx))
            self.sel_pane = self.ghosts[self.sel]["pane"]
            if self.lay:
                self.page = self.sel // self.lay["cap"]

    def jump(self, idx):
        if not 0 <= idx < len(self.ghosts):
            return
        g = self.ghosts[idx]
        self.select(idx)
        if self.demo:
            self.say(f"{g['pokemon'].upper()} used TELEPORT! (demo: would focus {g['pane']})")
            return
        r = subprocess.run([HERDR, "agent", "focus", g["pane"]], capture_output=True, text=True)
        if r.returncode == 0:
            self.say(f"{g['pokemon'].upper()} used TELEPORT! → {g['name']}")
        else:
            self.say(f"The jump failed… {(r.stderr or r.stdout).strip()[:80]}")

    def handle(self, buf):
        for m in INPUT.finditer(buf):
            if m.group(1):
                b, x, y, kind = int(m.group(1)), int(m.group(2)) - 1, int(m.group(3)) - 1, m.group(4)
                hit = self.hit(x, y)
                if b & 64:
                    self.turn_page(-1 if b & 1 == 0 else 1)
                elif b & 32:
                    if hit is not None and hit != self.sel:
                        self.select(hit)
                elif kind == b"M" and b & 3 == 0 and hit is not None:
                    self.jump(hit)
                continue
            if m.group(5) in (b"I", b"O"):  # focus in/out reports (?1004)
                if m.group(5) == b"I":
                    self.visible = True
                    self.wake.set()
                continue
            key = m.group(5) or m.group(6) or m.group(0)
            gc = self.lay["gc"] if self.lay else 1
            if key in (b"q", b"\x03"):
                self.stop = True
            elif key in (b"\r", b"\n", b" "):
                self.jump(self.sel)
            elif key in (b"C", b"l"):
                self.select(self.sel + 1)
            elif key in (b"D", b"h"):
                self.select(self.sel - 1)
            elif key in (b"B", b"j"):
                self.select(self.sel + gc)
            elif key in (b"A", b"k"):
                self.select(self.sel - gc)
            elif key in (b"\t", b"n"):
                self.turn_page(1)
            elif key in (b"Z", b"p"):
                self.turn_page(-1)
            elif key == b"r":
                self.wake.set()
                self.say("You looked around the floor…", 1.2)

    def turn_page(self, d):
        if self.lay and self.lay["pages"] > 1:
            self.page = (self.lay["page"] + d) % self.lay["pages"]
            self.select(self.page * self.lay["cap"])

    def hit(self, x, y):
        if not self.lay:
            return None
        for gi, (x0, y0, x1, y1) in self.lay["boxes"]:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return gi
        return None

    def frame(self, cols, rows, t):
        with self.lock:
            ghosts, err = list(self.ghosts), self.err
        flash = self.flash if time.monotonic() < self.flash_until else None
        if err and not ghosts:
            flash = f"Can't reach herdr: {err[:70]}"
        sel = min(self.sel, max(0, len(ghosts) - 1))
        cells, lay = self.scene.render(cols, rows, ghosts, sel, self.page, t, flash)
        self.lay = lay
        return cells

    def run(self):
        threading.Thread(target=self.poll, daemon=True).start()
        resized = []
        signal.signal(signal.SIGWINCH, lambda *_: resized.append(1))
        t0 = time.monotonic()
        with Term() as term:
            while not self.stop:
                start = time.monotonic()
                if self.visible:
                    cols, rows = shutil.get_terminal_size((100, 30))
                    term.draw(self.frame(cols, rows, start - t0), cols, rows)
                timeout = max(0.0, (1 / FPS if self.visible else 0.25) - (time.monotonic() - start))
                r, _, _ = select.select([term.fd], [], [], timeout)
                if r:
                    try:
                        self.handle(os.read(term.fd, 4096))
                    except OSError:
                        pass


def cmd_status_line():
    cache, rules = Cache(), load_rules()
    try:
        ghosts = collect(cache, rules)
    except Exception:
        return
    counts = {p: sum(1 for g in ghosts if g["pokemon"] == p) for p in TIERS}
    parts = [f"{p}×{counts[p]}" for p in reversed(TIERS) if counts[p]]
    blocked = sum(1 for g in ghosts if g["status"] == "blocked")
    working = sum(1 for g in ghosts if g["status"] == "working")
    s = " ".join(parts) or "no ghosts"
    if working:
        s += f" · {working}• working"
    if blocked:
        s += f" · {blocked}! waiting"
    print(s)


def cmd_open():
    wsl = herdr_json(["workspace", "list"]).get("workspaces", [])
    ws = next((w for w in wsl if w.get("label") == WORKSPACE_LABEL), None)
    if ws is None:
        res = herdr_json(["workspace", "create", "--label", WORKSPACE_LABEL, "--cwd", HOME, "--focus"])
        pane = res.get("root_pane", {}).get("pane_id")
        running = False
    else:
        herdr_json(["workspace", "focus", ws["workspace_id"]])
        panes = herdr_json(["pane", "list", "--workspace", ws["workspace_id"]]).get("panes", [])
        pane, running = (panes[0]["pane_id"] if panes else None), False
        for p in panes:
            info = _proc_info(p["pane_id"])
            if any("herdr_tower" in (fp.get("cmdline") or "") for fp in info.get("foreground_processes", [])):
                running = True
                break
    if pane and not running:
        subprocess.run([HERDR, "pane", "run", pane, f"exec {SELF}"], capture_output=True)


def cmd_snapshot(spec, demo=True):
    cols, rows = (int(v) for v in spec.lower().split("x"))
    app = App(demo=demo)
    app.ghosts = demo_ghosts(app.rules) if demo else collect(app.cache, app.rules, report=False)
    sys.stdout.write(frame_ansi(app.frame(cols, rows, 1.3), cols).replace("\x1b[?2026h", "").replace("\x1b[?2026l", ""))
    sys.stdout.write("\x1b[0m\n")


def main(argv):
    if "--help" in argv or "-h" in argv:
        print(__doc__)
    elif "--status-line" in argv:
        cmd_status_line()
    elif "--sidebar-sync" in argv:
        cmd_sidebar_sync()
    elif "--open" in argv:
        cmd_open()
    elif "--snapshot" in argv:
        cmd_snapshot(argv[argv.index("--snapshot") + 1], demo="--live" not in argv)
    else:
        if not sys.stdin.isatty():
            sys.exit("herdr-tower needs a terminal")
        App(demo="--demo" in argv).run()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        pass
