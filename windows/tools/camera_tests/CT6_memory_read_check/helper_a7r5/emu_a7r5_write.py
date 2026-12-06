# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Run the built A7R V 4.00 write libraries (build_a7r5_write.sh) in Unicorn against a model camera. Offline; no camera. (A7R V port, 2026-11-29)

  work\\venv\\Scripts\\python.exe -I -B emu_a7r5_write.py

helper_a1/emu_a1_write.py with this camera's models and steps:
  - coprocessor transfers must be whole 64-byte lines to or from the allocated buffer; a transfer TOWARDS the coprocessor may change only
    bytes of a listed site, and only to that site's stock or new bytes (of the variant in use);
  - L5/L6 (ogsq_a7r5_v1), R5/R6 (ogh2560_a7r5_v1), B5/B6 (test0, fhband_a7r5_v1) and T5/T6 (test5, ogbb_a7r5_v1): the sensor object
    0x1774e9c -> control -> +0x690 -> parameter object {vtable, 37, ids, 0, records} -> the 0x160-byte stored records; the two modes the
    designs change (0x880, 0x8c0) hold the A7R V's emulated stock records of one timing system (build/emu_drvparam.py a7r5_400 with the
    60 Hz or the 50 Hz table), the others a filler. readcheck.c's MULTI_REC path must pick the variant every record holds and refuse a
    camera whose records agree on none; each sensor step against the others' states (nothing written);
  - L16/L17 (output size) and S16/S17 (screen words): the movie size table as the A7R V's set-up fills it (build/emu_size_table.py
    a7r5_400), and the loaded image for the screen words;
  - L19/L20, N19, M19/M20 (29.97p as well), I19/I20, J19/J20 (S-I with 29.97p): av-cam.bin at its physical address and libmpr.so in the
    process's own mapping; which states build on each other and which put back puts back what.
Cases per library: apply on stock, apply again (nothing to do), put back (byte for byte), a site holding foreign bytes, a lost write
(undo), a guard wrong. Safety: the other kits' libraries of the same steps write nothing on an A7R V.
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "helper"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "build"))
import emu_built as E  # noqa: E402
from unicorn import arm64_const as R  # noqa: E402
import emu_size_table  # noqa: E402

BASE, CP_HI = 0x108000, 0x10000000
DES = ROOT / "modding/designs"
IMAGER, CTRL, OBJ, CTRL_DRVPARAM = 0x1774E9C, 0x1500000, 0x1500800, 0x690
IDS, RECS, REC, COUNT, VTABLE, CROP = 0xDB36DC, 0x24D506C, 0x160, 37, 0xDB4D94, 0xDB3770
MODES = (0x880, 0x8C0)
DESC, UNIT, CLIP = 0x38CF54, 0x38CEB4, 0x38ADD8
LM_AT = 0x7F82D15000
RESULT = E.RESULT
DEFAULT_DESIGN = E.DESIGN


def ex(rel, build="a7r5_400"):
    return (ROOT / f"work/extracted/{build}/0700_part_image/dev" / rel).read_bytes()


def design(name):
    return json.loads((DES / f"{name}.json").read_text(encoding="utf8"))


def lib(name, folder="helper_a7r5", prefix="a7r5"):
    return (HERE.parent / folder / f"libJit_{prefix}_{name}.so").read_bytes()


class Mem:
    """Coprocessor memory: the image at 0x108000, zeros elsewhere, with what the model camera adds."""

    def __init__(self, image):
        self.pages, self.image = {}, image

    def page(self, a):
        a &= ~0xFFF
        if a not in self.pages:
            p = bytearray(4096)
            if BASE <= a < BASE + len(self.image):
                chunk = self.image[a - BASE:a - BASE + 4096]
                p[:len(chunk)] = chunk
            self.pages[a] = p
        return self.pages[a]

    def read(self, a, n):
        return bytes(self.page(a + k)[(a + k) & 0xFFF] for k in range(n))

    def write(self, a, data):
        for k, v in enumerate(data):
            self.page(a + k)[(a + k) & 0xFFF] = v

    def snapshot(self):
        return {a: bytes(p) for a, p in self.pages.items()}


class Run(E.Run):
    """emu_fx30_write.py's run: every import is modelled here, against Mem."""

    def __init__(self, libbytes, files, dirs, mem, allowed, lose=None):
        saved, E.DESIGN = E.DESIGN, DEFAULT_DESIGN
        super().__init__(libbytes, 5, files, dirs, cp=b"")
        E.DESIGN = saved
        self.mem, self.allowed, self.lose, self.n_writes = mem, allowed, lose, 0

    def go(self):
        self.uc.reg_write(R.UC_ARM64_REG_SP, E.STACK - 0x1000)
        self.uc.reg_write(R.UC_ARM64_REG_X30, E.RET)
        self.uc.emu_start(self.ctor, E.RET, count=2_000_000_000)
        if not self.bad and self.uc.reg_read(R.UC_ARM64_REG_PC) != E.RET:
            self.bad = "the constructor did not return"
        return self

    def on_import(self, uc, address, size, _):
        x = lambda n: uc.reg_read(getattr(R, "UC_ARM64_REG_X%d" % n))
        name, ret = self.imports.get(address), 0
        if name == "_Z9dmm_allocjPj":
            uc.mem_write(x(1), struct.pack("<I", E.BUF_HANDLE))
            ret = self.buf
        elif name == "_Z8dmm_freej":
            pass
        elif name == "sen_dma_transfer":
            d, src, dst, n = x(0) & 0xFFFFFFFF, x(1), x(2), x(3) & 0xFFFFFFFF
            cp = src if d == 0 else dst
            if d not in (0, 1) or (dst if d == 0 else src) != self.buf or cp & 63 or n & 63 or not 0 < n <= 4096 or cp < BASE or cp + n > CP_HI:
                self.bad = "a transfer that is not whole lines to or from the buffer: dir %d src %#x dst %#x size %d" % (d, src, dst, n)
                uc.emu_stop()
                return
            va = next(v for v, off in self.map_phys.items() if v in self.maps and off <= self.buf < off + self.maps[v]) + self.buf % 4096
            if d == 0:
                uc.mem_write(va, self.mem.read(cp, n))
            else:
                data, now = bytes(uc.mem_read(va, n)), self.mem.read(cp, n)
                for k in range(n):
                    if data[k] != now[k] and data[k] not in self.allowed.get(cp + k, ()):
                        self.bad = "a write that changes %#x to %#x, which is not a listed site's stock or new byte" % (cp + k, data[k])
                        uc.emu_stop()
                        return
                self.n_writes += 1
                if self.lose != self.n_writes:
                    self.mem.write(cp, data)
        else:
            self.bad = "call of an unexpected import %r" % name
            uc.emu_stop()
            return
        uc.reg_write(R.UC_ARM64_REG_X0, ret)
        uc.reg_write(R.UC_ARM64_REG_PC, uc.reg_read(R.UC_ARM64_REG_X30))


def main():
    fail, passed = [], []
    ok = lambda cond, text: (print(("PASS  " if cond else "FAIL  ") + text), (passed if cond else fail).append(text))
    image = ex("nflasha8/cpapp-b.bin")
    files = E.tree()
    files["/dev/mem"] = b""
    dirs = {"/tmp_wbshd", "/sys/module/liro/parameters", "/proc/driver/pcie"}

    def go(libbytes, mem, allowed, **kw):
        r = Run(libbytes, files, dirs, mem, allowed, **kw).go()
        return r, r.writes.get(RESULT, b"").decode("utf8", "replace")

    def changed_only(mem, before, allowed):
        for a, p in mem.pages.items():
            b = before.get(a)
            if b is None:
                b = image[a - BASE:a - BASE + 4096].ljust(4096, b"\0") if BASE <= a < BASE + len(image) else bytes(4096)
            if any(p[k] != b[k] and (a + k) not in allowed for k in range(4096)):
                return False
        return True

    # ---- the sensor steps: L5 / L6 (ogsq_a7r5_v1), R5 / R6 (ogh2560_a7r5_v1), B5 / B6 (test0, fhband_a7r5_v1), T5 / T6 (test5, ogbb_a7r5_v1)
    des = {"L": design("ogsq_a7r5_v1"), "R": design("ogh2560_a7r5_v1"), "B": design("fhband_a7r5_v1"), "T": design("ogbb_a7r5_v1")}
    titles = {k: d["design"] for k, d in des.items()}

    def recs_of(d):
        return {s: {int(m, 16): (RECS + v["index"] * REC, bytes.fromhex(v[s]["stock"]), bytes.fromhex(v[s]["design"])) for m, v in d["stored_records"].items()}
                for s in ("ntsc", "pal")}
    recs = {k: recs_of(d) for k, d in des.items()}
    for s in ("ntsc", "pal"):                                       # every design starts from the same stock records
        assert all(recs["L"][s][m][1] == recs[k][s][m][1] for m in recs["L"][s] for k in recs) and tuple(recs["L"][s]) == MODES

    def table_allowed(d):
        al = {}
        for p in d["patches"]:
            a = int(p["addr"], 16)
            for k, (o, n) in enumerate(zip(bytes.fromhex(p["old"]), bytes.fromhex(p["new"]))):
                if o != n:
                    al[a + k] = (o, n)
        return al

    def allowed_for(kind, system):
        al = table_allowed(des[kind])
        for a, st, nw in recs[kind][system].values():
            for k in range(REC):
                if st[k] != nw[k]:
                    al[a + k] = (st[k], nw[k])
        return al

    def camera(system="ntsc", img=image, imager=IMAGER, mixed=None):
        m = Mem(img)
        m.write(imager, struct.pack("<I", CTRL))
        m.write(CTRL + CTRL_DRVPARAM, struct.pack("<I", OBJ))
        m.write(OBJ, struct.pack("<6I", VTABLE, COUNT, IDS, 0, RECS, CROP))
        for i in range(COUNT):
            m.write(RECS + i * REC, bytes([i]) * REC)
        for mode, (a, st, _) in recs["L"][system].items():
            m.write(a, recs["L"][mixed][mode][1] if mixed and mode == 0x8C0 else st)
        return m

    def state(mem, kind, system):
        vals = [(mem.read(a, 1)[0], pr) for a, pr in allowed_for(kind, system).items()]
        return "stock" if all(v == pr[0] for v, pr in vals) else "new" if all(v == pr[1] for v, pr in vals) else "mixed"
    for kind, (sa, sb) in (("L", ("L5", "L6")), ("R", ("R5", "R6")), ("B", ("B5", "B6")), ("T", ("T5", "T6"))):
        title = titles[kind]
        La, Lb = lib(sa), lib(sb)
        nsites = len(des[kind]["patches"])
        assert nsites == (4 if kind == "B" else 11)
        for system in ("ntsc", "pal"):
            al = allowed_for(kind, system)
            mem = camera(system)
            before = mem.snapshot()
            r, t = go(La, mem, al)
            name = "NTSC (60 Hz)" if system == "ntsc" else "PAL (50 Hz)"
            ok(not r.bad and f"DONE: all {nsites + 2} sites hold the target bytes (apply)" in t and f"the stored records are the {name} variant" in t
               and state(mem, kind, system) == "new" and changed_only(mem, before, al),
               f"{sa} ({title}) on a stock A7R V ({system}): {nsites} sites and the two stored records new ({name} variant), nothing else changed ({r.n_writes} line writes)")
            r, t = go(La, mem, al)
            ok(not r.bad and "NOTHING TO DO" in t and r.n_writes == 0, f"{sa} again ({system}): nothing to do, no write")
            r, t = go(Lb, mem, al)
            ok(not r.bad and "(put back)" in t and "DONE" in t and state(mem, kind, system) == "stock" and changed_only(mem, before, {}),
               f"{sb} ({system}): everything stock again, byte for byte")
            r, t = go(Lb, mem, al)
            ok(not r.bad and "NOTHING TO DO" in t and r.n_writes == 0, f"{sb} on a stock camera ({system}): nothing to do, no write")
        al = allowed_for(kind, "ntsc")
        mem = camera("ntsc", mixed="pal")
        before = mem.snapshot()
        r, t = go(La, mem, {**al, **allowed_for(kind, "pal")})
        ok(not r.bad and r.n_writes == 0 and "hold neither timing variant" in t and changed_only(mem, before, {}),
           f"{sa} with one record of the PAL variant among NTSC ones: refused, nothing is written")
        for lose in ((1, 6, 9, 13) if kind != "B" else (1, 3, 5, 6)):
            mem = camera()
            before = mem.snapshot()
            r, t = go(La, mem, al, lose=lose)
            ok(not r.bad and "NOT DONE: a step failed; every site this run touched was put back" in t and state(mem, kind, "ntsc") == "stock" and changed_only(mem, before, {}),
               f"{sa} with line write {lose} lost: reported, every site put back")
    al = allowed_for("L", "ntsc")
    L5 = lib("L5")
    # every sensor step (apply and put back) against every OTHER sensor step's state: nothing may be written (each step lists the record
    # bytes that tell the others apart: the band diagnostic through its variant guards, gen_a7r5_write.py)
    every = {kind: v for system in ("ntsc",) for kind in des for v in [allowed_for(kind, system)]}
    union = {k: v for kind in des for k, v in every[kind].items()}
    for a_kind in des:
        for b_kind in des:
            if a_kind == b_kind:
                continue
            for lvl in ("5", "6"):
                mem = camera()
                go(lib(a_kind + "5"), mem, every[a_kind])
                before = mem.snapshot()
                r, t = go(lib(b_kind + lvl), mem, union)
                ok(not r.bad and r.n_writes == 0 and changed_only(mem, before, {}) and ("hold neither timing variant" in t or "holds neither the stock nor the new bytes" in t),
                   f"{b_kind}{lvl} on a camera holding {a_kind}5's state: refused, nothing is written")
    mem = camera()
    mem.write(int(des["L"]["patches"][4]["addr"], 16) + 6, b"\x55")
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "holds neither the stock nor the new bytes; nothing is written" in t, "L5 with a table site holding other bytes: nothing is written")
    mem = camera()
    mcell = next(int(p["addr"], 16) for p in des["L"]["patches"] if p["note"].startswith("register matrix row 8 "))
    mem.write(mcell, b"\x1d")
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "holds neither the stock nor the new bytes; nothing is written" in t, "L5 with the window half-height cell foreign (29): nothing is written")
    mem = camera()
    a8c0 = recs["L"]["ntsc"][0x8C0][0]
    mem.write(a8c0 + 0x66, b"\x00\x10")
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "hold neither timing variant" in t, "L5 with the 0x8c0 record's window height foreign: nothing is written")
    mem = camera()
    mem.write(a8c0 + 0xEC, b"\x99")
    r, t = go(lib("B5"), mem, every["B"])
    ok(not r.bad and r.n_writes == 0 and "hold neither timing variant" in t, "B5 with one of its variant-guard bytes foreign (record 0x8c0 +0xec): nothing is written")
    mem = camera()
    mem.write(OBJ + 0x10, bytes(4))
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "a stored record was not found" in t, "L5 with a null records pointer: nothing is written")
    mem = camera()
    mem.write(IDS + 4 * 24, struct.pack("<I", 0x1234))     # 0x8c0 missing from the id table
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "a stored record was not found" in t, "L5 when mode 0x8c0 is not in the id table: nothing is written")
    mem = camera(imager=0x13BD0D8)                         # the pointer where the FX30 has it, not where the A7R V has it
    mem.write(IMAGER, bytes(4))
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "a stored record was not found" in t, "L5 with the A7R V's sensor object empty (the chain at the FX30's address): nothing is written")
    mem = camera()
    mem.write(CTRL + CTRL_DRVPARAM, bytes(4))
    r, t = go(L5, mem, al)
    ok(not r.bad and r.n_writes == 0 and "a stored record was not found" in t, "L5 with a null drive-parameter pointer at control +0x690: nothing is written")
    # the other kits' sensor steps on an A7R V: they must write nothing (an A7R V owner might run another kit)
    foreign = [("FX30 kit L5 (ogsq_fx30_v1)", HERE.parent / "helper_fx30/libJit_fx30_L5.so", 0x13BD0D8),
               ("FX3 kit L5 (ogsq_fx3_v1)", HERE.parent / "helper_fx3/libJit_fx3_L5.so", 0x127AB68),
               ("FX2 kit L5 (ogsq_fx2_v1)", HERE.parent / "helper_fx2/libJit_fx2_L5.so", 0x1750860),
               ("A1 kit L5 (ogsq_a1_v1)", HERE.parent / "helper_a1/libJit_a1_L5.so", 0x13399E0),
               ("A1 kit T5 (ogbb_a1_v1)", HERE.parent / "helper_a1/libJit_a1_T5.so", 0x13399E0),
               ("A1 II kit L5 (ogsq_a1m2_v1)", HERE.parent / "helper_a1m2/libJit_a1m2_L5.so", 0x1790350),
               ("A6700 kit L5 (ogsq_a6700_v1)", HERE.parent / "helper_a6700/libJit_a6700_L5.so", 0x17FAB08),
               ("A7C II kit level 5 (ogsq_c2_v1)", HERE.parent / "helper_c2/libJit_c2_level5_ogsq_c2_v1.so", 0x18AEB8C),
               ("A7 IV level 5 (ogsq_v3)", HERE.parent / "helper/libJit_level5_ogsq_v3.so", 0x12B9CE0)]
    for label, path, their_imager in foreign:
        if not path.is_file():
            print("NOTE  %s not built: skipped" % label)
            continue
        mem = camera(imager=their_imager)                  # even with its pointer chain made to reach the A7R V's real parameter object
        for off in (0x684, 0x690, 0x698, 0x6AC, 0x6CC):
            mem.write(CTRL + off, struct.pack("<I", OBJ))
        before = mem.snapshot()
        r, t = go(path.read_bytes(), mem, {})
        ok(not r.bad and r.n_writes == 0 and changed_only(mem, before, {}), f"{label} on an A7R V, its chain led to the A7R V's records: nothing is written")

    # ---- L16 / L17 (output size) and S16 / S17 (screen words)
    t_, srows, _ = emu_size_table.table("a7r5_400")
    assert t_ == 0x1915B80

    def words_mem():
        m = Mem(image)
        for k, (w, h, mid) in enumerate(srows):
            m.write(t_ + 8 * k, struct.pack("<2HI", w, h, mid))
        return m
    for name, s_apply, s_back in (("outsz2560_a7r5_v1", "L16", "L17"), ("lcdfill_a7r5_v1", "S16", "S17")):
        dw = design(name)
        w_allowed = {}
        for s in dw["sites"]:
            a = int(s["ram_address"], 16)
            for k, (o, n) in enumerate(zip(bytes.fromhex(s["old"]), bytes.fromhex(s["new"]))):
                w_allowed[a + k] = (o, n)
        La, Lb = lib(s_apply), lib(s_back)

        def wstate(mem):
            vals = [(mem.read(a, 1)[0], pr) for a, pr in w_allowed.items()]
            return "stock" if all(v == pr[0] for v, pr in vals) else "new" if all(v == pr[1] for v, pr in vals) else "mixed"
        mem = words_mem()
        assert wstate(mem) == "stock", "the model does not hold the design's stock words"
        before = mem.snapshot()
        r, t = go(La, mem, w_allowed)
        ok(not r.bad and "DONE" in t and wstate(mem) == "new" and changed_only(mem, before, w_allowed),
           f"{s_apply} ({name}) on the model: {len(dw['sites'])} word(s) new, nothing else changed ({r.n_writes} line writes)")
        r, t = go(La, mem, w_allowed)
        ok(not r.bad and "NOTHING TO DO" in t and r.n_writes == 0, f"{s_apply} again: nothing to do")
        r, t = go(Lb, mem, w_allowed)
        ok(not r.bad and "DONE" in t and wstate(mem) == "stock" and changed_only(mem, before, {}), f"{s_back}: stock again, byte for byte")
        r, t = go(Lb, mem, w_allowed)
        ok(not r.bad and "NOTHING TO DO" in t and r.n_writes == 0, f"{s_back} on stock words: nothing to do")
        bad_guard = None
        for g in dw["guards"]:
            mem = words_mem()
            ga = int(g["ram_address"], 16)
            mem.write(ga, bytes([mem.read(ga, 1)[0] ^ 1]))
            r, t = go(La, mem, w_allowed)
            if r.bad or r.n_writes:
                bad_guard = ga
                break
        ok(bad_guard is None, f"{s_apply} with any one of its {len(dw['guards'])} guards wrong: nothing is written")
        mem = words_mem()
        a0 = int(dw["sites"][0]["ram_address"], 16)
        mem.write(a0, b"\x5a\x5a\x5a\x5a")
        r, t = go(La, mem, w_allowed)
        ok(not r.bad and r.n_writes == 0, f"{s_apply} with its first word holding other bytes: nothing is written")
        mem = words_mem()
        r, t = go(La, mem, w_allowed, lose=1)
        ok(not r.bad and "NOT DONE" in t and wstate(mem) == "stock", f"{s_apply} with the first line write lost: everything put back")
    mem = Mem(image)                                       # before a movie mode has run its size set-up the table is zero
    r, t = go(lib("L16"), mem, {})
    ok(not r.bad and r.n_writes == 0, "L16 with the size table still zero (no movie mode has run): nothing is written")
    for label, path in (("FX30 kit S16 (lcd32dsq_fx30_v1)", HERE.parent / "helper_fx30/libJit_fx30_S16.so"),
                        ("FX30 kit L16 (outsz2560_fx30_v1)", HERE.parent / "helper_fx30/libJit_fx30_L16.so"),
                        ("FX2 kit S16 (lcd32dsq_fx2_v1)", HERE.parent / "helper_fx2/libJit_fx2_S16.so"),
                        ("FX2 kit L16 (outsz2560_fx2_v1)", HERE.parent / "helper_fx2/libJit_fx2_L16.so"),
                        ("A1 kit L16 (outsz2560_a1_v1)", HERE.parent / "helper_a1/libJit_a1_L16.so"),
                        ("A1 kit S16 (lcdratio32_a1_v1)", HERE.parent / "helper_a1/libJit_a1_S16.so"),
                        ("A1 kit W16 (lcdfill_a1_v1)", HERE.parent / "helper_a1/libJit_a1_W16.so"),
                        ("A6700 kit L16 (outsz2560_a6700_v1)", HERE.parent / "helper_a6700/libJit_a6700_L16.so"),
                        ("A6700 kit S16", HERE.parent / "helper_a6700/libJit_a6700_S16.so"),
                        ("A7 IV level 16 (outsz2560_v1)", HERE.parent / "helper/libJit_level16_outsz2560_v1.so"),
                        ("A7 IV level 16 (lcdfill_v2)", HERE.parent / "helper/libJit_level16_lcdfill_v2.so")):
        if path.is_file():
            mem = words_mem()
            before = mem.snapshot()
            r, t = go(path.read_bytes(), mem, {})
            ok(not r.bad and r.n_writes == 0 and changed_only(mem, before, {}), f"{label} on an A7R V: nothing is written")
        else:
            print("NOTE  %s not built: skipped" % label)

    # ---- the encoder side: L19 / L20 / N19 / M19 / M20, and XAVC S-I 4K: I19 / I20 / J19 / J20
    av, lm = ex("nflasha3/av-cam.bin"), ex("nflasha15/lib/libmpr.so")
    av = bytes([0x5A]) * 0x1000 + av[0x1000:]
    phoff, phentsize, phnum = struct.unpack_from("<Q", lm, 0x20)[0], *struct.unpack_from("<HH", lm, 0x36)
    span = next(struct.unpack_from("<IIQQQQQQ", lm, phoff + k * phentsize) for k in range(phnum) if struct.unpack_from("<I", lm, phoff + k * phentsize)[0] == 1)[5]
    lspan = (span + 0xFFF) & ~0xFFF
    lm0 = lm[:span].ljust(lspan, b"\0")
    mfiles = dict(files)
    mfiles["/proc/self/mem"] = b""
    mfiles["/proc/self/maps"] = (b"00400000-00409000 r-xp 00000000 fc:8f 81970                              /usr/bin/im.elf\n"
                                 + b"%x-%x r-xp 00000000 fc:8f 55354                          /usr/lib/libmpr.so\n" % (LM_AT, LM_AT + lspan)
                                 + b"%x-%x ---p %08x fc:8f 55354                          /usr/lib/libmpr.so\n" % (LM_AT + lspan, LM_AT + lspan + 0x10000, lspan)
                                 + b"7f8b936000-7f8b991000 r-xp 00000000 fc:8f 55344                          /usr/lib/libsencore.so\n")
    V2, V1, V3, SI, SJ = "ogfile2560_hs_s_a7r5_v2", "ogfile2560_hs_s_a7r5_v1", "ogfile2560_hs_s_a7r5_v3", "ogfilesi2560_a7r5_v1", "ogfilesi2560_a7r5_v2"
    sts = {}
    for dn in (V2, V1, V3, SI, SJ):
        fl = design(dn)
        sts[dn] = {"av-cam.bin": [], "libmpr.so": []}
        for p in fl["patches"]:
            sts[dn][p["binary"]].append((int(p["file_off"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"])))
    count = lambda dn: "%d + %d" % (len(sts[dn]["av-cam.bin"]), len(sts[dn]["libmpr.so"]))

    def applied(blob, dn, which):
        b = bytearray(blob)
        for o, old, new in sts[dn][which]:
            b[o:o + len(new)] = new
        return bytes(b)

    def on(*dns):
        a, m = av, lm0
        for dn in dns:
            a, m = applied(a, dn, "av-cam.bin"), applied(m, dn, "libmpr.so")
        return a, m

    def mp(step, av_mem, lm_mem, libpath=None, **wrong):
        r = E.Run(libpath.read_bytes() if libpath else lib(step), int(step[1:]), mfiles, dirs, {E.AVCAM_PHYS: av_mem}, own={LM_AT: lm_mem})
        r.kview_fail = False
        r.stale = {E.AVCAM_PHYS + o for o in wrong.get("stale", ())}
        r.pwrite_lost = {LM_AT + o for o in wrong.get("pwrite_lost", ())}
        r.go()
        return r, r.writes.get(RESULT, b"").decode("utf8", "replace"), bytes(r.phys[E.AVCAM_PHYS]), bytes(r.uc.mem_read(LM_AT, lspan))
    assert E.AVCAM_PHYS == 0x401000000
    (av2, lm2), (av1, lm1), (avm, lmm) = on(V2), on(V1), on(V3)
    ok(av1 == av2 and lm1 != lm2, "the two encoder designs v1 and v2 differ only in libmpr.so (the two MP4 header heights)")
    ok(lmm == lm2 and avm != av2, "the 29.97p design v3 differs from v2 only in av-cam.bin (%d more sites)" % (len(sts[V3]["av-cam.bin"]) - len(sts[V2]["av-cam.bin"])))
    r, t, a, m = mp("L19", av, lm0)
    ok(not r.bad and a == av2 and m == lm2 and "DONE" in t, f"L19 ({V2}): {count(V2)} sites new, every other byte unchanged")
    r, t, a, m = mp("L19", av2, lm2)
    ok(not r.bad and a == av2 and m == lm2 and not r.pwrites and not r.map_writes, "L19 again: no write")
    r, t, a, m = mp("L20", av2, lm2)
    ok(not r.bad and a == av and m == lm0 and "DONE" in t, "L20: both stock again, byte for byte")
    r, t, a, m = mp("N19", av, lm0)
    ok(not r.bad and a == av1 and m == lm1 and "DONE" in t, f"N19 ({V1}, --no-meta): its {count(V1)} sites new, the heights stock")
    r, t, a, m = mp("L20", av1, lm1)
    ok(not r.bad and a == av and m == lm0 and "DONE" in t, "L20 on a camera holding N19's state: both stock again, byte for byte")
    r, t, a, m = mp("L19", av1, lm1)
    ok(not r.bad and a == av2 and m == lm2 and "DONE" in t and len(r.pwrites) == 2 and not r.map_writes, "L19 on a camera holding N19's state: only the two heights written")
    # M19 / M20: the same with 29.97p (--rate30), in L19's place
    r, t, a, m = mp("M19", av, lm0)
    ok(not r.bad and a == avm and m == lmm and "DONE" in t, f"M19 ({V3}, --rate30): {count(V3)} sites new, every other byte unchanged")
    r, t, a, m = mp("M19", avm, lmm)
    ok(not r.bad and a == avm and m == lmm and not r.pwrites and not r.map_writes and "NOTHING TO DO" in t, "M19 again: nothing to do, no write")
    r, t, a, m = mp("M20", avm, lmm)
    ok(not r.bad and a == av and m == lm0 and "DONE" in t, "M20: both stock again, byte for byte")
    r, t, a, m = mp("M20", av, lm0)
    ok(not r.bad and a == av and m == lm0 and not r.pwrites and not r.map_writes and "NOTHING TO DO" in t, "M20 on a stock camera: nothing to do, no write")
    r, t, a, m = mp("M19", av2, lm2)
    ok(not r.bad and a == avm and m == lmm and "DONE" in t and not r.pwrites, "M19 on a camera holding L19's state: only the 29.97p sites of av-cam.bin written (v2's sites are v3's)")
    r, t, a, m = mp("L19", avm, lmm)
    ok(not r.bad and a == avm and m == lmm and not r.pwrites and not r.map_writes and "NOTHING TO DO" in t, "L19 on a camera holding M19's state: nothing to do, no write")
    for label, (a0, m0) in (("L19's", (av2, lm2)), ("N19's", (av1, lm1))):
        r, t, a, m = mp("M20", a0, m0)
        ok(not r.bad and a == av and m == lm0 and "DONE" in t, f"M20 on a camera holding {label} state: both stock again, byte for byte (M20 is the put back of every encoder version)")
    r, t, a, m = mp("L20", avm, lmm)
    left = sum(1 for o, old, new in sts[V3]["av-cam.bin"] if a[o:o + len(new)] == new)
    ok(not r.bad and m == lm0 and left == len(sts[V3]["av-cam.bin"]) - len(sts[V2]["av-cam.bin"]) and "DONE" in t,
       f"L20 on a camera holding M19's state: it puts back L19's sites only, {left} 29.97p sites stay (so the kit's put back is M20)")
    bad_av = bytearray(av)
    bad_av[design(V2)["descriptors"][0]["descriptor"] * 0x90 + DESC + 0x28] ^= 1
    for step in ("L19", "M19"):
        r, t, a, m = mp(step, bytes(bad_av), lm0)
        ok(not r.bad and a == bytes(bad_av) and m == lm0 and not r.pwrites and not r.map_writes, f"{step} with a guard of av-cam.bin wrong (a descriptor's profile key): nothing is written")
    for step, dn in (("L19", V2), ("M19", V3)):
        for g in [int(x["file_off"], 16) for x in design(dn)["libmpr_code_guards"][0]["guards"]]:
            bad_lm = bytearray(lm0)
            bad_lm[g] ^= 1
            r, t, a, m = mp(step, av, bytes(bad_lm))
            if r.bad or a != av or m != bytes(bad_lm) or r.pwrites or r.map_writes:
                ok(False, "%s with the code guard at %#x wrong: nothing is written" % (step, g))
                break
        else:
            ok(True, f"{step} with any one of the 8 instructions around the two MP4 heights wrong: nothing is written")
        for g, what in ((UNIT + 0x20, "the 4K unit row"), (CLIP + 0x50, "clip row 5")):
            bad = bytearray(av)
            bad[g] ^= 1
            r, t, a, m = mp(step, bytes(bad), lm0)
            ok(not r.bad and a == bytes(bad) and m == lm0 and not r.pwrites and not r.map_writes, f"{step} with {what} of av-cam.bin not the file's: nothing is written")
        r, t, a, m = mp(step, av, lm0, pwrite_lost=[sts[dn]["libmpr.so"][0][0]])
        ok(not r.bad and a == av and m == lm0 and "NOT DONE" in t, f"{step} with a libmpr.so write lost: everything put back")
        r, t, a, m = mp(step, av, lm0, stale=[sts[dn]["av-cam.bin"][3][0]])
        ok(not r.bad and a == av and m == lm0 and "NOT DONE" in t, f"{step} with the kernel's view not following a write: everything put back")
    # the S-I steps
    si, sj = sts[SI], sts[SJ]
    ok(not ({o for o, _, _ in sj["av-cam.bin"]} & {o for o, _, _ in sts[V3]["av-cam.bin"]}) and not ({o for o, _, _ in sj["libmpr.so"]} & {o for o, _, _ in sts[V3]["libmpr.so"]}),
       "the S-I steps' sites (%s; with 29.97p %s) are none of L19's or M19's" % (count(SI), count(SJ)))
    av3, lm3 = on(V2, SI)
    r, t, a, m = mp("I19", av2, lm2)
    ok(not r.bad and a == av3 and m == lm3 and "DONE" in t, f"I19 after L19 (the apply's order): the {count(SI)} S-I sites new, L19's and every other byte as they were")
    r, t, a, m = mp("I19", av3, lm3)
    ok(not r.bad and a == av3 and m == lm3 and not r.pwrites and not r.map_writes and "NOTHING TO DO" in t, "I19 again: nothing to do, no write")
    r, t, a, m = mp("L19", av3, lm3)
    ok(not r.bad and a == av3 and m == lm3 and not r.pwrites and not r.map_writes, "L19 on a camera holding L19 and I19 (an apply run again): no write")
    r, t, a, m = mp("I20", av3, lm3)
    ok(not r.bad and a == av2 and m == lm2 and "DONE" in t, "I20: the camera holds exactly L19's state again")
    r, t, a, m = mp("L20", av3, lm3)
    ok(not r.bad and (a, m) == on(SI) and "DONE" in t, "L20 on a camera holding both: puts back L19's sites only, the S-I sites stay (the S-I put back is its own step)")
    r, t, a, m = mp("I19", av, lm0)
    ok(not r.bad and (a, m) == on(SI) and "DONE" in t, "I19 on a stock camera (without L19): its own sites only")
    r, t, a, m = mp("I19", av1, lm1)
    ok(not r.bad and (a, m) == on(V1, SI) and "DONE" in t, "I19 after N19 (--no-meta)")
    r, t, a, m = mp("I19", av2, lm2, pwrite_lost=[si["libmpr.so"][0][0]])
    ok(not r.bad and a == av2 and m == lm2 and "NOT DONE: a step failed; every site this run touched was put back" in t, "I19 with its libmpr.so write lost: everything it wrote put back")
    r, t, a, m = mp("I19", av2, lm2, stale=[si["av-cam.bin"][5][0]])
    ok(not r.bad and a == av2 and m == lm2 and "NOT DONE" in t, "I19 with the kernel's view not following a write: everything it wrote put back")
    for step, dn, (a0, m0) in (("I19", SI, (av2, lm2)), ("J19", SJ, (avm, lmm))):
        fsg = [(int(x["descriptor"]) * 0x90 + DESC + 0x28) for x in design(dn)["descriptors"]]
        for g in fsg + [UNIT + 0x20, CLIP + 0x50]:
            bad_av = bytearray(a0)
            bad_av[g] ^= 1
            r, t, a, m = mp(step, bytes(bad_av), m0)
            if r.bad or a != bytes(bad_av) or m != m0 or r.pwrites or r.map_writes:
                ok(False, "%s with the guard at %#x wrong: nothing is written" % (step, g))
                break
        else:
            ok(True, f"{step} with any one of its {len(fsg) + 2} av-cam.bin guards wrong (the {len(fsg)} profile keys, the 4K unit row, clip row 5): nothing is written")
        bad_lm = bytearray(m0)
        bad_lm[sts[dn]["libmpr.so"][0][0] - 4] ^= 1
        r, t, a, m = mp(step, a0, bytes(bad_lm))
        ok(not r.bad and a == a0 and m == bytes(bad_lm) and not r.pwrites and not r.map_writes, f"{step} with comb row 9's width not 3840: nothing is written")
    # J19 / J20: the S-I step with 29.97p (--rate30), in I19's place, after M19
    avj, lmj = on(V3, SJ)
    r, t, a, m = mp("J19", avm, lmm)
    ok(not r.bad and a == avj and m == lmj and "DONE" in t, f"J19 after M19 (--rate30): the {count(SJ)} S-I sites new, M19's and every other byte as they were")
    r, t, a, m = mp("J19", avj, lmj)
    ok(not r.bad and a == avj and m == lmj and not r.pwrites and not r.map_writes and "NOTHING TO DO" in t, "J19 again: nothing to do, no write")
    r, t, a, m = mp("J20", avj, lmj)
    ok(not r.bad and a == avm and m == lmm and "DONE" in t, "J20: the camera holds exactly M19's state again")
    r, t, a, m = mp("J19", av3, lm3)
    ok(not r.bad and (a, m) == on(V2, SJ) and "DONE" in t and not r.pwrites, "J19 on a camera holding L19 and I19: only the 29.97p S-I sites written (I19's sites are J19's)")
    r, t, a, m = mp("J20", av3, lm3)
    ok(not r.bad and a == av2 and m == lm2 and "DONE" in t, "J20 on a camera holding L19 and I19: the S-I sites stock again (J20 is the put back of either S-I version)")
    r, t, a, m = mp("M20", *on(V2, SI))
    ok(not r.bad and (a, m) == on(SI) and "DONE" in t, "M20 on a camera holding L19 and I19: the HS/S sites stock, the S-I sites stay (J20 is theirs)")
    r, t, a, m = mp("J20", av2, lm2)
    ok(not r.bad and a == av2 and m == lm2 and not r.pwrites and not r.map_writes and "NOTHING TO DO" in t, "J20 without an S-I step applied (--no-si): nothing to do, no write")
    # the put back's order J20, M20 from every applied state of the kit
    for label, state_ in (("L19 + I19", on(V2, SI)), ("N19 + I19", on(V1, SI)), ("M19 + J19", on(V3, SJ)), ("L19", on(V2)), ("N19", on(V1)), ("M19", on(V3))):
        r, t, a, m = mp("J20", *state_)
        r2, t2, a, m = mp("M20", a, m)
        ok(not r.bad and not r2.bad and a == av and m == lm0, f"J20 then M20 on a camera holding {label}: av-cam.bin and libmpr.so stock again, byte for byte")
    for label, path in (("FX30 kit L19 (ogfile2560_hs_s_fx30_v2)", HERE.parent / "helper_fx30/libJit_fx30_L19.so"),
                        ("FX3 kit L19 (ogfile2560_hs_s_fx3_v2)", HERE.parent / "helper_fx3/libJit_fx3_L19.so"),
                        ("FX3 kit I19 (ogfilesi2560_fx3_v1)", HERE.parent / "helper_fx3/libJit_fx3_I19.so"),
                        ("FX2 kit L19 (ogfile2560_hs_s_fx2_v2)", HERE.parent / "helper_fx2/libJit_fx2_L19.so"),
                        ("A1 kit L19 (ogfile2560_hs_s_a1_v2)", HERE.parent / "helper_a1/libJit_a1_L19.so"),
                        ("A1 kit I19 (ogfilesi2560_a1_v1)", HERE.parent / "helper_a1/libJit_a1_I19.so"),
                        ("A1 II kit L19 (ogfile2560_hs_s_a1m2_v2)", HERE.parent / "helper_a1m2/libJit_a1m2_L19.so"),
                        ("A6700 kit L19", HERE.parent / "helper_a6700/libJit_a6700_L19.so"),
                        ("A7 IV level 19 (ogfile2560_hs_s_v2)", HERE.parent / "helper/libJit_level19_ogfile2560_hs_s_v2.so"),
                        ("A7 IV level 19 (ogfilesi2560_v1)", HERE.parent / "helper/libJit_level19_ogfilesi2560_v1.so")):
        if path.is_file():
            r, t, a, m = mp("L19", av, lm0, libpath=path)
            ok(not r.bad and a == av and m == lm0 and not r.pwrites and not r.map_writes, f"{label} on an A7R V: nothing is written")
        else:
            print("NOTE  %s not built: skipped" % label)
    print("%d checks passed, %d failed" % (len(passed), len(fail)))
    print("ALL PASS" if not fail else "FAILED: %d" % len(fail))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
