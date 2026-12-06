# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""A7R V 4.00 (a7r5_400) coprocessor RAM words of the open-gate kit's memory/size side (A7R V port, 2026-11-29).

  C:/Python313/python.exe -B build/build_ram_words_a7r5.py
        writes modding/designs/outsz2560_a7r5_v1.json (+ _pokes_ram.txt), evidence/a7r5/dmm/size_table_a7r5.json,
        evidence/a7r5/dmm/raw_write_buffer_a7r5.json and evidence/a7r5/dmm/dump_addresses_a7r5.json
  C:/Python313/python.exe -B build/build_ram_words_a7r5.py --dmmwb ROWS --pitch BYTES [--name dmmwb_a7r5_v1] [--write] [--force]
        a taller movie raw write buffer (memory id 0x43e) for a first stage of ROWS rows of BYTES per line, in place: checked in the
        A7R V's own DMM allocator; writes modding/designs/<name>.json only with --write. Refuses when the stock unit already holds the
        stage (not needed) unless --force, and when the size does not fit the two layouts in place.
  C:/Python313/python.exe -B build/build_ram_words_a7r5.py --fehold
        prints why there is no fehold_a7r5_v1 (the code it would change is not in this build) and writes nothing.

A parameterised copy of build/build_ram_words_a1.py. CLOSEST SIBLING: the FX30 6.01 (the A7 IV's generation of this code, relinked), not
the A7C II / A1 II generation although the body has 8K modes:
  - size-table set-up 0x499534 = the A7 IV's 0x4293c8 and the FX30's 0x4644bc (match_thumb exact, one hit, from both; from the A7C II's
    0x4b7354, the A6700's, the ZV-E1's, the FX2's, the A1 II's and the A7S III's: no hit), the FX30's 0x37e bytes;
  - its reader, the resize set-up 0x4b5830 = the FX30's 0x480970 (match_seed over 1,100 bytes: 210 votes from the FX30's, 67 from the
    A7 IV's 0x4455a4; diff_consts 337 of 381 aligned): the size class at [r6 + 0x7c] as on the FX30 (A7 IV and A1: +0x74);
  - over twelve functions of this side measured the same way (work/a7r5_port_ram/closest.py, evidence/a7r5/dmm/closest_sibling_a7r5.json):
    FX30 886 votes and 9 exact starts, A7 IV 846 / 8, A7C II 644 / 5, A6700 640 / 5, A1 636 / 6, A1 II 459 / 5; the frame flow is exact
    against the FX30 only;
  - the DMM module = the A7 IV's moved as one block (+0xde2e6), as on the FX30 (+0x6892e); the A1's and FX6's did not move as one block;
  - the drive-parameter control object has the FX30's offsets (build/emu_drvparam.py a7r5_400).
What it has of the A1's: the DmmCfg.bin platform (17 regions, the raw buffer in a 0x38 parent, an 8K buffer id 0x49e of 2 x 42,440,704).

1. Output size `outsz2560_a7r5_v1` (the A7 IV's working outsz2560_v1; closest relative outsz2560_fx30_v1, RAM 0x155d444):
  - The movie size table is filled at run time by 0x499534 (base 0x1915b30, table at base + 0x50 = 0x1915b80). build/emu_size_table.py
    a7r5_400 runs it alone: its 16 entries equal the A7 IV's and the FX30's (asserted): ONE 8K class, 7680 x 4320 with memory ids 0x49e /
    0x43f (class 1); 3840 x 2160 entries 0x43e / 0x2d9 at 0x1915bb0 / 0x1915bb8 (class 3).
  - The reader's tbh at 0x4b58f6 on the request's size class [r6 + 0x7c] (bound 12) loads base + 0x88 = 0x1915bb8 in case 3. Decoded
    from the file below; cases 1..11 pick the same entries as the FX30's switch (0x480a36) and the A7 IV's (0x44566a).
  - The output buffer of that entry, memory id 0x2d9, is 9 units of 13,271,040 bytes (as the A7 IV and FX30); a 3840 x 2560 picture at
    format code 2 (x 1.25 bytes per pixel, read on the A7 IV camera; the picture-bytes function 0x4b4a9c = A7 IV 0x444814, match_thumb
    exact) is 12,288,000 bytes. At code 3 it would be 14,745,600 and would not fit.
  Guards: the entry before (3840, 2160, memory id 0x43e) and this entry's memory id (0x2d9). Old/new/guard bytes equal the A7 IV's,
  FX30's and A1's designs (asserted).

2. Movie raw write buffer (memory id 0x43e, DMM key 0x57f): the stock unit holds the full-height stage; no DMM step.
  - Units: SEVEN records of 26,040,064 bytes in two layouts of a 130,023,424-byte parent (key 0x38): group 0x8d (0x635 of 13,271,040 +
    four 0x57f) and group 0x8f (0x635 + three 0x57f + 0x6b3 of 26,040,064, id 0x614), both limit 1, 12,592,128 bytes free in each.
  - The refusal check is the A7 IV's: port set-up 0x258174 (= A7 IV 0x247898, FX30 0x24e6d8: match_thumb exact; text 'CamCore: AIF%d
    out[0x%x] > memsize[0x%x]' at 0xf267bb), out = ((skip + 1) x (rows - 1) + 1) x line bytes, called only by the wrapper 0x74abe0
    (= A7 IV 0x6cef98, FX30 0x715432), which takes the line bytes from 0x258450(format, width): formats 0, 8, 13..16 x 2; 1..3 x 0.5;
    4..6 x 1; 7 x 1.5 (width rounded up to 16); 9 x 2.5; 10 x 3; 11, 12 x 4; formats 0x10 and 6 pack two lines (lines halved, line
    bytes doubled).
  - THE BYTES-PER-PIXEL ASSUMPTION OF THE SIBLINGS (A7 IV F673, FX30, A6700): need = rows x pitch at ONE byte per stage pixel, the pitch
    being the stage's memory width (= the sum of the two halves' frame widths, picture record +0x20). It is what the frame flow chooses:
    0x4aacea `type = 6; if ([ctx + 0x16a8] == 2) type = 0xf`, stored at ctx + 0x1520 (the A7 IV's 0x43af3a: ctx +0x15f8 / +0x1470), type 6
    being one byte a sample and 0xf two (the 'raw 2' case). The A7 IV's unit is exactly 7040 x 3958 by this rule and its 7040 x 4688
    unit records open gate on the camera; the A6700's is exactly 6016 x 3356.
  - On the A7R V: the resize set-up's view gives the stock full-frame 4K stage as 4800 x 2692 (memory width; 4764 active; halves
    2396 + 2396 = 4792 at record +0x20). Stock 4800 x 2692 = 12,921,600; open gate 4800 x 3188 = 15,302,400 <= 26,040,064 (the unit
    holds 5,425 rows of 4,800 bytes). THE SAME BUFFER ALREADY CARRIES A LARGER STOCK STAGE: the Super 35 4K modes 0x881 / 0x8c1 (the
    same size class 3, so the same id 0x43e) have a 6272 x 3528 stage = 22,127,616 bytes at one byte per pixel, which also rules out more
    than 1.17 bytes per pixel there (and the 8K class's 7744 x 4328 stage in its 42,440,704-byte unit rules out more than 1.26).
  - What is NOT ruled out by sizes alone: two bytes per pixel over the full width in the full-frame 2x2 mode only (stock 4800 x 2 x 2692
    = 25,843,200 would still fit, the open-gate stage 30,604,800 would not). That would need the raw word to be 2 in this mode and not in
    Super 35. The raw word (ctx + 0x16a8, copied from the request's +0xec at 0x4a1c44) is, by the A7 IV / FX2 reading (F924,
    reference/hdmi_output_and_raw.md), SET_MOVIE_FORMAT's `raw` byte: 2 = HDMI raw, reset to 0 each frame unless the sensor mode is a RAW
    mode (0x28xx; the A7R V's are 0x2820 / 0x28c0, stage 3904 x 2168 = 16,927,744 bytes at two bytes, which fits). 0x8c0 / 0x880 are not
    RAW modes. Read on the A7R V too: the mode test 0xaf9d36 (0x2820, 0x28c0, 0x2880; = A7 IV 0xa1eb0c) and its one caller, the sync
    task's 0x4b9c02 `if ([sync + 0x12d0] == 2 && !raw_mode([sync + 0x11e4])) [sync + 0x12d0] = 0` (the A7 IV's 0x4498bc instruction for
    instruction). The copy of that word into ctx + 0x16a8 is taken from the A7 IV's reading, and no camera has been read.
  - `--dmmwb ROWS --pitch BYTES` is kept for that case, in place: the largest unit both layouts still take is 29,188,096 bytes (group
    0x8d: 13,271,040 + 4 x S <= 130,023,424), i.e. 3,040 rows of 9,600 bytes: NOT enough for 3,188 rows at two bytes per pixel; that
    would need a layout change (fewer 0x57f units in a parent), which is not designed here.

3. fehold: the A1 II's / FX2's override call (output / (1 - margin) stored as the first-scaler size) is not in this build: the resize
   set-up 0x4b5830 calls only 0x4a2fd4, 0x95cacc, 0x95cc0c, 0x95cb0e, the print 0xb0de92 and the record readers 0x740c62 / 0x740f26 /
   0x741042 (build/emu_rcinput_a7r5.py). There is no fehold_a7r5_v1.

4. Unit-count setting: the split rule 0x4a0d80 (= A7 IV 0x430d5c, match_thumb exact) reads the byte [0x1915d94 + 0x10] = 0x1915da4 (A7 IV
   0x143c9b8, A7C II 0x1a533b4) with the same {1, 2, 4} table (0x4a0e2c). The 3840 x 2560 kit does not write it (the output stays 3,840
   wide), so no word and no guard; the address is given for a dump.
Design only; nothing has run on an A7R V.
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import emu_dmm_server as E  # noqa: E402
import emu_size_table  # noqa: E402
import find_movw  # noqa: E402
import locate_file  # noqa: E402
import parse_dmmcfg as P  # noqa: E402

B = 0x108000
BUILD, NAME = "a7r5_400", "outsz2560_a7r5_v1"
IMG = locate_file.locate(BUILD, "cpapp-b.bin").read_bytes()
SHA = hashlib.sha256(IMG).hexdigest()
SETUP, SETUP_BYTES, TABLE_BASE, TABLE_OFF = emu_size_table.CONSTS[BUILD]
RESIZE_SETUP, RESIZE_CALLER = 0x4B5830, 0x4BA8AE
OBJECT, CONTEXT, VIEW_OFF = 0x165D758, 0x164EEF0, 0x1974
# (switch address of the tbh, its bound, the base register value, the offset case 3 loads)
READERS = {"a7r5_400": (0x4B58F6, 0xC, 0x1915B30, 0x88), "fx30_601": (0x480A36, 0xC, 0x155D3BC, 0x88), "a7iv_602": (0x44566A, 0xC, 0x143C734, 0x88)}
KEY, PARENT, OUT_ID, RAW_ID = 0x57F, 0x38, 0x2D9, 0x43E
RAW_GROUPS = (0x8D, 0x8F)
RAW_LAYOUT = [0x8D] * 4 + [0x8F] * 3
STOCK_UNIT = 26040064
STAGE_W, STAGE_ROWS, STOCK_ROWS = 4764, 3188, 2692      # the sensor design's first stage 4764 x 3188 (crop 4752 x 3168); stock 4764 x 2692
STAGE_MEM_W = 4800                                      # the stage's memory width as the resize set-up's view gives it (build/emu_rcinput_a7r5.py)
PAIR_4K, PAIR_S35, PAIR_8K = (0xD15650, 0xD16208), (0xD16DC0, 0xD17978), (0xD12770, 0xD13328)   # build/emu_record_selector.py a7r5_400
SELE, SELE_COUNTERS, SELE_FORCE, SELE_TEXT = 0x4A2238, (0x192A448, 0x192A44C), 0x4A22BE, 0x4A235C
SPLIT_RULE, UNIT_COUNT_STRUCT = 0x4A0D80, 0x1915D94
ID_PAGES = (0x95E000, 0x499000, 0x4B5000, 0xBDD000)     # pages of 0x95ea64, 0x499534, 0x4b5830 and the DMM readers / set-up
EVID = ROOT / "evidence/a7r5/dmm"
MD = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)


def image(build):
    return IMG if build == BUILD else locate_file.locate(build, "cpapp-b.bin").read_bytes()


def dis(a, n, img=IMG):
    return [(i.address, i.mnemonic, i.op_str) for i in MD.disasm(img[a - B:a - B + n], a)]


def case_load(build, case):
    """Decode the reader's tbh switch from the file: the address it jumps to for `case`, and the base and offset that case loads
    (None for a case that loads nothing from the table: the error case 0 and the cases past the last size class)."""
    sw, bound, base, _ = READERS[build]
    img = image(build)
    pre = list(MD.disasm(img[sw - 4 - B:sw + 4 - B], sw - 4))          # cmp r0, #bound (16-bit); bhi (16-bit); tbh
    assert [i.mnemonic for i in pre] == ["cmp", "bhi", "tbh"] and pre[0].op_str.endswith("#%#x" % bound), pre
    entries = struct.unpack_from("<%dH" % (bound + 1), img, sw + 4 - B)
    target = sw + 4 + 2 * entries[case]
    ins = list(MD.disasm(img[target - B:target + 12 - B], target))[:3]
    if [i.mnemonic for i in ins][:2] != ["movw", "movt"] or not ins[2].mnemonic.startswith("ldr"):
        return target, None, None
    lo, hi = int(ins[0].op_str.split("#")[1], 0), int(ins[1].op_str.split("#")[1], 0)
    if (hi << 16 | lo) != base:
        return target, None, None
    return target, base, int(ins[2].op_str.split("#")[1].rstrip("]"), 0)


def loads_of(base, off):
    """Every MOVW/MOVT build of `base` in the image followed within eight instructions by a load at [reg, #off]."""
    hits = []
    names = {"r9": "sb", "r10": "sl", "r11": "fp", "r12": "ip", "r13": "sp", "r14": "lr"}
    for val, addr, reg in find_movw.pairs(IMG, base, base + 1, code_end=B + len(IMG)):
        reg = "r%d" % int(reg)
        reg = names.get(reg, reg)
        for i in list(MD.disasm(IMG[addr - B:addr + 32 - B], addr))[:8]:
            if i.mnemonic.startswith("ldr") and i.op_str.endswith("[%s, #%#x]" % (reg, off)):
                hits.append(hex(i.address))
    return sorted(set(hits))


def code_facts():
    """What the header says about the code, asserted on the A7R V's image. Returns the line-bytes table (bytes per pixel x 2 by format)."""
    ops = lambda a, n: [(m, o) for _, m, o in dis(a, n)]
    assert dis(SETUP, 2)[0][1] == "push" and dis(SETUP + SETUP_BYTES - 2, 2)[0][1:] == ("pop", "{r4, r5, r6, r7, pc}"), "the size-table set-up's bounds"
    assert dis(RESIZE_SETUP, 2)[0][1] == "push"
    assert dis(0x4B58F0, 10) == [(0x4B58F0, "ldr", "r0, [r6, #0x7c]"), (0x4B58F2, "cmp", "r0, #0xc"), (0x4B58F4, "bhi", "#0x4b5954"),
                                 (0x4B58F6, "tbh", "[pc, r0, lsl #1]")], "the reader's switch"
    # the caller: r5 = the context (callee-saved across the two calls between), r4 = the object, r1 = context + 0x1974
    assert ops(0x4BA862, 4) == [("movw", "r5, #0xeef0")] and ops(0x4BA86E, 4) == [("movt", "r5, #0x164")]
    between = [(a, m, o) for a, m, o in dis(0x4BA872, 0x4BA89E - 0x4BA872) if o.split(",")[0] == "r5" and not m.startswith(("cmp", "tst", "str"))]
    assert not between, between
    assert ops(0x4BA89E, 20) == [("movw", "r4, #0xd758"), ("movw", "r0, #0x1974"), ("movt", "r4, #0x165"), ("adds", "r1, r5, r0"),
                                 ("mov", "r0, r4"), ("bl", "#0x4b5830")], ops(0x4BA89E, 20)
    assert IMG[0xF267BB - B:].startswith(b"CamCore: AIF%d out[0x%x] > memsize[0x%x]")
    assert ops(0x74AC34, 4) == [("bl", "#0x258174")] and ops(0x74ABF4, 4) == [("bl", "#0x258450")]
    assert ops(0x74AC12, 16) == [("cmp", "r5, #0x10"), ("it", "ne"), ("cmpne", "r5, #6"), ("bne", "#0x74ac24"), ("lsrs", "r2, r2, #1"),
                                 ("lsrs", "r3, r3, #1"), ("lsls", "r0, r0, #1"), ("lsls", "r4, r4, #1")], "the wrapper's two-line packing of formats 0x10 and 6"
    # line bytes by format: the tbb table of 0x258450 (17 cases), decoded to bytes per pixel x 2
    assert dis(0x258458, 8)[:3] == [(0x258458, "cmp", "r1, #0x10"), (0x25845A, "bhi", "#0x258480"), (0x25845C, "tbb", "[pc, r1]")]
    kinds = {0x258472: 4, 0x258476: 1, 0x2584A4: 2, 0x258488: 3, 0x258498: 5, 0x2584A0: 6, 0x25847C: 8}
    half = [kinds[0x258460 + 2 * b] for b in IMG[0x258460 - B:0x258460 - B + 17]]
    assert half == [4, 1, 1, 1, 2, 2, 2, 3, 4, 5, 6, 8, 8, 4, 4, 4, 4], half
    # the frame flow's write type: 6 unless the raw word is 2
    assert ops(0x4AACEA, 26) == [("movw", "r0, #0x16a8"), ("movs", "r1, #6"), ("ldr.w", "r0, [fp, r0]"), ("cmp", "r0, #2"), ("mov.w", "r0, #0x1520"),
                                 ("it", "eq"), ("moveq", "r1, #0xf"), ("movs", "r3, #0"), ("str.w", "r1, [fp, r0]")], ops(0x4AACEA, 26)
    # the raw word is put back to 0 each frame unless the drive mode is a RAW mode (0x2820, 0x28c0, 0x2880)
    assert ops(0xAF9D36, 28) == [("movw", "r1, #0x2820"), ("cmp", "r0, r1"), ("beq", "#0xaf9d4a"), ("cmp.w", "r0, #0x28c0"), ("beq", "#0xaf9d4a"),
                                 ("cmp.w", "r0, #0x2880"), ("bne", "#0xaf9d4e"), ("movs", "r0, #1"), ("bx", "lr"), ("movs", "r0, #0"), ("bx", "lr")]
    assert ops(0x4B9C02, 36) == [("movw", "r0, #0x12d0"), ("ldr.w", "r0, [fp, r0]"), ("cmp", "r0, #2"), ("bne", "#0x4b9c26"), ("movw", "r0, #0x11e4"),
                                 ("ldr.w", "r0, [fp, r0]"), ("bl", "#0xaf9d36"), ("cbnz", "r0, #0x4b9c26"), ("movw", "r0, #0x12d0"), ("movs", "r1, #0"),
                                 ("str.w", "r1, [fp, r0]")], ops(0x4B9C02, 36)
    # the split rule's setting byte and its table
    assert ops(0x4A0DC6, 10) == [("movw", "r2, #0x5d94"), ("movt", "r2, #0x191"), ("ldrb", "r2, [r2, #0x10]")]
    assert struct.unpack_from("<3I", IMG, 0x4A0E2C - B) == (1, 2, 4)
    return half


def outsz():
    half_bytes = code_facts()
    t, rows, writes = emu_size_table.table(BUILD)
    t_f, rows_f, _ = emu_size_table.table("fx30_601")
    t_7, rows_7, _ = emu_size_table.table("a7iv_602")
    assert t == TABLE_BASE + TABLE_OFF == 0x1915B80 and rows == rows_f == rows_7, "the A7R V's table differs from the A7 IV's / FX30's"
    assert rows[2] == (7680, 4320, 0x49E) and rows[3] == (7680, 4320, 0x43F) and not any(w == 8192 for w, _, _ in rows)
    assert rows[6] == (3840, 2160, RAW_ID) and rows[7] == (3840, 2160, OUT_ID)
    lo, hi = min(a for a, _, _ in writes), max(a + s for a, s, _ in writes)
    assert not (lo <= UNIT_COUNT_STRUCT + 0x10 < hi), "the set-up writes the unit-count setting"
    site = t + 8 * 7
    tgt, base, off = case_load(BUILD, 3)
    tgt_f, base_f, off_f = case_load("fx30_601", 3)
    tgt_7, base_7, off_7 = case_load("a7iv_602", 3)
    assert base + off == site and base_f + off_f == 0x155D444 == t_f + 8 * 7 and base_7 + off_7 == 0x143C7BC == t_7 + 8 * 7, "case 3 does not load the second 3840 x 2160 entry"
    others = {c: case_load(BUILD, c)[2] for c in range(13)}
    others_f = {c: case_load("fx30_601", c)[2] for c in range(13)}
    others_7 = {c: case_load("a7iv_602", c)[2] for c in range(13)}
    live = [c for c in range(13) if others[c] is not None]
    assert live == [c for c in range(13) if others_f[c] is not None] == [c for c in range(13) if others_7[c] is not None] and 3 in live
    assert all(base + others[c] - t == base_f + others_f[c] - t_f == base_7 + others_7[c] - t_7 for c in live), "the switches pick different entries"
    readers = loads_of(base, off)
    assert hex(tgt + 8) in readers, readers
    cfg = P.Config(P.find_file(BUILD), BUILD)
    out_units = sorted(u["size"] for k in cfg.id_rows[OUT_ID]["keys"] for u in cfg.units_by_key[k])
    assert out_units == [13271040] * 9 and 3840 * 2560 * 5 // 4 <= out_units[0] < 3840 * 2560 * 3 // 2
    refs = {n: json.loads((ROOT / f"modding/designs/{n}.json").read_text(encoding="utf8")) for n in ("outsz2560_v1", "outsz2560_fx30_v1", "outsz2560_a1_v1")}
    ref = refs["outsz2560_v1"]
    sites = [{"ram_address": hex(site), "old": struct.pack("<HH", 3840, 2160).hex(), "new": struct.pack("<HH", 3840, 2560).hex(),
              "note": "size class 3, second entry: output width and height [A7 IV 0x143c7bc, FX30 0x155d444, A1 0x14b774c]"}]
    guards = [{"ram_address": hex(site - 8), "bytes": struct.pack("<HHI", 3840, 2160, RAW_ID).hex(),
               "note": "the entry before: 3840, 2160, memory id 0x43e [A7 IV 0x143c7b4, FX30 0x155d43c, A1 0x14b7744]"},
              {"ram_address": hex(site + 4), "bytes": struct.pack("<I", OUT_ID).hex(), "note": "this entry's memory id, 0x2d9 [A7 IV 0x143c7c0, FX30 0x155d448, A1 0x14b7750]"}]
    for r in refs.values():
        for mine, theirs in ((sites, r["sites"]), (guards, r["guards"])):
            assert [(x.get("old"), x.get("new"), x.get("bytes")) for x in mine] == [(x.get("old"), x.get("new"), x.get("bytes")) for x in theirs]
    res = {"design": NAME, "build": BUILD, "camera": "ILCE-7RM5 (A7R V), firmware 4.00",
           "title": "Output size of the stock 4K size class: 3840x2160 to 3840x2560, in the coprocessor's movie size table (RAM) (A7R V 4.00 port)",
           "kind": "ram_words", "artifact": "cpapp-b.bin, RAM only: these bytes are not in the file",
           "emulated_image_sha256": SHA,
           "generated_by": "build/build_ram_words_a7r5.py", "ported_from": {"design": "outsz2560_v1", "build": "a7iv_602", "also_as": "outsz2560_fx30_v1 (fx30_601, the same set-up function relinked and the same reader form), outsz2560_a1_v1 (a1_400)"},
           "status": "addresses from emulating and reading the A7R V's own code; never read or written on an A7R V. The same word change (outsz2560_v1) "
                     "works on the A7 IV (requests 26 to 29, F688, F698, F700) and, as outsz2560_fx30_v1, records on the FX30 (the A7R V's set-up "
                     "and reader are those bodies' functions relinked)",
           "table": f"movie size table {t:#x} (base {base:#x} + {TABLE_OFF:#x}; {SETUP:#x} fills it; the reader {RESIZE_SETUP:#x}, tbh {READERS[BUILD][0]:#x} case 3, loads base + {off:#x} = {site:#x})",
           "summary": dict(ref["summary"], goes_with=["the A7R V sensor-side design (first stage 4764 x 3188, squeezed into the stock 4336 x 2438 front end, or the real-rows variant)",
                                                      "the A7R V encoder-side design (3840 x 2560)",
                                                      "no raw-write-buffer change: the stock id 0x43e unit holds the 3188-row stage at one byte per stage pixel"]),
           "emulated": {"function": hex(SETUP), "bytes": SETUP_BYTES, "base": hex(base), "table": hex(t), "stores_into_block": len(writes),
                        "stores_span": [hex(lo), hex(hi)],
                        "entries_equal_a7iv_602_and_fx30_601": True, "entries": [[w, h, hex(m)] for w, h, m in rows],
                        "reader": {"function": hex(RESIZE_SETUP), "caller": hex(RESIZE_CALLER), "switch": hex(READERS[BUILD][0]), "size_class_at": "[r6 + 0x7c]",
                                   "case_3_code": hex(tgt), "case_3_loads": hex(base + off),
                                   "cases_that_load_an_entry": live, "their_entry_offsets": [hex(base + others[c] - t) for c in live],
                                   "fx30_601_switch": hex(READERS["fx30_601"][0]), "fx30_601_case_3_loads": hex(base_f + off_f),
                                   "a7iv_602_switch": hex(READERS["a7iv_602"][0]), "a7iv_602_case_3_loads": hex(base_7 + off_7),
                                   "every_load_of_base_plus_0x88": readers},
                        "output_buffer_id_0x2d9_units": out_units},
           "sites": sites, "guards": guards,
           "precondition": "a movie mode has run its size set-up (on the A7S III the table is zero before, and the guards then refuse); write it with "
                           "the camera in stills, as on the A7 IV",
           "restore": "write the old word back, or cold boot (the set-up fills the table again)",
           "checked_against": ["build/emu_size_table.py a7r5_400 (the A7R V's set-up run alone; entries equal the A7 IV's and the FX30's)",
                               "the tbh switches of the A7R V (0x4b58f6), FX30 (0x480a36) and A7 IV (0x44566a) readers, decoded from the files: every case that loads an entry picks the same one",
                               "the A7R V's DmmCfg.bin: id 0x2d9 = 9 x 13,271,040 bytes",
                               "build/emu_rcinput_a7r5.py (the reader run alone: output 3840x2560 with this word; first-scaler size always the records' 4336x2438)"],
           "not_shown": ["anything on an A7R V",
                         "the A7R V's format code in 4K (2 on the A7 IV camera, request 25; at code 3 a 3840x2560 picture would need 14,745,600 bytes, "
                         "more than the 13,271,040-byte unit)",
                         "what the table holds on a camera: the emulation runs the set-up with zeroed state (on the A7S III camera class 0 held 2048x1364, "
                         "the stills live view, and classes 1 to 7 were as emulated)",
                         "that the 4K movie request has +0x1c = 0 on the A7R V: for other values the reader limits the output to the first-scaler size "
                         "(3840x2438 with the squeeze design; build/emu_rcinput_a7r5.py). The A7 IV and FX30, same code, record 3840x2560 over a "
                         "2,438-row first-scaler picture"]}
    dd = ROOT / "modding/designs"
    (dd / f"{NAME}.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf8", newline="\n")
    (dd / f"{NAME}_pokes_ram.txt").write_text("".join(f"{x['ram_address']} {x['new']}\n" for x in sites), encoding="utf8", newline="\n")
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "size_table_a7r5.json").write_text(json.dumps(
        {"about": "The A7R V 4.00 movie size table as its set-up 0x499534 leaves it when run alone with zeroed state (build/emu_size_table.py a7r5_400; "
                  "build/build_ram_words_a7r5.py). Emulated; nothing was read on an A7R V.",
         "function": hex(SETUP), "bytes": SETUP_BYTES, "base": hex(base), "table": hex(t), "stores_into_block": len(writes),
         "entries": [{"address": hex(t + 8 * k), "class": k // 2, "entry": k % 2, "width": w, "height": h, "memory_id": hex(m)} for k, (w, h, m) in enumerate(rows)],
         "equal_to_a7iv_602_and_fx30_601": True, "site": sites[0], "guards": guards,
         "words_header_region": {"SIZE_TABLE": [hex(t), hex(t + 0x80)]},
         "line_bytes_by_format_0x258450_x2": half_bytes}, indent=1) + "\n", encoding="utf8", newline="\n")
    print(f"{NAME}: site {site:#x} {sites[0]['old']} -> {sites[0]['new']}; guards {[g['ram_address'] for g in guards]}; table {t:#x} = A7 IV's / FX30's; "
          f"reader case 3 at {tgt:#x} loads {base + off:#x} (FX30 {base_f + off_f:#x}); loads of base+{off:#x}: {readers}")
    print(f"  sha256 {hashlib.sha256((dd / f'{NAME}.json').read_bytes()).hexdigest()}")
    return res


# ------------------------------------------------------------------ the raw write buffer

def raw_units(cfg):
    us = [u for u in cfg.units_by_key[KEY]]
    assert sorted(u["group"]["gid"] for u in us) == RAW_LAYOUT and all(u["size"] == STOCK_UNIT for u in us)
    return us


def max_in_place(cfg):
    """The largest unit size (multiple of 128) for which both layouts still fit their parent, from the layouts' own arithmetic."""
    parent = min(cfg.parent_sizes(PARENT))
    best = None
    for s in range(STOCK_UNIT, parent, 128):
        ok = True
        for g in (g for g in cfg.groups if g["gid"] in RAW_GROUPS):
            run = 0
            for u in g["units"]:
                a = cfg.align(u["type"])
                run = ((run + a - 1) & -a if a else run) + (s if u["key"] == KEY else u["size"])
            ok &= run <= parent
        if not ok:
            break
        best = s
    return best, parent


def server(cfg, size=None):
    s = E.Server(cfg.data, cfg)
    assert s.init() == 0 and s.cur == len(cfg.data) and not s.fatal
    assert s.u32(E.G_UNITS) == s.u32(E.G_WS) + E.WS_UNITS_AT, "the unit objects are not WS_UNITS_AT into the workspace"
    words = []
    if size:
        for gid in RAW_GROUPS:
            words += s.set_size(KEY, gid, size)
    return s, words


def opens_check(cfg, size):
    """Seven opens of 0x43e, then 0x4b8 twice and 0x614, an eighth 0x43e, then free everything: the A7R V's own allocator."""
    s, words = server(cfg, size)
    n = len(RAW_LAYOUT)
    out = [s.open(RAW_ID) for _ in range(n)] + [s.open(0x4B8), s.open(0x4B8), s.open(0x614), s.open(RAW_ID)]
    want = size or STOCK_UNIT
    assert all(o["ok"] and [x["size"] for x in o["extents"]] == [want] for o in out[:n]), "an open of 0x43e did not return the expected size"
    assert all(out[n + k]["ok"] and out[n + k]["extents"][0]["size"] == 13271040 for k in (0, 1)), "0x4b8 no longer opens twice"
    assert out[n + 2]["ok"] and out[n + 2]["extents"][0]["size"] == 26040064, "0x614 no longer opens"
    assert not out[n + 3]["ok"], "an eighth write buffer was expected to be refused"
    spans = sorted((int(x["address"], 16), int(x["address"], 16) + x["size"]) for o in out if o["ok"] for x in o["extents"])
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "opened units overlap"
    bases = sorted(cfg.bases(PARENT))
    parent = min(cfg.parent_sizes(PARENT))
    assert all(any(b <= lo and hi <= b + parent for b in bases) for lo, hi in spans), "a unit lies outside its parent"
    frees = [s.free(k) for k in range(n + 3)]
    assert all(f["ok"] for f in frees) and not s.fatal
    assert not [o for o in s.objects() if o["in_use"]], "something stayed in use after the frees"
    return {"opens_of_0x43e": [o["extents"][0] for o in out[:n]], "opens_of_0x4b8": [out[n]["extents"][0], out[n + 1]["extents"][0]], "open_0x614": out[n + 2]["extents"],
            "eighth_open_of_0x43e": out[n + 3]["result"], "all_inside_a_parent_and_disjoint": True, "all_freed": True}, words


def record_fields(pair):
    v = [{struct.unpack_from("<H", IMG, a - B + o)[0] for a in pair} for o in (0xE, 0x16)]
    assert all(len(x) == 1 for x in v)
    return {"pair": [hex(a) for a in pair], "stage_rows": v[0].pop(), "active_rows": v[1].pop(),
            "half_frame_widths_0x20": [struct.unpack_from("<H", IMG, a - B + 0x20)[0] for a in pair]}


def stage_views():
    """The first-stage block of the resize set-up's view for the three stock classes (build/emu_rcinput_a7r5.py: 0x4b5830 run alone)."""
    import emu_rcinput_a7r5 as R
    out = {}
    for name, mode in (("0x8c0 (full-frame 4K)", 0x8C0), ("0x8c1 (Super 35 4K)", 0x8C1), ("0x2c0 (8K)", 0x2C0)):
        r = R.run((), 0, mode)
        b = r["first_stage_block_0x14"]
        out[name] = {"memory_width": b[0], "rows": b[1], "active_width": b[4], "crop": b[6:10], "first_scaler": r["first_scaler_in_view"], "output": r["output"]}
    return out


def raw_report(cfg):
    half_bytes = code_facts()
    us = raw_units(cfg)
    s_max, parent = max_in_place(cfg)
    stock = opens_check(cfg, None)[0]
    rec = {"0x8c0 / 0x880 (full-frame 4K)": record_fields(PAIR_4K), "0x8c1 / 0x881 (Super 35 4K)": record_fields(PAIR_S35), "0x2c0 / 0x280 (8K)": record_fields(PAIR_8K)}
    views = stage_views()
    v4, v35, v8 = views["0x8c0 (full-frame 4K)"], views["0x8c1 (Super 35 4K)"], views["0x2c0 (8K)"]
    assert (v4["memory_width"], v4["rows"], v4["active_width"], v4["crop"]) == (STAGE_MEM_W, STOCK_ROWS, STAGE_W, [6, 10, 4752, 2672]), v4
    assert rec["0x8c0 / 0x880 (full-frame 4K)"]["stage_rows"] == STOCK_ROWS and sum(rec["0x8c0 / 0x880 (full-frame 4K)"]["half_frame_widths_0x20"]) == 4792
    assert (v35["memory_width"], v35["rows"]) == (6272, 3528) == (sum(rec["0x8c1 / 0x881 (Super 35 4K)"]["half_frame_widths_0x20"]), rec["0x8c1 / 0x881 (Super 35 4K)"]["stage_rows"])
    assert v35["output"] == [3840, 2160] and v4["first_scaler"] == [4336, 2438]
    eight = sorted(u["size"] for k in cfg.id_rows[0x49E]["keys"] for u in cfg.units_by_key[k])
    assert eight == [42440704] * 2 and v8["memory_width"] * v8["rows"] <= eight[0] < 2 * v8["memory_width"] * v8["rows"]
    s35 = v35["memory_width"] * v35["rows"]
    assert s35 <= STOCK_UNIT < s35 * 5 // 4, "the Super 35 4K stage does not bound the bytes per pixel as the header says"
    half = sum(rec["0x8c0 / 0x880 (full-frame 4K)"]["half_frame_widths_0x20"])
    lines = {"stage memory width 4800, 1 byte per pixel (type 6: THE SIBLINGS' RULE, rows x pitch; = 2 bytes per pixel of a 2400-px half)": STAGE_MEM_W,
             "2 x half 2396 = 4792 (record +0x20, the A7 IV pitch rule)": half,
             "active stage width 4764, 1 byte per pixel": STAGE_W,
             "stage width 4764, 1.5 bytes per pixel (format 7: width rounded up to 16)": ((STAGE_W + 15) & ~15) * 3 // 2,
             "stage memory width 4800, 2 bytes per pixel over the full width (types 0, 8, 13..16: not what the frame flow chooses unless the raw word is 2)": 2 * STAGE_MEM_W,
             "active stage width 4764, 2 bytes per pixel over the full width": 2 * STAGE_W}
    cap = {k: {"line_bytes": v, "stock_stage_bytes_2692_rows": v * STOCK_ROWS, "open_gate_stage_bytes_3188_rows": v * STAGE_ROWS,
               "stock_fits": v * STOCK_ROWS <= STOCK_UNIT, "open_gate_fits_the_stock_unit": v * STAGE_ROWS <= STOCK_UNIT,
               "rows_in_a_stock_unit": STOCK_UNIT // v, "spare_rows": STOCK_UNIT // v - STAGE_ROWS} for k, v in lines.items()}
    fits = [c["open_gate_fits_the_stock_unit"] for c in cap.values()]
    assert fits == [True, True, True, True, False, False] and all(c["stock_fits"] for c in cap.values())
    need = STAGE_MEM_W * STAGE_ROWS
    rep = {"about": "The A7R V 4.00 movie raw write buffer (memory id 0x43e) against the full-height first stage of 4764 x 3188 rows (A7R V port, "
                    "build/build_ram_words_a7r5.py; see its header). Static plus the DMM server's own code in Unicorn.",
           "dmmcfg": {"file": cfg.file.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(cfg.data).hexdigest(), **{k: cfg.summary()[k] for k in ("file_size", "consumed_exactly", "regions", "groups", "unit_records", "ids", "stamp")}},
           "units": {"id": "0x43e", "key": hex(KEY), "size": STOCK_UNIT, "count": len(us), "parent_key": hex(PARENT), "parent_size": parent, "parent_path": cfg.path(PARENT),
                     "layouts": {"0x8d": "0x635 (id 0x4b8, 13,271,040) + four 0x57f, limit 1, 12,592,128 free", "0x8f": "0x635 + three 0x57f + 0x6b3 (id 0x614, 26,040,064), limit 1, 12,592,128 free"},
                     "records_file_offsets": [hex(u["at"]) for u in us], "records_ram": [hex(cfg.ram("unit_records", u["seq"] * 0x14)) for u in us],
                     "size_fields_ram": [hex(cfg.ram("unit_records", u["seq"] * 0x14) + 12) for u in us],
                     "parent_records_ram": sorted({hex(cfg.ram("unit_records", u["seq"] * 0x14)) for u in cfg.units_by_key[PARENT]})},
           "eight_k_buffer": {"id": "0x49e", "key": "0x616", "units": "2 x 42,440,704 (group 0x8e of the same parent)", "stage": f"{v8['memory_width']} x {v8['rows']} = {v8['memory_width'] * v8['rows']:,} at one byte per pixel"},
           "refusal_check": {"port_setup": "0x258174 (= A7 IV 0x247898, FX30 0x24e6d8: match_thumb exact)", "text": "0xf267bb 'CamCore: AIF%d out[0x%x] > memsize[0x%x]'",
                             "rule": "out = ((skip + 1) x (rows - 1) + 1) x line bytes > extent size -> refused, logged, no error", "wrapper": "0x74abe0 (only caller of 0x258174, at 0x74ac34; = A7 IV 0x6cef98, FX30 0x715432)",
                             "line_bytes": "0x258450(format, width); bytes per pixel x 2 by format 0..16: " + str(half_bytes) + "; formats 0x10 and 6 pack two lines",
                             "write_type_choice": "0x4aacea: type 6 (one byte a sample), or 0xf (two bytes) when [ctx + 0x16a8] == 2; stored at ctx + 0x1520 (A7 IV 0x43af3a: +0x15f8 / +0x1470)",
                             "raw_word": "SET_MOVIE_FORMAT's raw byte (F924): 2 = HDMI raw; the sync task puts it back to 0 each frame unless the drive mode is 0x2820 / 0x28c0 / 0x2880 "
                                         "(0x4b9c02 with the mode test 0xaf9d36; the A7 IV's 0x4498bc / 0xa1eb0c). 0x8c0 and 0x880 are not RAW modes",
                             "bytes_per_pixel_assumption_of_the_siblings": "one byte per stage pixel: need = rows x pitch (A7 IV F673: unit exactly 7040 x 3958; A6700: exactly 6016 x 3356; FX30)"},
           "records": rec, "stage_views_from_the_resize_setup": views,
           "stage": {"width": STAGE_W, "memory_width": STAGE_MEM_W, "rows": STAGE_ROWS, "source": "the lead's sensor design: first stage 4764 x 3188, crop 4752 x 3168 (stock 4764 x 2692, crop 4752 x 2672)"},
           "capacity": cap,
           "bounds_from_other_stock_modes": {"super_35_4k_stage_bytes_at_1_byte": s35, "unit_over_it": round(STOCK_UNIT / s35, 4),
                                             "eight_k_stage_bytes_at_1_byte": v8["memory_width"] * v8["rows"], "eight_k_unit_over_it": round(eight[0] / (v8["memory_width"] * v8["rows"]), 4),
                                             "meaning": "the same id 0x43e carries the Super 35 4K stage (size class 3 too), larger than the open-gate full-frame stage; more than "
                                                        "1.17 bytes per pixel is ruled out in that mode, more than 1.26 in 8K"},
           "largest_in_place_unit": s_max, "largest_in_place_rows": {"at_4800": s_max // STAGE_MEM_W, "at_9600": s_max // (2 * STAGE_MEM_W)},
           "verdict": f"no DMM step: at the siblings' one byte per stage pixel the open-gate stage needs {need:,} bytes ({STAGE_MEM_W} x {STAGE_ROWS}) of the stock "
                      f"{STOCK_UNIT:,}-byte unit ({STOCK_UNIT - need:,} spare; the unit holds {STOCK_UNIT // STAGE_MEM_W:,} such rows), less than the stock Super 35 4K stage "
                      f"({s35:,}) the same buffer already carries",
           "open_point": "two bytes per pixel over the full width in the full-frame 2x2 mode only is not excluded by sizes (stock 25,843,200 fits, open gate 30,604,800 "
                         "would not, and the two layouts take at most 29,188,096 in place); it needs the raw word [ctx + 0x16a8] to be 2 in that mode and not in Super 35. "
                         "By the A7 IV / FX2 reading (F924) that word is SET_MOVIE_FORMAT's raw byte, 2 only in the RAW sensor modes (0x2820 / 0x28c0 here), not in 0x8c0 / 0x880; "
                         "the reset is read on the A7R V (0x4b9c02 with the mode test 0xaf9d36). "
                         "The sign on a camera would be the log line 'CamCore: AIF.. out[..] > memsize[..]' and a missing frame, not an error",
           "helper_defines_if_a_step_is_ever_built": {"DMM_GLOBALS": "0x0194c000UL", "G_WORKSPACE": "0x9fcU", "G_UNITS": "0x550U",
                                                      "workspace_pointer": hex(E.G_WS), "unit_objects_pointer": hex(E.G_UNITS), "WS_UNITS_AT": "0x107e0 (asserted in the emulation)",
                                                      "N_OBJ": "0x580 of 0x50 bytes (cmp.w #0x580 at 0xbdc9a4 and 0xbdd0fa, #0x1b800 at 0xbdbdee)",
                                                      "busy_keys": ["0x57f", "0x635", "0x6b3"], "spare_key_0x8fe_unused": 0x8FE not in cfg.units_by_key,
                                                      "fit": "four units of the new size + 13,271,040 in every 0x38 parent (group 0x8d); three + 13,271,040 + 26,040,064 (group 0x8f)"},
           "stock_allocator_run": stock}
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "raw_write_buffer_a7r5.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf8", newline="\n")
    print(f"raw write buffer: {len(us)} x {STOCK_UNIT:,} (key 0x57f, groups 0x8d/0x8f of parent 0x38 {parent:,}); largest in-place unit {s_max:,}")
    for k, v in cap.items():
        print(f"  {k}: {v['line_bytes']} B/line, stock {v['stock_stage_bytes_2692_rows']:,}, open gate {v['open_gate_stage_bytes_3188_rows']:,} "
              f"({'fits' if v['open_gate_fits_the_stock_unit'] else 'DOES NOT FIT'}), {v['rows_in_a_stock_unit']} rows in a stock unit")
    print("  " + rep["verdict"])
    print("  stock allocator: 7 opens of 0x43e ok, eighth:", stock["eighth_open_of_0x43e"])
    return rep


def dmmwb(cfg, rows, pitch, name, write, force):
    size = (pitch * rows + 127) & ~127
    s_max, parent = max_in_place(cfg)
    if size <= STOCK_UNIT and not force:
        raise SystemExit(f"not needed: {rows} rows x {pitch} bytes = {pitch * rows:,} fits the stock unit of {STOCK_UNIT:,} (--force to build anyway)")
    if size > s_max:
        raise SystemExit(f"{size:,} bytes does not fit the layouts in place (largest {s_max:,} = {s_max // pitch} rows of {pitch}); a larger buffer needs another layout")
    run, words = opens_check(cfg, size)
    us = raw_units(cfg)
    sites = []
    for u in us:
        a = cfg.ram("unit_records", u["seq"] * 0x14) + 12
        sites.append({"ram_address": hex(a), "what": f"size of a key {KEY:#x} record of group {u['group']['gid']:#x}", "file_offset_of_the_same_field": hex(u["at"] + 12),
                      "old": struct.pack("<I", u["size"]).hex(), "new": struct.pack("<I", size).hex(), "old_value": u["size"], "new_value": size})
    assert sorted(w["ram_address"] for w in words) == sorted(st["ram_address"] for st in sites), "the harness wrote other words than the design's"
    design = {"design": name, "build": BUILD,
              "title": f"Memory-only DMM change: the movie raw write buffer (memory id 0x43e) grows from {STOCK_UNIT:,} to {size:,} bytes ({rows} rows of {pitch} bytes) (A7R V 4.00)",
              "artifact": "coprocessor RAM (the DMM server's copy of /cp/DmmCfg.bin); no file is changed",
              "generated_by": f"build/build_ram_words_a7r5.py --dmmwb {rows} --pitch {pitch} --name {name}",
              "summary": {"sites": len(sites), "bytes": 4 * len(sites), "rows": rows, "line_bytes": pitch, "unit_size": size, "stock_unit_size": STOCK_UNIT,
                          "parent_key": hex(PARENT), "parent_size": parent, "largest_in_place_unit": s_max,
                          "cache_lines_64": sorted({hex(int(st["ram_address"], 16) & ~63) for st in sites})},
              "helper": {"DMM_GLOBALS": "0x0194c000UL", "G_WORKSPACE": "0x9fcU", "G_UNITS": "0x550U", "busy_keys": ["0x57f", "0x635", "0x6b3"],
                         "parents": sorted({hex(cfg.ram("unit_records", u["seq"] * 0x14)) for u in cfg.units_by_key[PARENT]}),
                         "fit": [size, 4]},
              "precondition": "no unit object of key 0x57f, 0x635 or 0x6b3 exists when the words are written (every 0x38 parent undivided, or divided as another group): "
                              "an existing division keeps its old units",
              "restore": "write the old words back while the same precondition holds, or cold boot",
              "checked_in_the_firmware_allocator": dict(run, tool="build/emu_dmm_server.py --build a7r5_400 (the A7R V's own DMM code)"),
              "not_shown": ["anything on an A7R V", "the line bytes of the stage on a camera"],
              "sites": sites}
    print(f"{name}: {len(sites)} sites, unit {size:,} bytes ({rows} rows x {pitch}); largest in place {s_max:,}; allocator: 7 opens ok, eighth {run['eighth_open_of_0x43e']}")
    if write:
        d = ROOT / "modding/designs"
        (d / f"{name}.json").write_text(json.dumps(design, indent=1) + "\n", encoding="utf8", newline="\n")
        (d / f"{name}_pokes_ram.txt").write_text("".join(f"{st['ram_address']} {st['new']}\n" for st in sites), encoding="ascii", newline="\n")
        print(f"wrote modding/designs/{name}.json")
    return design


def fehold(quiet=False):
    """There is no fehold_a7r5_v1. The A1 II's fehold_a1m2_v1 turns `beq` into `b` over the call of its override 0xbceed4 in the resize
    set-up 0x521438. Asserted here on the A7R V's image: the resize set-up 0x4b5830 calls only the functions listed, and nowhere in the
    image is the override's arithmetic (rsb #0x10000 followed by two udiv; F1019 (5))."""
    calls = sorted({o for _, m, o in dis(RESIZE_SETUP, 0x4B5C34 - RESIZE_SETUP) if m == "bl"})
    assert calls == ["#0x4a2fd4", "#0x740c62", "#0x740f26", "#0x741042", "#0x95cacc", "#0x95cb0e", "#0x95cc0c", "#0xb0de92"], calls
    hits = []
    for off in range(0, len(IMG) - 4, 2):
        if (IMG[off] | IMG[off + 1] << 8) & 0xFBE0 != 0xF1C0:
            continue
        ins = list(MD.disasm(IMG[off:off + 44], B + off))
        if ins and ins[0].mnemonic.startswith("rsb") and ins[0].op_str.endswith("#0x10000") and sum(1 for i in ins if i.mnemonic == "udiv") >= 2:
            hits.append(hex(B + off))
    assert not hits, hits
    if not quiet:
        print("no fehold_a7r5_v1: the A7R V's resize set-up 0x4b5830 has no override call (its calls: %s) and the image has no 'rsb #0x10000 + two udiv' "
              "sequence (FX2 0xbd3a62, A1 II 0xbceefc). Nothing written." % ", ".join(c[1:] for c in calls))
    return [c[1:] for c in calls]


# ------------------------------------------------------------------ addresses for a read-only dump and for restart detection

def addresses(cfg):
    ops = lambda a, n: [(m, o) for _, m, o in dis(a, n)]
    cstr = lambda a: IMG[a - B:IMG.index(b"\0", a - B)].decode("latin1")
    # S-Ele Refresh: the A1's 0x42b134 instruction for instruction (match_thumb, one hit)
    assert ops(0x4A2298, 4) == [("movw", "r5, #0xa448")] and ops(0x4A229E, 4) == [("movt", "r5, #0x192")]
    assert ops(0x4A22A4, 4) == [("ldr", "r0, [r5]"), ("cmp", "r0, #0xb")]
    assert ops(0x4A22AA, 22) == [("adr", "r0, #0xb0"), ("bl", "#0xb0de92"), ("movw", "r1, #0xa44c"), ("movs", "r0, #0"), ("movt", "r1, #0x192"),
                                 ("str", "r0, [r5]"), ("str", "r0, [r1]"), ("str", "r0, [r0]")], ops(0x4A22AA, 22)
    assert dis(SELE_FORCE, 2) == [(SELE_FORCE, "str", "r0, [r0]")]
    assert cstr(SELE_TEXT) == "FW: S-Ele Refresh ng force exception" and cstr(0x4A2384) == "FW: S-Ele Refresh!"
    assert ops(0x4A2252, 10) == [("movs", "r0, #8"), ("movs", "r1, #5"), ("movs", "r2, #4"), ("bl", "#0xadb9d2")]
    callers = []
    for off in range(0, len(IMG) - 4, 2):
        h1, h2 = struct.unpack_from("<HH", IMG, off)
        if (h1 & 0xF800) == 0xF000 and (h2 & 0xD000) == 0xD000:
            s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
            imm = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
            if s:
                imm -= 1 << 25
            if B + off + 4 + imm == SELE:
                callers.append(hex(B + off))
    assert callers == ["0x4a249a", "0xaf8d94"], callers
    # kemco.txt and ulogio.bin
    root = ROOT / "work/extracted" / BUILD
    kemco = next(root.rglob("setting/kemco.txt"))
    words = kemco.read_text(encoding="latin1").split()
    klog = {w.split("=")[0]: w.split("=")[1] for w in words if w.startswith("klog.")}
    memrsv = [w for w in words if w.startswith(("memrsv=", "wbimem=", "mem="))]
    assert klog == {"klog.addr": "0x400040000", "klog.size": "0x40000"} and "memrsv=0x01000000@0x405000000" in memrsv and "wbimem=0x00780000@0x405000000" in memrsv
    ulog = next(root.rglob("setting/ulogio.bin")).read_bytes()
    recs, o = [], 0
    while o + 8 <= len(ulog):
        n = struct.unpack_from("<I", ulog, o)[0]
        if n < 8 or o + n > len(ulog):
            break
        recs.append((ulog[o + 4:o + 8].decode("latin1"), ulog[o + 8:o + n]))
        o += n
    assert o == len(ulog)
    tag = lambda t: [p for k, p in recs if k == t]
    base_tag = struct.unpack("<I", tag("BASE")[0][:4])[0]
    logb, logb_size = struct.unpack("<II", tag("LOGB")[0][:8])
    cur, sub3 = 0, None
    for p in tag("SUBS"):
        w = struct.unpack("<%dI" % (len(p) // 4), p)
        if w[0] == 3:
            sub3 = (cur, w[1], [x & 0x7FFFFFFF for x in w[2:]])
        cur += w[1]
    phys = (base_tag << 32) | logb
    at = phys + 0x3C + sub3[0]                      # the layout rule that reproduces the A1 II kit's addresses from the A1 II's file (work/a1_port_ram/ulog.py)
    a, areas = at + (sub3[1] - sum(sub3[2])), []
    for n in sub3[2]:
        areas.append((a, n))
        a += n
    assert (phys, logb_size, at, areas[1], areas[3]) == (0x405000000, 0x778000, 0x40510FFC4, (0x405150054, 0x2024), (0x40517209C, 0xA044)), (hex(at), areas)
    # identity pages: code pages whose bytes differ from the same address in every other build on disk
    others = {}
    for d in sorted((ROOT / "work/extracted").iterdir()):
        f = [p for p in d.rglob("cpapp-b.bin") if "nflasha8" in p.as_posix()]
        if f and d.name != BUILD:
            others[d.name] = f[0]
    pages = {}
    for pg in ID_PAGES:
        mine = IMG[pg - B:pg - B + 4096]
        assert len(mine) == 4096
        pages[hex(pg)] = {"sha256": hashlib.sha256(mine).hexdigest(), "same_in": []}
    for name, path in others.items():
        im = path.read_bytes()
        for pg in ID_PAGES:
            if im[pg - B:pg - B + 4096] == IMG[pg - B:pg - B + 4096]:
                pages[hex(pg)]["same_in"].append(name)
    assert all(not p["same_in"] for p in pages.values()), pages
    view = CONTEXT + VIEW_OFF
    R = P.RAM[BUILD]
    out = {"about": "A7R V 4.00 (a7r5_400): addresses for a read-only helper dump and for restart detection on the resize / S-Ele Refresh / camera-core log side, the "
                    "counterparts of the A1 kit's (evidence/a1/dmm/dump_addresses_a1.json). Each asserted on the A7R V's own files by build/build_ram_words_a7r5.py. "
                    "Nothing was read on an A7R V.",
           "cpapp_sha256": SHA,
           "size_table": {"setup": hex(SETUP), "base": hex(TABLE_BASE), "table": hex(TABLE_BASE + TABLE_OFF), "site": hex(TABLE_BASE + 0x88), "page": hex((TABLE_BASE + TABLE_OFF) & ~0xFFF)},
           "resize_setup": {"function": hex(RESIZE_SETUP), "caller": hex(RESIZE_CALLER) + " (one caller; taken when context byte +0x1915 is not 0)", "form": "the FX30's 0x480970 (the A7 IV's 0x4455a4 form)",
                            "calls": fehold(quiet=True), "certainty": "observed (code)"},
           "resize_object_r0": {"value": hex(OBJECT), "a1": "0x125e8e0", "how": "0x4ba89e movw / 0x4ba8a6 movt r4; mov r0, r4", "page": hex(OBJECT & ~0xFFF), "certainty": "observed (code)"},
           "resize_context": {"value": hex(CONTEXT), "a1": "0x124f808", "how": "0x4ba862 movw / 0x4ba86e movt r5 (callee-saved; no instruction writes r5 up to the call)", "certainty": "observed (code)"},
           "resize_view": {"value": hex(view), "a1": "0x125108c", "size": "0x54", "page": hex(view & ~0xFFF),
                           "fields": {"+0x00": "byte: live", "+0x01": "byte: 1 when context +0x7a0 is 0 (the request is then context + 0x6c0, else context + 0x20)",
                                      "+0x02": "byte: stills-live-view sizes taken",
                                      "+0x14": "first stage block: memory width, rows, 0, 0, width, rows, x0, y0, crop width, crop rows (stock full-frame 4K: 4800, 2692, 0, 0, 4764, 2692, 6, 10, 4752, 2672)",
                                      "+0x28": "the same block from 0x741042",
                                      "+0x3c": f"first-scaler size by the records (u16 w, h; stock 4336, 2438) = {view + 0x3C:#x}",
                                      "+0x40 / +0x44": "the two halves (stock 2176 x 2438, 2160 x 2438)",
                                      "+0x48": f"output size (u16 w, h; stock 3840, 2160) = {view + 0x48:#x}",
                                      "+0x4c": f"drive mode (u32) = {view + 0x4C:#x}"},
                           "second_view": hex(CONTEXT + 0x19C4) + " (r1 of the next call, 0x4b6fa4)",
                           "certainty": "observed (code) for the address (context + 0x1974); the fields emulated (build/emu_rcinput_a7r5.py), never read on a camera"},
           "override_and_margin_table": "none: no override call in the set-up and no 'rsb #0x10000 + two udiv' sequence in the image (so no fehold design)",
           "s_ele_refresh": {"function": hex(SELE), "a1": "0x42b134 (match_thumb, one hit; the same instructions)", "callers": callers,
                             "counter": hex(SELE_COUNTERS[0]), "second_counter": hex(SELE_COUNTERS[1]), "a1_counters": "0x14cb508 / 0x14cb50c", "page": hex(SELE_COUNTERS[0] & ~0xFFF),
                             "rule": "counter >= 11 at entry (and bit 6 of the state byte clear): print the text, zero both counters, store through address 0 (the forced exception); "
                                     "each refresh adds 1 to the counter and zeroes the second; the second counts calls without a refresh and both are zeroed at 21",
                             "force_exception_pc": hex(SELE_FORCE) + " (str r0, [r0] with r0 = 0)", "a1_force_exception_pc": "0x42b1ba",
                             "text": hex(SELE_TEXT) + " 'FW: S-Ele Refresh ng force exception'", "refresh_text": "0x4a2384 'FW: S-Ele Refresh!'",
                             "busy_check_8_5_4": "0xadb9d2 (= A1 0x9fb5a2, match_thumb exact)",
                             "state_bytes": {"0x1915e82": "[0x1915d94 + 0xee]: bit 1 skips the function, bit 6 skips the counter test", "0x19d19b4": "flag byte cleared on exit",
                                             "0x1915ca3": "[0x1915c94 + 0xf]: bits 0x81 tested, bit 0 cleared by a refresh"},
                             "certainty": "observed (code, strings)"},
           "camera_core_print": {"function": "0xb0de92 (= A7 IV 0xa32386, A1 0xa2d2a8; match_thumb gives two hits, 0xb0de92 and 0xbda796: this is the one the camera core calls)"},
           "unit_count_setting": {"struct": hex(UNIT_COUNT_STRUCT), "byte": hex(UNIT_COUNT_STRUCT + 0x10), "split_rule": hex(SPLIT_RULE) + " (= A7 IV 0x430d5c, match_thumb exact; callers 0x4a0558, 0x4a0950)",
                                  "table": "0x4a0e2c {1, 2, 4}", "a7iv": "0x143c9b8", "a7c2": "0x1a533b4",
                                  "written_by_the_3840x2560_kit": False, "guard_needed": False,
                                  "note": "zero-initialised data above the image's end; the size-table set-up does not store into it (stores span 0x1915b30..0x1915c64). A 5.7K-style output "
                                          "(more than two scaler units) would write 3 here, with the A7 IV's guards on the 16 bytes around it"},
           "raw_port": {"setup": "0x258174", "wrapper": "0x74abe0", "line_bytes": "0x258450", "aif_text": "0xf267bb", "write_type_choice": "0x4aacea (ctx + 0x16a8 -> ctx + 0x1520)"},
           "dmm": {"module": "0xbda2e6..0xbdf6e6 (the A7 IV's +0xde2e6)", "setup": hex(E.INIT), "open": hex(E.OPEN), "free": hex(E.FREE), "readers": "0xbdd326 / 0xbdef6c", "getcfg": hex(E.GETCFG),
                   "fatal_reporters": [hex(x) for x in E.FATAL] + ["0xbdd180 (not called by the readers)"], "history": hex(E.SKIP[0]),
                   "workspace_pointer": hex(E.G_WS), "unit_objects_pointer": hex(E.G_UNITS),
                   "ram_copies": {k: hex(v) for k, v in R.items()},
                   "size_fields_of_the_0x57f_records": [hex(cfg.ram("unit_records", u["seq"] * 0x14) + 12) for u in cfg.units_by_key[KEY]],
                   "page_of_the_0x57f_records": hex(cfg.ram("unit_records", cfg.units_by_key[KEY][0]["seq"] * 0x14) & ~0xFFF)},
           "kernel_log": {"file": kemco.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(kemco.read_bytes()).hexdigest(), **klog, "lines": memrsv,
                          "log_region": "memrsv=0x01000000@0x405000000 with wbimem=0x00780000@0x405000000 (the A1's and A1 II's lines)",
                          "av_cam": "memrsv=0x01000000@0x401000000:ex"},
           "ulogio": {"file": "update/0800_appli/setting/ulogio.bin", "size": len(ulog), "sha256": hashlib.sha256(ulog).hexdigest(), "BASE": base_tag, "LOGB": hex(logb), "LOGB_size": hex(logb_size),
                      "physical": hex(phys), "subsystem_3": hex(at), "subsystem_3_total": hex(sub3[1]), "area_1": [hex(areas[1][0]), hex(areas[1][1])], "area_3": [hex(areas[3][0]), hex(areas[3][1])],
                      "certainty": "inferred: the layout rule (regions in file order from LOGB + 0x3c) reproduces the A1 II kit's addresses from the A1 II's file; the A7R V's records "
                                   "up to subsystem 3 give the same three addresses and sizes as the A1's and A1 II's"},
           "identity_pages": {"pages": pages, "compared_with": sorted(others), "what": "4,096-byte code pages of cpapp-b.bin (RAM address = file offset + 0x108000) whose bytes differ from the "
                              "same address in every other build on disk: the pages of the drive-parameter constructor caller 0x95ea64, the size-table set-up 0x499534, the resize "
                              "set-up 0x4b5830 and the DMM readers / set-up 0xbdd326 / 0xbddea0"},
           "suggested_dump_pages": [hex(x) for x in (0x1915000, view & ~0xFFF, OBJECT & ~0xFFF, SELE_COUNTERS[0] & ~0xFFF, 0x247C000, 0x194C000)]}
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "dump_addresses_a7r5.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8", newline="\n")
    print(f"addresses: view {view:#x} (object {OBJECT:#x}, context {CONTEXT:#x}); S-Ele {SELE:#x}, counters {SELE_COUNTERS[0]:#x} / {SELE_COUNTERS[1]:#x}, forced exception pc {SELE_FORCE:#x}; "
          f"unit-count byte {UNIT_COUNT_STRUCT + 0x10:#x}; klog {klog}; ulog subsystem 3 {at:#x}; identity pages {list(pages)}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fehold", action="store_true", help="show that fehold has no counterpart on the A7R V (writes nothing)")
    ap.add_argument("--dmmwb", type=int, metavar="ROWS")
    ap.add_argument("--pitch", type=int, default=STAGE_MEM_W)
    ap.add_argument("--name", default="dmmwb_a7r5_v1")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.fehold:
        fehold()
        return
    E.use_build(BUILD)
    cfg = P.Config(P.find_file(BUILD), BUILD)
    if a.dmmwb:
        dmmwb(cfg, a.dmmwb, a.pitch, a.name, a.write, a.force)
        return
    outsz()
    raw_report(cfg)
    addresses(cfg)


if __name__ == "__main__":
    main()
