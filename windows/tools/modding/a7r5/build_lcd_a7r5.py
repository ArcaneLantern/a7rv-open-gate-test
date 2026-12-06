# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""A7R V 4.00 (a7r5_400, ILCE-7RM5) rear screen at 3:2 in the open-gate movie state with the focus frames: design lcdfill_a7r5_v1
(the step to ship), and lcdfill_a7r5_v2 (optional, not shipped: v1 plus the viewfinder). Notes: modding/A7R5_PORT_SCREEN.md.

  work\\venv\\Scripts\\python.exe -I -B build\\build_lcd_a7r5.py     writes modding/designs/lcdfill_a7r5_v1.json, lcdfill_a7r5_v2.json, their
                                                                     _pokes_ram.txt, and evidence/a7r5/screen/lcd_regions_a7r5.json

The A7R V's coprocessor image holds the A7 IV 6.02's display (VDF) code, moved as one block by +0xc2dc, and the A7 IV's frame checks at
the A7 IV's own addresses. It is the A7 IV kind, not the A7S III / A1 kind (every fact is asserted below against both images):
  fit-mode function + tables (0x94 bytes)    A7 IV 0x1e4b78  ->  0x1f0e54   byte for byte, once in the image
  picture-ratio function (0xf0 bytes)        A7 IV 0x1e4da0  ->  0x1f107c   byte for byte: the A7 IV's own form (`mov.w lr, #9`,
                                                                            `movs r0, #16; b`), not the A7S III form the A7C II / A1 II have
  automatic layout (197 instructions)        A7 IV 0x1e4e90  ->  0x1f116c   equal but for call targets and the accessor's slots (+0x40):
                                                                            panel code, picture code, fit, ratio. No de-squeeze test,
                                                                            no forced letterbox: as the A7 IV's
  panel code (output, accessor)              A7 IV 0x1e54a8  ->  0x1f1784   65 instructions equal but for call targets, slots, MOVW/MOVT
  frame tables (0x78 bytes each)             A7 IV 0xd7b560 / 5d8 / 650  ->  0xe89794 / 0xe8980c / 0xe89884, byte for byte, the three
                                                                            equal and nowhere else
  frame checks                               A7 IV 0x128438 / 0x128d60 / 0x1297e8  ->  the SAME addresses, 480 bytes each equal but for
                                                                            call targets and MOVW/MOVT; table loads 0x128558 / 0x128e28 /
                                                                            0x12994a (the A7 IV's own), the only references
  column map                                 A7 IV 0xb7c380  ->  0xc8b7e0 = 2, 1, 0, 3, 0, 3, 0, 4

lcdfill_a7r5_v1 = the A7 IV's lcdfill_v2 (works on that camera: F791, F969) at these addresses, the same old and new words and the same
guard bytes in the same order: the fit word of a 16:9 picture on a panel of code 1 (3:2) 0x1f0ea8 from 3 (letterbox) to 0 (fill), and
the three frame widgets' expected rectangle for a 16:9 picture on the rear panel (row 1, column 3) from the stock letterbox
(0, 38, 640, 404) to the whole panel (0, 0, 640, 480). 7 words, 11 guards, kind ram_words (levels 16/17 form).

lcdfill_a7r5_v2 = v1 plus the viewfinder, a 4:3 panel (panel code 0, fit 3 kept): the picture-ratio function's 16:9 constants 9/16
become its own 3:2 pair 2/3 (0x1f10a0 `mov.w lr, #9` -> `#2`, 0x1f10a4 `movs r0, #16` -> `#3`; the A7 IV writes these two words on a
camera for its 2:1 / 2.4:1 previews, lcdratio21_v1 and the C3 cycle, so the instruction form is known to take a RAM change), and row 2
(the second output) of the three tables from (0, 60, 640, 360) to (0, 26, 640, 428), the firmware's own rectangle of a 3:2 picture
there. 15 words, 20 guards. Built as the A6700's lcdfill_a6700_v3 was: optional, for after v1 is confirmed on a camera.

The panel shape is NOT in the firmware: a type byte in RAM (rear: 0x19e5ba8 = [0x19e5b8c + 0x1c], read by 0x686590, 4 or more counts
as 1; viewfinder: 0x19e5cd8 = [0x19e5cbc + 0x1c], read by 0x6865a2, 2 or more counts as 2). Type -> index table 0x1f1828 = 255, 1, 0, 2;
index -> panel code table 0xce1b30 = 0, 2, 1: type 3 = 3:2 (code 1), type 2 = 4:3 (code 0), type 1 = 16:9 (code 2), as on the A7 IV.
Sony gives the A7R V monitor as 3.2-type 2,095,104 dots = 1024 x 682 x 3 (3:2: expected type 3) and the viewfinder as 9,437,184 dots =
2048 x 1536 x 3 (4:3: expected type 2). Expected, not read on a camera.

Every stock byte is asserted against the a7r5_400 file. Read-only apart from the files named above. Nothing here talks to a camera.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import locate_file  # noqa: E402
import find_movw  # noqa: E402
import match_thumb  # noqa: E402

BUILD = "a7r5_400"
B = 0x108000
CP = locate_file.locate(BUILD, "cpapp-b.bin").read_bytes()
A4 = locate_file.locate("a7iv_602", "cpapp-b.bin").read_bytes()
SHA = "3269bf62426339791fcfbe8529698cd4accbe6c3d2ea61cd7c368a90ab7ee7c8"
MOVED = 0xC2DC                                                    # the A7 IV's VDF block -> the A7R V's
FIT_FN, FIT_LEN = 0x1F0E54, 0x94                                  # function (0x50 bytes) + its three tables (0x44 bytes)
FIT_43, FIT_32 = FIT_FN + 0x50, FIT_FN + 0x54                     # picture code 2 (16:9) on panel code 0 (4:3) / 1 (3:2)
RATIO_FN, RATIO_LEN = 0x1F107C, 0xF0
CONST = (RATIO_FN + 0x24, RATIO_FN + 0x28)                        # mov.w lr, #n ; movs r0, #d + b   (a 16:9 picture: 9/16)
LAYOUT_FN, LAYOUT_LEN, PANEL_WRAP, PANEL_FN = 0x1F116C, 0x234, 0x6A0440, 0x1F1784
TYPE_TABLE, CODE_TABLE = 0x1F1828, 0xCE1B30
GET_REAR, GET_EVF = 0x686590, 0x6865A2
PANEL_TYPE_REAR, PANEL_TYPE_EVF = 0x19E5B8C + 0x1C, 0x19E5CBC + 0x1C
# (name, table, check function, where the check forms the table's address, A7 IV table)
TABLES = (("cpActAfWindow (focus area frames), check 0x128438", 0xE89794, 0x128438, 0x128558, 0xD7B560),
          ("cpActAfWindowRemoteSend (the same frames for a remote viewer), check 0x128d60", 0xE8980C, 0x128D60, 0x128E28, 0xD7B5D8),
          ("cpActTrackingFrame (tracking and face frames), check 0x1297e8", 0xE89884, 0x1297E8, 0x12994A, 0xD7B650))
COLUMN_MAP = 0xC8B7E0
TABLE_LEN = 0x78                                                  # 3 rows of 5 entries {x, y, w, h} u16 on a 640 x 480 grid
RECT_169 = {0: (0, 60, 640, 360), 1: (0, 38, 640, 404), 2: (0, 60, 640, 360)}
RECT_FILL, RECT_32_ON_43 = (0, 0, 640, 480), (0, 26, 640, 428)
MD = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
rect = lambda r: struct.pack("<4H", *r)
cp = lambda a, n: CP[a - B:a - B + n]
a4 = lambda a, n: A4[a - B:a - B + n]
entry = lambda t, row: t + 8 * (5 * row + 3)                      # column 3 = a 16:9 picture
dis = lambda img, a, n: [(i.address - a, i.mnemonic, i.op_str) for i in MD.disasm(img[a - B:a - B + n], a)]
REGIONS = ROOT / "evidence/a7r5/screen/lcd_regions_a7r5.json"


def same_code(a_iv, a_r5, n, slot_shifts):
    """Instruction by instruction: equal, or a call (target moved), a MOVW/MOVT, or a load of an accessor slot moved by one of slot_shifts."""
    def local(img, a):                                             # branches inside the function: the target as an offset from its start
        out = []
        for off, m, o in dis(img, a, n):
            if (m in ("cbz", "cbnz") or (m[0] == "b" and m not in ("bl", "blx", "bx", "bic", "bics", "bfc", "bfi"))) and "#0x" in o:
                t = int(o.split("#")[-1], 16)
                if a <= t < a + n:
                    o = o.split("#")[0] + "fn+%#x" % (t - a)
            out.append((off, m, o))
        return out
    x, y = local(A4, a_iv), local(CP, a_r5)
    assert [i[0] for i in x] == [i[0] for i in y] and x[-1][0] + 2 == n, "instruction boundaries differ"
    moved = {"calls": 0, "slots": 0, "movw_movt": 0}
    for (_, m1, o1), (off, m2, o2) in zip(x, y):
        if (m1, o1) == (m2, o2):
            continue
        assert m1 == m2, (hex(a_r5 + off), m1, m2)
        if m1 in ("bl", "b.w"):
            moved["calls"] += 1
        elif m1 in ("movw", "movt"):
            moved["movw_movt"] += 1
        else:
            assert m1 == "ldr.w" and ", [r0, #" in o1 and ", [r0, #" in o2, (hex(a_r5 + off), m1, o1, o2)
            (r1, s1), (r2, s2) = o1.split(", [r0, #"), o2.split(", [r0, #")
            assert r1 == r2 and int(s2[:-1], 16) - int(s1[:-1], 16) in slot_shifts, (hex(a_r5 + off), o1, o2)
            moved["slots"] += 1
    return dict(moved, instructions=len(x))


def check():
    """Every fact of the 4.00 image the designs rest on. Returns notes for the design records."""
    assert hashlib.sha256(CP).hexdigest() == SHA, "not the a7r5_400 cpapp-b.bin this builder was written against"
    facts = {}
    # fit mode: the A7 IV's function and tables, once; the 16:9 table and the 3:2-picture table
    assert cp(FIT_FN, FIT_LEN) == a4(FIT_FN - MOVED, FIT_LEN) and FIT_FN - MOVED == 0x1E4B78 and CP.count(cp(FIT_FN, 0x50)) == 1
    assert struct.unpack("<6I", cp(FIT_43, 24)) == (3, 3, 0, 0, 0, 2), "the fit words of a 16:9 picture are not 3, 3, 0, 0, 0, 2"
    assert struct.unpack("<4I", cp(FIT_FN + 0x68, 16)) == (3, 0, 2, 0)
    assert cp(FIT_FN + 0x28, 10) == bytes.fromhex("062a" "ecd2" "08a0" "50f82200")             # cmp r2, #6; bhs; adr r0, table; ldr.w r0, [r0, r2, lsl #2]
    assert ((FIT_FN + 0x2C + 4) & ~3) + 0x20 == FIT_43, "the function does not read the 16:9 table where the word is"
    # picture ratio: the A7 IV's own form byte for byte; the 16:9 constants, the function's own 3:2 pair, the A7S III form absent
    assert cp(RATIO_FN, RATIO_LEN) == a4(RATIO_FN - MOVED, RATIO_LEN) and RATIO_FN - MOVED == 0x1E4DA0 and RATIO_FN + RATIO_LEN == LAYOUT_FN
    assert cp(CONST[0], 8) == bytes.fromhex("4ff0090e" "1020" "07e0") and CP.count(bytes.fromhex("4ff0090e102007e0")) == 1
    assert cp(CONST[0] - 8, 8) == bytes.fromhex("4ff0020e" "0320" "0be0"), "the function's own 3:2 case is not lr 2, r0 3"
    assert CP.count(bytes.fromhex("4ff0090e08bf1020")) == 0, "the A7S III form of the constants was not expected in this image"
    # the automatic layout and the panel-code function: the A7 IV's, instruction by instruction
    facts["layout_vs_a7iv"] = same_code(LAYOUT_FN - MOVED, LAYOUT_FN, LAYOUT_LEN, {0x40})
    facts["panel_fn_vs_a7iv"] = same_code(PANEL_FN - MOVED, PANEL_FN, 0x98, {0x40, 0x50})
    assert facts["layout_vs_a7iv"] == {"calls": 14, "slots": 9, "movw_movt": 0, "instructions": 197}, facts["layout_vs_a7iv"]
    assert facts["panel_fn_vs_a7iv"] == {"calls": 2, "slots": 5, "movw_movt": 2, "instructions": 65}, facts["panel_fn_vs_a7iv"]
    lay = {off + LAYOUT_FN: (m, o) for off, m, o in dis(CP, LAYOUT_FN, LAYOUT_LEN)}
    assert lay[0x1F133A] == ("bl", "#%#x" % PANEL_WRAP) and lay[0x1F1380] == ("bl", "#%#x" % FIT_FN) and lay[0x1F1394] == ("bl", "#%#x" % RATIO_FN)
    assert [o for m, o in lay.values() if m == "bl"].count("#%#x" % RATIO_FN) == 1 and len([1 for m, o in lay.values() if m == "bl"]) == 14
    wrap = {off + PANEL_WRAP: (m, o) for off, m, o in dis(CP, PANEL_WRAP, 0x2C)}
    assert wrap[0x6A0456] == ("b.w", "#%#x" % PANEL_FN) and wrap[0x6A044C] == ("movs", "r3, #0xb") and wrap[0x6A044E] == ("movt", "r3, #0x8000")   # outputs 1, 2, 4, 0x20
    # panel type: the function's A7 IV twin (slots differ by +0x40 or +0x50), the two getters, the type -> index and index -> code tables
    y = dis(CP, PANEL_FN, 0x98)
    for at, base, lim, ret in ((GET_REAR, PANEL_TYPE_REAR - 0x1C, 4, 1), (GET_EVF, PANEL_TYPE_EVF - 0x1C, 2, 2)):
        got = ["%s %s" % (m, o) for _, m, o in dis(CP, at, 18)]
        assert got[:7] == ["movw r0, #%#x" % (base & 0xFFFF), "movt r0, #%#x" % (base >> 16), "ldrb r0, [r0, #0x1c]", "cmp r0, #%d" % lim,
                           "it hs", "movhs r0, #%d" % ret, "bx lr"], hex(at)
    assert match_thumb.match(A4, CP, 0x60E1A4, 18) == (18, [GET_REAR]) and match_thumb.match(A4, CP, 0x60E1B6, 18) == (18, [GET_EVF])
    pf = {off + PANEL_FN: (m, o) for off, m, o in y}
    assert pf[0x1F179A] == ("bl", "#%#x" % GET_EVF) and pf[0x1F17B6] == ("bl", "#%#x" % GET_REAR)
    assert pf[0x1F17BA] == ("adr", "r1, #0x6c") and ((0x1F17BA + 4) & ~3) + 0x6C == TYPE_TABLE
    assert pf[0x1F17C0] == ("movw", "r1, #%#x" % (CODE_TABLE & 0xFFFF)) and pf[0x1F17C4] == ("movt", "r1, #%#x" % (CODE_TABLE >> 16))
    t1, t2 = struct.unpack("<4I", cp(TYPE_TABLE, 16)), struct.unpack("<3I", cp(CODE_TABLE, 12))
    assert t1 == (255, 1, 0, 2) == struct.unpack("<4I", a4(0x1E554C, 16)) and t2 == (0, 2, 1) == struct.unpack("<3I", a4(0xBC4044, 12))
    assert [t2[t1[k]] for k in (1, 2, 3)] == [2, 0, 1]
    facts["panel_code_by_type"] = {"1": 2, "2": 0, "3": 1}
    # frame tables: the A7 IV's byte for byte, the three equal and nowhere else; their only references; the column map
    assert all(CP.count(n) == c for n, c in ((b"cpActAfWindowRemoteSend", 2), (b"cpActTrackingFrame", 4)))
    for _, t, chk, mv, t4 in TABLES:
        assert cp(t, TABLE_LEN) == a4(t4, TABLE_LEN), hex(t)
        for row, r in RECT_169.items():
            assert cp(entry(t, row), 8) == rect(r), hex(entry(t, row))
        assert cp(entry(t, 1) - 8, 8) == rect((107, 0, 426, 480)) and cp(entry(t, 1) + 8, 8) == rect((0, 50, 640, 380))
        assert cp(entry(t, 2) - 8, 8) == rect((106, 26, 428, 428)) and cp(entry(t, 2) + 8, 8) == rect((0, 71, 640, 338)) and cp(t + 0x50, 8) == rect(RECT_32_ON_43)
        assert match_thumb.match(A4, CP, chk, 480) == (480, [chk]), "frame check %#x is not the A7 IV's" % chk
    assert all(CP.count(cp(t, TABLE_LEN)) == 3 for _, t, _, _, _ in TABLES) and CP.count(rect(RECT_169[1])) == 3
    loads = sorted(c for v, c, _ in find_movw.pairs(CP, TABLES[0][1], TABLES[2][1] + TABLE_LEN))
    assert loads == [mv for _, _, _, mv, _ in TABLES] == sorted(c for v, c, _ in find_movw.pairs(A4, 0xD7B560, 0xD7B650 + TABLE_LEN)), loads
    assert struct.unpack("<8I", cp(COLUMN_MAP, 32)) == (2, 1, 0, 3, 0, 3, 0, 4) == struct.unpack("<8I", a4(0xB7C380, 32))
    assert sorted(c for v, c, _ in find_movw.pairs(CP, COLUMN_MAP, COLUMN_MAP + 4)) == [0x128548, 0x128E18, 0x12993A]
    # the checks' grid (640 x 480), tolerance (5.0) and where each takes the model's aspect
    assert struct.unpack("<3d", cp(0x128628, 24)) == (480.0, 640.0, 0.0) and cp(0x128578, 4) == bytes.fromhex("b1ee044b")
    assert cp(0x128524, 4) == bytes.fromhex("41f65861") and cp(0x128E06, 4) == bytes.fromhex("d4f8d804")       # movw r1, #0x1e58 ; ldr.w r0, [r4, #0x4d8]
    facts["table_loads"] = [hex(x) for x in loads]
    # De-Squeeze Display: appFw.so holds the A7 IV 6.02's names (a hidden setting there); the coprocessor layout has no test for it
    try:
        app = locate_file.locate(BUILD, "appFw.so").read_bytes()
        facts["appfw_names"] = {n.decode(): app.count(n) for n in (b"setting_de_squeeze_disp", b"sequence_set_anamo_desqueeze_scale", b"de_squeeze_ratio")}
    except SystemExit:
        facts["appfw_names"] = "appFw.so not located: not checked"
    return facts


def G(a, n, note):
    return {"ram_address": hex(a), "bytes": cp(a, n).hex(), "note": note}


def fill_sites():
    sites = [{"ram_address": hex(FIT_32), "old": "03000000", "new": "00000000",
              "note": "VDF fit mode for a 16:9 picture on a 3:2 panel (table for picture code 2, entry for panel code 1): 3 letterbox to 0 fill. The rear "
                      "screen then shows the squeezed 16:9 live view over the whole 3:2 panel, i.e. stretched x32/27 vertically [A7 IV 0x1e4bcc]"}]
    for name, t, _, _, t4 in TABLES:
        e = entry(t, 1)
        assert e == t + 0x40
        for off, part in ((0, "x, y"), (4, "w, h")):
            sites.append({"ram_address": hex(e + off), "old": rect(RECT_169[1])[off:off + 4].hex(), "new": rect(RECT_FILL)[off:off + 4].hex(),
                          "note": "%s: expected live-view rectangle for a 16:9 picture on the rear panel (row 1), %s: stock letterbox (0, 38, 640, 404) to the whole "
                                  "panel (0, 0, 640, 480) [A7 IV %#x]" % (name, part, t4 + 0x40 + off)})
    return sites


def fill_guards():
    g = [G(FIT_FN, 16, "first 16 bytes of the fit-mode function, as in the file [A7 IV 0x1e4b78]"),
         G(FIT_FN + 0x40, 16, "last 16 bytes of the fit-mode function before its tables, as in the file [A7 IV 0x1e4bb8]"),
         G(FIT_43, 4, "picture code 2 (16:9), panel code 0 (4:3): 3 letterbox (the viewfinder's entry, left alone) [A7 IV 0x1e4bc8]"),
         G(FIT_32 + 4, 16, "picture code 2, panel codes 2 to 5: 0, 0, 0, 2 [A7 IV 0x1e4bd0]"),
         G(FIT_FN + 0x68, 16, "the table for picture code 1 (3:2), panel codes 0 to 3: 3, 0, 2, 0 [A7 IV 0x1e4be0]")]
    for _, t, _, _, t4 in TABLES:
        e = entry(t, 1)
        g += [G(e - 8, 8, "the entry before (1:1 on the rear panel: 107, 0, 426, 480), as in the file [A7 IV %#x]" % (t4 + 0x38)),
              G(e + 8, 8, "the entry after (fifth aspect on the rear panel: 0, 50, 640, 380), as in the file [A7 IV %#x]" % (t4 + 0x48))]
    return g


def finish(sites, guards):
    """Aligned file words, guards of 16 bytes at most, nothing overlapping."""
    for s in sites:
        a = int(s["ram_address"], 16)
        assert a % 4 == 0 and cp(a, 4).hex() == s["old"] and s["old"] != s["new"], hex(a)
    for g in guards:
        a, n = int(g["ram_address"], 16), len(g["bytes"]) // 2
        assert a % 4 == 0 and 0 < n <= 16 and cp(a, n).hex() == g["bytes"], hex(a)
    spans = sorted([(int(s["ram_address"], 16), 4) for s in sites] + [(int(g["ram_address"], 16), len(g["bytes"]) // 2) for g in guards])
    assert all(a + n <= b for (a, n), (b, _) in zip(spans, spans[1:])), "a guard overlaps a site or a guard"


COMMON = {"build": BUILD, "camera": "ILCE-7RM5 (A7R V), firmware 4.00", "kind": "ram_words",
          "artifact": "cpapp-b.bin 4.00 (ILCE-7RM5), its loaded image in coprocessor RAM: the words are in the file, the change is made in RAM only",
          "artifact_sha256": SHA, "generated_by": "build/build_lcd_a7r5.py"}
PANELS_NOTE = ("rear LCD type byte RAM 0x19e5ba8 (expected 3 = 3:2: 2,095,104 dots = 1024 x 682 x 3), viewfinder type byte 0x19e5cd8 (expected 2 = 4:3: "
               "9,437,184 dots = 2048 x 1536 x 3): RAM the camera fills at start-up, NOT in the files and not read on a camera")
FIT_REGION = [hex(FIT_43), hex(FIT_43 + 24)]
FRAME_REGIONS = [[hex(t), hex(t + TABLE_LEN)] for _, t, _, _, _ in TABLES]
FIT_GUARD_REGION, RATIO_GUARD_REGION = [hex(FIT_FN), hex(FIT_FN + FIT_LEN)], [hex(RATIO_FN), hex(RATIO_FN + RATIO_LEN)]


def design_v1(facts):
    sites, guards = fill_sites(), fill_guards()
    finish(sites, guards)
    ref = json.loads((ROOT / "modding/designs/lcdfill_v2.json").read_text(encoding="utf8"))       # the A7 IV's working design: the same words and guards
    assert [(s["old"], s["new"]) for s in ref["sites"]] == [(s["old"], s["new"]) for s in sites], "not the words of lcdfill_v2"
    assert [g["bytes"] for g in ref["guards"]] == [g["bytes"] for g in guards], "not the guards of lcdfill_v2"
    assert [int(s["ram_address"], 16) - int(r["ram_address"], 16) for s, r in zip(sites, ref["sites"])][0] == MOVED
    assert len(sites) == 7 and len(guards) == 11
    return dict(COMMON, design="lcdfill_a7r5_v1",
                title="Rear screen (LCD) at 3:2 in movie mode with the focus frames: VDF fills the 3:2 panel with the 16:9 live view, and the frame widgets "
                      "expect the live view there (A7R V 4.00 port)",
                ported_from={"design": "lcdfill_v2", "build": "a7iv_602", "status": "works on an A7 IV (F791, F969); the same old and new words and the same guard bytes, in the same order"},
                table="VDF fit-mode table 0x1e4bc8 and the frame widgets' rectangle tables 0xd7b560, 0xd7b5d8, 0xd7b650 (entry: rear panel, 16:9) "
                      "[A7 IV addresses; A7R V: fit function %#x, fit table %#x, frame tables %s]" % (FIT_FN, FIT_43, ", ".join(hex(t) for _, t, _, _, _ in TABLES)),
                summary={"sites": len(sites), "bytes": 4 * len(sites), "guards": len(guards), "panel": "rear LCD, 3:2 (panel code 1 from type byte 3 at RAM 0x19e5ba8, expected)",
                         "picture": "16:9 live view (picture code 2)", "fit_stock": "letterbox (3)", "fit_new": "fill (0)",
                         "frame_rectangle_stock": list(RECT_169[1]), "frame_rectangle_new": list(RECT_FILL),
                         "viewfinder": "unchanged: a 4:3 panel (panel code 0) keeps the 16:9 letterbox and shows the squeezed frame, as on the A7 IV (lcdfill_a7r5_v2 adds it)",
                         "goes_with": ["the A7R V open-gate state (a 16:9 live view holding the whole 3:2 sensor area, squeezed 32/27)"]},
                while_applied="every 16:9 picture on the rear screen is stretched over the 3:2 panel (other movie formats and 16:9 playback look wrong there until the "
                              "step is put back); the viewfinder and HDMI are unchanged",
                checked_in_the_image=facts, sites=sites, guards=guards,
                word_regions={"FIT": FIT_REGION, "FRAMES": FRAME_REGIONS, "guard_only": [FIT_GUARD_REGION],
                              "note": "for a helper header in the gen_*_write.py WORD_REGIONS form (helper_a1m2 reads these keys): sites only inside FIT and FRAMES, "
                                      "guards also in the fit function"},
                checked_against=["cpapp-b.bin 4.00: every site and guard byte; fit function and tables byte-identical to the A7 IV's (0x1e4b78 -> %#x), frame tables "
                                 "byte-identical (0xd7b560 -> %#x), table loads %s, column map %#x = 2,1,0,3,0,3,0,4" % (FIT_FN, TABLES[0][1], facts["table_loads"], COLUMN_MAP),
                                 "lcdfill_v2.json (a7iv_602): the same old and new words and the same guard bytes, in the same order",
                                 "emulated: build/emu_lcd_a7r5.py (the A7R V's own panel-code function, fit function, picture-ratio function and the three frame checks)"],
                not_checked=["on a camera: nothing of this design has run on an A7R V",
                             PANELS_NOTE + ". If the rear byte reads 2 (4:3) the fit word is not read and the screen stays letterboxed, as on the A7S III with lcdfill_s3_v1",
                             "that the frame widgets use row 1 for the rear panel (the checks ask a model word, [.. + 0x244]; row 1 is the only row that takes the stock "
                             "16:9 view of a 3:2 panel: emulated, and it is the A7 IV's row)",
                             "that the open-gate live view of the A7R V port is a 16:9 frame (picture code 2) holding the whole 3:2 area, as on the A7 IV: if the "
                             "sensor-side design gives a native 3:2 live view instead, this step is not needed (3:2 on a 3:2 panel fills already)"])


def design_v2(facts):
    sites, guards = fill_sites(), fill_guards()
    sites += [{"ram_address": hex(CONST[0]), "old": cp(CONST[0], 4).hex(), "new": "4ff0020e",
               "note": "picture-ratio function, 16:9 picture: `mov.w lr, #9` to `#2` (the numerator of height = width x n / d) [A7 IV 0x1e4dc4, the word its "
                       "lcdratio21_v1 and C3 cycle write]"},
              {"ram_address": hex(CONST[1]), "old": cp(CONST[1], 4).hex(), "new": "032007e0",
               "note": "picture-ratio function, 16:9 picture: `movs r0, #16` to `#3` (the denominator); the `b` after it unchanged. With 2 and 3 the function adds "
                       "3 to the width first, as for its own 3:2 pictures: a 4:3 panel's letterbox gets the 3:2 height [A7 IV 0x1e4dc8]"}]
    assert cp(CONST[0], 4) == bytes.fromhex("4ff0090e") and cp(CONST[1], 4) == bytes.fromhex("102007e0")
    guards += [G(RATIO_FN, 16, "first 16 bytes of the picture-ratio function, as in the file [A7 IV 0x1e4da0]"),
               G(CONST[0] - 8, 8, "the function's own 3:2 case just before (lr 2, r0 3), as in the file [A7 IV 0x1e4dbc]"),
               G(CONST[1] + 4, 16, "the 16 bytes after the two constants (the 1:1 and 256:135 cases), as in the file [A7 IV 0x1e4dcc]")]
    for name, t, _, _, t4 in TABLES:
        e = entry(t, 2)
        for off, part in ((0, "x, y"), (4, "w, h")):
            sites.append({"ram_address": hex(e + off), "old": rect(RECT_169[2])[off:off + 4].hex(), "new": rect(RECT_32_ON_43)[off:off + 4].hex(),
                          "note": "%s: expected live-view rectangle for a 16:9 picture on the second output (the viewfinder; row 2), %s: stock %s to %s, the "
                                  "table's own rectangle of a 3:2 picture there [A7 IV %#x]" % (name, part, RECT_169[2], RECT_32_ON_43, entry(t4, 2) + off)})
        guards += [G(e - 8, 8, "the entry before (1:1 on the second output: 106, 26, 428, 428), as in the file"),
                   G(e + 8, 8, "the entry after (fifth aspect on the second output: 0, 71, 640, 338), as in the file")]
    finish(sites, guards)
    assert len(sites) == 15 and len(guards) == 20
    # the letterbox the function gives for 2/3 on the viewfinder's sizes, in the widgets' 640 x 480 grid: within their tolerance of 5
    for w, h in ((2048, 1536), (1600, 1200), (1024, 768), (800, 600)):
        hh = ((((w + 3) << 8) // 3) * 2 >> 8) & 0xFFFE
        got = (0, (h - hh) // 2 * 480 / h, 640, hh * 480 / h)
        assert all(abs(p - q) <= 2 for p, q in zip(got, RECT_32_ON_43)), (w, h, got)
    return dict(COMMON, design="lcdfill_a7r5_v2",
                title="Rear screen (3:2 panel) AND viewfinder (4:3 panel) show the open-gate live view at 3:2 with the focus frames: lcdfill_a7r5_v1 plus the "
                      "16:9 letterbox ratio 9/16 -> 2/3 and the second output's frame rectangles (A7R V 4.00)",
                status="OPTIONAL, not the screen step to ship: nothing of it has run on an A7R V, and the A7 IV kit it follows leaves the viewfinder alone. It takes "
                       "lcdfill_a7r5_v1's place. Applied over v1 the seven shared words are found already changed and the other eight are written; its put back "
                       "restores all fifteen. v1's own put back would restore only its seven words and leave v2's other eight (none of v1's guards covers them): put "
                       "v2 back with v2's own step",
                ported_from={"rear": "lcdfill_v2 (a7iv_602; works on an A7 IV)",
                             "viewfinder": "the constants: the two words the A7 IV's lcdratio21_v1 / lcdratio24_v1 / C3 cycle write on a camera (same instruction form, "
                                           "0x1e4dc4 / 0x1e4dc8), with the value 2/3 that works on the A7S III (lcdratio32_s3_v1, 4:3 panels, the other instruction form); "
                                           "row 2: as lcdratio32_s3_v1 and the A6700's lcdfill_a6700_v3"},
                summary={"sites": len(sites), "bytes": 4 * len(sites), "guards": len(guards), "includes": "the 7 words of lcdfill_a7r5_v1",
                         "ratio_stock": "9/16", "ratio_new": "2/3", "viewfinder_frame_rectangle_stock": list(RECT_169[2]),
                         "viewfinder_frame_rectangle_new": list(RECT_32_ON_43),
                         "note": "the remote-send check 0x128d60 reads rows 0 and 1 only; its row 2 is changed with the other two so that the three tables stay equal",
                         "goes_with": ["the A7R V open-gate state"]},
                while_applied="every 16:9 picture on the rear screen and in the viewfinder is shown at 3:2; HDMI is unchanged (its panel code gives fit 0 or 2, "
                              "where the ratio is not used)",
                checked_in_the_image=facts, sites=sites, guards=guards,
                word_regions={"FIT": FIT_REGION, "RATIO": [hex(CONST[0]), hex(CONST[1] + 4)], "FRAMES": FRAME_REGIONS, "guard_only": [FIT_GUARD_REGION, RATIO_GUARD_REGION],
                              "note": "sites only inside FIT, RATIO (the two constant words) and FRAMES; a guard may also lie in the fit-mode function with its tables or "
                                      "in the picture-ratio function"},
                checked_against=["cpapp-b.bin 4.00: every site and guard byte; the picture-ratio function byte-identical to the A7 IV's (0x1e4da0 -> %#x)" % RATIO_FN,
                                 "emulated: build/emu_lcd_a7r5.py"],
                not_checked=["on a camera: nothing of this design has run on an A7R V, and a 2/3 ratio in this instruction form has run on no camera (1/2, 4/9 and "
                             "5/12 have, on the A7 IV)", PANELS_NOTE,
                             "that the viewfinder is the output the frame checks call the second one (output-kind flag bit 1 -> row 2)",
                             "that the viewfinder's output is a 4:3 raster (2048 x 1536, or a smaller 4:3 one): emulated at 2048 x 1536, 1600 x 1200, 1024 x 768, 800 x 600"])


def regions(v1, v2):
    return {"about": "Where the A7R V 4.00 screen designs may have a site, and where only a guard, and what a read-only dump should copy and decode for the screen "
                     "step (cpapp-b.bin addresses; build/build_lcd_a7r5.py, modding/A7R5_PORT_SCREEN.md). In the form of helper_a6700/lcd_regions_a6700.json, "
                     "so a helper generator can read it as gen_a6700_write.py reads that file. Not yet copied into a helper folder.",
            "lcdfill_a7r5_v1": {"sites": [FIT_REGION] + FRAME_REGIONS,
                                "sites_note": "the fit words of a 16:9 picture (the site is %#x); the three frame tables" % FIT_32,
                                "guards": [FIT_GUARD_REGION], "guards_note": "a guard may also lie in the fit-mode function with its tables"},
            "lcdfill_a7r5_v2": {"sites": [FIT_REGION, [hex(CONST[0]), hex(CONST[1] + 4)]] + FRAME_REGIONS,
                                "sites_note": "v1's regions and the two words holding the ratio function's 16:9 constants",
                                "guards": [FIT_GUARD_REGION, RATIO_GUARD_REGION], "guards_note": "as v1, and the picture-ratio function"},
            "reference_entries": {
                "about": "the display keys of a helper reference file in the helper_a1m2/a1m2_reference.json form, which a1m2_run.py's dump decoder reads "
                         "(ref['panel_type'], ref['screen_words'], ref['screen_design'], ref['c3_ratio_constants']); it prints "
                         "`panel types: rear N (aspect), viewfinder N (aspect)`. Expected on an A7R V: rear 3 (3:2), viewfinder 2 (4:3)",
                "panel_type": {"rear": hex(PANEL_TYPE_REAR), "evf": hex(PANEL_TYPE_EVF), "codes": {"1": "16:9", "2": "4:3", "3": "3:2"},
                               "expected": {"rear": 3, "evf": 2}},
                "screen_design": v1["design"],
                "screen_words": [{"address": s["ram_address"], "stock": s["old"], "new": s["new"], "note": s["note"]} for s in v1["sites"]],
                "c3_ratio_constants": {"addresses": [hex(CONST[0]), hex(CONST[1])],
                                       "note": "the picture-ratio function's 16:9 constants (stock 4ff0090e 102007e0): what a later C-key routine would write "
                                               "per state, and what lcdfill_a7r5_v2 sets to 2/3 (4ff0020e 032007e0)"},
                "fit_word_16x9_on_3x2_panel": hex(FIT_32)},
            "dump_decoder": {
                "about": "A7R V 4.00 coprocessor RAM the read-only dump should copy and decode for the screen step. Panel type: 3 = 3:2, 2 = 4:3, 1 = 16:9 "
                         "(type -> panel code 0x1f1784, tables 0x1f1828 / 0xce1b30: 3 -> 1, 2 -> 0, 1 -> 2).",
                "panel_type_rear": hex(PANEL_TYPE_REAR),
                "panel_type_rear_note": "byte [0x19e5b8c + 0x1c], read by 0x686590 (>= 4 counts as 1). Expected 3 (3:2): Sony gives the monitor as 2,095,104 dots = 1024 x 682 x 3",
                "panel_type_rear_expected": 3,
                "panel_type_second": hex(PANEL_TYPE_EVF),
                "panel_type_second_note": "byte [0x19e5cbc + 0x1c], read by 0x6865a2 (>= 2 counts as 2): the viewfinder. Expected 2 (4:3): 9,437,184 dots = 2048 x 1536 x 3",
                "panel_type_second_expected": 2,
                "panel_codes": {"1": "16:9", "2": "4:3", "3": "3:2"},
                "report": "print both bytes with their meaning and say which screen design fits: rear 3 -> lcdfill_a7r5_v1 acts (expected); rear 2 -> v1's words are "
                          "never read (the rear panel is 4:3: a row 0 design would be needed, not built); rear 1, 0 or 4 and more -> 16:9 or unknown, stop and report. "
                          "second 2 -> the viewfinder is 4:3 (v2's extra words apply); anything else -> report only",
                "pages": ["0x1f0000", "0x1f1000", "0xe89000", "0x19e5000"],
                "fit_words_169": [hex(FIT_43), hex(FIT_32)],
                "fit_words_note": "fit mode of a 16:9 picture on panel code 0 (4:3) and 1 (3:2): 3, 3 stock; the screen step sets the second to 0 (3 letterbox, 0 fill)",
                "ratio_169": {"address": hex(CONST[0]), "stock": "4ff0090e102007e0", "patched_v2": "4ff0020e032007e0",
                              "note": "mov.w lr, #9 / movs r0, #16; b -> #2 / #3 (v2 only). The A7 IV form: n is byte 2 of the first word, d byte 0 of the second"},
                "frame_tables": {"cpActAfWindow": hex(TABLES[0][1]), "cpActAfWindowRemoteSend": hex(TABLES[1][1]), "cpActTrackingFrame": hex(TABLES[2][1])},
                "frame_table_layout": "3 rows (0 and 1 rear output: 1 on the 3:2 panel; 2 second output) x 5 aspect columns (3:2, 4:3, 1:1, 16:9, fifth) x (x, y, w, h) u16 "
                                      "on a 640 x 480 grid; the 16:9 column is entry 3: row r at table + 8 * (5 * r + 3) (the 5 columns of fx2_run.decode_pages)",
                "frame_rows_169_stock": {str(r): list(v) for r, v in RECT_169.items()},
                "frame_rows_169_v1": {"0": list(RECT_169[0]), "1": list(RECT_FILL), "2": list(RECT_169[2])},
                "frame_rows_169_v2": {"0": list(RECT_169[0]), "1": list(RECT_FILL), "2": list(RECT_32_ON_43)},
                "screen_words_v1": [{"address": s["ram_address"], "stock": s["old"], "new": s["new"]} for s in v1["sites"]],
                "screen_words_v2": [{"address": s["ram_address"], "stock": s["old"], "new": s["new"]} for s in v2["sites"]],
                "desqueeze_note": "the coprocessor layout 0x1f116c has no De-Squeeze test (as the A7 IV 6.02's): nothing to read"}}


def check_regions(reg, d):
    """helper gen_*_write.words_header's rules, applied here so a header generator cannot fail on them."""
    r = reg[d["design"]]
    sr = [(int(a, 16), int(b, 16)) for a, b in r["sites"]]
    gr = sr + [(int(a, 16), int(b, 16)) for a, b in r["guards"]]
    within = lambda a, n, regs: any(lo <= a and a + n <= hi for lo, hi in regs)
    assert all(within(int(s["ram_address"], 16), 4, sr) for s in d["sites"]), d["design"]
    assert all(within(int(g["ram_address"], 16), len(g["bytes"]) // 2, gr) for g in d["guards"]), d["design"]


def designs():
    facts = check()
    return design_v1(facts), design_v2(facts)


if __name__ == "__main__":
    v1, v2 = designs()
    reg = regions(v1, v2)
    for d in (v1, v2):
        check_regions(reg, d)
        out = ROOT / "modding" / "designs" / (d["design"] + ".json")
        out.write_text(json.dumps(d, indent=1) + "\n", encoding="utf8", newline="\n")
        pokes = out.with_name(d["design"] + "_pokes_ram.txt")
        pokes.write_text("".join("%s %s\n" % (s["ram_address"], s["new"]) for s in d["sites"]), encoding="utf8", newline="\n")
        print("%s: %d sites, %d guards; sha256 %s" % (out.name, len(d["sites"]), len(d["guards"]), hashlib.sha256(out.read_bytes()).hexdigest()))
        for s in d["sites"]:
            print("  %s %s -> %s  %s" % (s["ram_address"], s["old"], s["new"], s["note"][:96]))
    REGIONS.parent.mkdir(parents=True, exist_ok=True)
    REGIONS.write_text(json.dumps(reg, indent=1) + "\n", encoding="utf8", newline="\n")
    print("wrote", REGIONS.relative_to(ROOT))
