#!/usr/bin/env python3
"""Merge herdr/theme.toml into a herdr config.toml.

usage: merge_config.py THEME CONFIG BACKUP

- No config yet, or no shared top-level tables -> append the theme text as-is (keeps comments).
- Shared tables ([theme], [ui], [keys] ...) -> back up CONFIG to BACKUP, deep-merge
  (theme values win; [[keys.command]] entries are added unless that key is already bound)
  and rewrite CONFIG. Comments of the old file are kept in BACKUP.
- Theme already present ($card0 rows) -> nothing to do.
"""
import json
import os
import sys
import tomllib

BEGIN = "# >>> gengar-tower >>>"
END = "# <<< gengar-tower <<<"


def merge(base, extra, path=()):
    for k, v in extra.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            merge(base[k], v, path + (k,))
        elif path == ("keys",) and isinstance(v, list) and isinstance(base.get(k), list):
            bound = {c.get("key") for c in base[k] if isinstance(c, dict)}
            for c in v:
                if c.get("key") in bound:
                    print(f"config: kept your own {c.get('key')} binding; theme's "
                          f"'{c.get('description', c.get('command'))}' was not bound")
                else:
                    base[k].append(c)
        else:
            base[k] = v
    return base


def key(k):
    return k if k and all(c.isalnum() or c in "-_" for c in k) else json.dumps(k, ensure_ascii=False)


def val(v, top=True):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{key(k)} = {val(x, False)}" for k, x in v.items()) + " }"
    if isinstance(v, list):
        if top and any(isinstance(x, (dict, list)) for x in v):
            return "[\n" + "".join(f"  {val(x, False)},\n" for x in v) + "]"
        return "[" + ", ".join(val(x, False) for x in v) + "]"
    raise TypeError(f"unsupported TOML value: {v!r}")


def is_table_array(path, v):
    # herdr's [[keys.*]] bindings read best as arrays of tables; everything else stays inline.
    return path == ("keys",) and isinstance(v, list) and v and all(isinstance(x, dict) for x in v)


def dump(d, path=()):
    scalars = [(k, v) for k, v in d.items() if not isinstance(v, dict) and not is_table_array(path, v)]
    tables = [(k, v) for k, v in d.items() if isinstance(v, dict)]
    arrays = [(k, v) for k, v in d.items() if is_table_array(path, v)]
    text = ""
    if path and (scalars or not (tables or arrays)):
        text += "\n[" + ".".join(key(p) for p in path) + "]\n"
    text += "".join(f"{key(k)} = {val(v)}\n" for k, v in scalars)
    for k, v in tables:
        text += dump(v, path + (k,))
    for k, v in arrays:
        for item in v:
            text += "\n[[" + ".".join(key(p) for p in path + (k,)) + "]]\n"
            text += "".join(f"{key(a)} = {val(b)}\n" for a, b in item.items())
    return text


def installed(cfg):
    rows = (((cfg.get("ui") or {}).get("sidebar") or {}).get("agents") or {}).get("rows") or []
    return "$card0" in json.dumps(rows)


def main(theme_path, cfg_path, backup_path):
    theme_text = open(theme_path, encoding="utf-8").read()
    theme = tomllib.loads(theme_text)
    cfg_text = open(cfg_path, encoding="utf-8").read() if os.path.exists(cfg_path) else ""
    cfg = tomllib.loads(cfg_text)
    if installed(cfg):
        print("config: Gengar theme already present, left unchanged")
        return 0
    if not set(cfg) & set(theme):
        block = f"{BEGIN}\n{theme_text.strip()}\n{END}\n"
        new = (cfg_text.rstrip() + "\n\n" if cfg_text.strip() else "") + block
        mode = "appended to"
    else:
        merged = merge(cfg, theme)
        new = ("# Merged with the Gengar / Pokémon Tower theme by gengar-tower/install.sh.\n"
               f"# Your previous config (with its comments) is in {os.path.basename(backup_path)}.\n\n"
               + dump(merged).lstrip("\n"))
        if tomllib.loads(new) != merged:
            print("config: merge self-check failed, config left unchanged", file=sys.stderr)
            return 1
        mode = "merged into"
    tomllib.loads(new)
    os.makedirs(os.path.dirname(os.path.abspath(cfg_path)), exist_ok=True)
    if cfg_text:
        with open(backup_path, "w", encoding="utf-8") as f:
            f.write(cfg_text)
    tmp = cfg_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new)
    os.replace(tmp, cfg_path)
    print(f"config: theme {mode} {cfg_path}" + (f" (backup: {backup_path})" if cfg_text else ""))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
