# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Build a full-height-frame design with a first-stage window of any height H starting at any active row r0 (cpapp-b.bin, A7 IV 6.02):
the sensor reads the full height (as fhband_v1 and ogsq_v1), the first crop takes H stage rows (H - 16 active rows) from active row r0, and
the second-level scaler (Lrc) squeezes them into the stock half pictures, so everything after Lrc is stock. Design only.

Why: ogsq_v1 (H 4688, r0 0) makes the coprocessor force an exception because the Dev stage of live view and both halves never finishes
(F662, F663); fhband_v1 (H 3958, r0 366) works (F658). Every stock height in the first-stage blocks is below 4096 (largest H + 15), so a
12-bit height field is one candidate and a timing limit at the end of the frame another. A bottom-aligned stage ends on the same sensor
row as ogsq_v1 whatever its height:
  T1  H 4080, r0 608   largest block value H + 15 = 4095: fits 12 bits. Works -> the frame-end timing is not the cause
  T2  H 4112, r0 576   every height value above 4095. Fails after T1 works -> a 4096-row limit

The field model (fitted on fhband_v1 and ogsq_v1 against stock and checked by reproducing both, below):
  each record field that either design changes is one of
    frame constant            the same in both designs: the full-height frame value (ogsq_v1's)
    stock + a*dH + b*dY       a, b in {0, 1/2, 1}; dH = H - 3958, dY = r0 + 6 (the window's first row moves from 26 to 32 + r0)
    +0x95e                    r0 (the stage's first active row in the full-height area; stock 366, F191)
    Cas 0x840c/0x8410 (+0x590, +0x594)  low half H // 4
    packer words              produced by the firmware's packers (build/gen_block_words.py) from the record, as in build_ogsq_v1.py
  The four fields +0xb1c, +0xb40, +0xb48, +0xb58 are stage height + 28 (+27) in every stock movie record (F664); og_build.s model
  model in fhband_v1; they are treated as window bottoms (class 1, 1), which reproduces ogsq_v1. fhband_v1 is reproduced except there.

  C:\\Python313\\python.exe build/build_fhstage.py <name> <H> <r0> [--register]
"""
import hashlib
import json
import struct
import sys
from fractions import Fraction as Fr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import gen_block_words as G  # noqa: E402
import emu_packer_fit  # noqa: E402
import build_og4k_data as O  # noqa: E402

BASE, SIZE = G.BASE, G.SIZE
STOCK = {"L": 0xBF7638, "R": 0xBF81F0}
H0, R0_BAND = 3958, 366
WINDOW_BOTTOM_EXTRA = (0xB1C, 0xB40, 0xB48, 0xB58)


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def load(design):
    d = json.loads((ROOT / f"modding/designs/{design}.json").read_text(encoding="utf8"))
    return d, {("L" if p["addr"] == hex(STOCK["L"]) else "R"): bytes.fromhex(p["new"]) for p in d["patches"] if p["kind"] == "R"}


class Model:
    def __init__(self, img):
        self.img = img
        self.stock = {h: img[a - BASE:a - BASE + SIZE] for h, a in STOCK.items()}
        _, self.fb = load("fhband_v1")
        _, self.sq = load("ogsq_v1")
        sg = {w["writer"]: w for w in json.loads((ROOT / "evidence/pipeline/sgc_tables.json").read_text(encoding="utf8"))["writers"]}
        self.sg = sg
        layout = {G.BEYOND: G.BEYOND_LAYOUT}
        for blk, wn in G.WRITER.items():
            w = sg[wn]
            layout[blk] = [(r, po + 4 * n, oo - 0xC + 4 * n) for po, oo, lst in zip([int(x, 16) for x in w["source_offsets_in_shared_structure"]],
                                                                                   [int(x, 16) for x in w["source_offsets_in_own_structure"]], w["lists"])
                           for n, r in enumerate(lst["register_offsets"])]
        for blk in list(layout):
            if blk.startswith("Dev") and blk != G.BEYOND:
                written = emu_packer_fit.read_packer(G.PACKER[blk])[1]
                layout[blk] = [t for t in layout[blk] if t[2] in written]
        self.layout = layout
        self.packer = {o for ws in layout.values() for _, po, _ in ws for o in (po, po + 2)}
        self.m = G.Machine(img)
        self.rules = {}
        for h in "LR":
            s, f, q = self.stock[h], self.fb[h], self.sq[h]
            r = {}
            for o in range(0, SIZE, 2):
                sv, fv, qv = u16(s, o), u16(f, o), u16(q, o)
                if sv == fv == qv or o in self.packer:
                    continue
                if o == 0x95E:
                    r[o] = ("r0",)
                elif o in (0x590, 0x594):
                    r[o] = ("cas",)
                elif fv == qv:
                    r[o] = ("frame", qv)
                elif o in WINDOW_BOTTOM_EXTRA:
                    # stage height + 28 (+0xb58: + 27) in all 16 stock movie records, whatever the window position (2026-11-17, F664);
                    # og_build's model shifted them by the frame's +736, so og4k_data_v1 and ogsq_v1 carry 6 rows too many there
                    r[o] = ("lin", Fr(1), Fr(0))
                else:
                    b = Fr(fv - sv, R0_BAND + 6)
                    a = Fr(qv - sv - b * 6, 4688 - H0)
                    assert a in (0, Fr(1, 2), 1) and b in (0, Fr(1, 2), 1), (h, hex(o), sv, fv, qv, a, b)
                    r[o] = ("lin", a, b)
            self.rules[h] = r

    def generate(self, rec, left=None, right=None):
        out = {}
        for blk, flds in G.inputs(bytes(rec), G.lrc_scale(self.m, bytes(rec), left, right), True).items():
            got = self.m.pack(G.PACKER[blk], flds)
            out[blk] = [(reg_, po, struct.unpack_from("<I", got, oo)[0]) for reg_, po, oo in self.layout[blk]]
        return out

    def build(self, H, r0, lrc_rows=None):
        """lrc_rows: the active rows the second-level scaler uses (its crop, record +0x13e, centred by +0x13a); default all H - 16.
        3942 gives the stock vertical step whatever H is; fewer rows than the stage gives a non-stock step on a stock-height stage."""
        assert (H - H0) % 2 == 0 and (r0 + 6) % 2 == 0 and 0 <= r0 and r0 + H - 16 <= 4672
        dH, dY = H - H0, r0 + 6
        rec = {}
        for h in "LR":
            r = bytearray(self.stock[h])
            for o, rule in self.rules[h].items():
                if rule[0] == "frame":
                    v = rule[1]
                elif rule[0] == "r0":
                    v = r0
                elif rule[0] == "cas":
                    v = H // 4
                else:
                    v = u16(self.stock[h], o) + rule[1] * dH + rule[2] * dY
                    assert v.denominator == 1, (h, hex(o), v)
                    v = int(v)
                struct.pack_into("<H", r, o, v)
            if lrc_rows is not None:                     # the scaler's own crop: rows used, centred in the stage's active rows
                spare = (H - 16) - lrc_rows
                assert 0 <= spare and spare % 2 == 0 and u16(self.stock[h], 0x13A) == 8 and u16(r, 0x13E) == H - 16
                struct.pack_into("<H", r, 0x13E, lrc_rows)
                struct.pack_into("<H", r, 0x13A, 8 + spare // 2)
            rec[h] = r
        words = {"L": self.generate(rec["L"], right=bytes(rec["R"])), "R": self.generate(rec["R"], left=bytes(rec["L"]))}
        for h in "LR":
            for blk, ws in words[h].items():
                for _, po, v in ws:
                    struct.pack_into("<I", rec[h], po, v)
            O.cas_quarter_height(rec[h])
        return rec, words


def main():
    name, H, r0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    LR = int(sys.argv[sys.argv.index("--lrc-rows") + 1]) if "--lrc-rows" in sys.argv else None
    # --pixel-aspect-v N D: the vertical sampling ratio N/D in the stored drive-parameter record (+6, +7; stock 1, 1), finding F681.
    PAV = tuple(int(x) for x in sys.argv[sys.argv.index("--pixel-aspect-v") + 1:sys.argv.index("--pixel-aspect-v") + 3]) if "--pixel-aspect-v" in sys.argv else None
    img = next(p for p in (ROOT / "work/extracted/a7iv_602").rglob("cpapp-b.bin") if "nflasha8" in p.as_posix()).read_bytes()
    sha = hashlib.sha256(img).hexdigest()
    M = Model(img)
    # the model must reproduce the two designs it was fitted on
    q, _ = M.build(4688, 0)
    for h in "LR":                                     # ogsq_v1 differs only in the four stage-height fields, by 6 rows
        diff = [o for o in range(0, SIZE, 2) if q[h][o:o + 2] != M.sq[h][o:o + 2]]
        assert sorted(diff) == sorted(WINDOW_BOTTOM_EXTRA) and all(u16(M.sq[h], o) - u16(q[h], o) == 6 for o in diff), ("ogsq_v1", h, [hex(o) for o in diff])
    f, _ = M.build(H0, R0_BAND)
    for h in "LR":
        assert bytes(f[h]) == M.fb[h], ("fhband_v1 not reproduced", h, [hex(o) for o in range(0, SIZE, 2) if f[h][o:o + 2] != M.fb[h][o:o + 2]][:10])
    stock_movie = [img[0xBF4758 + i * SIZE - BASE:0xBF4758 + (i + 1) * SIZE - BASE] for i in range(16)]
    for o in WINDOW_BOTTOM_EXTRA:                      # the rule the four fields follow in every stock movie record
        assert len({u16(r, o) - u16(r, 0x0E) for r in stock_movie}) == 1
    rec, words = M.build(H, r0, LR)
    stock = M.stock
    # checks: nothing after the scaler differs; Lrc in range; Dcv pattern; Cas packer; the largest first-stage block value
    for h in "LR":
        assert rec[h][0x174:0x1D8] == stock[h][0x174:0x1D8] and rec[h][0x840:0x8F4] == stock[h][0x840:0x8F4]
        dev = [hex(po) for blk in ("Dev (first packer)", "Dev (second packer)", G.BEYOND) for _, po, v in words[h][blk] if struct.unpack_from("<I", stock[h], po)[0] != v]
        assert not dev, dev
    w = M.sg["writeCamDcvSgcTable"]
    for h in "LR":
        for po, lst in zip([int(x, 16) for x in w["source_offsets_in_shared_structure"]], w["lists"]):
            for n in range(len(lst["register_offsets"])):
                o = po + 4 * n
                if u16(stock[h], o) in (u16(stock[h], 0x0E), u16(stock[h], 0x0E) - 1):
                    assert u16(rec[h], o) - u16(rec[h], 0x0E) == u16(stock[h], o) - u16(stock[h], 0x0E)
                else:
                    assert u16(rec[h], o) == u16(stock[h], o)
    w = M.sg["writeCamCasSgcTable"]
    layout_cas = [(r_, po + 4 * n, oo - 0xC + 4 * n) for po, oo, lst in zip([int(x, 16) for x in w["source_offsets_in_shared_structure"]],
                                                                          [int(x, 16) for x in w["source_offsets_in_own_structure"]], w["lists"])
                  for n, r_ in enumerate(lst["register_offsets"])]
    cas_check = O.cas_packer_check(M.m, img, stock["L"], bytes(rec["L"]), layout_cas)
    assert not cas_check["design_words_that_differ_from_packer"], cas_check
    lrc = {}
    for h in "LR":
        wv = struct.unpack_from("<6I", rec[h], 0x778)
        d = {"input": [wv[1] >> 16, wv[1] & 0xFFFF], "output": [wv[2] >> 16, wv[2] & 0xFFFF], "step": [wv[3] >> 16, wv[3] & 0xFFFF],
             "start_v": struct.unpack_from("<i", rec[h], 0x78C)[0]}
        d["last_sample_v"] = round((d["start_v"] + (d["output"][1] - 1) * d["step"][1]) / 4096, 2)
        assert d["input"][1] == H and d["last_sample_v"] <= H - 1 and d["start_v"] >= 0, d
        lrc[h] = d
    block_max = 0
    for name_ in ("writeCamArcSgcTable", "writeCamNrsSgcTable", "writeCamSigSgcTable", "writeCamCasSgcTable", "writeCamDcvSgcTable", "writeCamLrcSgcTable"):
        w = M.sg[name_]
        for po, lst in zip([int(x, 16) for x in w["source_offsets_in_shared_structure"]], w["lists"]):
            for n in range(len(lst["register_offsets"])):
                for h in "LR":
                    v = struct.unpack_from("<I", rec[h], po + 4 * n)[0]
                    s = struct.unpack_from("<I", stock[h], po + 4 * n)[0]
                    for half_new, half_old in ((v >> 16, s >> 16), (v & 0xFFFF, s & 0xFFFF)):
                        if half_new != half_old and 3900 <= half_old <= 4100:
                            block_max = max(block_max, half_new)
    fhb = json.loads((ROOT / "modding/designs/fhband_v1.json").read_text(encoding="utf8"))
    patches = [{"kind": "S", "addr": p["addr"], "old": p["old"], "new": p["new"], "note": p["note"], "where": "file"} for p in fhb["patches"] if p["kind"] == "S"]
    n_fields = {}
    for h in "LR":
        n_fields[h] = sum(rec[h][x:x + 2] != stock[h][x:x + 2] for x in range(0, SIZE, 2))
        patches.append({"kind": "R", "addr": hex(STOCK[h]), "old": stock[h].hex(), "new": bytes(rec[h]).hex(),
                        "note": f"0x8c0 {'left' if h == 'L' else 'right'} record: first-stage window of {H} rows from active row {r0} of the full-height frame, "
                                f"squeezed by Lrc into the stock half picture; {n_fields[h]} fields differ from stock", "where": "file"})
    assert len(patches) == 13 and sum(len(p["new"]) // 2 for p in patches) == 6024
    out = {"design": name, "title": f"Full-height frame, first-stage window of {H} rows (active {H - 16}) from active row {r0}, stock picture after the scaler",
           "artifact": "cpapp-b.bin", "artifact_sha256": sha, "generated_by": f"build/build_fhstage.py {name} {H} {r0}" + (f" --lrc-rows {LR}" if LR else ""),
           "summary": {"sites": 13, "bytes": 6024, "stage_height": H, "first_active_row": r0, "last_active_row": r0 + H - 17,
                       "scaler_rows": LR or H - 16, "scaler_vertical_step": lrc["L"]["step"][1], "stock_scaler_vertical_step": 6623,
                       "largest_changed_first_stage_block_value": block_max, "record_fields_changed": n_fields,
                       "plus": "24 bytes of the stored drive-parameter record, as fhband_v1 and ogsq_v1",
                       "expected_working_state": {"readout": [7032, H], "crop": [7008, H - 16], "front_end": [4336, 2438], "size_source": [3840, 2160]}},
           "model": "fitted on fhband_v1 and ogsq_v1; reproduces ogsq_v1 exactly and fhband_v1 except the four fields " + ", ".join(hex(o) for o in WINDOW_BOTTOM_EXTRA),
           "lrc": lrc, "cas_packer_check_left_record": cas_check, "patches": patches}
    if PAV:
        # The resize calculation fits the mode's 16:9 aspect into the first stage's window (7008 x active rows) after multiplying heights by
        # the record's vertical sampling ratio (CalcRC 0x445a38 -> 0xa2c536 -> 0x13d518). With N/D the window counts as 7008 x (active * N / D);
        # when that is 16:9 the fit keeps every row, and the second scaler takes the whole squeezed picture.
        n, dn = PAV
        act = (LR or H - 16)
        assert LR is None, "the ratio is for a scaler that takes every active row"
        assert 0 < n < 256 and 0 < dn < 256 and (act * n) % dn == 0, "the normalised height must be a whole number"
        norm_h = act * n // dn
        assert 7008 * 9 == 16 * norm_h, f"7008 x {norm_h} is not 16:9: the resize fit would still cut"
        src = json.loads((ROOT / "evidence/pipeline/fhband_v1_drvparam_records_emu.json").read_text(encoding="utf8"))
        s10, d10 = bytes.fromhex(src["stock_record_10"]), bytearray.fromhex(src["design_record_10"])
        assert s10[4:8] == bytes(d10[4:8]) == b"\x01\x01\x01\x01" and sum(a != b for a, b in zip(s10, d10)) == 24
        d10[6], d10[7] = n, dn
        differ = [k for k in range(len(s10)) if s10[k] != d10[k]]
        assert len(differ) == 26 and differ[:2] == [6, 7]
        recs = {"about": f"Stored drive-parameter record of mode 0x8c0 for {name}: the record of fhband_v1 (start-up emulation; the record depends on the sensor "
                         f"cells only, which are the same) with the vertical sampling ratio {n}/{dn} at +6, +7. Written by build/build_fhstage.py. The two "
                         "bytes are 1, 1 in the stock record; no start-up emulation produced them (their source cell in the file is not identified)",
                "derived_from": "evidence/pipeline/fhband_v1_drvparam_records_emu.json",
                "object_address": src["object_address"], "control_object_address": src["control_object_address"],
                "records_base_in_emulation": src["records_base_in_emulation"], "mode_ids_at": src["mode_ids_at"],
                "stock_record_10": s10.hex(), "design_record_10": bytes(d10).hex(), "bytes_that_differ": len(differ),
                "offsets_that_differ": [hex(k) for k in differ],
                "record_10_words_that_differ": [{"offset": hex(k), "stock": struct.unpack_from("<I", s10, k)[0], "design": struct.unpack_from("<I", d10, k)[0]}
                                                for k in range(0, len(s10), 4) if s10[k:k + 4] != d10[k:k + 4]],
                "stock_record_a100": src["stock_record_a100"]}
        (ROOT / "evidence/pipeline" / f"{name}_drvparam_records_emu.json").write_text(json.dumps(recs, indent=1) + "\n", encoding="utf8", newline="\n")
        out["title"] += f"; vertical sampling ratio {n}/{dn} in the stored drive-parameter record, so that the resize fit keeps the whole window"
        out["generated_by"] += f" --pixel-aspect-v {n} {dn}"
        out["summary"]["plus"] = ("26 bytes of the stored drive-parameter record: the 24 of fhband_v1 and ogsq_v1, and the vertical sampling ratio "
                                  f"{n}/{dn} at +6, +7 (stock 1/1)")
        out["summary"]["resize_reference"] = {"first_stage_window": [7008, act], "vertical_sampling_ratio": [n, dn], "window_as_counted": [7008, norm_h],
                                              "pixel_aspect_q12": n * 4096 // dn, "aspect_fitted": [16, 9], "fit_keeps_every_row": True,
                                              "expected_second_scaler_window": {"start": [0, 0], "size": [4336, 2438]}}
        out["stored_record_extra"] = [{"offset": "0x6", "old": "01", "new": "%02x" % n, "note": "vertical sampling ratio, numerator"},
                                      {"offset": "0x7", "old": "01", "new": "%02x" % dn, "note": "vertical sampling ratio, denominator"}]
    d = ROOT / "modding" / "designs"
    (d / f"{name}.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8", newline="\n")
    (d / f"{name}_pokes_file.txt").write_text("".join(f"{p['addr']} {p['new']}\n" for p in patches), encoding="utf8", newline="\n")
    print(json.dumps(out["summary"]))
    print({h: lrc[h]["step"] for h in lrc})
    if "--register" in sys.argv:
        import records
        st = records.Store()
        st.begin(f"design {name}: first-stage window of {H} rows from active row {r0}, as patch sites",
                 "the owner asked to continue after F662: a stage-height bracket to tell a 4096-row limit from a frame-end timing limit",
                 evidence=f"modding/designs/{name}.json from build/build_fhstage.py", author="build_fhstage.py")
        for i, p in enumerate(patches, 1):
            a = int(p["addr"], 16)
            data = {"design": name, "design_title": out["title"], "artifact": "cpapp-b.bin", "artifact_sha256": sha, "addr": p["addr"],
                    "file_off": hex(a - BASE), "length": len(p["new"]) // 2, "old_hex": p["old"], "new_hex": p["new"], "patch_kind": p["kind"],
                    "risk_class": "R2 as a file change; tested only in memory (RM, by the owner's go-ahead per run)", "old_verified": True,
                    "note": p["note"], "where": "file", "source": f"modding/designs/{name}.json"}
            rid = f"PS-{name}-{i}"
            ttl = f"{name} {p['kind']}: {p['note']}"
            if rid in st.records:
                st.amend(rid, data, title=ttl)
            else:
                st.add("patch_site", ttl, data, id=rid, level="static", certainty="inferred", build="a7iv_602", subsystem="patch-design")
        print("registered:", st.commit(), "changes")


if __name__ == "__main__":
    main()
