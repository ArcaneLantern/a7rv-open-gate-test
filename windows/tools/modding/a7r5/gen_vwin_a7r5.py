#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Based on Arcane Lantern's work (https://github.com/ArcaneLantern): the level 16/17 word-step format of helper/readcheck.c and the
# open-gate sensor design ogsq_a7r5_v1 (L5) / ogh2560_a7r5_v1 (R5) that this step sits on.
"""Generate the level 16/17 word header of vwin_a7r5_v2 (C16 / C17): the full-height fine vertical window for the open gate.

  python -I gen_vwin_a7r5.py <cpapp-b.bin 4.00> [<CT6 helper dir>]
  -> camera_tests/CT6_memory_read_check/helper/expected_words_vwin_a7r5_v2.h and modding/designs/vwin_a7r5_v2.json

The sensor's register matrix (cpapp-b.bin) holds, per column, a FINE vertical readout window (registers 0x06-0x09, used when
register 0x05 bit 0 is set). Column 11 (read mode 0x45, 2x2 binned; drive modes 0x880/0x8c0, the full-frame 4K modes the open gate
uses) has bit 0 clear (flags 4), so the sensor reads 0x45's built-in 16:9 band. vwin_a7r5_v2, on top of L5 (or R5): column 11
flags 5, start 73, size 1595, blocks 0/33 -- the window placed by Sony's own rules, checked below on every 2x2/3x3 fine-window
column: band row (crop table [3]) = (start - 73) / k, size = stage rows / 2 + 1. L5's tables say band row 0 and a 3188-row stage,
so the read that matches them is start 73, size 1595. On the body (2026-12-08) this gives the whole 3:2 sensor at 3840x2560
without the fixed-row (phase-detect line) pattern and the two bad bottom rows of a window placed by the centred rule alone
(start 85, size 1589, kept below as vwin_a7r5_v1 for the comparison only).

Each site is the aligned word holding the column-11 cell (columns 8-11 of a row); the other three bytes are written back unchanged.
Static/offline; the image is untrusted data, passed as an argument.
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = 0x108000
CPAPP_SHA = "3269bf6242633979"
MATRIX, ROW, COLMAP = 0x11024B4, 0x18, 0x1102D6C
COL, COL10 = 11, 10
ROWS = range(2, 9)                              # regs 0x05, 0x06, 0x07, 0x08, 0x09, 0x0e, 0x10
REGS = {2: 0x05, 3: 0x06, 4: 0x07, 5: 0x08, 6: 0x09, 7: 0x0E, 8: 0x10}
DST = {2: 0x1184BA4, 3: 0x1184BA8, 4: 0x1184BAC, 5: 0x1184BB0, 6: 0x1184BB4, 7: 0x1184BC8, 8: 0x1184BD0}
READOUT = 0xEA5566
hx = lambda b: ", ".join("0x%02x" % x for x in b)


def parse_sites(p):
    t = Path(p).read_text(encoding="utf8")
    arr = {m.group(1): bytes(int(x, 16) for x in m.group(2).split(","))
           for m in re.finditer(r"static const u8 (site\d+_(?:old|new))\[\d+\] = \{([^}]*)\}", t)}
    return {int(a, 16): (arr[k + "_old"], arr[k + "_new"]) for a, _, k in re.findall(r"\{ (0x[0-9a-f]+), (\d+), (site\d+)_old", t)}


def cell(row, col=COL):
    return MATRIX + row * ROW + 4 + col


def cells_of(flags, start, size, bs, bh):
    return {2: flags, 3: start & 0xFF, 4: start >> 8, 5: size & 0xFF, 6: size >> 8, 7: bs, 8: bh}


def main(img_path, al_helper=None):
    global HELPER
    HELPER = Path(al_helper) if al_helper else HERE.parents[1] / "camera_tests/CT6_memory_read_check/helper"
    al_helper = HELPER
    img = Path(img_path).read_bytes()
    sha = hashlib.sha256(img).hexdigest()
    assert sha.startswith(CPAPP_SHA), "not cpapp-b.bin 4.00"
    rd = lambda a, n: img[a - BASE:a - BASE + n]
    u32 = lambda a: struct.unpack("<I", rd(a, 4))[0]
    l5 = parse_sites(Path(al_helper) / "expected_sites_ogsq_a7r5_v1.h")

    assert rd(cell(0), 1)[0] == 0x45 and rd(cell(0, COL10), 1)[0] == 0x45
    assert [u32(COLMAP + 4 * i) for i in (23, 24)] == [COL, COL]
    for r, d in DST.items():
        assert u32(MATRIX + r * ROW) == d, (r, hex(u32(MATRIX + r * ROW)))
    stock11 = {r: rd(cell(r), 1)[0] for r in ROWS}
    col10 = {r: rd(cell(r, COL10), 1)[0] for r in ROWS}
    assert stock11 == cells_of(4, 71, 3194, 5, 28), stock11
    assert col10 == cells_of(5, 1093, 1085, 11, 22), col10
    # columns 10 and 11 differ only in rows 2-8 (so Q16 makes column 11 a copy of column 10)
    nrows = 92
    assert [r for r in range(nrows) if rd(cell(r), 1) != rd(cell(r, COL10), 1)] == list(ROWS)
    # the placement rule, checked on Sony's own windows (k = sensor rows per output line)
    for col, k in ((10, 2), (12, 1), (13, 1), (18, 1), (8, 3), (4, 3)):
        fl = rd(cell(2, col), 1)[0]
        st = rd(cell(3, col), 1)[0] | rd(cell(4, col), 1)[0] << 8
        sz = rd(cell(5, col), 1)[0] | rd(cell(6, col), 1)[0] << 8
        assert fl & 1 and abs(st - (97 + (6336 - 2 * k * sz) / 2)) <= 3, (col, st, sz)
    # L5 zeroes rows 2/7/8 of column 11 and leaves rows 3-6 stock
    l5cells = dict(stock11)
    for r in (2, 7, 8):
        assert l5[cell(r)] == (bytes([stock11[r]]), b"\x00")
        l5cells[r] = 0
    for r in (3, 4, 5, 6):
        assert all(not (a <= cell(r) < a + len(o)) for a, (o, n) in l5.items())
    ro_old, ro_new = l5[READOUT]
    assert struct.unpack_from("<HH", ro_new, 14) == (1641, 1641) and struct.unpack_from("<HH", ro_new, 32) == (1641, 1641)
    ro = rd(READOUT, 36)
    assert struct.unpack_from("<HH", ro, 14) == (1393, 1393) and struct.unpack_from("<HH", ro, 32) == (1393, 1393)

    full_size = 3168 // 2 + 5                                       # 1589: Sony's 0x45 margin (column 10: 2160/2 + 5)
    full_start = round(97 + (6336 - 4 * full_size) / 2) - 2         # 85: column 10 sits 2 rows above the centred rule
    assert (full_size, full_start) == (1589, 85)
    assert full_start >= 71 and 4 * full_size + (full_start - 71) <= 4 * 3194   # inside the full-sensor placeholder window
    # Sony's placement rules, checked on its own fine-window columns of k = 2 and 3 (drive-mode index -> column, binning k):
    CROP, S0 = (0xDB3770, 20), (0xEA46C6, 38)
    u16t = lambda tb, i, f: struct.unpack_from("<H", rd(tb[0] + i * tb[1] + 2 * f, 2))[0]
    for idx, col, k in ((21, 10, 2), (18, 8, 3), (11, 4, 3)):
        assert u32(COLMAP + 4 * idx) == col
        st = rd(cell(3, col), 1)[0] | rd(cell(4, col), 1)[0] << 8
        sz = rd(cell(5, col), 1)[0] | rd(cell(6, col), 1)[0] << 8
        stage = u16t(S0, idx, 12) + u16t(S0, idx, 13) + u16t(S0, idx, 14)
        assert (st - 73) % k == 0 and (st - 73) // k == u16t(CROP, idx, 3), ("band-row rule", col, st, u16t(CROP, idx, 3))
        assert sz == stage // 2 + 1, ("size rule", col, sz, stage)
    # L5's tables for 0x880/0x8c0: band row 0 and a stage of 10 + 3168 + 10 rows -> the matching window
    def l5u16(tb, i, f):
        a = tb[0] + i * tb[1] + 2 * f
        for sa, (o, n) in l5.items():
            if sa <= a and a + 2 <= sa + len(n):
                return struct.unpack_from("<H", n, a - sa)[0]
        return u16t(tb, i, f)
    for idx in (23, 24):
        assert l5u16(CROP, idx, 3) == 0 and u16t(CROP, idx, 3) == 248
        assert [l5u16(S0, idx, f) for f in (12, 13, 14)] == [10, 3168, 10]
    v2_start, v2_size = 73 + 2 * 0, (10 + 3168 + 10) // 2 + 1
    assert (v2_start, v2_size) == (73, 1595) == (round(97 + (6336 - 4 * 1595) / 2) - 2, 1595)   # the centred rule agrees
    designs = {
        "vwinprobe_a7r5_v1": {"letter": "Q", "from": stock11, "to": col10, "base": "stock",
                              "readout": ro[14:18], "note": "column 11 rows 2-8 := column 10 (Sony's 0x45 fine window, 4320 rows)"},
        "vwin_a7r5_v1": {"letter": "U", "from": l5cells, "to": cells_of(5, full_start, full_size, 0, 33), "base": "L5",
                         "readout": ro_new[14:18], "note": "on L5: column 11 fine window on, start %d, size %d (3168 binned rows)"
                                                           % (full_start, full_size)},
        "vwin_a7r5_v2": {"letter": "C", "from": l5cells, "to": cells_of(5, v2_start, v2_size, 0, 33), "base": "L5",
                         "readout": ro_new[14:18], "note": "on L5: column 11 fine window on, start %d, size %d (band row 0 and the "
                                                           "3188-row stage of L5's tables, by Sony's rules)" % (v2_start, v2_size)},
    }

    def word_at(a, cells):
        w = bytearray(rd(a, 4))
        for r, v in cells.items():
            if a <= cell(r) < a + 4:
                w[cell(r) - a] = v
        return bytes(w)

    out = {}
    for name, d in designs.items():
        if name != "vwin_a7r5_v2":                                   # the kit ships C16/C17 only (the others: the comparison above)
            continue
        sites, guards = [], [
            (MATRIX + 4 + 8, rd(MATRIX + 4 + 8, 4)),                        # row 0 cols 8-11: read modes (10, 11 = 0x45)
            (COLMAP + 4 * 23, rd(COLMAP + 4 * 23, 8)),                       # 0x880 / 0x8c0 -> column 11
            (READOUT + 14, d["readout"]), (READOUT + 32, d["readout"]),       # stock 1393 (Q) or L5's 1641 (U), both modes
        ] + [(MATRIX + r * ROW, rd(MATRIX + r * ROW, 4)) for r in ROWS]       # register targets of rows 2-8
        for r in ROWS:
            a = cell(r) & ~3
            old, new = word_at(a, d["from"]), word_at(a, d["to"])
            if old == new:
                guards.append((a, old))
            else:
                assert old[:3] == new[:3] == rd(a, 3)
                sites.append((a, old, new))
        assert not any(ga < sa + 4 and sa < ga + len(gb) for ga, gb in guards for sa, _, _ in sites), "guard overlaps a site"
        other = designs["vwin_a7r5_v1" if d["base"] == "stock" else "vwinprobe_a7r5_v1"]
        assert not all(word_at(a, other["from"]) == o for a, o, _ in sites) or other["readout"] != d["readout"]
        hdr = ["/* SPDX-License-Identifier: GPL-3.0-only */",
               "/* Generated by modding/a7r5/gen_vwin_a7r5.py (2026-12-08). Do not edit. */",
               "/* Level 16/17 word header in the format of Arcane Lantern's helper/readcheck.c (https://github.com/ArcaneLantern); */",
               "/* %s: %s. */" % (name, d["note"]),
               "/* cpapp-b.bin 4.00 %s...: %d site(s), %d guard(s). From-state = %s. */" % (sha[:16], len(sites), len(guards), d["base"]),
               '#define WORDS_DESIGN "%s"' % name,
               "struct ram_word { u32 address; u8 stock[4]; u8 changed[4]; };",
               "static const struct ram_word ram_words[] = {"]
        hdr += ["    { 0x%x, { %s }, { %s } }," % (a, hx(o), hx(n)) for a, o, n in sites]
        hdr += ["};", "/* bytes beside the sites that must be as listed before anything is written */",
                "struct ram_guard { u32 address; u32 len; u8 bytes[16]; };", "static const struct ram_guard ram_guards[] = {"]
        hdr += ["    { 0x%x, %d, { %s } }," % (a, len(b), hx(b.ljust(16, b"\0"))) for a, b in guards]
        hdr += ["};"]
        (HELPER / ("expected_words_%s.h" % name)).write_text("\n".join(hdr) + "\n", encoding="utf8", newline="\n")
        cells = lambda c: {"reg%02x" % REGS[r]: c[r] for r in ROWS}
        design = {"name": name, "kind": "ram_words", "build": "a7r5_400", "artifact": "cpapp-b.bin", "artifact_sha256": sha,
                  "on_top_of": d["base"], "note": d["note"], "cells_col11_from": cells(d["from"]), "cells_col11_to": cells(d["to"]),
                  "steps": {"apply": d["letter"] + "16", "putback": d["letter"] + "17"},
                  "sites": [{"ram_address": hex(a), "old": o.hex(), "new": n.hex()} for a, o, n in sites],
                  "guards": [{"ram_address": hex(a), "bytes": b.hex()} for a, b in guards]}
        (HERE.parent / "designs" / ("%s.json" % name)).write_text(json.dumps(design, indent=1) + "\n", encoding="utf8", newline="\n")
        print(name, "sites", [(hex(a), o.hex(), n.hex()) for a, o, n in sites])
        print(" " * len(name), "guards", [(hex(a), b.hex()) for a, b in guards])
        out[name] = (len(sites), len(guards))
    return out


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    print(main(*sys.argv[1:]))
