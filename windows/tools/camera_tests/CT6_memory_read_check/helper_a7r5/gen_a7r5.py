# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Write a7r5_expected.h for a7r5read.c from the A7R V 4.00 files and the port designs (A7R V port, 2026-11-29).

  work\\venv\\Scripts\\python.exe -I -B gen_a7r5.py

helper_a1/gen_a1.py with this build's files, designs and addresses (modding/A7R5_PORT.md, evidence/a7r5/dmm/dump_addresses_a7r5.json,
evidence/a7r5/screen/lcd_regions_a7r5.json). Everything the helper compares against is taken here from the extracted 4.00 update and from
modding/designs/{ogsq_a7r5_v1, outsz2560_a7r5_v1, ogfile2560_hs_s_a7r5_v2, lcdfill_a7r5_v1}.json. The helper holds no other constant about
the camera except the addresses listed at the top of this file.
  - The sensor design's 11 table/record/matrix sites are hard sites (stock or target, counted). The real-rows alternative (ogh2560_a7r5_v1)
    has the same table and matrix bytes and other record bytes: its records read OTHER here (R5's own result says what it wrote).
  - The two stored drive-parameter records (modes 0x880, 0x8c0) are soft sites: the camera computes them at start-up (NTSC or PAL table)
    and keeps run-time bytes in them, so they need not equal the emulated ones; the check prints their bytes and the PC reads the design
    offsets.
  - The output-size word is soft (the size table is zero until a movie mode has run), the screen words soft (the screen step is optional).
  - The XAVC S-I step (I19) and the optional 29.97p steps (M19, J19) are not listed: their own libraries check and report their sites.
  - Both builds print the two panel-type bytes (rear 0x19e5ba8, viewfinder 0x19e5cd8) after the sites, not counted: the apply reads
    them from its read-only check and sends the screen step only to a 3:2 rear panel (type 3).
Also writes a7r5_expected.json (what the PC checks against) and a7r5_reference.json (what the PC needs to read a dump). Read-only on the inputs.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EX = ROOT / "work/extracted/a7r5_400/0700_part_image/dev"
DES = ROOT / "modding/designs"

BASE = 0x108000
LABEL = "a7r5read_v1"                                 # the A1 kit's a1read_v1 on the A7R V's addresses (the two logs in the dump build)
CP_LO, CP_HI = 0xC0000, 0x2700000                     # coprocessor addresses a read may have: its logs, image and RAM tables (stored records end 0x24d834c)
AVCAM_PHYS, AVCAM_RESERVE = 0x401000000, "@0x401000000"   # kemco.txt: memrsv=0x01000000@0x401000000:ex, as every body so far
KEMCO = ROOT / "work/extracted/a7r5_400/update/0800_appli/setting/kemco.txt"
ID_FILES = {"/libmpr.so": "nflasha15/lib/libmpr.so", "/libsencore.so": "nflasha15/lib/libsencore.so", "/libJiritsu.so": "nflasha15/lib/libJiritsu.so"}
# four 4 KB pages of coprocessor CODE that no design touches: a low code page, the record selector's (0x2665dc), the drive-parameter
# calculator's (0x384574) and the drive-parameter constructor caller's (0x95ea64); each differs from the same address in the 15 other
# builds on disk (modding/A7R5_PORT.md section 3)
ID_PAGES = (0x128000, 0x266000, 0x384000, 0x95E000)
# The A7R V sensor's register matrix: 92 rows of 24 bytes (the register shadow's address, then one byte per column, 20 columns) and a
# zero row, then the column map (37 words, one per drive mode). Shadow addresses 0x1184b94..0x1184e60.
MATRIX, MATRIX_ROWS, MROW, COLMAP, IDS, NMODES = 0x11024B4, 92, 24, 0x1102D6C, 0xDB36DC, 37
OG_COLUMN = 11                                        # the column of the two FF 4K modes 0x880, 0x8c0 (sensor mode 0x45)
SHADOW_PAGE = 0x1184000
RECS, REC = 0x24D506C, 0x160
MODES = ("0x880", "0x8c0")
SIZE_TABLE = 0x1915B80                                # base 0x1915b30 + 0x50 (build/build_ram_words_a7r5.py; the site is 0x1915bb8)
DESIGNS = ("ogsq_a7r5_v1", "outsz2560_a7r5_v1", "ogfile2560_hs_s_a7r5_v2", "lcdfill_a7r5_v1", "ogh2560_a7r5_v1")
UNIT, DESC, DSIZE, CLIP, NDESC = 0x38CEB4, 0x38CF54, 0x90, 0x38ADD8, 689    # build_ogfile (a7r5_400; A7R5_PORT_ENCODER.md)
PANEL_REAR, PANEL_EVF = 0x19E5BA8, 0x19E5CD8          # rear panel type byte (expected 3 = 3:2) and the viewfinder's (expected 2 = 4:3): A7R5_PORT_SCREEN.md
FIT_WORD, RATIO = 0x1F0EA8, 0x1F10A0                  # fit of a 16:9 picture on a 3:2 panel; the picture-ratio function's two 16:9 constant words
# The resize set-up's view (context 0x164eef0 + 0x1974), the S-Ele refresh counters and the forced-exception pc
# (evidence/a7r5/dmm/dump_addresses_a7r5.json: observed in the code, never read on a camera)
VIEW, S_ELE, FORCE_PC, RESIZE_OBJECT = 0x1650864, 0x192A448, 0x4A22BE, 0x165D758
# The dump build's two logs: the kernel log buffer (kemco.txt: klog.addr / klog.size) and the camera core's log subsystem 3 with two of
# its areas (ulogio.bin laid out as on the A1 II; INFERRED for this body, and on the A1 the same inference read zeros: the helper prints
# each header and says "NOT AS EXPECTED" if it is not a log area; the data is copied raw either way)
KLOG_PHYS, KLOG_SIZE = 0x400040000, 0x40000
ULOG_RESERVE, ULOG_SUB, ULOG_TOTAL = "memrsv=0x01000000@0x405000000", 0x40510FFC4, 0xB6738
CAMLOGS = (("camlog_last", 0x405150054, 0x2024), ("camlog_first", 0x40517209C, 0xA044))
# The pages the dump reads beyond the display pages (taken from the screen design's sites and guards below, one page each):
DUMP_FIXED = (("shadow", SHADOW_PAGE, 1), ("matrix", 0x1102000, 1),
              # the movie size table 0x1915b80 and, in the same page, the S-Ele state bytes (0x1915ca3, 0x1915e82) and the unit-count setting 0x1915da4
              ("sizetable", 0x1915000, 1), ("records", 0x24D5000, 4),
              ("kprint", 0xE0000, 32), ("bootlog", 0xC0000, 8),
              # the memory manager: its two pointers (workspace 0x194c9fc, unit objects 0x194c550) and the raw write buffer's unit records (0x247c6ac..)
              ("dmmglobals", 0x194C000, 1), ("dmmrecs", 0x247C000, 1), ("sensorobject", 0x1774000, 1),
              # the resize set-up's view 0x1650864 (0x54 bytes: first-scaler size +0x3c, output +0x48, mode +0x4c; set-up 0x4b5830, caller
              # 0x4ba8ae), the object it is called with (0x165d758: r4 of a forced S-Ele exception) and the S-Ele counters 0x192a448 / 0x192a44c
              ("view", 0x1650000, 1), ("resizeobject", 0x165D000, 1), ("resizestate", 0x192A000, 1),
              # the panel records: rear panel type byte 0x19e5ba8, viewfinder 0x19e5cd8; the picture-ratio constants' page (no design of
              # this kit writes them: lcdfill_a7r5_v2 and a later C-key routine would)
              ("paneltype", 0x19E5000, 1), ("ratio", 0x1F1000, 1))


def c_bytes(b):
    return "{" + ",".join(str(x) for x in b) + "}"


def design(n):
    d = json.loads((DES / f"{n}.json").read_text(encoding="utf8"))
    assert d.get("build") == "a7r5_400", n
    return d


def site_name(p):
    n = p["note"]
    if p["kind"] == "R":
        assert n.startswith(("left picture record", "right picture record")), n[:40]
        return "record_left" if n.startswith("left") else "record_right"
    for k, v in (("crop table", "crop"), ("stream-0", "window"), ("stream-1", "pdaf"), ("LC table", "lc"), ("read-out table", "readout"),
                 ("geometry table", "geometry"), ("register matrix row 2 ", "matrix_flags"), ("register matrix row 7 ", "matrix_start"),
                 ("register matrix row 8 ", "matrix_half")):
        if n.startswith(k):
            return v
    raise SystemExit("site without a name: " + n[:60])


def kemco_facts():
    """The kernel command line of the 4.00 update: the av-cam reservation and the log lines the helper looks for must be in it."""
    words = KEMCO.read_text(encoding="latin1").split()
    assert "memrsv=0x01000000@0x401000000:ex" in words and AVCAM_RESERVE in "memrsv=0x01000000@0x401000000:ex"
    assert "klog.addr=%#x" % KLOG_PHYS in words and "klog.size=%#x" % KLOG_SIZE in words and ULOG_RESERVE in words
    return hashlib.sha256(KEMCO.read_bytes()).hexdigest()


def main():
    cp = (EX / "nflasha8/cpapp-b.bin").read_bytes()
    av = (EX / "nflasha3/av-cam.bin").read_bytes()
    lm = (EX / "nflasha15/lib/libmpr.so").read_bytes()
    og, oz, fl, sc, rr = (design(n) for n in DESIGNS)
    sha_cp = hashlib.sha256(cp).hexdigest()
    assert sha_cp == "3269bf62426339791fcfbe8529698cd4accbe6c3d2ea61cd7c368a90ab7ee7c8"
    assert og["artifact_sha256"] == sha_cp == rr["artifact_sha256"] == sc["artifact_sha256"] == oz["emulated_image_sha256"]
    assert fl["artifact_sha256"] == {"libmpr.so": hashlib.sha256(lm).hexdigest(), "av-cam.bin": hashlib.sha256(av).hexdigest()}
    assert (EX / "nflasha15/share/pmbp/DeviceInfo.xml").read_bytes() == (HERE / "DeviceInfo.xml").read_bytes()
    kemco_sha = kemco_facts()
    # the real-rows alternative has the same table and matrix sites (S) as the default, only other record bytes (R)
    assert [(p["addr"], p["old"], p["new"]) for p in og["patches"] if p["kind"] == "S"] == [(p["addr"], p["old"], p["new"]) for p in rr["patches"] if p["kind"] == "S"]
    out, blobs = [], []

    def blob(b):
        blobs.append(f"static const unsigned char B{len(blobs)}[] = {c_bytes(b)};")
        return f"B{len(blobs) - 1}"

    out.append(f'#define A7R5_LABEL "{LABEL}"\n#define CP_LO {CP_LO:#x}U\n#define CP_HI {CP_HI:#x}U\n#define AVCAM_PHYS {AVCAM_PHYS:#x}UL\n'
               f'#define AVCAM_RESERVE "{AVCAM_RESERVE}"\n#define PANEL_REAR {PANEL_REAR:#x}U\n#define PANEL_EVF {PANEL_EVF:#x}U')
    out.append("struct id_file { const char *name; unsigned char sha256[32]; };\nstruct id_page { unsigned int address; unsigned char sha256[32]; };\n"
               "struct cp_site { const char *name; unsigned int address, length; const unsigned char *stock, *target; int soft;\n"
               "                 const unsigned short *doff; const unsigned char *dval; unsigned int ndiff; };   /* target = stock + these, when target is null */\n"
               "struct mp_site { unsigned long offset; unsigned int length; const unsigned char *stock, *target; };\n"
               "struct av_guard { const char *name; unsigned long offset; unsigned int length; unsigned char sha256[32]; };\n"
               "struct dump_range { const char *name; unsigned int address, pages; };")
    rows = [f'    {{"{n}", {c_bytes(hashlib.sha256((EX / p).read_bytes()).digest())}}},' for n, p in ID_FILES.items()]
    out.append("static const struct id_file id_files[] = {\n" + "\n".join(rows) + "\n};")
    # ---- coprocessor sites
    sites = []
    for p in sorted(og["patches"], key=lambda p: int(p["addr"], 16)):
        a, old, new = int(p["addr"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        assert cp[a - BASE:a - BASE + len(old)] == old and len(old) == len(new)
        sites.append((site_name(p), a, old, new, 0))
    assert len({s[0] for s in sites}) == len(sites) == 11
    ids = list(struct.unpack_from("<%dI" % NMODES, cp, IDS - BASE))
    assert tuple(og["stored_records"]) == MODES and og["record_size"] == REC
    for m, sr in og["stored_records"].items():            # soft: computed at start-up, run-time bytes; the PC reads the design offsets
        assert sr["index"] == ids.index(int(m, 16))
        sites.append((f"stored_record_{m}", RECS + sr["index"] * REC, bytes.fromhex(sr["ntsc"]["stock"]), bytes.fromhex(sr["ntsc"]["design"]), 1))
    assert len(oz["sites"]) == 1 and SIZE_TABLE <= int(oz["sites"][0]["ram_address"], 16) < SIZE_TABLE + 0x80
    for s in oz["sites"]:                                 # soft: the size table is zero until a movie mode has run
        sites.append(("outsize", int(s["ram_address"], 16), bytes.fromhex(s["old"]), bytes.fromhex(s["new"]), 1))
    for k, g in enumerate(oz["guards"]):
        sites.append((f"outsize_guard{k}", int(g["ram_address"], 16), bytes.fromhex(g["bytes"]), None, 1))
    for k, s in enumerate(sc["sites"]):                   # soft: the screen step is optional (apply --no-screen); reported, not counted
        a, old = int(s["ram_address"], 16), bytes.fromhex(s["old"])
        assert BASE <= a < BASE + len(cp) and cp[a - BASE:a - BASE + 4] == old
        sites.append((f"screen{k}", a, old, bytes.fromhex(s["new"]), 1))
    assert len(sc["sites"]) == 7 and int(sc["sites"][0]["ram_address"], 16) == FIT_WORD
    pages = {x & ~0xFFF for _, a, o, _, _ in sites for x in (a, a + len(o) - 1) if a < BASE + len(cp)}
    assert not any(p in pages for p in ID_PAGES), "an identity page holds a design site"
    rows = [f"    {{{a:#x}, {c_bytes(hashlib.sha256(cp[a - BASE:a - BASE + 4096]).digest())}}}," for a in ID_PAGES]
    out.append("static const struct id_page id_pages[] = {\n" + "\n".join(rows) + "\n};")
    rows = []
    for name, a, old, new, soft in sites:
        assert CP_LO <= a and a + len(old) <= CP_HI and len(old) <= 3072
        if new is not None and len(old) > 64:              # a long site: its target as the stock bytes with a list of changed bytes (a7r5read.c same_patched)
            ks = [k for k in range(len(old)) if old[k] != new[k]]
            blobs.append("static const unsigned short D%d[] = {%s};" % (len(blobs), ",".join(str(k) for k in ks)))
            doff = "D%d" % (len(blobs) - 1)
            rows.append(f'    {{"{name}", {a:#x}, {len(old)}, {blob(old)}, 0, {soft}, {doff}, {blob(bytes(new[k] for k in ks))}, {len(ks)}}},')
        else:
            rows.append(f'    {{"{name}", {a:#x}, {len(old)}, {blob(old)}, {blob(new) if new is not None else "0"}, {soft}, 0, 0, 0}},')
    out.append("static const struct cp_site cp_sites[] = {\n" + "\n".join(rows) + "\n};")
    # ---- main-processor sites: the encoder side (hard)
    lmr, avr, av_hi = [], [], 0
    for p in fl["patches"]:
        o, old, new = int(p["file_off"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        src = lm if p["binary"] == "libmpr.so" else av
        assert src[o:o + len(old)] == old
        (lmr if p["binary"] == "libmpr.so" else avr).append(f"    {{{o:#x}UL, {len(old)}, {blob(old)}, {blob(new)}}},")
        if p["binary"] == "av-cam.bin":
            av_hi = max(av_hi, o + len(old))
    assert (len(lmr), len(avr)) == (6, 101)
    out.append("static const struct mp_site lm_sites[] = {\n" + "\n".join(lmr) + "\n};")
    out.append("static const struct mp_site av_sites[] = {\n" + "\n".join(avr) + "\n};")
    spans = [(int(p["file_off"], 16), len(p["old"]) // 2) for p in fl["patches"] if p["binary"] == "av-cam.bin"]
    free = lambda k: all(DESC + DSIZE * (k + 4) <= so or so + sn <= DESC + DSIZE * k for so, sn in spans)
    d0 = next(k for k in range(NDESC - 4) if free(k))
    guards = (("unit_rows_0_2", UNIT, 0x30), ("clip_rows_2_7", CLIP + 0x20, 0x60), (f"descriptors_{d0}_{d0 + 3}", DESC + DSIZE * d0, 4 * DSIZE))
    rows = []
    for name, o, n in guards:
        assert all(o + n <= so or so + sn <= o for so, sn in spans), name
        rows.append(f'    {{"{name}", {o:#x}UL, {n}, {c_bytes(hashlib.sha256(av[o:o + n]).digest())}}},')
        av_hi = max(av_hi, o + n)
    out.append("static const struct av_guard av_guards[] = {\n" + "\n".join(rows) + "\n};")
    av_lo = min([so for so, _ in spans] + [o for _, o, _ in guards]) & ~0xFFF
    out.append(f"#define AV_LO {av_lo:#x}UL\n#define AV_HI {av_hi:#x}UL")
    # the dump's display pages: every page holding a screen site or guard
    disp_pages = sorted({int(x["ram_address"], 16) & ~0xFFF for x in sc["sites"] + sc["guards"]})
    dump_ranges = list(DUMP_FIXED) + [(f"display{k}", p, 1) for k, p in enumerate(disp_pages) if not any(a <= p < a + 4096 * n for _, a, n in DUMP_FIXED)]
    rows = [f'    {{"{n}", {a:#x}, {k}}},' for n, a, k in dump_ranges]
    assert all(CP_LO <= a and a + 4096 * k <= CP_HI for _, a, k in dump_ranges)
    starts = sorted((a, a + 4096 * k) for _, a, k in dump_ranges)
    assert all(e <= s for (_, e), (s, _) in zip(starts, starts[1:])), "two dump ranges overlap"
    covered = lambda a, n: any(lo <= a and a + n <= lo + 4096 * k for _, lo, k in dump_ranges)
    assert all(covered(a, n) for a, n in ((PANEL_REAR, 1), (PANEL_EVF, 1), (FIT_WORD, 4), (RATIO, 8), (VIEW, 0x54), (S_ELE, 8), (RESIZE_OBJECT, 4),
                                          (SIZE_TABLE, 0x80), (RECS, REC * NMODES), (MATRIX, COLMAP + 4 * NMODES - MATRIX)))
    out.append("#if DUMP\nstatic const struct dump_range dump_ranges[] = {\n" + "\n".join(rows) + "\n};")
    # the dump build's log part (a7r5read.c log_part)
    out.append(f"#define KLOG_PHYS {KLOG_PHYS:#x}UL\n#define KLOG_SIZE {KLOG_SIZE:#x}UL\n"
               f'#define KLOG_ADDR_TEXT "klog.addr={KLOG_PHYS:#x}"\n#define KLOG_SIZE_TEXT "klog.size={KLOG_SIZE:#x}"\n'
               f'#define ULOG_RESERVE "{ULOG_RESERVE}"\n#define ULOG_SUB_PHYS {ULOG_SUB:#x}UL\n#define ULOG_SUB_TOTAL {ULOG_TOTAL:#x}U\n'
               "static const struct camlog_area { const char *name; unsigned long phys; unsigned int size; } camlogs[] = {\n"
               + "\n".join(f'    {{ "{n}", {p:#x}UL, {s:#x} }},' for n, p, s in CAMLOGS) + "\n};\n#endif")
    text = ("/* Generated by gen_a7r5.py from the A7R V 4.00 files and the port designs. Do not edit. */\n#ifndef DUMP\n#define DUMP 0\n#endif\n"
            + "\n".join(blobs) + "\n" + "\n".join(out) + "\n")
    (HERE / "a7r5_expected.h").write_text(text, encoding="utf8", newline="\n")
    facts = {"label": LABEL, "cp_lo": CP_LO, "cp_hi": CP_HI, "avcam_phys": AVCAM_PHYS, "avcam_reserve": AVCAM_RESERVE,
             "id_files": {n: hashlib.sha256((EX / p).read_bytes()).hexdigest() for n, p in ID_FILES.items()},
             "id_pages": {hex(a): hashlib.sha256(cp[a - BASE:a - BASE + 4096]).hexdigest() for a in ID_PAGES},
             "cp_sites": [{"name": n, "address": hex(a), "length": len(o), "soft": s} for n, a, o, _, s in sites],
             "lm_sites": len(lmr), "av_sites": len(avr), "av_guards": [g[0] for g in guards], "dump_ranges": [[n, hex(a), k] for n, a, k in dump_ranges],
             "kemco_sha256": kemco_sha,
             "logs": {"klog": [hex(KLOG_PHYS), KLOG_SIZE], "ulog_reserve": ULOG_RESERVE, "ulog_subsystem": [hex(ULOG_SUB), ULOG_TOTAL],
                      "camlogs": [[n, hex(p), s] for n, p, s in CAMLOGS]},
             "designs": {d["design"]: hashlib.sha256((DES / (d["design"] + ".json")).read_bytes()).hexdigest() for d in (og, oz, fl, sc, rr)}}
    (HERE / "a7r5_expected.json").write_text(json.dumps(facts, indent=1) + "\n", encoding="utf8", newline="\n")
    # ---- what the PC needs to read a dump without the firmware files
    matrix = []
    for k in range(MATRIX_ROWS):
        a = struct.unpack_from("<I", cp, MATRIX - BASE + MROW * k)[0]
        assert SHADOW_PAGE <= a < SHADOW_PAGE + 0x1000
        matrix.append([a, cp[MATRIX - BASE + MROW * k + 4:MATRIX - BASE + MROW * k + MROW].hex()])
    assert not any(cp[MATRIX - BASE + MROW * MATRIX_ROWS:MATRIX - BASE + MROW * (MATRIX_ROWS + 1)]) and MATRIX + MROW * (MATRIX_ROWS + 1) == COLMAP
    shadow0 = min(a for a, _ in matrix)
    colmap = list(struct.unpack_from("<%dI" % NMODES, cp, COLMAP - BASE))
    assert [hex(ids[i]) for i, col in enumerate(colmap) if col == OG_COLUMN] == list(MODES), "the open-gate column is not the two FF 4K modes' own"
    # the three window cells: found by their shadow offsets, their stock and design values read from the design's own sites
    cells = {}
    for name, off in (("flags", 0x10), ("start_block", 0x34), ("half_height", 0x3C)):
        row = next(k for k, (a, _) in enumerate(matrix) if a - shadow0 == off)
        cell = MATRIX + MROW * row + 4 + OG_COLUMN
        p = next(p for p in og["patches"] if int(p["addr"], 16) == cell)
        cells[name] = {"row": row, "shadow_offset": hex(off), "stock": int(p["old"], 16), "open_gate": int(p["new"], 16)}
    assert [(c["row"], c["stock"], c["open_gate"]) for c in cells.values()] == [(2, 4, 0), (7, 5, 0), (8, 28, 0)]
    emu = json.loads((ROOT / "evidence/a7r5/drvparam_stock_a7r5_400.json").read_text(encoding="utf8"))["modes"]
    # the record offsets the PC decodes (u16 each): checked here against the design's stock and new records
    roff = {"height": 0x66, "pdaf_rows": 0x8C, "lc4": 0xF6, "band": 0x102, "readout_length": 0x142, "lc6": 0x15A, "sampling_ratio": 0x4}
    for m in MODES:
        st, nw = (bytes.fromhex(og["stored_records"][m]["ntsc"][k]) for k in ("stock", "design"))
        u = lambda b, k: struct.unpack_from("<H", b, roff[k])[0]
        assert emu[m]["record"] == st.hex()
        assert [u(st, k) for k in ("height", "pdaf_rows", "lc4", "band", "readout_length", "lc6")] == [2672, 55, 574, 248, 1393, 626]
        assert [u(nw, k) for k in ("height", "pdaf_rows", "lc4", "band", "readout_length", "lc6")] == [3168, 57, 78, 0, 1641, 536]
        assert st[4:8] == b"\x02\x01\x02\x01" and nw[4:8] == b"\x02\x01\x1b\x10"
    # The kit's other sensor designs, for the PC's reading of a result: the real-rows design writes the same stored-record bytes as the
    # default (so the stored records alone do not tell them apart) and other picture records; the two diagnostics have their own stored
    # records. A picture record the helper prints as OTHER is named by its SHA-256.
    bb, fh = design("ogbb_a7r5_v1"), design("fhband_a7r5_v1")
    assert all(rr["stored_records"][m][v] == og["stored_records"][m][v] for m in MODES for v in ("ntsc", "pal"))
    assert not [p for p in fh["patches"] if p["kind"] == "R"]
    pics = {"record_left": {}, "record_right": {}}
    for d in (rr, bb):
        for p in d["patches"]:
            if p["kind"] == "R":
                pics[site_name(p)][hashlib.sha256(bytes.fromhex(p["new"])).hexdigest()] = d["design"]
    assert all(len(v) == 2 for v in pics.values())
    ref = {"about": "A7R V 4.00 reference data for reading an a7r5read dump; from cpapp-b.bin and build/emu_drvparam.py a7r5_400", "matrix_address": hex(MATRIX),
           "matrix_row_bytes": MROW, "matrix_columns": MROW - 4, "matrix": matrix, "column_map": colmap,
           "mode_ids": [hex(x) for x in ids], "records_address": hex(RECS), "record_size": REC, "shadow_first": hex(shadow0),
           "emulated_stock_records": {m: v["record"] for m, v in emu.items()}, "size_table_address": hex(SIZE_TABLE),
           "stored_records_design": og["stored_records"], "stored_records_design_test5": bb["stored_records"],
           "stored_records_design_test0": fh["stored_records"], "open_gate_column": OG_COLUMN,
           "picture_records": pics,
           "window_cells": cells,
           "window": {"stock_height": 2672, "design_height": og["summary"]["window"][1],
                      "record_offsets": {k: hex(v) for k, v in roff.items()}},
           "screen_words": [{"address": s["ram_address"], "stock": s["old"], "new": s["new"], "note": s.get("note", "")} for s in sc["sites"]],
           "screen_design": sc["design"],
           "panel_type": {"rear": hex(PANEL_REAR), "evf": hex(PANEL_EVF), "codes": {"1": "16:9", "2": "4:3", "3": "3:2"}, "expected": {"rear": 3, "evf": 2}},
           "fit_word_16x9_on_3x2_panel": hex(FIT_WORD),
           "ratio_constants": {"address": hex(RATIO), "stock": cp[RATIO - BASE:RATIO - BASE + 8].hex(),
                               "note": "the picture-ratio function's 16:9 constants (mov.w lr, #9 / movs r0, #16): no step of this kit writes them"},
           "ram": {"view": hex(VIEW), "view_note": "first-scaler size +0x3c, output +0x48, mode +0x4c (0x54 bytes)",
                   "s_ele_counters": hex(S_ELE), "force_exception_pc": hex(FORCE_PC), "resize_object": hex(RESIZE_OBJECT),
                   "sensor_object": "0x1774e9c", "drive_parameter_pointer": "control +0x690"}}
    assert ref["ratio_constants"]["stock"] == "4ff0090e102007e0" and len(ref["emulated_stock_records"]) == NMODES
    assert cp[FORCE_PC - BASE:FORCE_PC - BASE + 2] == bytes.fromhex("0060"), "0x4a22be is not `str r0, [r0]`"
    (HERE / "a7r5_reference.json").write_text(json.dumps(ref) + "\n", encoding="utf8", newline="\n")
    print(f"a7r5_expected.h: {len(sites)} coprocessor sites ({len(sc['sites'])} of the screen, {len(MODES)} stored records), "
          f"{len(lmr)} libmpr sites, {len(avr)} av-cam sites, {len(dump_ranges)} dump ranges ({sum(k for _, _, k in dump_ranges)} pages), "
          f"{len(text)} bytes of header")


if __name__ == "__main__":
    main()
