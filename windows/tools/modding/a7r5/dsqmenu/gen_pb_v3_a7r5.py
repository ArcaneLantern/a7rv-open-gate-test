#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Based on Arcane Lantern's work (https://github.com/ArcaneLantern): writes a header in the format of AL's gen_expected.py --pb for AL's
# readcheck.c levels 36/37/38 (kit 0.3), for the A7R V De-Squeeze menu (a port of AL's A7 IV dsqmenu_v7 / A7C II dsqmenu_c2_v1).
"""Write expected_pb_dsqmenu_v7_a7r5_v3[og].h: the De-Squeeze menu on AL's own PB engine (no engine change).

  python -I gen_pb_v3_a7r5.py <stock appFw.so 4.00> [--opengate]
  (after assemble_block_a7r5.py <appFw.so> --pb [--opengate]; writes camera_tests/CT6_memory_read_check/helper/expected_pb_...h)

Source of truth for every site's bytes = build_dsqmenu_loader.collect() on the v2[og] design and block (the build that ran on the body,
2026-12-07/08), so the PB build changes exactly the same bytes of appFw.so. Translation (README.md):
  MP lm guard + row/ckey sites      -> pb_s0 kind 0/1 (same order; the ckey group count last), after an ELF-header guard (AL's own)
  12 runtime-label slots            -> pb_s0 kind 2 (the helper checks them and puts them back to the file's ids)
  MP cave (284 chunks)              -> pb_block = dsqmenu_v7_a7r5_v3[og]_block.bin (helper-made mapping; +8 base, +16 data page)
  MP redirect 0x352318c -> cave     -> pb_s0: a 10-instruction stub in the same 0xff run + the redirect to it (see stub())
  MP D2 resolver trace 0x1be12fc    -> dropped (diagnostics)
  MP ld byte sites (+ leaf count)   -> pb_ds (same order; the count last)
  MP ld kind-2 pointers             -> pb_ptr (block + offset; the Sony-stub pointer -> the block's dsq_cond_stub)
  the block's 8 tree reparents      -> pb_trees (the design's trees[])
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_dsqmenu_loader as L  # noqa: E402

RW_BIAS = L.RW_BIAS
STUB_VA = 0x3755b18                     # the stock 0xff run the MP cave used (4808 bytes); the stub needs 40
REDIRECT_VA, STOCK_BL = 0x352318c, bytes.fromhex("74f8ff97")      # bl 0x352135c (the op-0x147 LCD options-table send)
TRANSMIT = 0x352135c
RES_VA = 0x1be12fc
ROWS_PTR_VA, ROWS_STOCK = 0x5849010, 0x3f56080                     # the leaf's rows pointer: stock = base + 0x3f56080


def adrp(rd, pc, target):
    d = (target >> 12) - (pc >> 12)
    immlo, immhi = d & 3, (d >> 2) & 0x7ffff
    return 0x90000000 | immlo << 29 | immhi << 5 | rd


def stub(e_opt, rows_off):
    """The preview stub at STUB_VA. Entered by the redirected `bl` (x30 = return into the sender, x0-x4 the serializer's arguments).
    It finds the block through the leaf's rows pointer, which the helper rebinds to block + rows_off: while that pointer still holds its
    stock value (before the helper's ptr step on apply, after it on put back) it tail-branches to Sony's transmit exactly as the stock
    `bl` would have; once rebound, to the block's dsq_opt. x16/x17 (IP0/IP1) are scratch at a call."""
    S = STUB_VA
    w = [adrp(16, S + 0, ROWS_PTR_VA),                                   # x16 = page of the rows pointer slot
         0xf9400000 | ((ROWS_PTR_VA & 0xfff) // 8) << 10 | 16 << 5 | 16,  # ldr x16, [x16, #lo12]
         adrp(17, S + 8, ROWS_STOCK),                                    # x17 = page of the stock rows
         0x91000000 | (ROWS_STOCK & 0xfff) << 10 | 17 << 5 | 17,         # add x17, x17, #lo12   (x17 = base + 0x3f56080)
         0xeb11021f,                                                     # cmp x16, x17
         0x54000000 | (((S + 36) - (S + 20)) >> 2) << 5 | 0,             # b.eq +16 -> the stock transmit
         0xd1000000 | rows_off << 10 | 16 << 5 | 16,                     # sub x16, x16, #rows_off   (x16 = the block)
         0x91000000 | e_opt << 10 | 16 << 5 | 16,                        # add x16, x16, #e_opt     (dsq_opt)
         0xd61f0200,                                                     # br x16
         0x14000000 | ((TRANSMIT - (S + 36)) >> 2) & 0x3ffffff]          # b transmit
    assert rows_off < 0x1000 and e_opt < 0x1000 and (ROWS_PTR_VA & 7) == 0
    return b"".join(struct.pack("<I", x) for x in w)


def b16(bs):
    bs = bytes(bs) + bytes(16 - len(bs))
    return "{ " + ", ".join("0x%02x" % x for x in bs) + " }"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("appfw", type=Path)
    ap.add_argument("--opengate", action="store_true")
    a = ap.parse_args()
    og = "og" if a.opengate else ""
    v2, v3 = "dsqmenu_v7_a7r5_v2" + og, "dsqmenu_v7_a7r5_v3" + og
    stock = a.appfw.read_bytes()
    if hashlib.sha256(stock).hexdigest() != L.STOCK_SHA:
        sys.exit("needs the stock ILCE-7RM5 4.00 appFw.so")
    design = json.loads((HERE / (v2 + ".json")).read_text())
    v2block = bytes.fromhex(design["block"]["image"])        # the block of the build that ran on the body (assemble_block_a7r5.py without --pb)
    assert hashlib.sha256(v2block).hexdigest() == design["block"]["sha256"]
    block = (HERE / (v3 + "_block.bin")).read_bytes()
    side = json.loads((HERE / (v3 + "_block.json")).read_text())
    assert hashlib.sha256(block).hexdigest() == side["block_sha256"] and side["delivery"].startswith("pb")
    hdr = side["header"]
    rows_off, e_opt = int(hdr["rows_off"], 16), int(hdr["e_opt"], 16)
    sym = {k: int(v, 16) for k, v in side["symbols"].items()}
    assert block[rows_off:] == v2block[int(design["block"]["rows_off"]) if isinstance(design["block"]["rows_off"], int)
                                       else int(design["block"]["rows_off"], 16):], "v3 rows must equal the on-body v2 rows"

    _av, lm, ld = L.collect(stock, v2block, design)          # the on-body build's validated sites
    cave = int(design["block"]["cave_va"], 16)
    image = bytearray(stock)
    relocs = {}
    ra, roff, rsz = L._parse_elf(stock)[".rela.dyn"]
    for off in range(roff, roff + rsz, 24):
        tgt, kind = struct.unpack_from("<QQ", stock, off)
        if kind == 1027:
            relocs[tgt] = off + 16

    # ---- seg0
    s0 = [(0x0, 16, 0, stock[0:16], bytes(16))]               # AL's ELF-header guard (big6_a7r5_v1 has the same)
    st = stub(e_opt, rows_off)
    assert all(x == 0xff for x in stock[STUB_VA:STUB_VA + len(st)]), "stub run not 0xff"
    lm_rest, lm_last = [], None
    for va, ln, kind, old, new, _r in lm:
        if cave <= va < cave + len(v2block):
            continue                                            # the MP cave: replaced by pb_block and the stub
        if va == RES_VA:
            continue                                            # the D2 trace redirect: dropped
        if va == REDIRECT_VA:
            assert old == STOCK_BL
            continue                                            # re-made below, pointing at the stub
        lm_rest.append((va, ln, kind, old, new if kind else bytes(16)))
    lm_last = lm_rest.pop()                                     # collect() puts the ckey group count last
    assert lm_last[0] == 0x3f0a158, "the last MP lm site must be the ckey group count"
    guard = lm_rest.pop(0)
    assert guard[0] == L.GUARD_VA and guard[2] == 0
    s0.append(guard)
    for p in range(0, len(st), 16):                            # the stub, then the redirect into it
        ch = st[p:p + 16]
        s0.append((STUB_VA + p, len(ch), 1, b"\xff" * len(ch), ch))
    imm = ((STUB_VA - REDIRECT_VA) >> 2) & 0x3ffffff
    s0.append((REDIRECT_VA, 4, 1, STOCK_BL, struct.pack("<I", 0x94000000 | imm)))
    s0 += lm_rest
    for ls in design["label_slots"]:                           # the 12 runtime-label slots, kind 2
        va = int(ls["va"], 16)
        s0.append((va, 4, 2, stock[va:va + 4], bytes(16)))
    s0.append(lm_last)

    # ---- data sites and pointers (MP ld order: byte sites, pointers, the leaf count last)
    ds, ptrs = [], []
    by_va = {int(p["va"], 16): p for p in design["pointers"]}
    for va, ln, kind, old, new, _r in ld:
        if kind == 2:
            p = by_va[va]
            old_t = int(p["old_target"], 16)
            assert struct.unpack("<Q", old)[0] == old_t and va in relocs
            if "block" in p["new"]:                            # a v2 block offset -> the same entry in v3 (by symbol)
                v2off = p["new"]["block"]
                v2sym = {int(v, 16): k for k, v in design["block"]["symbols"].items()}
                name = "rows" if v2off == int(design["block"]["rows_off"]) else v2sym[v2off]
                new_off = rows_off if name == "rows" else sym[name]
            else:
                assert int(p["new"]["va"], 16) == 0x1c5fe6c
                name, new_off = "dsq_cond_stub", sym["dsq_cond_stub"]
            ptrs.append((va, va - RW_BIAS, old_t, new_off, name))
        else:
            ds.append((va, ln, kind, old, new))
    assert ds[-1][0] == 0x584900c, "the last data site must be the leaf row count"
    trees = [(int(t["container"], 16), t["key"], t["old"], t["new"]) for t in design["trees"]]

    # ---- checks: stock bytes, no relocation targets, no overlaps
    seen = []
    for va, ln, kind, old, new in s0:
        assert bytes(stock[va:va + ln]) == bytes(old)[:ln], "seg0 stock mismatch %#x" % va
        assert va not in relocs and va + ln <= L.RX_END
        seen.append((va, va + ln))
    for va, ln, kind, old, new in ds:
        assert bytes(stock[va - RW_BIAS:va - RW_BIAS + ln]) == bytes(old)[:ln] and va not in relocs, "data %#x" % va
        seen.append((va, va + ln))
    for va, foff, old_t, new_off, _n in ptrs:
        assert struct.unpack_from("<Q", stock, relocs[va])[0] == old_t and new_off < len(block)
        seen.append((va, va + 8))
    seen.sort()
    assert all(seen[i][1] <= seen[i + 1][0] for i in range(len(seen) - 1)), "overlapping sites"

    body = []
    body.append("static const struct pb_site pb_s0[%d] = {       /* the mapping with file offset 0: virtual address = file offset; apply order */" % len(s0))
    body += ["    { %#x, %d, %d, %s, %s }," % (va, ln, k, b16(o[:ln]), b16(n[:ln] if k == 1 else b"")) for va, ln, k, o, n in s0]
    body.append("};")
    body.append("static const struct pb_site pb_ds[%d] = {       /* the data segment: virtual address = file offset + 0x10000 */" % len(ds))
    body += ["    { %#x, %d, %d, %s, %s }," % (va, ln, k, b16(o[:ln]), b16(n[:ln])) for va, ln, k, o, n in ds]
    body.append("};")
    body.append("static const volatile u32 pb_ds_foff[%d] = { %s };   /* each data entry's file offset */"
                % (len(ds), ", ".join("%#x" % (va - RW_BIAS) for va, *_ in ds)))
    body.append("static const struct pb_ptr pb_ptr[%d] = {       /* apply order; va, file offset, stock target, offset in the block */" % len(ptrs))
    body += ["    { %#x, %#x, %#x, %#x },   /* -> %s */" % (va, fo, ot, no, nm) for va, fo, ot, no, nm in ptrs]
    body.append("};")
    body.append("static const volatile struct pb_treev pb_trees[%d] = {     /* std::map containers in .bss: container, key, stock value, new value */" % len(trees))
    body += ["    { %#x, %d, %d, %d }," % t for t in trees]
    body.append("};")
    body.append("#define PB_BLOCK_BYTES %dUL" % len(block))
    body.append("static const u8 pb_block[%d] = {   /* the code block, sha256 %s; the helper writes +8 (load base) and +16 (data page) */"
                % (len(block), hashlib.sha256(block).hexdigest()[:16]))
    body += ["    " + ", ".join("0x%02x" % x for x in block[i:i + 16]) + "," for i in range(0, len(block), 16)]
    body.append("};")
    build_id = hashlib.sha256("\n".join(body).encode()).hexdigest()[:32]
    pbmax = max(len(s0), len(ds), len(ptrs), len(trees))
    head = [
        "/* Generated by gen_pb_v3_a7r5.py from %s (+ the %s block) and stock appFw.so %s... (a7r5_400). Do not edit. */" % (v2 + ".json", v3, L.STOCK_SHA[:16]),
        "/* SPDX-License-Identifier: GPL-3.0-only. Based on Arcane Lantern's work <https://github.com/ArcaneLantern>: AL's PB header format and",
        " * dsqmenu_v7 design, ported to the A7R V. kind 1: a site of the design; kind 0: a guard; kind 2: a label slot the block writes at run time. */",
        '#define PB_DESIGN "%s"' % v3,
        '#define PB_LIB "appFw.so"',
        '#define PB_BUILD "%s"' % build_id,
        "#define PB_N_S0 %d" % len(s0),
        "#define PB_N_DS %d" % len(ds),
        "#define PB_N_PTR %d" % len(ptrs),
        "#define PB_N_TREE %d" % len(trees),
    ] + (["#define PB_MAX %d                         /* more than 32 entries in a table */" % (64 if pbmax <= 64 else 128)] if pbmax > 32 else [])
    out = HERE.parents[2] / "camera_tests/CT6_memory_read_check/helper" / ("expected_pb_%s.h" % v3)
    out.write_text("\n".join(head + body) + "\n")
    print("%s: seg0 %d (guards %d, sites %d, labels %d)  data %d  ptr %d  tree %d  block %d B  build %s"
          % (out.name, len(s0), sum(1 for s in s0 if s[2] == 0), sum(1 for s in s0 if s[2] == 1), sum(1 for s in s0 if s[2] == 2),
             len(ds), len(ptrs), len(trees), len(block), build_id))


if __name__ == "__main__":
    main()
