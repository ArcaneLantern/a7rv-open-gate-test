# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""A7R V 4.00 port (2026-11-29): build/emu_rc_fit.py's resize calculation run on the A7R V's own code.

  C:\\Python313\\python.exe -B build\\emu_rc_fit_a7r5.py [--trace]     -> evidence/a7r5/rc_fit_a7r5_emu.json

build/emu_rc_fit_a6700.py with this build's addresses. The A7R V's resize calculation is the FX30's (and so the A7 IV's): the entry
0xb07a26 equals the FX30's 0xa8c274 over 200 bytes and the A7 IV's 0xa2cabc over 96 (match_thumb, one exact hit each), the core is
0xb074a0 (= A7 IV 0xa2c536, match_thumb exact; the entry's bl), the target calculation 0x13e4c8 (= A7 IV 0x13d518, match_thumb exact).
Its working structure is 0x1660878 (FX30 0x12ddef8, A7 IV 0x11e1510; diff_consts on the core), its module settings 0x192c07c.. (FX30
0x1573a30.., A7 IV 0x1452488..: the same code sites build it, each 0xfb0 above the A7 IV's).

Run with the same assumed settings as the A7 IV, FX30 and A6700 runs (they reproduce the A7 IV camera's result blocks in all three camera
cases) and the A7 IV's input block with this mode's reference window. The A7R V's full-frame 4K (drive modes 0x8c0 / 0x880) is a 2x2
read-out: reference window 4752 x 2672 (stock) or 4752 x 3168 (open gate), front end 4336 x 2438 (the A7 IV's, so the A7 IV's block fits
as it is), and the stock stored drive-parameter record has +4..+7 = 02 01 02 01 (horizontal 2/1, vertical 2/1; the A7 IV's are 1/1, 1/1).
As on the FX30 the path makes a hardware-command call through the message buffer (get 0x53c220 = FX30 0x5077e4): the buffer get is handed
a scratch buffer. Everything else is the firmware's own code, run as it is (a call that left the image's code would return 0 and be
counted; --trace lists them).
No A7R V camera block exists to compare with; the A7 IV's code is run on the like cases for comparison.

What it answers: which pair at the stored record's +6/+7 (vertical sampling ratio), over +4/+5 = 2/1, makes the second scaler take every
row of the 4336 x 2438 front end when the true picture is 3,168 rows squeezed into it by the first scaler.
  - (27, 16)   = 2 x 27/32  (the A7 IV / A1 value: 3168 x 27/32 = 2673, 16:9 of 4752)
  - (167, 99)  = 2 x 167/198 (3168 x 167/198 = 2672, the stock row count)
Pass: stock takes every row of the front end; open gate with the stock bytes takes a 16:9 cut of the rows; each candidate takes all 2,438 rows from
row 0 (the columns left out at each side are reported: the stock mode itself leaves 0.89).
"""
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn import arm_const as A

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import locate_file  # noqa: E402
import emu_rc_fit as AIV  # noqa: E402

IMG = locate_file.locate("a7r5_400", "cpapp-b.bin").read_bytes()
BASE = 0x108000
MAP_LO, MAP_HI = 0x100000, 0x2800000
STACK_TOP, INP, PRM, OUTB, AUX, RET, SCRATCH = 0x2700000, 0x2710000, 0x2710100, 0x2710200, 0x2710400, 0x2720000, 0x2730000
ENTRY, WORK = 0xB07A26, 0x1660878
MSG_GET = 0x53C220
OWN = ((0x108000, BASE + len(IMG)),)           # code the run may execute: the image's own
STUB = set()
SHIFT = 0x192C07C - 0x1452488
SETTINGS = {a + SHIFT: b for a, b in AIV.SETTINGS.items()}
WIDTH, STOCK_ROWS, OG_ROWS = 4752, 2672, 3168
STOCK_PA = (2, 1, 2, 1)                         # stored record +4..+7 of 0x8c0 (build/emu_drvparam.py a7r5_400)


def run(ref, pa=STOCK_PA, width=WIDTH, trace=None, front=None, out=None):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    try:
        uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A15)
    except Exception:
        pass
    uc.mem_map(MAP_LO, MAP_HI - MAP_LO)
    uc.mem_write(BASE, IMG)
    uc.reg_write(A.UC_ARM_REG_C1_C0_2, uc.reg_read(A.UC_ARM_REG_C1_C0_2) | (0xF << 20))
    uc.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
    for a, b in SETTINGS.items():
        uc.mem_write(a, b)
    w = list(AIV.INPUT_4K)
    w[13], w[14] = width, ref
    if front:                                        # another first-scaler picture and output size: words 5..12 of the input block are
        # {front end w, h, output w, h, left half w, h, right half w, h} (4336, 2438, 3840, 2160, 2176, 2438, 2160, 2438 in the 4K request)
        w[5], w[6], w[7], w[8] = front[0], front[1], out[0], out[1]
        w[10], w[12] = front[1], front[1]
    w[1], w[2], w[3], w[4] = pa[1], pa[3], pa[0], pa[2]
    uc.mem_write(INP, struct.pack("<20I", *w))
    uc.mem_write(PRM, AIV.PARAM_4K + bytes(0xBC - len(AIV.PARAM_4K)))
    uc.mem_write(OUTB, b"\0" * 0x200)
    log = {"unmapped": [], "stubbed": {}}
    state = {"last": ENTRY}

    def on_code(u, addr, size, _):
        if addr == RET:
            u.emu_stop()
            return
        if addr == MSG_GET:                              # message-buffer get: hand out a scratch buffer
            u.mem_write(u.reg_read(A.UC_ARM_REG_R1), struct.pack("<I", SCRATCH))
            log["stubbed"][hex(addr)] = log["stubbed"].get(hex(addr), 0) + 1
            u.reg_write(A.UC_ARM_REG_R0, 0)
            u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))
            return
        if addr in STUB or not any(lo <= addr < hi for lo, hi in OWN):   # a stubbed call: returns 0
            log["stubbed"][hex(addr)] = log["stubbed"].get(hex(addr), 0) + 1
            if trace is not None:
                trace.append((hex(state["last"]), hex(addr)))
            u.reg_write(A.UC_ARM_REG_R0, 0)
            u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))
            return
        state["last"] = addr

    def on_unmapped(u, access, addr, size, value, _):
        log["unmapped"].append(hex(addr))
        return False

    uc.hook_add(UC_HOOK_CODE, on_code)
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, on_unmapped)
    for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), (INP, PRM, OUTB, AUX)):
        uc.reg_write(r, v)
    uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP - 0x800)
    uc.reg_write(A.UC_ARM_REG_LR, RET | 1)
    err = None
    try:
        uc.emu_start(ENTRY | 1, RET, count=20_000_000)
    except UcError as e:
        err = f"{e} pc={uc.reg_read(A.UC_ARM_REG_PC):#x}"
    outb = bytes(uc.mem_read(OUTB, 0x40))
    ws = bytes(uc.mem_read(WORK, 0xDC))
    r = struct.unpack_from("<10H", outb)
    return {"words": list(r), "start": [round(r[2] + r[6] / 4096, 4), round(r[3] + r[7] / 4096, 4)],
            "size": [round(r[4] + r[8] / 4096, 4), round(r[5] + r[9] / 4096, 4)],
            "pixel_aspect_q12": struct.unpack_from("<i", ws, 0x48)[0], "input_words": w, "error": err, "unmapped": log["unmapped"][:4],
            "calls_out_stubbed": log["stubbed"]}


# (name, reference rows, record bytes +4..+7, the like A7 IV case (rows, bytes) or None, expected, front end, output)
CASES = (("stock 4752x2672, record bytes 2/1 2/1 (stock)", STOCK_ROWS, STOCK_PA, (3942, (1, 1, 1, 1)), "whole", None, None),
         ("stock 4752x2672, bytes 1/1 1/1 (for reference: the A7 IV's stock bytes)", STOCK_ROWS, (1, 1, 1, 1), (3942, (1, 1, 1, 1)), "whole", None, None),
         ("open gate 4752x3168, stock bytes 2/1 2/1", OG_ROWS, STOCK_PA, (4672, (1, 1, 1, 1)), "cut", None, None),
         ("open gate 4752x3168, 2/1 27/16 (= 27/32, the A7 IV / A1 value)", OG_ROWS, (2, 1, 27, 16), (4672, (1, 1, 27, 32)), "whole", None, None),
         ("open gate 4752x3168, 2/1 167/99 (= 167/198)", OG_ROWS, (2, 1, 167, 99), None, "whole", None, None),
         ("open gate 4752x3168, 1/1 27/32 (the A7 IV's bytes as they are)", OG_ROWS, (1, 1, 27, 32), (4672, (1, 1, 27, 32)), "whole", None, None),
         ("open gate 4752x3168, 1/1 167/198", OG_ROWS, (1, 1, 167, 198), None, "whole", None, None),
         ("real rows: front end 4336x2560, output 3840x2560, stock bytes 2/1 2/1", OG_ROWS, STOCK_PA, None, "info", (4336, 2560), (3840, 2560)),
         ("real rows: front end 4336x2560, output 3840x2560, 2/1 27/16", OG_ROWS, (2, 1, 27, 16), None, "info", (4336, 2560), (3840, 2560)),
         ("real rows: front end 4336x2560, output 3840x2560, 2/1 167/99", OG_ROWS, (2, 1, 167, 99), None, "info", (4336, 2560), (3840, 2560)))


def main():
    trace = [] if "--trace" in sys.argv else None
    res = {"about": __doc__, "assumed_settings": {hex(a): b.hex() for a, b in SETTINGS.items()}, "cases": {}}
    ok = True
    for name, ref, pa, a7iv, want, front, out in CASES:
        e = run(ref, pa, WIDTH, trace, front, out)
        entry = {"record_bytes_4_7": list(pa), "reference_window": [WIDTH, ref], "a7r5": e, "expected": want}
        cmp_ = ""
        if a7iv:
            a = AIV.run(a7iv[0], a7iv[1])
            entry["a7iv_like_case_7008_wide"] = {"rows": a7iv[0], "bytes": list(a7iv[1]), **{k: a[k] for k in ("start", "size", "pixel_aspect_q12")}}
            cmp_ = f" | A7 IV {a['size']} from {a['start']} (aspect {a['pixel_aspect_q12']})"
        rows = front[1] if front else 2438
        # "every row": the height taken is the front end's to a hundredth of a row, from row 0. The width is reported beside it: the stock mode
        # itself leaves 0.89 px at each side (the 4336 x 2438 front end is a little wider than 16:9), so the full 4336 is not the stock reference.
        whole = e["error"] is None and e["size"][1] > rows - 0.01 and e["start"][1] < 0.01
        entry["takes_every_row"] = whole
        entry["columns_left_out_each_side"] = e["start"][0]
        entry["rows_left_out_top"] = e["start"][1]
        good = e["error"] is None and (want == "info" or (want == "whole") == whole)
        entry["as_expected"] = good
        ok &= good
        res["cases"][name] = entry
        print(f"{name:72} takes {e['size']} from {e['start']} (pixel aspect {e['pixel_aspect_q12']}) {'every row' if whole else 'ROWS CUT'}"
              f" {'' if good else 'NOT AS EXPECTED'} {e['error'] or ''}{cmp_}")
    if trace is not None:
        print("calls out of the image (from, to):", sorted(set(trace)))
    c = res["cases"]
    pick = lambda k: {"takes_every_row": c[k]["takes_every_row"], "size": c[k]["a7r5"]["size"], "start": c[k]["a7r5"]["start"],
                      "pixel_aspect_q12": c[k]["a7r5"]["pixel_aspect_q12"]}
    res["stock_reference"] = pick("stock 4752x2672, record bytes 2/1 2/1 (stock)")
    res["candidates"] = {"(27, 16)": pick("open gate 4752x3168, 2/1 27/16 (= 27/32, the A7 IV / A1 value)"),
                         "(167, 99)": pick("open gate 4752x3168, 2/1 167/99 (= 167/198)")}
    res["candidates_real_rows_variant"] = {"(27, 16)": pick("real rows: front end 4336x2560, output 3840x2560, 2/1 27/16"),
                                           "(167, 99)": pick("real rows: front end 4336x2560, output 3840x2560, 2/1 167/99")}
    res["reading"] = ("both candidates keep every one of the 2,438 front-end rows; (27, 16) also keeps the width to 0.14 px a side (the window "
                      "4752 x 3168 x 27/32 = 4752 x 2673 is exactly 16:9, pixel aspect exactly 3456/4096), (167, 99) leaves 1.39 px a side "
                      "(167/198 is stored as 3454/4096); the stock mode leaves 0.89 px a side")
    res["all_as_expected"] = ok
    out = ROOT / "evidence/a7r5/rc_fit_a7r5_emu.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf8", newline="\n")
    print("stock:", res["stock_reference"])
    print("candidates (squeeze variant):", res["candidates"])
    print("candidates (real-rows variant):", res["candidates_real_rows_variant"])
    print("all as expected:", ok)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
