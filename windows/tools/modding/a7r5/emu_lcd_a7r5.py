# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Emulate the A7R V 4.00 screen layout pieces, stock and with lcdfill_a7r5_v1 / lcdfill_a7r5_v2 applied, in Unicorn on the A7R V's own
code. (A7R V port, 2026-11-29; made from build/emu_lcd_a6700.py and build/emu_lcd_a1m2.py.)

  C:\\Python313\\python.exe -B build\\emu_lcd_a7r5.py [--save]         (--save writes evidence/a7r5/screen/lcdfill_a7r5_emu.json)

Functions run (cpapp-b.bin 4.00, loaded at 0x108000), each called the way its caller calls it:
  0x6a0440  panel code of an output: (output, accessor) -> 0x1f1784; output 1 reads the rear type byte RAM 0x19e5ba8 (0x686590), output 2
            the viewfinder's 0x19e5cd8 (0x6865a2), through the tables 0x1f1828 and 0xce1b30
  0x1f0e54  fit mode (panel code, picture aspect code)                                    (the A7 IV's 0x1e4b78, byte for byte)
  0x1f107c  picture ratio: (_, w | h << 16, panel code, aspect, [fit, out])               -> out = x, y, w, h   (the A7 IV's 0x1e4da0; the
            layout 0x1f116c calls fit, then this with fit's answer)
  0x128438  frame check of cpActAfWindow, 0x128d60 of cpActAfWindowRemoteSend, 0x1297e8 of cpActTrackingFrame (the A7 IV's three, at the
            A7 IV's addresses). Each runs with its own rectangle getters (0x61831a -> 0x61829e, 0x61a854, 0x62463c -> 0x6245ce, 0x624648)
            and its own small readers; only the three record accessors are stubbed:
              0x628dd6  the live-view record: per output selector s the rectangle (x, y, w, h) at +8s, its source frame (x0, y0, w, h) at
                        +0x28 + 8s, the output size at +0x50 + 2s (w) and +0x5a + 2s (h)
              0x618768  the AF-window widgets' record: +0x244 the panel query (0 -> table row 0, else row 1), +0x270 "accept anything"
              0x6249ca  the tracking widget's record: +4 the panel query, +8 the picture aspect
            The output kind is the model's flag word at +0x1e (0x626d32: bit 1 -> 2 = the second output, table row 2; 8 -> a third kind
            that uses the rear's rows; else the rear output). Picture aspect of the model: +0x1e58 (AF window), +0x4d8 (remote send);
            4 = 16:9 -> column 3 through the map 0xc8b7e0. Grid 640 x 480, tolerance 5.
Panels: 1024 x 682 and 720 x 480 (3:2: the A7R V's rear monitor is 1024 x 682 by its dot count; panel code 1, frame row 1) and
2048 x 1536, 1600 x 1200, 1024 x 768 (4:3: the viewfinder is 2048 x 1536 by its dot count; panel code 0, the second output, frame row 2).
Picture aspect 2 (16:9) is the open-gate live view. Every expected value is asserted. Read-only apart from the evidence file.
"""
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn import arm_const as A

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import locate_file  # noqa: E402

B = 0x108000
IMG = locate_file.locate("a7r5_400", "cpapp-b.bin").read_bytes()
DESIGNS = {n: json.loads((ROOT / "modding/designs" / (n + ".json")).read_text(encoding="utf8")) for n in ("lcdfill_a7r5_v1", "lcdfill_a7r5_v2")}
RET, STK, OBJ = 0x2810000, 0x2700000, 0x2840000
PANEL_WRAP, FIT, RATIO = 0x6A0440, 0x1F0E54, 0x1F107C
CHECKS = {"cpActAfWindow 0x128438": 0x128438, "cpActAfWindowRemoteSend 0x128d60": 0x128D60, "cpActTrackingFrame 0x1297e8": 0x1297E8}
AF, RS, TRK = CHECKS
LV_RECORD, AF_RECORD, TRK_RECORD = 0x628DD6, 0x618768, 0x6249CA
TYPE_REAR, TYPE_EVF = 0x19E5BA8, 0x19E5CD8
FIT_32, CONST = 0x1F0EA8, 0x1F10A0
TABLES = (0xE89794, 0xE8980C, 0xE89884)
REAR = {"3:2 1024x682 (rear monitor)": (1024, 682), "3:2 720x480": (720, 480)}
EVF = {"4:3 2048x1536 (viewfinder)": (2048, 1536), "4:3 1600x1200": (1600, 1200), "4:3 1024x768": (1024, 768)}
ASPECT_169 = 4                                                    # the model's aspect value whose column is 3 (16:9)


class Cp:
    def __init__(self, design=None):
        img = bytearray(IMG)
        if design:
            for s in DESIGNS[design]["sites"]:
                a = int(s["ram_address"], 16)
                assert img[a - B:a - B + 4] == bytes.fromhex(s["old"])
                img[a - B:a - B + 4] = bytes.fromhex(s["new"])
            for g in DESIGNS[design]["guards"]:
                a = int(g["ram_address"], 16)
                assert img[a - B:a - B + len(g["bytes"]) // 2] == bytes.fromhex(g["bytes"])
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        try:
            uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A15)
        except Exception:
            pass
        uc.mem_map(0x100000, 0x2800000)                                  # the image, its RAM, and the harness's stack/objects up to 0x2900000
        uc.mem_write(B, bytes(img))
        uc.reg_write(A.UC_ARM_REG_C1_C0_2, uc.reg_read(A.UC_ARM_REG_C1_C0_2) | (0xF << 20))
        uc.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        self.stubs, self.log = {}, []
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, addr, sz, v, _: self.log.append(f"unmapped {addr:#x} pc={u.reg_read(A.UC_ARM_REG_PC):#x}") or False)

    def stub(self, addr, fn):
        """fn(uc) -> r0; the stubbed function returns to LR at once"""
        if addr not in self.stubs:
            self.uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: self._run_stub(ad), begin=addr, end=addr)
        self.stubs[addr] = fn

    def _run_stub(self, addr):
        u = self.uc
        u.reg_write(A.UC_ARM_REG_R0, self.stubs[addr](u) & 0xFFFFFFFF)
        u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))

    def call(self, fn, regs, stack=()):
        u = self.uc
        sp = STK - 0x800
        for i, v in enumerate(stack):
            u.mem_write(sp + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), tuple(regs) + (0,) * (4 - len(regs))):
            u.reg_write(r, v & 0xFFFFFFFF)
        u.reg_write(A.UC_ARM_REG_SP, sp)
        u.reg_write(A.UC_ARM_REG_LR, RET | 1)
        u.emu_start(fn | 1, RET, count=200000)
        assert not self.log, self.log
        assert u.reg_read(A.UC_ARM_REG_PC) == RET, hex(u.reg_read(A.UC_ARM_REG_PC))
        return u.reg_read(A.UC_ARM_REG_R0)

    def panel_code(self, output, type_byte):
        self.uc.mem_write(TYPE_REAR if output == 1 else TYPE_EVF, bytes([type_byte]))
        return self.call(PANEL_WRAP, (output, 0))

    def fit(self, panel, aspect):
        return self.call(FIT, (panel, aspect))

    def ratio(self, w, h, panel, aspect, fit=None):
        out = OBJ + 0x8000
        self.uc.mem_write(out, bytes(8))
        self.call(RATIO, (0, w | h << 16, panel, aspect), (self.fit(panel, aspect) if fit is None else fit, out))
        return list(struct.unpack("<4H", bytes(self.uc.mem_read(out, 8))))

    def check(self, which, live, out_w, out_h, kind=0, query=1, aspect=ASPECT_169, accept_all=0):
        """One frame check; live = (x, y, w, h) in output pixels; kind = the output-kind flags (0 rear, 2 second output, 8); 1 = drawn"""
        u = self.uc
        m, lvr, afr, trr = OBJ + 0x10000, OBJ + 0x14000, OBJ + 0x15000, OBJ + 0x16000
        u.mem_write(m, bytes(0x7000))
        u.mem_write(m + 0x1E, struct.pack("<H", kind))
        u.mem_write(m + 0x1E58, struct.pack("<I", aspect))                 # cpActAfWindow's model
        if which == RS:
            u.mem_write(m + 0x4D8, struct.pack("<I", aspect))              # cpActAfWindowRemoteSend's model (another class: its own offsets)
        sel = {2: 1, 8: 2}.get(kind, 0) if which != RS else 0
        x, y, w, h = live
        u.mem_write(lvr + 8 * sel, struct.pack("<2h2H", x, y, w, h))
        u.mem_write(lvr + 0x28 + 8 * sel, struct.pack("<2h2H", 0, 0, out_w, out_h))      # the rectangle is given in output pixels
        u.mem_write(lvr + 0x50 + 2 * sel, struct.pack("<H", out_w))
        u.mem_write(lvr + 0x5A + 2 * sel, struct.pack("<H", out_h))
        u.mem_write(afr + 0x244, struct.pack("<I", query))
        u.mem_write(afr + 0x270, struct.pack("<I", accept_all))
        u.mem_write(trr + 4, struct.pack("<2I", query, aspect))
        self.stub(LV_RECORD, lambda uc: lvr)
        self.stub(AF_RECORD, lambda uc: afr)
        self.stub(TRK_RECORD, lambda uc: trr)
        return self.call(CHECKS[which], (m,))


def run():
    st, v1, v2 = Cp(), Cp("lcdfill_a7r5_v1"), Cp("lcdfill_a7r5_v2")
    res = {"build": "a7r5_400", "designs": {n: d["artifact_sha256"] for n, d in DESIGNS.items()}, "cases": []}
    case = lambda **k: res["cases"].append(k)
    # ---- the panel code of the two outputs from their type bytes (stock code; the designs do not touch it)
    rear_codes = {t: st.panel_code(1, t) for t in (1, 2, 3, 4, 7)}
    evf_codes = {t: st.panel_code(2, t) for t in (1, 2, 3)}
    assert rear_codes == {1: 2, 2: 0, 3: 1, 4: 2, 7: 2} and evf_codes == {1: 2, 2: 0, 3: 0}, (rear_codes, evf_codes)
    assert all(cp.panel_code(1, 3) == 1 and cp.panel_code(2, 2) == 0 for cp in (v1, v2))
    case(what="panel code from the type byte (0x6a0440 -> 0x1f1784)", rear_output={"type 1": 2, "type 2": 0, "type 3": 1, "type 4 or more (counted as 1)": 2},
         second_output={"type 1": 2, "type 2 or more (counted as 2)": 0}, panel_codes={"0": "4:3", "1": "3:2", "2": "16:9"},
         expected_on_the_camera={"rear 0x19e5ba8": 3, "viewfinder 0x19e5cd8": 2})
    # ---- fit mode: of the 36 (panel code, aspect) pairs exactly one changes, in both designs
    changed = {name: [(p, a, st.fit(p, a), cp.fit(p, a)) for p in range(6) for a in range(6) if st.fit(p, a) != cp.fit(p, a)] for name, cp in (("v1", v1), ("v2", v2))}
    assert changed["v1"] == changed["v2"] == [(1, 2, 3, 0)], changed
    case(what="fit mode, all 36 pairs of panel code 0..5 and picture aspect code 0..5", changed_pairs=1,
         the_one="16:9 picture (code 2) on the 3:2 panel (code 1): 3 letterbox -> 0 fill", v1_equals_v2=True)
    for name, pc in (("3:2 panel (rear monitor)", 1), ("4:3 panel (viewfinder)", 0)):
        got = {"stock": st.fit(pc, 2), "v1": v1.fit(pc, 2), "v2": v2.fit(pc, 2)}
        assert got == ({"stock": 3, "v1": 0, "v2": 0} if pc == 1 else {"stock": 3, "v1": 3, "v2": 3}), got
        case(what="fit mode, 16:9 picture", panel=name, **got)
    assert st.fit(2, 2) == v1.fit(2, 2) == v2.fit(2, 2) == 0 and st.fit(5, 2) == v2.fit(5, 2) == 2          # HDMI's kinds of panel code: untouched
    # ---- the live view: the picture-ratio function with the fit word in force
    views = {}
    for name, (w, h) in REAR.items():
        got = [cp.ratio(w, h, 1, 2) for cp in (st, v1, v2)]
        hs = (w * 9 // 16) & ~1
        assert got[0] == [0, (h - hs) // 2, w, hs] and got[1] == got[2] == [0, 0, w, h], (name, got)
        views[name] = got
        case(what="live view, 16:9 picture (the open-gate frame)", panel=name, stock=got[0], v1=got[1], v2=got[2],
             shown_aspect={"stock": round(got[0][2] / got[0][3], 4), "v1": round(got[1][2] / got[1][3], 4), "v2": round(got[2][2] / got[2][3], 4)},
             note="v1 and v2: the whole 3:2 panel, the true shape of the 32/27-squeezed frame")
    for name, (w, h) in EVF.items():
        got = [cp.ratio(w, h, 0, 2) for cp in (st, v1, v2)]
        hs = (w * 9 // 16) & ~1
        assert got[0] == got[1] == [0, (h - hs) // 2, w, hs] and got[2][0] == 0 and got[2][2] == w and abs(got[2][2] / got[2][3] - 1.5) < 0.01 \
            and abs(2 * got[2][1] + got[2][3] - h) <= 1, (name, got)
        views[name] = got
        case(what="live view, 16:9 picture (the open-gate frame)", panel=name, stock=got[0], v1=got[1], v2=got[2],
             shown_aspect={"stock": round(got[0][2] / got[0][3], 4), "v1": round(got[1][2] / got[1][3], 4), "v2": round(got[2][2] / got[2][3], 4)},
             note="v1 leaves the viewfinder's 16:9 letterbox (the squeezed frame, as on the A7 IV); v2 gives it the 3:2 height")
    for name, (w, h) in list(REAR.items()) + list(EVF.items()):          # every other picture shape is untouched, on every panel
        pc = 1 if name in REAR else 0
        for asp in (0, 1, 3, 4, 5):
            assert st.ratio(w, h, pc, asp) == v1.ratio(w, h, pc, asp) == v2.ratio(w, h, pc, asp), (name, asp)
    case(what="live view, other picture aspect codes 0, 1, 3, 4, 5 on all five panels", stock_equals_v1_equals_v2=True)
    # v2's ratio words alone on the 3:2 panels (fit left at 3) also give the whole panel: the fit word and the constants agree there
    for name, (w, h) in REAR.items():
        assert v2.ratio(w, h, 1, 2, fit=3) == [0, 0, w, h] and st.ratio(w, h, 1, 2, fit=3) == views[name][0], name
    case(what="v2's ratio words alone on the 3:2 panels (fit left at 3)", stock={n: v[0] for n, v in views.items() if n in REAR},
         v2={n: [0, 0, w, h] for n, (w, h) in REAR.items()})
    # ---- the three frame checks, rear output (kind 0, panel query 1 -> row 1)
    for label in CHECKS:
        for name, (w, h) in REAR.items():
            s_live, f_live = views[name][0], views[name][1]
            r = {"stock_tables_stock_view": st.check(label, s_live, w, h), "v1_tables_filled_view": v1.check(label, f_live, w, h),
                 "v2_tables_filled_view": v2.check(label, f_live, w, h), "stock_tables_filled_view": st.check(label, f_live, w, h),
                 "v1_tables_stock_view": v1.check(label, s_live, w, h)}
            assert r == {"stock_tables_stock_view": 1, "v1_tables_filled_view": 1, "v2_tables_filled_view": 1, "stock_tables_filled_view": 0,
                         "v1_tables_stock_view": 0}, (label, name, r)
            case(what="frame check (%s), rear output, table row 1" % label, panel=name, **r,
                 note="stock tables with the filled view fail: the fit word alone would lose the focus frames (the A7 IV's F966)")
            for asp, pic in ((3, 1), (2, 0), (1, 3)):                    # the other columns of row 1 are untouched: a 3:2, 4:3 and 1:1 picture
                lv = st.ratio(w, h, 1, pic)
                assert st.check(label, lv, w, h, aspect=asp) == v1.check(label, lv, w, h, aspect=asp) == v2.check(label, lv, w, h, aspect=asp) == 1, (label, name, asp, lv)
        case(what="frame check (%s), rear output, the 3:2, 4:3 and 1:1 pictures on both 3:2 panels" % label, stock=1, v1=1, v2=1)
    # ---- the two checks that know the second output (kind 2 -> row 2): the viewfinder
    for label in (AF, TRK):
        for name, (w, h) in EVF.items():
            s_live, t_live = views[name][0], views[name][2]
            r = {"stock_tables_stock_view": st.check(label, s_live, w, h, kind=2), "v1_tables_stock_view": v1.check(label, s_live, w, h, kind=2),
                 "v2_tables_v2_view": v2.check(label, t_live, w, h, kind=2), "v2_tables_stock_view": v2.check(label, s_live, w, h, kind=2),
                 "stock_tables_v2_view": st.check(label, t_live, w, h, kind=2)}
            assert r == {"stock_tables_stock_view": 1, "v1_tables_stock_view": 1, "v2_tables_v2_view": 1, "v2_tables_stock_view": 0, "stock_tables_v2_view": 0}, (label, name, r)
            case(what="frame check (%s), second output (the viewfinder), table row 2" % label, panel=name, **r)
    # the remote-send check has no second output: it reads the rear's rows whatever the flags say
    w, h = REAR["3:2 1024x682 (rear monitor)"]
    assert st.check(RS, views["3:2 1024x682 (rear monitor)"][0], w, h, kind=2) == 1 and v1.check(RS, [0, 0, w, h], w, h, kind=2) == 1
    case(what="frame check (%s): no second output; with the flags of one it still reads row 0 or 1" % RS, stock=1, v1=1)
    # ---- which row each panel uses, from the stock geometry alone (the stock camera draws its frames on both screens)
    for label in (AF, TRK):
        w, h = REAR["3:2 1024x682 (rear monitor)"]
        rear_rows = {"row 0 (query 0)": st.check(label, views["3:2 1024x682 (rear monitor)"][0], w, h, query=0),
                     "row 1 (query 1)": st.check(label, views["3:2 1024x682 (rear monitor)"][0], w, h, query=1)}
        w, h = EVF["4:3 2048x1536 (viewfinder)"]
        still = st.ratio(w, h, 0, 1)                                     # a 3:2 picture in the viewfinder: centred
        evf_rows = {"row 0 (rear flags, query 0)": st.check(label, still, w, h, kind=0, query=0, aspect=3), "row 2 (second output)": st.check(label, still, w, h, kind=2, aspect=3)}
        assert rear_rows == {"row 0 (query 0)": 0, "row 1 (query 1)": 1} and evf_rows == {"row 0 (rear flags, query 0)": 0, "row 2 (second output)": 1} \
            and still == [0, 85, 2048, 1366], (label, rear_rows, evf_rows, still)
        case(what="frame check (%s), stock: which table row fits each panel's stock view" % label,
             rear_3x2_panel_16x9_view=rear_rows, viewfinder_4x3_panel_3x2_picture=evf_rows, viewfinder_3x2_picture_view=still)
    # ---- the checks' own short cuts (stock code, untouched)
    r = {"AF window, 800 x 600 output, query 1, any rectangle": st.check(AF, (0, 0, 2, 2), 800, 600),
         "tracking, 640 x 480 output, query 1, any rectangle": st.check(TRK, (0, 0, 2, 2), 640, 480),
         "AF window, the record's accept-anything word set": st.check(AF, (0, 0, 2, 2), 1024, 682, accept_all=1),
         "remote send, the record's accept-anything word set": st.check(RS, (0, 0, 2, 2), 1024, 682, accept_all=1),
         "AF window, 1024 x 682 output, query 1, the same rectangle": st.check(AF, (0, 0, 2, 2), 1024, 682)}
    assert list(r.values()) == [1, 1, 1, 1, 0], r
    case(what="the checks' short cuts (stock code)", results=r)
    # the third output kind (flag 8) uses the rear's rows by the query: kept right by v1 as the rear is
    w, h = REAR["3:2 1024x682 (rear monitor)"]
    r = {lab: [st.check(lab, views["3:2 1024x682 (rear monitor)"][0], w, h, kind=8), v1.check(lab, [0, 0, w, h], w, h, kind=8)] for lab in (AF, TRK)}
    assert all(v == [1, 1] for v in r.values()), r
    case(what="output kind 8 (rows 0 / 1 by the panel query), 3:2 raster: stock view on stock tables, filled view on v1's", results=r)
    # ---- if the rear panel were 4:3 after all (type byte 2 -> panel code 0, query 0 -> row 0): what each design would do
    w, h = 800, 600
    got = [cp.ratio(w, h, 0, 2) for cp in (st, v1, v2)]
    r = {"stock": st.check(AF, got[0], w, h, query=0), "v1": v1.check(AF, got[1], w, h, query=0), "v2": v2.check(AF, got[2], w, h, query=0)}
    assert got[0] == got[1] == [0, 75, 800, 450] and got[2] == [0, 33, 800, 534] and r == {"stock": 1, "v1": 1, "v2": 0}, (got, r)
    case(what="NOT the expected panel: a 4:3 rear panel (type 2, row 0), 800 x 600", live_view={"stock": got[0], "v1": got[1], "v2": got[2]}, af_window_frames_drawn=r,
         note="v1's words are never read (screen stays letterboxed, frames kept); v2 would show 3:2 but hide the rear frames (row 0 is not in either design)")
    # ---- for a later preview-cycle port (not built): the A7 IV cycle's states with this body's own ratio function and checks
    cyc = {}
    for label, (n, d), entry, want in (("2:1", (1, 2), (0, 60, 640, 360), 2.0), ("2.25:1", (4, 9), (0, 80, 640, 320), 2.25), ("2.4:1", (5, 12), (0, 90, 640, 300), 2.4)):
        for name, (w, h) in REAR.items():
            c = Cp("lcdfill_a7r5_v1")
            c.uc.mem_write(FIT_32, struct.pack("<I", 3))
            c.uc.mem_write(CONST, bytes([0x4F, 0xF0, n, 0x0E, d, 0x20, 0x07, 0xE0]))        # mov.w lr, #n ; movs r0, #d ; b
            live = c.ratio(w, h, 1, 2)
            for t in TABLES:
                c.uc.mem_write(t + 0x40, struct.pack("<4H", *entry))
            ok = [c.check(lab, live, w, h) for lab in CHECKS]
            cyc["%s on %s" % (label, name)] = {"live_view": live, "shown_ratio": round(live[2] / live[3], 4), "row_1_entry": list(entry), "accepted_by_the_three_checks": ok}
            assert ok == [1, 1, 1] and abs(live[2] / live[3] / want - 1) < 0.012 and live[0] == 0 and live[2] == w, (label, name, live, ok)
    case(what="for a later C-key cycle (not built here): fit word 3 and the A7 IV cycle's constants 1/2, 4/9, 5/12 at 0x1f10a0 give each letterbox, and the "
              "three checks accept it against the A7 IV routine's row 1 entries", results=cyc)
    return res


if __name__ == "__main__":
    res = run()
    for c in res["cases"]:
        print(json.dumps(c))
    print(f"{len(res['cases'])} cases as expected")
    if "--save" in sys.argv:
        out = ROOT / "evidence" / "a7r5" / "screen" / "lcdfill_a7r5_emu.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf8", newline="\n")
        print("wrote", out)
