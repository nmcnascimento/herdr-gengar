#!/usr/bin/env python3
"""Build the "Gengar Sprites" COLR color font used by herdr's sidebar agent cards.

Card borders (one color per agent state) and mini tower sprites are baked into
Supplementary PUA-B glyphs; alacritty renders them in their own colors, so a
single herdr sidebar token can mix colored borders/sprites with plain text.

Re-run after changing sprites (sprites/*.png) or card colors:
  /usr/bin/python3 ~/.config/herdr/tower/build_sprite_font.py
then restart the terminal.
"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.expanduser("~/.local/share/herdr-tower/lib"))

from fontTools.colorLib.builder import buildCOLR, buildCPAL  # noqa: E402
from fontTools.fontBuilder import FontBuilder  # noqa: E402
from fontTools.pens.ttGlyphPen import TTGlyphPen  # noqa: E402

import herdr_tower as ht  # noqa: E402

OUT = os.path.expanduser("~/.local/share/fonts/GengarSprites.ttf")
# JetBrainsMono Nerd Font metrics, so glyphs fill exactly one terminal cell
UPEM, ADV, ASC, DESC = 1000, 600, 1020, -300
CELL_H = ASC - DESC
MID_X, MID_Y = ADV // 2, (ASC + DESC) // 2
LINE = 100       # border stroke thickness
OVER = 40        # strokes poke past the cell edge so neighbours join without seams
RADIUS = 300     # rounded-corner radius
SEAM = 10        # sprite pixels spanning a cell edge overlap it slightly


def _area(pts):
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1])) / 2


def outline(polys):
    pen = TTGlyphPen(None)
    for pts in polys:
        if _area(pts) > 0:  # TrueType wants clockwise outer contours
            pts = pts[::-1]
        pen.moveTo(pts[0])
        for p in pts[1:]:
            pen.lineTo(p)
        pen.closePath()
    return pen.glyph()


def rect(x0, y0, x1, y1):
    return [(round(x0), round(y0)), (round(x0), round(y1)), (round(x1), round(y1)), (round(x1), round(y0))]


def border_polys(piece):
    h = LINE / 2
    if piece in ("v", "vl"):
        x = MID_X - (ADV * ht.LEFT_SHIFT if piece == "vl" else 0)
        return [rect(x - h, DESC - OVER, x + h, ASC + OVER)]
    if piece == "h":
        return [rect(-OVER, MID_Y - h, ADV + OVER, MID_Y + h)]
    mx = MID_X - (ADV * ht.LEFT_SHIFT if piece == "bll" else 0)
    piece = piece[:2]
    sx = 1 if piece in ("tl", "bl") else -1   # horizontal arm points right (+1) or left
    sy = -1 if piece in ("tl", "tr") else 1   # vertical arm points down (-1) or up
    cx, cy = mx + sx * RADIUS, MID_Y + sy * RADIUS
    steps = 16
    ring = [(cx - sx * (RADIUS + h) * math.cos(a), cy - sy * (RADIUS + h) * math.sin(a))
            for a in (i * math.pi / 2 / steps for i in range(steps + 1))]
    ring += [(cx - sx * (RADIUS - h) * math.cos(a), cy - sy * (RADIUS - h) * math.sin(a))
             for a in (i * math.pi / 2 / steps for i in range(steps, -1, -1))]
    ring = [(round(x), round(y)) for x, y in ring]
    vend = DESC - OVER if sy < 0 else ASC + OVER
    hend = ADV + OVER if sx > 0 else -OVER
    return [ring,
            rect(mx - h, min(cy, vend), mx + h, max(cy, vend)),
            rect(min(cx, hend), MID_Y - h, max(cx, hend), MID_Y + h)]


def sprite_cells(poke):
    """{(row, col): [(color, rect), ...]} for the ICON_COLS x ICON_ROWS tile block."""
    px = ht.sprite_pixels(poke)
    h, w = len(px), max(len(r) for r in px)
    bw, bh = ht.ICON_COLS * ADV, ht.ICON_ROWS * CELL_H
    size = min(bw / w, bh / h)
    ox, oy = (bw - w * size) / 2, (bh - h * size) / 2
    runs = []  # merged horizontal runs in block coords (y down from the block top)
    for y, row in enumerate(px):
        x = 0
        while x < len(row):
            col = row[x]
            if col is None:
                x += 1
                continue
            x1 = x
            while x1 + 1 < len(row) and row[x1 + 1] == col:
                x1 += 1
            runs.append((col, ox + x * size, oy + y * size, ox + (x1 + 1) * size, oy + (y + 1) * size))
            x = x1 + 1
    cells = {}
    for r in range(ht.ICON_ROWS):
        for c in range(ht.ICON_COLS):
            cx0, cy0 = c * ADV, r * CELL_H
            gx = cx0 + ht.ICON_SHIFT * ADV  # tile draws ICON_SHIFT cells left of its own cell
            out = []
            for col, x0, y0, x1, y1 in runs:
                a0, a1 = max(x0, cx0 - SEAM), min(x1, cx0 + ADV + SEAM)
                b0, b1 = max(y0, cy0 - SEAM), min(y1, cy0 + CELL_H + SEAM)
                if a0 < a1 and b0 < b1:  # to glyph coords: x from cell left, y up from baseline
                    out.append((col, rect(a0 - gx, ASC - (b1 - cy0), a1 - gx, ASC - (b0 - cy0))))
            cells[(r, c)] = out
    return cells


def main():
    palette, pidx = [], {}

    def color(rgb, alpha=1.0):
        key = (tuple(rgb), alpha)
        if key not in pidx:
            pidx[key] = len(palette)
            palette.append((rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, alpha))
        return pidx[key]

    glyphs = {".notdef": outline([]), "space": outline([])}
    cmap, layers = {0x20: "space"}, {}

    def add(name, cp, parts):  # parts: [(palette index, [polys])]
        glyphs[name] = outline([p for _, ps in parts for p in ps])
        cmap[cp] = name
        if parts:
            layers[name] = []
            for i, (pi, ps) in enumerate(parts):
                glyphs[f"{name}.{i}"] = outline(ps)
                layers[name].append((f"{name}.{i}", pi))

    for st in ht.CARD_STATES:
        ci = color(ht.hexc(ht.CARD_BORDER[st]))
        for piece in ht.BORDER_PIECES:
            add(f"border.{st}.{piece}", ht.border_cp(st, piece), [(ci, border_polys(piece))])

    for poke in ht.TIERS:
        for (r, c), rects in sprite_cells(poke).items():
            groups = {}
            for (rgb, alpha), poly in rects:
                groups.setdefault(color(rgb, alpha), []).append(poly)
            # translucent gas first, opaque body on top
            parts = sorted(groups.items(), key=lambda kv: palette[kv[0]][3])
            add(f"icon.{poke}.{r}.{c}", ht.icon_cp(poke, r, c), parts)

    order = list(glyphs)
    fb = FontBuilder(UPEM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    fb.setupHorizontalMetrics({g: (ADV, getattr(glyf[g], "xMin", 0)) for g in order})
    fb.setupHorizontalHeader(ascent=ASC, descent=DESC)
    fb.setupNameTable({"familyName": "Gengar Sprites", "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=ASC, sTypoDescender=DESC, usWinAscent=ASC, usWinDescent=-DESC,
                sTypoLineGap=0, achVendID="GNGR")
    fb.setupPost(isFixedPitch=1)
    fb.font["COLR"] = buildCOLR(layers)
    fb.font["CPAL"] = buildCPAL([palette])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    # Atomic replace: running terminals keep the old (mmapped) file intact.
    tmp = OUT + ".tmp"
    fb.save(tmp)
    os.replace(tmp, OUT)
    subprocess.run(["fc-cache", "-f", os.path.dirname(OUT)], check=False)
    print(f"wrote {OUT}: {len(cmap) - 1} glyphs, {len(palette)} colors")


if __name__ == "__main__":
    main()
