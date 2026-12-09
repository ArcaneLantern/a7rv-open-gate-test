#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Based on Arcane Lantern's work (https://github.com/ArcaneLantern): a port of AL's A7 IV dsqmenu_v7 block to the A7R V.
"""Step 2 of the A7R V dsqmenu_v7 PB port: ASSEMBLE THE BLOCK.

Compiles the freestanding PIC block (menu_a7r5.c + pool_a7r5.h) with the hermetic Zig toolchain
(tools/zigbuild-venv ziglang = clang 22 + LLD, the same that built libJit_a7r5_DSQV7_*), lays it out
exactly as the upstream kit does (link.ld: .text.0hdr first), builds the 9 A7 IV-shaped (0x80-byte,
RX, VA==file-off) option rows from the stock A7R V appFw.so with the dsqmenu_v7 row-site patches, then
appends the rows and fills the block header (e_avail/e_get/e_set/e_commit from the compiled symbols;
rows_off; nrows=9; e_cond=0 -- the A7 IV branch sets row condition directly in the rows).

Static / offline only; no camera writes. appFw.so is untrusted firmware data, passed as an argument.
Run:  python -I assemble_block_a7r5.py <stock appFw.so 4.00> --pb [--opengate] [--zig "python -m ziglang"]

Outputs (in this directory):
  <out>_block.bin   the assembled block image (code + 9 rows, header filled)
  <out>_block.json  sidecar: header fields, symbol offsets, rows_off, the 9 rows, and the derived
                    M-row / M-label appFw patch sites (for Step 3's design JSON).

NOTE: compile+link use the Zig toolchain and its real build tools; this reads only our own source
(menu_a7r5.c, pool_a7r5.h) and the firmware image. Run with the plain venv python (NOT -I is fine too),
but -I is harmless here since we import only stdlib + elftools.
"""
import argparse, io, json, os, struct, subprocess, sys, tempfile, hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZIG = [sys.executable, "-m", "ziglang"]                  # --zig overrides (the ziglang package of helper/rebuild.sh)
SRC = HERE / "menu_a7r5.c"
POOL = HERE / "pool_a7r5.h"

STOCK_SHA = "41bd8f4cda1f44c7038912837737e1ce6a650065f2108061ada30e5c7f9ce7c7"
MAGIC = 0x43515344                                       # from pool_a7r5.h
DSQ_OG_MAGIC = 0x3233474F                                # "OG32", menu_a7r5.c: the open-gate build's header og
ROW_BYTES = 0x80
NROWS = 9

# Self-contained addressing (the MP engine delivers a flat cave, so the block locates itself via
# self_base() = &H - DSQ_CAVE_VA, and keeps its data in writable final-page slack at DSQ_DATA_VA).
# These are the single source of truth: compiled in with -D and recorded in the sidecar so the
# loader binds the cave to this exact VA and never engine-touches the data page.
DSQ_CAVE_VA = 0x3755b18                                   # stock 0xff RX run the cave installs into
DSQ_DATA_VA = 0x8e83300                                   # RW final-page slack past .bss (ends 0x8e832c0), zeroed at cold boot
# (was 0x8e83000 until 2026-12-07: INSIDE .bss -- struct data overwrote lib::create_thread's thread table, ids 71..74)
DSQ_DATA_END = 0x8e83e64                                  # the commit ring's last byte + 1 (menu_a7r5.c: +0xA40 + 4 + 12*24)

# Display order = ALIAS[] in pool_a7r5.h: states 0..8.  (alias, record file offset; RX => VA==file off)
RECS = [
    (0xCC9, 0x3F56080), (0xCCA, 0x3F56100), (0xCCB, 0x3F56180),   # native De-Squeeze, setting 0x815
    (0xDC4, 0x3F3D480), (0xDC5, 0x3F3D500), (0xDC6, 0x3F3D580),   # donors, setting 0x840
    (0xDC7, 0x3F3D600), (0xDC8, 0x3F3D680), (0xDC9, 0x3F3D700),
]
NATIVE = {0xCC9, 0xCCA, 0xCCB}
DSQ_SETTING = 0x815
DONOR_SETTING = 0x840
COL16_OFF = 0x64                                         # +0x44 + 2*16

# dsqmenu_v7 catalog text swaps (0x02 static ids chosen in the M0/catalog pass; stock asserted below).
TXT_32 = 0x0200A094        # "3:2"   -> row 0xCC9 +0x08
TXT_21 = 0x021C6193        # "2:1"   -> row 0xCCA +0x08
TXT_239 = 0x021C6195       # "2.39:1"-> row 0xDC4 +0x08 and +0x10

# states 0..8, V = lens turned 90 deg (pillarbox)
STATE_VALUE = {0xCC9: 0, 0xCCA: 1, 0xCCB: 2, 0xDC4: 3, 0xDC5: 4, 0xDC6: 5, 0xDC7: 6, 0xDC8: 7, 0xDC9: 8}
# Wire selector value written to each record's +0x34. D2 FULL-9 (confirmed on body 2026-12-06): Sony's
# 0x815 claims wire {0,1,2} (keyed on +0x34, not alias), so the 3 natives move to 9/10/11 -- the same
# escape the donors use at 3..8. The earlier 9/10/11 build only failed because the leaf count was 9 ->
# 9/10/11 were OUTSIDE the selectable window (value < count); this build bumps the count to 12 (see
# gen_design_a7r5.py LEAF_COUNT). st2wire/wire2st map wire<->state; wire range is [3,11].
WIRE_VALUE = {0xCC9: 9, 0xCCA: 10, 0xCCB: 11, 0xDC4: 3, 0xDC5: 4, 0xDC6: 5, 0xDC7: 6, 0xDC8: 7, 0xDC9: 8}


def compile_block(pb=False):
    """menu_a7r5.c + pool_a7r5.h -> (.text bytes, {symbol: offset}). Exactly the upstream recipe."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "menu.c").write_bytes(SRC.read_bytes())
        (td / "pool.h").write_bytes(POOL.read_bytes())
        # Link at DSQ_CAVE_VA (NOT 0): the cave is installed at a non-page-aligned VA, so every
        # adrp/add (self_base()'s &H and all intra-block rodata) is only correct when the link base
        # carries the same sub-page offset the runtime load does. With B page-aligned, loading at
        # B+DSQ_CAVE_VA preserves that offset, so the PC-relative math reconstructs each address and
        # self_base() recovers B exactly. Still fully resolved -> no relocations.
        (td / "link.ld").write_text(
            "ENTRY(dsq_get)\nSECTIONS {\n  . = %#x;\n  .text : { *(.text.0hdr) *(.text*) *(.rodata*) }\n"
            "  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.data*) *(.bss*) *(.got*) }\n}\n"
            % (0 if pb else DSQ_CAVE_VA), encoding="ascii")
        obj, elf = td / "menu.o", td / "menu.elf"
        cflags = ["-target", "aarch64-linux-gnu", "-Oz", "-ffreestanding", "-fno-builtin",
                  "-fno-stack-protector", "-fPIE", "-fno-plt", "-ffixed-x18", "-mgeneral-regs-only",
                  "-fno-omit-frame-pointer",     # TRACE: keep the x29 frame chain so dsq_commit's fp-walk is valid
                  "-fno-asynchronous-unwind-tables", "-ffunction-sections", "-Wall", "-Wextra", "-Werror",
                  "-DDSQ_CAVE_VA=%#xUL" % DSQ_CAVE_VA, "-DDSQ_DATA_VA=%#xUL" % DSQ_DATA_VA] + (["-DDSQ_PB"] if pb else [])
        # PB build (AL readcheck.c levels 36/37/38): the helper maps the block page-aligned in its own anonymous mapping and writes
        # H.base / H.data, so the block is linked at 0 and never uses DSQ_CAVE_VA / DSQ_DATA_VA.
        subprocess.run(ZIG + ["cc"] + cflags + ["-c", str(td / "menu.c"), "-o", str(obj)], check=True)
        subprocess.run(ZIG + ["cc", "-target", "aarch64-linux-gnu", "-nostdlib", "-static",
                              "-Wl,-T," + str(td / "link.ld"), str(obj), "-o", str(elf)], check=True)
        from elftools.elf.elffile import ELFFile
        e = ELFFile(io.BytesIO(elf.read_bytes()))
        text = e.get_section_by_name(".text")
        link = 0 if pb else DSQ_CAVE_VA
        assert text["sh_addr"] == link, "the block's .text must be based at %#x" % link
        bad = [s.name for s in e.iter_sections()
               if s.name.startswith(".rela") or s.name in (".got", ".data", ".bss", ".dynamic")]
        assert not bad, "the block must have no data section or relocations: %s" % bad
        # symbols are link-VA (DSQ_CAVE_VA-relative); rebase to block-relative offsets for the header/loader
        sym = {s.name: s["st_value"] - link for s in e.get_section_by_name(".symtab").iter_symbols()
               if s.name}
        return text.data(), sym


def _patch(row, off, width, old_expect, new, img_region, sites, alias, note):
    """Apply one row-site patch, asserting the stock bytes, and record it for Step 3."""
    fmt = {2: "<H", 4: "<I"}[width]
    cur = struct.unpack_from(fmt, row, off)[0]
    assert cur == old_expect, (hex(alias), hex(off), "stock %#x != expected %#x" % (cur, old_expect))
    assert cur != new, (hex(alias), hex(off), "patch is a no-op")
    # the appended block row and the in-place appFw record carry identical patched bytes
    struct.pack_into(fmt, row, off, new)
    va = RECS_BY_ALIAS[alias] + off
    sites.append({"alias": hex(alias), "va": hex(va), "file_off": hex(va), "width": width,
                  "old": struct.pack(fmt, old_expect).hex(), "new": struct.pack(fmt, new).hex(),
                  "segment": "R-X (first PT_LOAD), VA == file offset", "note": note})


RECS_BY_ALIAS = {a: off for a, off in RECS}


def build_rows(appfw):
    """Return (list of 9 patched 0x80 row bodies in display order, M-row sites, M-label slots)."""
    sites, labels = [], []
    rows = []
    for alias, off in RECS:
        r = bytearray(appfw[off:off + ROW_BYTES])
        assert len(r) == ROW_BYTES
        # stock invariants
        assert struct.unpack_from("<II", r, 0) == (alias, alias), hex(alias)
        assert struct.unpack_from("<I", r, 0x34)[0] == (STATE_VALUE[alias] if alias in NATIVE else STATE_VALUE[alias] - 3), hex(alias)
        assert struct.unpack_from("<I", r, 0x38)[0] == (DSQ_SETTING if alias in NATIVE else DONOR_SETTING), hex(alias)
        assert struct.unpack_from("<H", r, COL16_OFF)[0] == 0, hex(alias)
        # column-16 availability flag: hidden -> shown, all nine
        _patch(r, COL16_OFF, 2, 0, 1, appfw, sites, alias, "column-16 flag 0 -> 1 (shown)")
        if alias in NATIVE:
            # D2 FULL-9: the 3 native rows error because their stock selector values 0/1/2 are exactly
            # the values Sony's 0x815 setting hard-claims (0=Off, 1/2=native anamorphic -> Log error in
            # open-gate), upstream of our rebound commit. Move them out of {0,1,2} onto 9/10/11 -- the
            # same escape the donors use -- so the commit falls through to our dsq_commit. Setting stays
            # 0x815 (visibility); the block maps wire<->state so geometry/state space (0..8) is unchanged.
            # Requires the leaf count bumped to 12 (gen_design_a7r5.py LEAF_COUNT) so 9/10/11 are in-window.
            _patch(r, 0x34, 4, STATE_VALUE[alias], WIRE_VALUE[alias], appfw, sites, alias,
                   "selector value %d -> %d (out of Sony native range {0,1,2})" % (STATE_VALUE[alias], WIRE_VALUE[alias]))
        else:
            # donor: selector value -> 3..8, setting 0x840 -> 0x815 (cond already 0 => no e_cond)
            _patch(r, 0x34, 4, STATE_VALUE[alias] - 3, WIRE_VALUE[alias], appfw, sites, alias,
                   "selector value %d -> %d" % (STATE_VALUE[alias] - 3, WIRE_VALUE[alias]))
            _patch(r, 0x38, 4, DONOR_SETTING, DSQ_SETTING, appfw, sites, alias,
                   "setting %#x -> %#x (De-Squeeze)" % (DONOR_SETTING, DSQ_SETTING))
        rows.append(r)

    # catalog text swaps (3 rows); the other 6 keep stock text/help and are minted at runtime (M-label)
    by = {a: rows[i] for i, (a, _) in enumerate(RECS)}
    _patch(by[0xCC9], 0x08, 4, 0x021C6E1A, TXT_32, appfw, sites, 0xCC9, "text 'Off' -> '3:2'")
    _patch(by[0xCCA], 0x08, 4, 0x021C6E1C, TXT_21, appfw, sites, 0xCCA, "text '1.3x' -> '2:1'")
    _patch(by[0xDC4], 0x08, 4, 0x0200A024, TXT_239, appfw, sites, 0xDC4, "text -> '2.39:1'")
    _patch(by[0xDC4], 0x10, 4, 0x0200852F, TXT_239, appfw, sites, 0xDC4, "help -> '2.39:1'")

    # the 6 runtime-label rows: text/help slots the block overwrites at menu-open time (helper checks+restores)
    RUNTIME = [(0xCCB, "2.25:1"), (0xDC5, "2.55:1"), (0xDC6, "1.33V"), (0xDC7, "1.5V"), (0xDC8, "1.6V"), (0xDC9, "1.7V")]
    for alias, s in RUNTIME:
        base = RECS_BY_ALIAS[alias]
        for o, w in ((0x08, "text"), (0x10, "help")):
            va = base + o
            labels.append({"alias": hex(alias), "va": hex(va), "file_off": hex(va),
                           "old": appfw[va:va + 4].hex(),
                           "new": "runtime text id 0x01xxxxxx (minted by the block)",
                           "segment": "R-X (first PT_LOAD), VA == file offset",
                           "note": "option %#x +%#x (%s) -> runtime label '%s'; helper checks & restores" % (alias, o, w, s)})
    return [bytes(r) for r in rows], sites, labels


def assemble(code, sym, rows, opengate=False, pb=False):
    img = bytearray(code)
    assert struct.unpack_from("<I", img, 0)[0] == MAGIC and struct.unpack_from("<I", img, 4)[0] == 1, \
        "header magic/version not first in the block"
    assert struct.unpack_from("<QQ", img, 8) == (0, 0), "header base/data must be 0 at build time"
    img += bytes((-len(img)) % 0x10)
    rows_off = len(img)
    for r in rows:
        assert len(r) == ROW_BYTES
        img += r
    e_cond = 0                                           # A7 IV branch: condition set directly in the rows
    # e_opt (PRV-3): block offset of the op-0x147 preview trampoline dsq_opt. The loader reads it from the
    # header to synthesize the redirect bl at 0x352318c. dsq_opt hardcodes DSQ_CAVE_VA / transmit as movz/movk
    # halves, so keep those constants in step with the block.
    assert pb or DSQ_CAVE_VA == 0x3755b18, "dsq_opt trampoline hardcodes CAVE_VA halves 0x5b18/0x375"
    struct.pack_into("<8I", img, 24, sym["dsq_avail"], sym["dsq_get"], sym["dsq_set"],
                     sym["dsq_commit"], rows_off, NROWS, e_cond, sym["dsq_opt"])
    # e_res (D2 trace): block offset of the resolver-entry trampoline dsq_res_thunk, at header off 56
    # (pad[0]); build_dsqmenu_loader reads it to synthesize the b at 0x1be12fc. dsq_res_thunk hardcodes
    # CAVE_VA / return-VA halves as movz/movk, so it may move within the cave freely.
    struct.pack_into("<I", img, 56, 0 if pb else sym["dsq_res_thunk"])   # PB build: no resolver trace
    # og (header off 60): DSQ_OG_MAGIC selects the open-gate preview geometry in dsq_hook_c (3:2 = the whole
    # panel, V states at full height). The only byte difference between dsqmenu_v7_a7r5_v2 and _v2og.
    assert struct.unpack_from("<I", img, 60)[0] == 0, "header og must be 0 at build time"
    struct.pack_into("<I", img, 60, DSQ_OG_MAGIC if opengate else 0)
    return bytes(img), rows_off, e_cond


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("appfw", type=Path)
    ap.add_argument("--out", default=None, help="build id (default dsqmenu_v7_a7r5_v2, or _v2og with --opengate; v3/v3og with --pb)")
    ap.add_argument("--pb", action="store_true",
                    help="the PB build for AL readcheck.c levels 36/37/38 (dsqmenu_v7_a7r5_v3*): linked at 0, H.base/H.data from the helper")
    ap.add_argument("--opengate", action="store_true",
                    help="the open-gate build: header og = DSQ_OG_MAGIC (AL open-gate preview geometry)")
    ap.add_argument("--zig", default=None, help='the zig command (default: this python -m ziglang)')
    a = ap.parse_args()
    if a.zig:
        ZIG[:] = a.zig.split()
    a.out = a.out or ("dsqmenu_v7_a7r5_v%d%s" % (3 if a.pb else 2, "og" if a.opengate else ""))

    appfw = a.appfw.read_bytes()
    sha = hashlib.sha256(appfw).hexdigest()
    if sha != STOCK_SHA:
        sys.exit("appFw.so sha mismatch: %s (want stock 4.00)" % sha[:16])

    # the data page must be past the RW segment's memsz end (.bss) and inside its final mapped page
    phoff, = struct.unpack_from("<Q", appfw, 32); nph, = struct.unpack_from("<H", appfw, 56)
    rw_end = max(struct.unpack_from("<Q", appfw, phoff + i * 56 + 16)[0] + struct.unpack_from("<Q", appfw, phoff + i * 56 + 40)[0]
                 for i in range(nph) if struct.unpack_from("<II", appfw, phoff + i * 56) == (1, 6))
    assert a.pb or rw_end <= DSQ_DATA_VA and DSQ_DATA_END <= ((rw_end + 0xfff) & ~0xfff), \
        "data page %#x..%#x not in the slack %#x..%#x" % (DSQ_DATA_VA, DSQ_DATA_END, rw_end, (rw_end + 0xfff) & ~0xfff)
    code, sym = compile_block(a.pb)
    for s in ("dsq_avail", "dsq_get", "dsq_set", "dsq_commit", "dsq_cond", "dsq_opt", "dsq_hook_c") + \
            (("dsq_cond_stub",) if a.pb else ("dsq_res_thunk", "dsq_res_log")):
        assert s in sym, "missing symbol %s" % s
    rows, sites, labels = build_rows(appfw)
    img, rows_off, e_cond = assemble(code, sym, rows, a.opengate, a.pb)

    # self-check: re-read the header and re-extract the rows
    hd = struct.unpack_from("<8I", img, 24)
    assert hd == (sym["dsq_avail"], sym["dsq_get"], sym["dsq_set"], sym["dsq_commit"], rows_off, NROWS, 0,
                  sym["dsq_opt"])
    assert struct.unpack_from("<I", img, 56)[0] == (0 if a.pb else sym["dsq_res_thunk"]), "e_res not at header offset 56"
    assert struct.unpack_from("<I", img, 60)[0] == (DSQ_OG_MAGIC if a.opengate else 0), "og not at header offset 60"
    for i in range(NROWS):
        assert img[rows_off + i * ROW_BYTES: rows_off + (i + 1) * ROW_BYTES] == rows[i]

    out_bin = HERE / (a.out + "_block.bin")
    out_json = HERE / (a.out + "_block.json")
    out_bin.write_bytes(img)
    meta = {
        "build": a.out, "source_appfw_sha": sha,
        "toolchain": "ziglang 0.17.1 (clang 22 + LLD)",
        "magic": hex(MAGIC), "version": 1, "opengate": a.opengate,
        "delivery": "pb (AL readcheck.c levels 36/37/38; helper-made block, H.base/H.data)" if a.pb else "mp cave",
        "cave_va": None if a.pb else hex(DSQ_CAVE_VA), "data_va": None if a.pb else hex(DSQ_DATA_VA),
        "code_len": len(code), "rows_off": hex(rows_off), "nrows": NROWS, "block_len": len(img),
        "block_sha256": hashlib.sha256(img).hexdigest(),
        "header": {"e_avail": hex(sym["dsq_avail"]), "e_get": hex(sym["dsq_get"]),
                   "e_set": hex(sym["dsq_set"]), "e_commit": hex(sym["dsq_commit"]),
                   "rows_off": hex(rows_off), "nrows": NROWS, "e_cond": e_cond,
                   "e_opt": hex(sym["dsq_opt"]), "e_res": None if a.pb else hex(sym["dsq_res_thunk"])},
        "symbols": {k: hex(v) for k, v in sorted(sym.items()) if k.startswith("dsq_")},
        "rows": [{"alias": hex(a_), "file_off": hex(o), "hex": rows[i].hex()}
                 for i, (a_, o) in enumerate(RECS)],
        "m_row_sites": sites, "m_label_slots": labels,
        "note": ("e_cond=0 (A7 IV branch: donor rows' +0x30 condition is already 0, set directly in the "
                 "row body; no runtime condition callback). Block rows == in-place appFw M-row patches."),
    }
    out_json.write_text(json.dumps(meta, indent=1))

    print("block assembled:")
    print("  code_len   %#x (%d)" % (len(code), len(code)))
    print("  rows_off   %#x" % rows_off)
    print("  block_len  %#x (%d) = code + pad + 9*%#x" % (len(img), len(img), ROW_BYTES))
    print("  header e_avail=%#x e_get=%#x e_set=%#x e_commit=%#x rows_off=%#x nrows=%d e_cond=%d e_opt=%#x"
          % (sym["dsq_avail"], sym["dsq_get"], sym["dsq_set"], sym["dsq_commit"], rows_off, NROWS, e_cond,
             sym["dsq_opt"]))
    print("  symbols    " + "  ".join("%s=%#x" % (k, sym[k]) for k in sorted(sym) if k.startswith("dsq_")))
    print("  block sha  %s" % meta["block_sha256"][:16])
    print("  wrote %s" % out_bin.name)
    print("  wrote %s  (%d M-row sites, %d M-label slots)" % (out_json.name, len(sites), len(labels)))


if __name__ == "__main__":
    main()
