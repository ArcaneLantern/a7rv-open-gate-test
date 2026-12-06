# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""A7R V 4.00 (a7r5_400) open gate, sensor and first-stage side: designs ogsq_a7r5_v1 / ogh2560_a7r5_v1 / ogbb_a7r5_v1 (A7R V port, 2026-11-29).

  C:\\Python313\\python.exe -B build\\build_og_a7r5.py [--real-rows | --bottom-band] [--check]     (needs Unicorn and capstone)

writes modding/designs/<name>.json and evidence/a7r5/sensor/*.json. Nothing is written to a firmware file or sent to a camera.

What the A7R V does in FF 4K (read from cpapp-b.bin 4.00, every fact asserted below; modding/A7R5_PORT.md section 2):
  - 37 drive modes (ids 0xdb36dc). 0x880 and 0x8c0 (indices 23, 24) read the 9504 x 6336 sensor 2x2-binned over the full width: a window of
    4752 x 2672 (+ margins: stage 4764 x 2692) = a 16:9 band of 9504 x 5344 physical rows from binned row 248. Their crop, stream-0,
    stream-1 (phase detect), LC and read-out rows are equal; both use register-matrix column 11 (sensor mode 0x45), which no other mode
    uses. 0x8c0 = 23.98p (60 Hz table) / 25.00p (50 Hz), 0x880 = 29.97p / 25.00p. The other user of sensor mode 0x45 is column 10 (modes
    0x820, 0x2820, 0x28c0, 0x282, 0x2c2: a 3840 x 2160 window of the same binned frame).
  - The record selector 0x2665dc gives 0x880 and 0x8c0 one pair of picture records, 0xd15650 / 0xd16208. The first scaler (Lrc) makes
    4336 x 2438 from 4752 x 2672 (step 4489/4096): the front end is the A7 IV's 4336 x 2438, and the second scaler makes 3840 x 2160.
  - The record layout is the A7 IV's: build_fhnative.assemble (the A7 IV's split planner and packers) rebuilds every A7R V left/right pair
    (0x8c0, 0x820, 0x2820, 0x881, 0x2c0) byte for byte from its own frame, crop and output size.
  - The sensor's vertical window in a full-width mode is set by three register-matrix rows: shadow +0x10 (flags: bit 2 = block window in
    use, bit 0 = fine window in use), +0x34 (start block s) and +0x3c (half height n, in blocks of 96 rows: 66 blocks = 6336 rows).
    s + n = 33 in every column that has a window, and flags 0 with (0, 0) in the columns that read the full height (the live-view modes
    0x5000 / 0x5020 and the stills modes 0xa000 / 0xa100). n = (phase-detect rows + 1) / 2 and crop [9] = s in the columns of sensor mode
    0x45. Columns 10 and 11 differ in matrix rows 2..8 only (the flags, the fine window of the cropped width, and s, n), so nothing
    else in the sensor's mode set depends on the window height.
So the open gate keeps the 4K mode's own sensor mode, binning and line timing and only makes the window full height: 4752 x 3168 (3:2).
A line period carries two binned rows (read-out length = rows / 2 + 57 in both columns of mode 0x45), so the full height takes 1,641
line periods and fits every frame length these modes use (3,050 at 23.98p, 2,440 at 29.97p, 2,920 at 25p).

The cells (the rows of both modes; the full-height values are those of the stock modes that read the full height):
  matrix   column 11, rows +0x10 4 -> 0, +0x34 5 -> 0, +0x3c 28 -> 0
  crop     0xdb3770 (20) [3] band row 248 -> 0, [9] first phase-detect block 5 -> 4 (4 in every full-height mode)
  stream-0 0xea46c6 (38) [13] window height 2672 -> 3168 (margins 10 / 10 kept)
  stream-1 0xea4c44 (38) [13] phase-detect rows 55 -> 57 (57 in every full-height mode), [15] 77 -> 75 ([9] + [10] + [13] + [15] = 162 in
           both windows of sensor mode 0x45 = the records' +0x290)
  LC       0xea51c2 (14) [4] 574 -> 78 (= 78 + 2 x band row in both 2x2 windows), [6] 626 -> 536 (536 in every full-height mode)
  read-out 0xea53c8 (18) [7], [8] read-out length 1393 -> 1641 (rows / 2 + 57)
  geometry 0xd5840c (12-byte rows by mode id) +10 band row 250 -> 2 (= crop [3] + 2 in both 2x2 windows)

The picture records: a row model fitted on the A7R V's own two windows of sensor mode 0x45 (0x8c0 2692 stage rows, 0x820 2168): each
field before the first scaler that follows the geometry does so as a rule in the stage rows H, the phase-detect rows p, the window row
and the band row; then the column geometry and every register word come from build/build_fhnative.assemble. Two windows fix a rule less
firmly than the A1's four, so every rule is also compared with the A7 IV's own row model (build_fhstage, fitted on designs that ran on the
camera): the same record layout, field by field. Default: the Lrc squeezes 4752 x 3168 into the stock 4336 x 2438 front end (the A7 IV's
ogsq_v3 shape; stored record +6/+7 = 27/16 over +4/+5 = 2/1: 3168 x 27/32 = 2673 rows as counted = 16:9 of 4752) and the output-size step
makes the file 3840 x 2560. --real-rows: the Lrc picture is 4336 x 2560 (the A7 IV's ogh2560_v1 shape). --bottom-band: diagnostic, the
full-height sensor frame and tables with a stock-size stage taken from active row 496.

NOT KNOWN: no stock mode reads sensor mode 0x45 at full height. On the A1 and A1 II (another sensor) the same kind of change made the
stage wait for rows that never came (modding/A1_PORT.md section 5). The kit therefore runs the diagnostics first.
"""
import hashlib
import json
import struct
import sys
from fractions import Fraction as Fr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import locate_file  # noqa: E402
import build_fhstage as F  # noqa: E402
import build_fhnative as N  # noqa: E402
import lint_split_record as LINT  # noqa: E402
import emu_drvparam as E  # noqa: E402
import emu_record_selector as S  # noqa: E402

B, SIZE = 0x108000, F.SIZE
BUILD = "a7r5_400"
REAL = "--real-rows" in sys.argv                     # variant: the Lrc picture is 4336 x 2560 (the A7 IV's ogh2560_v1 form)
BOTTOM = "--bottom-band" in sys.argv                  # diagnostic (the A7 IV's fhs3958b, F664/F665): full-height sensor frame and tables,
                                                      # stock-size first stage taken from the BOTTOM of the frame, everything after stock
NAME = "ogbb_a7r5_v1" if BOTTOM else "ogh2560_a7r5_v1" if REAL else "ogsq_a7r5_v1"
NEW_H = 3168
STOCK_H = 2672
BOTTOM_ROWS = NEW_H - STOCK_H                         # 496: the stage starts 496 active rows down the 3,168-row frame
X = locate_file.locate(BUILD, "cpapp-b.bin").read_bytes()
A = locate_file.locate("a7iv_602", "cpapp-b.bin").read_bytes()
SHA = hashlib.sha256(X).hexdigest()
IDS, NMODES = 0xDB36DC, 37
REC = 0x160                                           # stored drive-parameter record (0x95f9ec mov.w r2, #0x160)
MODES = (0x880, 0x8C0)
COLMAP, MATRIX, MROW, MCOL = 0x1102D6C, 0x11024B4, 24, 11
GEO, GEO_ROWS = 0xD5840C, 24                           # 12-byte rows: u32 mode id, u16 x3, u16 band row
CROP, S0, S1, LC, RO = (0xDB3770, 20), (0xEA46C6, 38), (0xEA4C44, 38), (0xEA51C2, 14), (0xEA53C8, 18)
PAIRS = {"A": {"L": 0xD15650, "R": 0xD16208}}
USES = {"A": (0x880, 0x8C0)}
# the windows of sensor mode 0x45 the row model is fitted on: pair -> a mode that uses it (its table rows give the geometry)
FAMILY = {"A": ({"L": 0xD15650, "R": 0xD16208}, 0x8C0), "crop": ({"L": 0xD13EE0, "R": 0xD14A98}, 0x820)}
# the second pair of the 3840 x 2160 window (0x2820, 0x28c0): the same geometry with some blocks off (their fields are 0); used as a check
CROP_B = ({"L": 0xD1B410, "R": 0xD1BFC8}, 0x2820)
# other families (unbinned): only for the rules in H and the window row
OTHER = {"full-res S35": ({"L": 0xD16DC0, "R": 0xD17978}, 0x881), "8K": ({"L": 0xD12770, "R": 0xD13328}, 0x2C0)}
MATRIX_EDITS = {0x10: (4, 0), 0x34: (5, 0), 0x3C: (0x1C, 0)}     # shadow offset: (stock, full height)
MATRIX_WHAT = {0x10: "window flags (bit 2 = block window in use)", 0x34: "window start block", 0x3C: "window half-height n"}
PAV = (2, 1) if BOTTOM else (27, 16)                  # stored record +6/+7 over +4/+5 = 2/1: 27/32
STOCK_OUT = (4336, 2438)
OUT = (4336, 2560) if REAL else STOCK_OUT              # the first scaler's picture (the front end)

u16 = lambda b, o: struct.unpack_from("<H", b, o)[0]
rd = lambda a, n: X[a - B:a - B + n]


def row(tbl, i):
    base, n = tbl
    return list(struct.unpack_from("<%dH" % (n // 2), X, base - B + n * i))


def ids():
    return list(struct.unpack_from("<%dI" % NMODES, X, IDS - B))


def geom(mode):
    """(stage rows H, phase-detect rows p, window row, band row, active rows, first active row) of a mode, from its table rows."""
    i = ids().index(mode)
    s0, s1, cr = row(S0, i), row(S1, i), row(CROP, i)
    return (s0[12] + s0[13] + s0[14], s1[13], s0[10] + s0[11], cr[3], s0[13], s0[10] + s0[11] + s0[12])


def xgeom(mode, rec):
    """geom() plus (frame width, Lrc output width, Lrc output rows): the column and output terms, used only to classify fields."""
    s0 = row(S0, ids().index(mode))
    _, _, target = N.pair_inputs(rec)
    return geom(mode) + (s0[3] + s0[4] + s0[5], target[0], target[1])


def matrix_rows():
    out = []
    for r in range((COLMAP - MATRIX) // MROW):
        p = struct.unpack_from("<I", X, MATRIX - B + MROW * r)[0]
        if not p:
            break
        out.append(p)
    base = min(out)
    return {p - base: k for k, p in enumerate(out)}, base


def geo_rows():
    return {struct.unpack_from("<I", X, GEO - B + 12 * r)[0]: GEO + 12 * r for r in range(GEO_ROWS)}


def check_sensor_facts():
    ii = ids()
    idx = [ii.index(m) for m in MODES]
    assert idx == [23, 24], idx
    col = struct.unpack_from("<%dI" % NMODES, X, COLMAP - B)
    assert all(col[i] == MCOL for i in idx) and sum(c == MCOL for c in col) == 2, "column 11 is not exactly the two FF 4K modes'"
    for tbl in (CROP, S0, S1, LC, RO):
        assert all(row(tbl, i) == row(tbl, idx[0]) for i in idx), f"table {tbl[0]:#x}: the two modes' rows differ"
    s0, s1, cr, lc, ro = (row(t, idx[0]) for t in (S0, S1, CROP, LC, RO))
    assert s0 == [0, 8, 16, 6, 4752, 6, 12, 0, 0, 6, 10, 2, 10, STOCK_H, 10, 0, 0, 0, 0], s0
    assert (s1[9], s1[10], s1[13], s1[15], cr[3], cr[9], lc[4], lc[6], ro[2], ro[7], ro[8]) == (26, 4, 55, 77, 248, 5, 574, 626, 66, 1393, 1393)
    # the full-height values: the live-view and stills modes that read the full height (0x5000, 0x5020 3x3, 0xa000 full resolution)
    rows, _ = matrix_rows()
    cell = lambda off, c: X[MATRIX - B + MROW * rows[off] + 4 + c]
    for m in (0xA000, 0x5020, 0x5000):
        i = ii.index(m)
        assert row(CROP, i)[9] == 4 and row(LC, i)[6] == 536 and row(S1, i)[13] == 57 and row(S1, i)[15] == 29, hex(m)
        assert (cell(0x34, col[i]), cell(0x3C, col[i])) == (0, 0), hex(m)
    # the two windows of sensor mode 0x45: every rule the cells use holds in both
    g = geo_rows()
    for at, m in ((0xD15650, 0x8C0), (0xD13EE0, 0x820)):
        i = ii.index(m)
        r1, c, l, r0, q = row(S1, i), row(CROP, i), row(LC, i), row(S0, i), row(RO, i)
        assert u16(X, at - B + 0x290) == r1[9] + r1[10] + r1[13] + r1[15] == 162, hex(m)
        assert l[4] == 78 + 2 * c[3] and q[7] == q[8] == r0[13] // 2 + 57, hex(m)
        assert u16(X, g[m] - B + 10) == c[3] + 2 == u16(X, at - B + 0x95E), hex(m)
        assert cell(0, col[i]) == 0x45 and c[9] == cell(0x34, col[i]) and 2 * cell(0x3C, col[i]) == r1[13] + 1, hex(m)
    # register matrix: s + n = 33 wherever a window is set; columns 10 and 11 differ in rows 3..8 only
    for c in range(20):
        s, n = cell(0x34, c), cell(0x3C, c)
        assert (s, n) == (0, 0) or s + n == 33, (c, s, n)
        # shadow +0x10: bit 2 set exactly where a block window is set, bit 0 exactly where the fine window (rows 3..6) is not the
        # full-frame value 71 / 3194; the full-height columns have 0
        if c < 19:
            fine = bytes(cell(o, c) for o in (0x14, 0x18, 0x1C, 0x20)) != bytes([0x47, 0x00, 0x7A, 0x0C])
            assert bool(cell(0x10, c) & 4) == ((s, n) != (0, 0)) and bool(cell(0x10, c) & 1) == fine and cell(0x10, c) & ~5 == 0, (c, cell(0x10, c))
    assert [rows[o] for o in (0x10, 0x14, 0x18, 0x1C, 0x20, 0x34, 0x3C)] == [2, 3, 4, 5, 6, 7, 8]
    differ = [k for off, k in rows.items() if cell(off, 10) != cell(off, 11)]
    assert sorted(differ) == [2, 3, 4, 5, 6, 7, 8], differ
    for off, (old, new) in MATRIX_EDITS.items():
        assert cell(off, MCOL) == old, (hex(off), cell(off, MCOL))
    sel, _ = S.records(BUILD)
    for p, modes in USES.items():
        assert all(sel[m] == [PAIRS[p]["L"], PAIRS[p]["R"]] for m in modes), {hex(m): sel[m] for m in modes}
    users = sorted(hex(m) for m, r in sel.items() if set(r) & {a for pp in PAIRS.values() for a in pp.values()})
    assert users == sorted(hex(m) for m in MODES), users
    geo = {m: g[m] for m in MODES}
    assert all(u16(X, a - B + 10) == 250 for a in geo.values())
    return idx, geo, rows


def cells(idx, geo, rows):
    """Table sites: one per table over the rows of indices 23..24, the geometry rows, and the two matrix cells."""
    p_new, ro_len = 57, NEW_H // 2 + 57
    assert ro_len == 1641
    edits = {CROP: {3: 0, 9: 4}, S0: {13: NEW_H}, S1: {13: p_new, 15: 162 - 26 - 4 - p_new}, LC: {4: 78, 6: 536}, RO: {7: ro_len, 8: ro_len}}
    names = {CROP: "crop", S0: "stream-0 window", S1: "stream-1 (phase detect)", LC: "LC", RO: "read-out"}
    sites, imgcells = [], []
    for tbl, ed in edits.items():
        base, n = tbl
        lo, hi = base + n * idx[0], base + n * (idx[-1] + 1)
        old = bytearray(rd(lo, hi - lo))
        new = bytearray(old)
        for i in idx:
            for f, v in ed.items():
                struct.pack_into("<H", new, n * (i - idx[0]) + 2 * f, v)
                imgcells.append((base + n * i + 2 * f, v))
        sites.append({"kind": "S", "addr": hex(lo), "old": bytes(old).hex(), "new": bytes(new).hex(), "where": "file",
                      "note": f"{names[tbl]} table {base:#x}, rows of indices 23-24 (0x880, 0x8c0): "
                              + ", ".join(f"field {f} {u16(old, 2 * f)} -> {v}" for f, v in ed.items())})
    glo, ghi = min(geo.values()), max(geo.values()) + 12
    old = bytearray(rd(glo, ghi - glo))
    new = bytearray(old)
    for m, a in geo.items():
        struct.pack_into("<H", new, a - glo + 10, 2)
        imgcells.append((a + 10, 2))
    sites.append({"kind": "S", "addr": hex(glo), "old": bytes(old).hex(), "new": bytes(new).hex(), "where": "file",
                  "note": "geometry table (12-byte rows by mode id): band row 250 -> 2 in the rows of " + ", ".join(hex(m) for m in sorted(geo))})
    for off, (o, nv) in MATRIX_EDITS.items():
        a = MATRIX + MROW * rows[off] + 4 + MCOL
        sites.append({"kind": "S", "addr": hex(a), "old": "%02x" % o, "new": "%02x" % nv, "where": "file",
                      "note": f"register matrix row {rows[off]} (shadow +{off:#x}), column 11 (sensor mode 0x45, used by the two FF 4K modes only): "
                              f"{o} -> {nv} ({MATRIX_WHAT[off]}; 0 in every stock column that reads the full height)"})
        imgcells.append((a, bytes([nv])))
    return sites, imgcells, {"p": p_new, "readout_length": ro_len}


# ---------------------------------------------------------------- the row model

def pair(at):
    return {h: rd(a, SIZE) for h, a in at.items()}


TERMS = {"H": lambda g: g[0], "p": lambda g: g[1], "row": lambda g: g[2], "band": lambda g: g[3], "H+row": lambda g: g[0] + g[2],
         "H+row+p": lambda g: g[0] + g[2] + g[1], "p+row": lambda g: g[1] + g[2], "act": lambda g: g[4], "first": lambda g: g[5],
         "act+first": lambda g: g[4] + g[5],
         # column and output terms: a field that follows one of these is left stock (the design keeps the width and the front end)
         "W": lambda g: g[6], "oW": lambda g: g[7], "oH": lambda g: g[8]}
# order = preference where two rules fit both windows: the margins ("first": 22 / 16) before p / 2 (55 / 43 gives the same step of 6)
CANDS = [("H", Fr(1)), ("H", Fr(1, 2)), ("H", Fr(1, 4)), ("H+row", Fr(1)), ("H+row", Fr(1, 2)), ("row", Fr(1)), ("row", Fr(1, 2)),
         ("band", Fr(1)), ("act", Fr(1)), ("act", Fr(1, 2)), ("act", Fr(1, 4)), ("first", Fr(1)), ("first", Fr(1, 2)), ("act+first", Fr(1)),
         ("p", Fr(1)), ("p", Fr(1, 2)), ("H+row+p", Fr(1)), ("p+row", Fr(1))]
OUTCANDS = [(t, k) for t in ("W", "oW", "oH") for k in (Fr(1), Fr(1, 2), Fr(1, 4), Fr(1, 8))]
ROUND = {"floor": lambda v, m: (v // m) * m, "ceil": lambda v, m: -((-v) // m) * m, "near": lambda v, m: ((v + Fr(m, 2)) // m) * m}


def value(rule, base_v, g0, g):
    kind, k, rnd = rule
    if kind == "const":
        return base_v
    if kind == "band" and k == 1 and rnd is None and base_v == g0[3]:
        return g[3]
    v = base_v + k * (TERMS[kind](g) - TERMS[kind](g0))
    if rnd:
        how, m, c = rnd
        v = ROUND[how](TERMS[kind](g) * k + c, m)
    return v


def all_fits(cands, v, gx):
    """Every exact candidate rule (kind, k) the family obeys."""
    return [(kind, k, None) for kind, k in cands
            if all(Fr(v["A"]) + k * (TERMS[kind](gx[n]) - TERMS[kind](gx["A"])) == v[n] for n in v)]


def fits(cands, v, gx):
    """The first candidate rule (kind, k, rounding or None) that every pair of the family obeys exactly."""
    exact = all_fits(cands, v, gx)
    if exact:
        return exact[0]
    for kind, k in cands:                                       # a rounded term: round(k * term + c, m), one c for the family
        for how in ROUND:
            for m in (1, 4, 8, 16):
                c0 = v["A"] - k * TERMS[kind](gx["A"])            # only constants that can give pair A's value
                for c in range(int(c0) - m - 1, int(c0) + m + 2):
                    if all(ROUND[how](k * TERMS[kind](gx[n]) + c, m) == v[n] for n in v):
                        return (kind, k, (how, m, c))
    return None


def fit_rules(M, fam):
    """Classify every 16-bit field that differs within the family and is not written by the planner or a packer:
       row rule (H, p, window row, band row)  -> applied to the design
       column / output rule (frame width, Lrc output size) -> left stock (the design keeps the width and the front end)
       neither -> listed."""
    recs = {n: pair(a) for n, (a, _) in fam.items()}
    gx = {n: xgeom(m, recs[n]) for n, (_, m) in fam.items()}
    planner = set(range(N.COLS[0], N.COLS[1], 2))
    rules, column_like, unexplained, ambiguous, several = {}, {}, {}, {}, {}
    for h in "LR":
        rules[h], column_like[h], unexplained[h], ambiguous[h], several[h] = {}, [], [], [], {}
        for o in range(0, SIZE, 2):
            v = {n: u16(recs[n][h], o) for n in recs}
            if len(set(v.values())) == 1 or o in M.packer or o in planner:
                continue
            r_row, r_out = fits(CANDS, v, gx), fits(OUTCANDS, v, gx)
            if r_row and r_out:
                ambiguous[h].append((hex(o), str(r_row), str(r_out)))
            if r_row and not r_out:
                rules[h][o] = r_row
                several[h][o] = all_fits(CANDS, v, gx)
            elif r_out:
                column_like[h].append(o)
            else:
                unexplained[h].append(o)
    return rules, column_like, {n: g[:6] for n, g in gx.items()}, unexplained, ambiguous, several


def apply_rules(rules, base, g0, g):
    out = {}
    for h in "LR":
        r = bytearray(base[h])
        for o, rule in rules[h].items():
            v = value(rule, Fr(u16(base[h], o)), g0, g)
            assert v.denominator == 1 and 0 <= v < 0x10000, (h, hex(o), rule, v)
            struct.pack_into("<H", r, o, int(v))
        out[h] = bytes(r)
    return out


def build_pair(M, rules, base, g0, g, frame, crop, target):
    mod = apply_rules(rules, base, g0, g)
    return N.assemble(M, mod, target, frame=frame, crop=crop, mirror_as=base)


def frame_crop(mode, H=None):
    """Lrc frame and crop of a mode's pair, from its stream-0 row (as N.pair_inputs reads them from a stock pair)."""
    s0 = row(S0, ids().index(mode))
    h = s0[13] if H is None else H
    return (s0[3] + s0[4] + s0[5], s0[12] + h + s0[14]), (s0[3], s0[12], s0[4], h)


def a7iv_cross_check(rules, base, g0, g_new, several, const):
    """Each field the A7 IV's own row model moves (evidence/a7s3/a7iv_fhstage_rules.json: the same record layout; fitted on designs that
    changed only the rows and ran on the camera) against this model, for a change of the stage rows alone (dH = the design's, window row
    kept): the A7 IV's 'lin' rule (a, b) predicts stock + a x dH; its 'frame' fields are the sensor frame's rows."""
    a7 = json.loads((ROOT / "evidence/a7s3/a7iv_fhstage_rules.json").read_text(encoding="utf8"))
    dH = g_new[0] - g0[0]
    out = {"dH": dH, "agree": {}, "differ": {}, "a7iv_only": {}, "here_only": {}}
    for h in "LR":
        agree, differ, a7only = 0, [], []
        a7f = {}
        for r in a7[h]:
            a7f[int(r[0], 16)] = r
        for o, r in sorted(a7f.items()):
            kind, co = r[1], r[2]
            if N.COLS[0] <= o < N.COLS[1]:
                continue
            if o not in rules[h]:
                if kind == "lin" and Fr(co[0]) == 0:
                    continue                                      # follows the window row only: this design keeps the window row
                a7only.append({"offset": hex(o), "a7iv_rule": [kind, co], "value_here": u16(base[h], o),
                               "same_in_both_windows": o in const[h]})
                continue
            mine = value(rules[h][o], Fr(u16(base[h], o)), g0, g_new) - u16(base[h], o)
            if kind == "frame":                                  # the A7 IV's frame-level values: phase-detect rows (a p rule here)
                ok = rules[h][o][:2] in (("p", Fr(1)), ("H", Fr(1)))   # ... or the frame's rows (stage rows + 12 in both windows)
                agree += ok
                if not ok:
                    differ.append({"offset": hex(o), "a7iv_rule": kind, "delta_here": str(mine), "rule_here": str(rules[h][o])})
            elif kind == "cas":                                  # Cas words: low half = stage rows // 4
                ok = rules[h][o][:2] == ("H", Fr(1, 4)) and u16(base[h], o) == g0[0] // 4
                agree += ok
                if not ok:
                    differ.append({"offset": hex(o), "a7iv_rule": kind, "delta_here": str(mine), "rule_here": str(rules[h][o])})
            elif kind == "r0":                                   # the stage's first active row in the full-height area
                ok = rules[h][o][0] == "band"
                agree += ok
                if not ok:
                    differ.append({"offset": hex(o), "a7iv_rule": kind, "delta_here": str(mine), "rule_here": str(rules[h][o])})
            elif kind == "lin":
                want = Fr(co[0]) * dH
                alts = [value(alt, Fr(u16(base[h], o)), g0, g_new) - u16(base[h], o) for alt in several[h].get(o, [])]
                if mine == want:
                    agree += 1
                else:
                    differ.append({"offset": hex(o), "a7iv_rule": co, "a7iv_delta": str(want), "delta_here": str(mine),
                                   "rule_here": str(rules[h][o]), "other_exact_rules_give": [str(x) for x in alts]})
            else:
                agree += mine == dH
                if mine != dH:
                    differ.append({"offset": hex(o), "a7iv_rule": kind, "delta_here": str(mine), "rule_here": str(rules[h][o])})
        out["agree"][h], out["differ"][h], out["a7iv_only"][h] = agree, differ, a7only
        out["here_only"][h] = [{"offset": hex(o), "rule": str(r), "stock": u16(base[h], o),
                                "two_window_fit_would_give": int(value(r, Fr(u16(base[h], o)), g0, g_new))}
                               for o, r in sorted(rules[h].items()) if o not in a7f]
        out.setdefault("a7iv_fields", {})[h] = sorted(a7f)
    return out


def main():
    idx, geo, mrows = check_sensor_facts()
    sites, imgcells, sfacts = cells(idx, geo, mrows)
    M = F.Model(A)
    rules, column_like, gm, unexplained, ambiguous, several = fit_rules(M, FAMILY)
    print("rules", {h: len(r) for h, r in rules.items()}, "column/output", {h: len(c) for h, c in column_like.items()},
          "unexplained", {h: [hex(o) for o in u] for h, u in unexplained.items()}, "ambiguous", ambiguous)
    # rules in H / window row only, checked on the other families too
    other = {n: (pair(a), geom(m)) for n, (a, m) in OTHER.items()}
    other_bad = []
    for h in "LR":
        for o, rule in rules[h].items():
            if rule[0] in ("H", "row", "H+row", "act", "first", "act+first") and rule[2] is None:
                for n, (rec, g) in other.items():
                    want = value(rule, Fr(u16(pair(FAMILY["A"][0])[h], o)), gm["A"], g)
                    if want != u16(rec[h], o):
                        other_bad.append((h, hex(o), n, str(rule), int(want), u16(rec[h], o)))
    # self-test: rebuild each real pair from the other window of the sensor mode: rows by the model, columns by the planner
    selftest = {}
    planner = range(N.COLS[0], N.COLS[1], 2)
    for name, frm_n, to_n in (("A_from_crop", "crop", "A"), ("crop_from_A", "A", "crop")):
        base, want = pair(FAMILY[frm_n][0]), pair(FAMILY[to_n][0])
        frame, crop, target = N.pair_inputs(want)
        got, _ = build_pair(M, rules, base, gm[frm_n], gm[to_n], frame, crop, target)
        diff = {h: [hex(o) for o in sorted(set(rules[h]) | set(planner)) if got[h][o:o + 2] != want[h][o:o + 2]] for h in "LR"}
        selftest[name] = diff
        print(f"self-test {name}: rule/planner fields that differ L {len(diff['L'])} R {len(diff['R'])}", {h: d[:12] for h, d in diff.items() if d})
    g_new = (NEW_H + 20, sfacts["p"], gm["A"][2], 0, NEW_H, gm["A"][5])
    frame, crop = frame_crop(0x8C0, NEW_H)
    assert frame == (4764, NEW_H + 20) and crop == (6, 10, 4752, NEW_H)
    if BOTTOM:              # stage rows, active rows stock; window row, first active row and band row move down by BOTTOM_ROWS; the frame-level
        #                   phase-detect rows are the full frame's (the sensor sends the whole height)
        g_new = (gm["A"][0], sfacts["p"], gm["A"][2] + BOTTOM_ROWS, BOTTOM_ROWS, gm["A"][4], gm["A"][5] + BOTTOM_ROWS)
        frame, crop = frame_crop(0x8C0)
    recs_f = {n: pair(a) for n, (a, _) in FAMILY.items()}
    const = {h: {o for o in range(0, SIZE, 2) if recs_f["A"][h][o:o + 2] == recs_f["crop"][h][o:o + 2]} for h in "LR"}
    cross = a7iv_cross_check(rules, pair(PAIRS["A"]), gm["A"], (NEW_H + 20, sfacts["p"], gm["A"][2], 0, NEW_H, gm["A"][5]), several, const)
    # Two windows cannot tell a row rule from a column value that happens to step alike (the right half's widths step by 512 and 536,
    # the same as the active rows and H + row + p). The record layout is the A7 IV's, so only the fields the A7 IV's own row model moves
    # are changed; every other two-window fit is dropped and listed (evidence: here_only).
    dropped = {h: len(cross["here_only"][h]) for h in "LR"}
    rules = {h: {o: r for o, r in rules[h].items() if o in set(cross["a7iv_fields"][h])} for h in "LR"}
    # the second 3840 x 2160 pair: every kept rule field it has (non-zero) equals the first pair's
    cb = pair(CROP_B[0])
    crop_b_bad = [(h, hex(o), u16(recs_f["crop"][h], o), u16(cb[h], o)) for h in "LR" for o in rules[h]
                  if u16(cb[h], o) and u16(cb[h], o) != u16(recs_f["crop"][h], o)]
    print("kept rules", {h: len(r) for h, r in rules.items()}, "dropped two-window fits", dropped, "second crop pair differs at", crop_b_bad)
    print("A7 IV row model: agree", cross["agree"], "differ", {h: len(v) for h, v in cross["differ"].items()},
          "A7 IV only", {h: len(v) for h, v in cross["a7iv_only"].items()}, "here only", {h: len(v) for h, v in cross["here_only"].items()})
    print("H/row rules off on the other families:", len(other_bad), other_bad[:12])
    ev = ROOT / "evidence/a7r5/sensor"
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "row_model_a7iv_cross_check.json").write_text(json.dumps({
        "about": "build/build_og_a7r5.py: every row rule of the A7R V model against the A7 IV's own row model (same record layout)",
        **cross, "other_families_H_rules_off": other_bad}, indent=1) + "\n", encoding="utf8", newline="\n")
    if "--check" in sys.argv:
        return
    exact = all(not d["L"] and not d["R"] for d in selftest.values())
    assert exact, "the row model does not rebuild the stock pairs"
    assert not cross["differ"]["L"] and not cross["differ"]["R"], "a rule disagrees with the A7 IV's row model"
    assert all(r["same_in_both_windows"] and r["a7iv_rule"][0] == "frame" for h in "LR" for r in cross["a7iv_only"][h]), \
        "an A7 IV row field has no rule here and is not a frame-level value that both windows share"
    assert not crop_b_bad, crop_b_bad
    # the design pairs
    recs, lrc, nfields, post_lrc = {}, {}, {}, {}
    for p, at in PAIRS.items():
        base = pair(at)
        assert N.pair_inputs(base) == (frame_crop(0x8C0)[0], frame_crop(0x8C0)[1], STOCK_OUT), (p, N.pair_inputs(base))
        rec, facts = build_pair(M, rules, base, gm["A"], g_new, frame, crop, OUT)
        lint, _ = LINT.lint_design_records(rec["L"], rec["R"])
        broken = {r: d for r, (ok, d) in lint.items() if not ok}
        assert not broken, (p, broken)
        lrc[p] = {}
        for h in "LR":
            k = LINT.lrc(rec[h])
            lrc[p][h] = {"input": list(k["in"]), "output": list(k["out"]), "step_q12": list(k["step"]), "start": list(k["start"])}
            assert k["in"][1] == (STOCK_H + 20 if BOTTOM else NEW_H + 20) and u16(rec[h], 0x95E) == (BOTTOM_ROWS + 2 if BOTTOM else 2)
            moved = [hex(o) for o in range(0x174, 0x1D8, 2) if rec[h][o:o + 2] != base[h][o:o + 2]]
            post_lrc.setdefault(p, {})[h] = {"row_pad": [u16(base[h], 0x186), u16(rec[h], 0x186)], "fields": moved}
            if not REAL:            # only the Lrc output's row padding may move (the movie row rule: padded rows = rows + 2 x the fit's pad)
                assert set(moved) <= {"0x17a", "0x182", "0x186"}, (p, h, moved)
        recs[p] = rec
        nfields[p] = {h: sum(rec[h][x:x + 2] != base[h][x:x + 2] for x in range(0, SIZE, 2)) for h in "LR"}
        for h in "LR":
            sites.append({"kind": "R", "addr": hex(at[h]), "old": base[h].hex(), "new": bytes(rec[h]).hex(), "where": "file",
                          "note": f"{'left' if h == 'L' else 'right'} picture record of modes {', '.join(hex(m) for m in USES[p])}: first stage "
                                  + (f"{STOCK_H + 20} rows from active row {BOTTOM_ROWS} of the full-height frame, everything after stock; "
                                     if BOTTOM else f"{NEW_H + 20} rows (crop 4752 x {NEW_H}), ")
                                  + ("" if BOTTOM else f"Lrc picture {OUT[0]} x {OUT[1]}; " if REAL else f"squeezed by Lrc into the stock {OUT[0]} x {OUT[1]} front end; ")
                                  + f"{nfields[p][h]} fields differ"})
    sites.sort(key=lambda s: int(s["addr"], 16))
    # stored records: the A7R V's own calculator, stock and with the cells, NTSC (60 Hz) and PAL (50 Hz) timing
    f = E.CONSTS[BUILD]["fields"]
    pal = [(f[0x2C], rd(f[0x30], 24 * NMODES))]
    stored = {}
    for system, base in (("ntsc", []), ("pal", pal)):
        st, l1 = E.records(BUILD, base)
        de, l2 = E.records(BUILD, base + imgcells)
        assert not l1 and not l2 and all(st[m][2] is None and de[m][2] is None for m in st)
        changed_modes = sorted(m for m in st if st[m][1] != de[m][1])
        assert changed_modes == sorted(MODES), [hex(m) for m in changed_modes]
        stored[system] = {m: (bytearray(st[m][1]), bytearray(de[m][1])) for m in MODES}
    ids_all = ids()
    recs_out, fields = {}, {}
    for m in MODES:
        var = {}
        for system in ("ntsc", "pal"):
            s, d = stored[system][m]
            assert s[4:8] == b"\x02\x01\x02\x01", s[4:8].hex()
            d[6], d[7] = PAV
            # the fields the cells move, found by value in this build's 0x160-byte layout: each (stock, design) pair must sit at one
            # offset at least
            want = [(STOCK_H, NEW_H), (55, sfacts["p"]), (574, 78), (248, 0), (626, 536), (1393, sfacts["readout_length"])]
            found = {w: [k for k in range(REC - 1) if u16(s, k) == w[0] and u16(d, k) == w[1] and s[k:k + 2] != d[k:k + 2]] for w in want}
            assert all(found.values()), (hex(m), system, {str(w): v for w, v in found.items()})
            fields.setdefault(m, {})[system] = {f"{w[0]}->{w[1]}": [hex(k) for k in v] for w, v in found.items()}
            var[system] = (bytes(s), bytes(d))
        offs = sorted({k for s, d in var.values() for k in range(len(s)) if s[k] != d[k]})
        timing_only = [hex(k) for k in range(0, REC, 2) if k not in offs and var["ntsc"][0][k:k + 2] != var["pal"][0][k:k + 2]]
        recs_out[hex(m)] = {"index": ids_all.index(m), "offsets_that_differ": [hex(k) for k in offs],
                            "fields_found_by_value": fields[m],
                            "ntsc_pal_stock_differ_elsewhere_untouched": timing_only,
                            **{sy: {"stock": var[sy][0].hex(), "design": var[sy][1].hex(),
                                    "words": {hex(k): [u16(var[sy][0], k), u16(var[sy][1], k)] for k in range(0, REC, 2)
                                              if var[sy][0][k:k + 2] != var[sy][1][k:k + 2]}} for sy in var}}
        print(f"stored record {m:#06x}: {len(offs)} bytes are sites {[hex(k) for k in offs]}")
    (ev / f"{NAME}_stored_records_emu.json").write_text(json.dumps({
        "about": "Stored drive-parameter records (0x160 bytes) of the two FF 4K modes, from the A7R V's own calculator 0x384574 "
                 "(build/emu_drvparam.py a7r5_400), stock and with the design's table cells, plus the vertical sampling ratio at +6/+7 "
                 "(over +4/+5 = 2/1), with the 60 Hz (ntsc) and the 50 Hz (pal) timing table. The sites are the union of the bytes either variant changes.",
        "records_base_in_emulation": hex(f[0x10]), "record_bytes": REC, "modes": recs_out}, indent=1) + "\n", encoding="utf8", newline="\n")
    (ev / f"{NAME}_selftest.json").write_text(json.dumps({
        "about": "build/build_og_a7r5.py self-test: the row model (fitted on the A7R V's two windows of sensor mode 0x45) with "
                 "build_fhnative.assemble (planner columns, movie row rule, firmware packers) rebuilds each real pair from the other",
        "family": {n: {"pair": {h: hex(a) for h, a in at.items()}, "mode": hex(m), "geometry_H_p_row_band": geom(m)} for n, (at, m) in FAMILY.items()},
        "rules": {h: {hex(o): f"{r[0]}*{r[1]}" + (f" rounded {r[2]}" if r[2] else "") for o, r in sorted(rules[h].items())} for h in "LR"},
        "fields_left_stock_column_or_output_dependent": {h: [hex(o) for o in v] for h, v in column_like.items()},
        "fields_left_stock_no_simple_rule": {h: [hex(o) for o in v] for h, v in unexplained.items()},
        "a7iv_row_fields_all_covered_and_agree": True,
        "H_or_row_rules_that_other_families_do_not_follow": other_bad,
        "rebuilds": selftest, "exact": exact}, indent=1) + "\n", encoding="utf8", newline="\n")
    out = {"design": NAME, "build": BUILD, "camera": "ILCE-7RM5 (A7R V), firmware 4.00",
           "title": "A7R V open gate, sensor side: 4752 x 3168 (3:2, 2x2 binned, full height) in modes 0x880/0x8c0, first stage "
                    + (f"4764 x {STOCK_H + 20} taken from active row {BOTTOM_ROWS} of the full-height frame (diagnostic; everything after stock)" if BOTTOM
                       else "4764 x 3188, Lrc picture 4336 x 2560 (the second scaler makes 3840 x 2560)" if REAL
                       else "4764 x 3188 squeezed into the stock 4336 x 2438 front end, vertical sampling ratio 27/32"),
           "status": "built from the firmware files and emulated in parts; never run on a camera",
           "artifact": "cpapp-b.bin", "artifact_sha256": SHA, "generated_by": "build/build_og_a7r5.py",
           "ported_from": {"design": "ogh2560_v1" if REAL else "ogsq_v3", "build": "a7iv_602",
                           "how": "the A7 IV's mechanism (full-height window, Lrc squeeze into the 4336 x 2438 front end, 27/32) rebuilt on the "
                                  "A7R V's own tables and records; the window is the sensor's own vertical window registers in the 4K sensor "
                                  "mode (the A7 IV switched to a stock full-height column; the A7R V has none in 2x2 binning)"},
           "modes": [hex(m) for m in MODES], "mode_indices": idx,
           "summary": {"window": [4752, NEW_H], "stock_window": [4752, STOCK_H], "first_stage": [4764, (STOCK_H if BOTTOM else NEW_H) + 20], "front_end": list(OUT),
                       "sensor": {"mode": "0x45 (2x2 binning)", "window_registers": {"flags_0x10": [4, 0], "start_block_0x34": [5, 0], "half_height_0x3c": [28, 0]}},
                       "pdaf": sfacts, "line_periods_per_frame": {"23.98p": 3050, "29.97p": 2440, "25p": 2920}, "line_periods_read": sfacts["readout_length"],
                       "lrc": lrc, "record_fields_changed": nfields, "post_lrc_row_padding": post_lrc, "sites": len(sites), "bytes": sum(len(s["old"]) // 2 for s in sites),
                       "expected_working_state": {"crop": [4752, NEW_H], "front_end": list(OUT), "second_scaler_takes": "the whole front end",
                                                  "file": [3840, 2560]}},
           "patches": sites, "record_size": REC,
           "stored_records": {k: {"index": v["index"], "offsets_that_differ": v["offsets_that_differ"],
                                  "ntsc": {"stock": v["ntsc"]["stock"], "design": v["ntsc"]["design"]},
                                  "pal": {"stock": v["pal"]["stock"], "design": v["pal"]["design"]}} for k, v in recs_out.items()},
           "stored_record_note": "RAM, filled by the camera at start-up from the tables; records base = the drive-parameter object's +0x10 "
                                 "(emulation " + hex(f[0x10]) + ") + index x 0x160; the write level finds each mode's record through the pointer chain",
           "stored_record_extra": [] if BOTTOM else [{"offset": "0x6", "old": "02", "new": "%02x" % PAV[0], "note": "vertical sampling ratio, numerator (+4/+5 = 2/1 kept)"},
                                                     {"offset": "0x7", "old": "01", "new": "%02x" % PAV[1], "note": "vertical sampling ratio, denominator"}],
           "not_shown": ["that the sensor reads 3,168 binned rows in mode 0x45 with the window registers at 0 / 0 (0 / 0 is the full height in "
                         "every stock column that reads it; no stock column is 2x2 at full height)",
                         "the margins a full-height 2x2 window gives (the stock 4K margins 10 / 10 are kept)",
                         "the phase-detect layout at full height in 2x2 (57 rows, as every full-height stock mode)",
                         "the row rules beyond the two stock windows of sensor mode 0x45 (they agree with the A7 IV's row model field by field)",
                         "anything on a camera"],
           "evidence": [f"evidence/a7r5/sensor/{NAME}_selftest.json", f"evidence/a7r5/sensor/{NAME}_stored_records_emu.json",
                        "evidence/a7r5/sensor/row_model_a7iv_cross_check.json"]}
    (ROOT / "modding/designs" / f"{NAME}.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8", newline="\n")
    print(json.dumps(out["summary"]))


if __name__ == "__main__":
    main()
