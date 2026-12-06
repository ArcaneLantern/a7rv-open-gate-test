# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""A7R V 4.00: run the resize set-up 0x4b5830 alone and show the sizes it hands on (A7R V port, 2026-11-29).

  C:\\Python313\\python.exe -B build\\emu_rcinput_a7r5.py [--save] [--designs NAME,NAME]

build/emu_rcinput_a1.py with this build's addresses. The A7R V's resize set-up is the FX30's 0x480970 (match_seed 210 votes over 1,100
bytes; the A7 IV's 0x4455a4 gives 67; diff_consts 337 of 381 aligned) at 0x4b5830: the request's size class is read at [r6 + 0x7c] as on the FX30 (A7 IV / A1 +0x74), the
tbh at 0x4b58f6. One caller, 0x4ba8ae: r0 = the object 0x165d758, r1 = the context 0x164eef0 + 0x1974 = the view 0x1650864 (movw/movt at
0x4ba862/0x4ba86e and 0x4ba89e/0x4ba8a6; movw r0, #0x1974; adds r1, r5, r0).

NO OVERRIDE STEP (so no fehold design), as on the A1 and the A7 IV: the set-up's calls are 0x4a2fd4, the sensor-object getter 0x95cacc with
0x95cc0c / 0x95cb0e (a block run only when context byte +0xc64 bits 0-1 are set), the log print 0xb0de92 and the three record readers
0x740c62 / 0x740f26 / 0x741042; build/build_ram_words_a7r5.py --fehold asserts that and that the image has no 'rsb #0x10000 + two udiv'
sequence (FX2 0xbd3a62, A1 II 0xbceefc).

What this form has instead (0x4b5b1c..0x4b5be0, the A1's 0x43db62.. instruction for instruction): WHEN REQUEST +0x1c IS NOT 0 the OUTPUT
size (view +0x48/+0x4a, from the movie size table) is limited to the records' first-scaler size (view +0x3c/+0x3e): width = min(output,
first-scaler width) & 0xffe0, height = min(output, first-scaler height) (request +0x18 set). With +0x1c = 0 the limit is skipped
(0x4b5b20 beq 0x4b5be4). On the A7 IV, A7S III, FX3 and FX30, which have this same form, 3840 x 2560 over a 2,438- or 2,392-row first-scaler
picture records as a true 3840x2560 file: their 4K movie request does not take the limit.

With the lead's sensor designs (run when their files are in modding/designs): ogsq_a7r5_v1 keeps the records' first-scaler size at
4336 x 2438 over a 4800 x 3188 stage (the squeeze), ogh2560_a7r5_v1 makes it 4336 x 2560 and is immune to the limit.

What is run: the function itself on the A7R V's image, RAM zero but for the movie size table (build/emu_size_table.py a7r5_400) and the
request block (P = context + 0x20 because context +0x7a0 is set; drive mode at +0; +0x14 = 1 (else the view is marked idle); size class 3
at +0x7c; +0x1c = 0 (the movie request) or 3 with +0x18 = 1 (the limited kind)). Sizes only: nothing reaches hardware.
"""
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn import arm_const as A

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import emu_size_table  # noqa: E402
import locate_file  # noqa: E402

BUILD, B = "a7r5_400", 0x108000
IMG = locate_file.locate(BUILD, "cpapp-b.bin").read_bytes()
SETUP, RECORD_SIZE, PRINT = 0x4B5830, 0x740C62, 0xB0DE92
OBJECT, CONTEXT, VIEW_OFF = 0x165D758, 0x164EEF0, 0x1974      # what the caller 0x4ba8ae passes
H = 0x30000000                                      # harness block, outside the firmware's RAM
OBJ, OBJ2, CTX, VIEW, OUT, STACK, RET = H, H + 0x1000, H + 0x10000, H + 0x20000, H + 0x21000, H + 0x80000, H + 0x90000
DES = ROOT / "modding/designs"
OUTSZ = "outsz2560_a7r5_v1"
SENSOR = ("ogsq_a7r5_v1", "ogh2560_a7r5_v1")       # the sensor-side designs of the A7R V kit (the lead's; run when their files exist)
MODES = (0x8C0, 0x880)                              # the two full-frame 4K drive modes (one record pair, 0xd15650 / 0xd16208)


def design_writes(name):
    d = json.loads((DES / f"{name}.json").read_text(encoding="utf8"))
    assert d["build"] == BUILD, name
    if d.get("kind") == "ram_words":
        return [(int(s["ram_address"], 16), bytes.fromhex(s["old"]), bytes.fromhex(s["new"])) for s in d["sites"]]
    return [(int(p["addr"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"])) for p in d["patches"]]


def machine(designs):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x2700000)
    uc.mem_map(H, 0x100000)
    uc.mem_write(B, IMG)
    t, rows, _ = emu_size_table.table(BUILD)
    assert t == 0x1915B80 and rows[7] == (3840, 2160, 0x2D9), (hex(t), rows)
    uc.mem_write(t, b"".join(struct.pack("<HHI", *r) for r in rows))
    for name in designs:
        for addr, old, new in design_writes(name):
            if old and any(old) and len(old) == len(new):       # stored-record sites (run-time RAM, zero here) are not checked against the image
                got = bytes(uc.mem_read(addr, len(old)))
                assert got == old or not any(got), (name, hex(addr))
            uc.mem_write(addr, new)
    calls = {"print": 0}

    def hook(uc_, address, size, _):
        calls["print"] += 1
        uc_.reg_write(A.UC_ARM_REG_PC, uc_.reg_read(A.UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, hook, begin=PRINT, end=PRINT)
    return uc, calls


def call(uc, addr, r0, r1=0, r2=0, r3=0, stack=()):
    sp = STACK - 0x100
    uc.mem_write(sp, b"".join(struct.pack("<I", x) for x in stack))
    for reg, v in ((A.UC_ARM_REG_R0, r0), (A.UC_ARM_REG_R1, r1), (A.UC_ARM_REG_R2, r2), (A.UC_ARM_REG_R3, r3),
                   (A.UC_ARM_REG_SP, sp), (A.UC_ARM_REG_LR, RET | 1)):
        uc.reg_write(reg, v)
    uc.emu_start(addr | 1, RET, count=400000)
    assert uc.reg_read(A.UC_ARM_REG_PC) == RET, hex(uc.reg_read(A.UC_ARM_REG_PC))


def run(designs, kind=0, mode=0x8C0):
    uc, calls = machine(designs)
    p = CTX + 0x20
    uc.mem_write(OBJ + 0xC, struct.pack("<I", CTX))
    uc.mem_write(OBJ + 0x34, struct.pack("<I", OBJ2))
    uc.mem_write(CTX + 0x7A0, struct.pack("<I", 1))   # P = context + 0x20, view +1 = 0
    for off, v in ((0x00, mode),       # drive mode (view +0x4c)
                   (0x14, 1),          # with +0 != 1: the view is live (view +0 = 1)
                   (0x18, 1),          # read only when +0x1c != 0: the limit takes the first-scaler size as it is
                   (0x1C, kind),       # 0 = no limit; 1, 2 = the stills live view sizes; other = the output limited to the first-scaler size
                   (0x7C, 3)):         # size class 3: base + 0x88 = 0x1915bb8
        uc.mem_write(p + off, struct.pack("<I", v))
    call(uc, SETUP, OBJ, VIEW)
    view = bytes(uc.mem_read(VIEW, 0x54))
    call(uc, RECORD_SIZE, mode, 0, 0, 0, stack=(OUT, OUT + 8, OUT + 16))
    rec = struct.unpack("<HH", uc.mem_read(OUT, 4))
    u = lambda o: struct.unpack_from("<HH", view, o)
    return {"designs": list(designs), "request_kind_0x1c": kind, "mode": hex(mode), "view": view.hex(), "flags_0_2_5": [view[0], view[2], view[5]],
            "first_stage": list(u(0x14)), "first_stage_block_0x14": list(struct.unpack_from("<10H", view, 0x14)),
            "block_0x28": list(struct.unpack_from("<10H", view, 0x28)),
            "first_scaler_in_view": list(u(0x3C)), "view_0x40": list(u(0x40)), "view_0x44": list(u(0x44)),
            "first_scaler_by_records": list(rec), "output": list(u(0x48)), "view_mode": hex(struct.unpack_from("<I", view, 0x4C)[0]),
            "log_prints": calls["print"], "sizes_agree": list(u(0x3C)) == list(rec)}


def main():
    extra = [n for n in SENSOR if (DES / f"{n}.json").exists()]
    if "--designs" in sys.argv:
        extra += [n for n in sys.argv[sys.argv.index("--designs") + 1].split(",") if n and n not in extra]
    assert (DES / f"{OUTSZ}.json").exists(), "run build/build_ram_words_a7r5.py first"
    m, lim = "movie request (+0x1c = 0)", "limited kind (+0x1c = 3)"
    cases = {}
    for kind, k in ((0, m), (3, lim)):
        cases[f"stock, {k}"] = ((), kind, 0x8C0)
        cases[f"outsz, {k}"] = ((OUTSZ,), kind, 0x8C0)
        for n in extra:
            cases[f"{n}, {k}"] = ((n,), kind, 0x8C0)
            cases[f"{n} + outsz, {k}"] = ((n, OUTSZ), kind, 0x8C0)
    cases["stock, movie request, mode 0x880"] = ((), 0, 0x880)
    cases["outsz, movie request, mode 0x880"] = ((OUTSZ,), 0, 0x880)
    cases["stock, movie request, mode 0x8c1 (Super 35 4K)"] = ((), 0, 0x8C1)
    res = {k: run(*v) for k, v in cases.items()}
    for k, r in res.items():
        print("%-52s first scaler %dx%d (records %dx%d, %s); output %dx%d; stage %dx%d; flags %s; prints %d"
              % (k, *r["first_scaler_in_view"], *r["first_scaler_by_records"], "agree" if r["sizes_agree"] else "DIFFER", *r["output"], *r["first_stage"],
                 r["flags_0_2_5"], r["log_prints"]))
    checks = []

    def check(name, ok):
        checks.append((name, bool(ok)))
        print("  %s  %s" % ("PASS" if ok else "FAIL", name))
    check("stock, modes 0x8c0 and 0x880: first scaler 4336x2438 in the view and by the records, output 3840x2160",
          all(res[k]["first_scaler_in_view"] == [4336, 2438] and res[k]["sizes_agree"] and res[k]["output"] == [3840, 2160]
              for k in (f"stock, {m}", "stock, movie request, mode 0x880")))
    check("the view's first-scaler size is the records' in every case (nothing on the A7R V overrides it)", all(r["sizes_agree"] for r in res.values()))
    check("outsz2560_a7r5_v1 alone, movie request: output 3840x2560, first scaler 4336x2438 unchanged (both modes)",
          all(res[k]["output"] == [3840, 2560] and res[k]["first_scaler_in_view"] == [4336, 2438] for k in (f"outsz, {m}", "outsz, movie request, mode 0x880")))
    check("limited kind, stock: output 3840x2160 kept (the first-scaler picture is larger)", res[f"stock, {lim}"]["output"] == [3840, 2160])
    check("limited kind, outsz alone: the output height is cut to the first scaler's 2438 rows", res[f"outsz, {lim}"]["output"] == [3840, 2438])
    if "ogsq_a7r5_v1" in extra:
        r = res[f"ogsq_a7r5_v1 + outsz, {m}"]
        check("ogsq_a7r5_v1 + outsz, movie request: stage 4800x3188, records still give 4336x2438 (the squeeze), output 3840x2560",
              r["first_stage"] == [4800, 3188] and r["first_scaler_in_view"] == [4336, 2438] and r["output"] == [3840, 2560])
        check("ogsq_a7r5_v1 + outsz, limited kind: output cut to 3840x2438", res[f"ogsq_a7r5_v1 + outsz, {lim}"]["output"] == [3840, 2438])
    if "ogh2560_a7r5_v1" in extra:
        check("ogh2560_a7r5_v1 + outsz: stage 4800x3188, records give 4336x2560 and the output stays 3840x2560 in both request kinds",
              all(res[f"ogh2560_a7r5_v1 + outsz, {k}"]["first_stage"] == [4800, 3188] and res[f"ogh2560_a7r5_v1 + outsz, {k}"]["first_scaler_in_view"] == [4336, 2560]
                  and res[f"ogh2560_a7r5_v1 + outsz, {k}"]["output"] == [3840, 2560] for k in (m, lim)))
    check("the view's drive mode word (+0x4c) is the request's", res[f"stock, {m}"]["view_mode"] == "0x8c0" and res["stock, movie request, mode 0x880"]["view_mode"] == "0x880")
    check("no case reaches a log print", all(r["log_prints"] == 0 for r in res.values()))
    verdict = {"override_step_exists": False, "fehold_design": "none (no such code on the A7R V)", "sensor_designs_run": extra,
               "stock_first_stage_in_view": res[f"stock, {m}"]["first_stage"], "stock_first_scaler": res[f"stock, {m}"]["first_scaler_in_view"],
               "movie_request_output_with_outsz": res[f"outsz, {m}"]["output"],
               "limited_kind_output_with_outsz_over_a_2438_row_first_scaler": res[f"outsz, {lim}"]["output"],
               "meaning": "the first-scaler size the second scaler is told is always the records'; the squeeze design cannot be overridden. The only size the "
                          "set-up can change is the OUTPUT, and only for requests whose +0x1c is not 0 (not the 4K movie request on the A7 IV, A7S III, FX3 "
                          "and FX30, where the same code records 3840x2560 over a 2,438- or 2,392-row first-scaler picture)"}
    print("verdict:", json.dumps(verdict))
    ok = all(v for _, v in checks)
    print("%d of %d checks pass" % (sum(v for _, v in checks), len(checks)))
    if "--save" in sys.argv:
        out = {"about": "A7R V 4.00, 0x4b5830 (resize set-up, the FX30's 0x480970 form) run alone: the first-scaler size and the output size the view hands "
                        "on, against the size the mode's records give (build/emu_rcinput_a7r5.py). Sizes only; nothing here reaches hardware.",
               "addresses": {"resize_setup": hex(SETUP), "caller": "0x4ba8ae", "object_r0": hex(OBJECT), "context": hex(CONTEXT),
                             "view": hex(CONTEXT + VIEW_OFF), "view_first_stage_block": hex(CONTEXT + VIEW_OFF + 0x14),
                             "view_first_scaler_size": hex(CONTEXT + VIEW_OFF + 0x3C),
                             "view_output_size": hex(CONTEXT + VIEW_OFF + 0x48), "view_drive_mode": hex(CONTEXT + VIEW_OFF + 0x4C),
                             "record_size_reader": hex(RECORD_SIZE), "log_print": hex(PRINT)},
               "verdict": verdict, "cases": res, "checks": [{"check": n, "pass": v} for n, v in checks]}
        (ROOT / "evidence/a7r5").mkdir(parents=True, exist_ok=True)
        (ROOT / "evidence/a7r5/rcinput_emu_a7r5.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8", newline="\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
