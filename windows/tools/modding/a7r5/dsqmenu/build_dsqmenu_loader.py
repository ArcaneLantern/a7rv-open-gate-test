# SPDX-License-Identifier: GPL-3.0-only
# Based on Arcane Lantern's work (https://github.com/ArcaneLantern). Used by gen_pb_v3_a7r5.py for collect(): the sites of the design.
"""Camera LOADER for dsqmenu_v7_a7r5_v2 (A7R V 4.00) -- the De-Squeeze Display menu, delivered on the
self-reverting readcheck MP path (the engine the Pi has: OPT18 check / OPT19 apply / OPT20 putback),
reverting on battery pull. Offline; no camera writes here.

Unlike build_movie_selector_loader.py this does NOT relink a component: the block is already the final
self-contained cave image (assemble_block_a7r5.py -> dsqmenu_v7_a7r5_v2_block.bin, linked at CAVE_VA,
self-locating via self_base()). We only place it and emit the sparse MP site tables:

  * code cave  -> the stock 0xff run at CAVE_VA (0x3755b18, RX, VA==file offset, already mapped). The
                  block (header + code + 9 rows) fits the 4808-byte run. Delivered as 16-byte kind-1
                  chunks (stock 0xff -> block bytes).
  * data page  -> RW final-page slack past .bss at DATA_VA (0x8e83300; was 0x8e83000 = inside .bss, fixed 2026-12-07), zeroed at cold boot. NOT engine-delivered
                  and NOT seeded: the block initializes it in process RAM at menu-open. (That slack is
                  past p_filesz, so the engine cannot address it anyway.)
  * seg0 bytes -> the M-row (x25) and M-ckey (x6) static patches, RX kind-1 lm sites (VA==file off).
  * data bytes -> the M-desc (x3) + M-leaf-data (x1) static patches, RW kind-1 ld sites, and the five
                  leaf-callback pointers rebound into the block, RW kind-2 reloc-aware ld sites (the
                  live pointer holds base+stock; the engine adds the load base to verify and to write).
  * NOT delivered here: the 8 std::map tree reparents (the block self-delivers them via dsq_reparent)
                  and the 6 runtime label slots (the block mints and writes them via /proc/self/mem).

Apply order (the engine writes all of mp_lm forward, then all of mp_ld forward -- "data segment last";
putback reverses): guard, cave, the seg0 sites, then the custom-key group count 5->6 last in lm; then
the data-seg M-desc, the pointers, and the leaf row count 3->9 last in ld.

Every stock byte is asserted against the live 4.00 appFw.so (SHA 41bd8f4c); the helper writes nothing
if any differ. appFw.so is untrusted firmware, passed as an argument; no camera writes.

argv: stock out_header out_image   (out_image = patched appFw.so for the emulator; must be a new path)
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
STOCK_SHA = '41bd8f4cda1f44c7038912837737e1ce6a650065f2108061ada30e5c7f9ce7c7'
DESIGN_JSON = HERE / 'dsqmenu_v7_a7r5_v2.json'
BLOCK_BIN = HERE / 'dsqmenu_v7_a7r5_v2_block.bin'

RW_BIAS = 0x10000                      # RW VA = file offset + 0x10000 (LOAD[1])
RX_END = 0x500fbb7                     # LOAD[0] memsz (VA == file offset below this)
PAGE_TOP = 0x8e84000                   # top of the RW final mapped page
RW_FILE_END_VA = 0x5ceb100             # RW p_offset+p_filesz (+RW_BIAS); the data page lives past this

# Read-only version guard (same appFw invariant the v19r/movie builds check); kind 0, stock == changed.
GUARD_VA = 0x1b63300
# av-cam.bin read-only guard (same entry the proven v19r header carries); verifies the coprocessor image.
MP_AV_FIRST = 0x38a000
MP_AV_BYTES = 0x1000
AV_GUARD_OFF = 0x38ae28
AV_GUARD_BYTES = bytes((0x01, 0x00, 0x00, 0x00, 0x00, 0x0f, 0x00, 0x00,
                        0x70, 0x08, 0x00, 0x00, 0x17, 0x00, 0x00, 0x00))


def _parse_elf(data):
    SEC = struct.Struct('<IIQQQQIIQQ')
    soff, = struct.unpack_from('<Q', data, 40)
    size, num, strndx = struct.unpack_from('<HHH', data, 58)
    rows = [SEC.unpack_from(data, soff + i * size) for i in range(num)]
    names = data[rows[strndx][4]:rows[strndx][4] + rows[strndx][5]]
    nm = lambda o: names[o:names.index(0, o)].decode()
    return {nm(r[0]): (r[3], r[4], r[5]) for r in rows}     # name -> (addr, off, size)


def collect(stock, block, design):
    """Compute (mp_av, mp_lm, mp_ld) as lists of (va, len, kind, stock, changed, reloc_foff|None)."""
    image = bytearray(stock)
    cave_va = int(design['block']['cave_va'], 16)
    assert hashlib.sha256(block).hexdigest() == design['block']['sha256'], 'block sha != design'

    # .rela.dyn: map each R_AARCH64_RELATIVE pointer VA -> its addend file offset (for the emu image only).
    sections = _parse_elf(stock)
    ra, roff, rsz = sections['.rela.dyn']
    relocs = {}
    for off in range(roff, roff + rsz, 24):
        tgt, kind = struct.unpack_from('<QQ', image, off)
        if kind == 1027:
            relocs[tgt] = off + 16

    av = [(AV_GUARD_OFF, 16, 0, AV_GUARD_BYTES, AV_GUARD_BYTES, None)]

    lm, lm_last = [], []        # RX sites (VA == file off); lm_last = the apply_last count (last in lm)
    ld, ld_last = [], []        # RW sites (file off = VA - RW_BIAS); ld_last = the apply_last count

    # read-only version guard
    g = bytes(image[GUARD_VA:GUARD_VA + 4])
    lm.append((GUARD_VA, 4, 0, g, g, None))

    # code cave: stock 0xff -> block bytes, 16-byte kind-1 chunks
    assert all(b == 0xff for b in image[cave_va:cave_va + len(block)]), 'cave region is not all 0xff'
    for p in range(0, len(block), 16):
        ch = block[p:p + 16]
        lm.append((cave_va + p, len(ch), 1, b'\xff' * len(ch), ch, None))

    # PRV-3 preview redirect: the stock op-0x147 LCD options-table send `bl 0x352135c` at 0x352318c is
    # retargeted to the block's dsq_opt trampoline (cave_va + e_opt), which rewrites the LCD-16:9 row's dst
    # per d->last then tail-calls transmit 0x352135c. e_opt comes from the block header (offset 52, after the
    # 7 published entry words). RX kind-1 site; placed after the cave so the trampoline exists before it is
    # activated (putback reverses). No absolute appFw address is baked in -- only a PC-relative bl immediate.
    e_opt = struct.unpack_from('<I', block, 52)[0]
    assert e_opt and e_opt < len(block), 'block header e_opt out of range (%#x)' % e_opt
    REDIRECT_VA = 0x352318c
    STOCK_BL = bytes.fromhex('74f8ff97')                  # bl 0x352135c
    assert REDIRECT_VA <= RX_END and REDIRECT_VA not in relocs, 'redirect site bad'
    assert bytes(image[REDIRECT_VA:REDIRECT_VA + 4]) == STOCK_BL, 'op-0x147 send not stock bl 0x352135c'
    target = cave_va + e_opt
    imm = ((target - REDIRECT_VA) >> 2) & 0x03ffffff
    new_bl = struct.pack('<I', 0x94000000 | imm)
    lm.append((REDIRECT_VA, 4, 1, STOCK_BL, new_bl, None))

    # D2 trace (capture-only): availability-resolver entry redirect. The first instruction of the
    # resolver 0x1be12fc -- `ldr w1,[x0,#0x7c]` (01 7c 40 b9) -- is replaced with an unconditional
    # `b dsq_res_thunk` (cave_va + e_res). The thunk logs the resolver object's table ids/rows, re-runs
    # the displaced ldr, then branches back to 0x1be1300. e_res from block header offset 56. RX kind-1,
    # appended after the cave so the trampoline exists before it is activated; putback reverses. No
    # absolute appFw address is baked in -- only a PC-relative b immediate.
    e_res = struct.unpack_from('<I', block, 56)[0]
    assert e_res and e_res < len(block), 'block header e_res out of range (%#x)' % e_res
    RES_VA = 0x1be12fc
    STOCK_RES = bytes.fromhex('017c40b9')                 # ldr w1,[x0,#0x7c]
    assert RES_VA <= RX_END and RES_VA not in relocs, 'resolver site bad'
    assert bytes(image[RES_VA:RES_VA + 4]) == STOCK_RES, 'resolver entry not stock ldr w1,[x0,#0x7c]'
    res_target = cave_va + e_res
    res_imm = ((res_target - RES_VA) >> 2) & 0x03ffffff
    res_b = struct.pack('<I', 0x14000000 | res_imm)       # b (unconditional, no link)
    lm.append((RES_VA, 4, 1, STOCK_RES, res_b, None))

    # seg0 static patches (M-row, M-ckey): RX kind-1 lm. The apply_last one (ckey group count) goes last.
    for pt in design['patches']:
        if pt['kind'] in ('M-row', 'M-ckey'):
            va = int(pt['va'], 16)
            old, new = bytes.fromhex(pt['old']), bytes.fromhex(pt['new'])
            assert va <= RX_END, 'seg0 patch above RX end %#x' % va
            assert bytes(image[va:va + len(old)]) == old, 'M-row/ckey stock mismatch %#x' % va
            assert va not in relocs, 'seg0 kind-1 site is a reloc target %#x' % va
            (lm_last if pt.get('apply_last') else lm).append((va, len(old), 1, old, new, None))

    # data-seg static patches (M-desc) then the pointers then the leaf count (M-leaf-data, last in ld).
    for pt in design['patches']:
        if pt['kind'] == 'M-desc':
            va = int(pt['va'], 16)
            old, new = bytes.fromhex(pt['old']), bytes.fromhex(pt['new'])
            foff = va - RW_BIAS
            assert bytes(image[foff:foff + len(old)]) == old, 'M-desc stock mismatch %#x' % va
            assert va not in relocs, 'M-desc kind-1 site is a reloc target %#x' % va
            ld.append((va, len(old), 1, old, new, None))

    # the five leaf-callback pointers -> the block (RW kind-2, reloc-aware)
    for p in design['pointers']:
        va = int(p['va'], 16)
        assert va in relocs, 'pointer VA not a RELATIVE reloc %#x' % va
        old = struct.pack('<Q', int(p['old_target'], 16))
        # new target: a block offset (the 5 leaf callbacks) or a base-relative appFw VA (the D2
        # condition flip -> Sony's 0x1c5fe6c stub). Both are stored base-relative; the kind-2 engine
        # adds the load base to verify and to write.
        new = struct.pack('<Q', cave_va + p['new']['block'] if 'block' in p['new'] else int(p['new']['va'], 16))
        foff = va - RW_BIAS
        assert bytes(image[foff:foff + 8]) == old, 'pointer stock mismatch %#x' % va
        ld.append((va, 8, 2, old, new, relocs[va]))

    # the leaf row count 3 -> 9, written last
    for pt in design['patches']:
        if pt['kind'] == 'M-leaf-data':
            va = int(pt['va'], 16)
            old, new = bytes.fromhex(pt['old']), bytes.fromhex(pt['new'])
            foff = va - RW_BIAS
            assert bytes(image[foff:foff + len(old)]) == old, 'M-leaf-data stock mismatch %#x' % va
            assert va not in relocs
            ld_last.append((va, len(old), 1, old, new, None))

    return av, lm + lm_last, ld + ld_last


def emu_image(stock, lm, ld):
    """Same-size patched appFw.so for the base-0 emulator (file-resident edits only). The data page at
    DATA_VA is seeded by the block at runtime (BSS slack beyond p_filesz) -- not in this image."""
    image = bytearray(stock)
    for va, ln, kind, old, new, reloc in lm:
        if kind == 0:                                  # guard: verified, not written
            continue
        foff = va if va <= RX_END else va - RW_BIAS
        assert bytes(image[foff:foff + ln]) == old, 'lm stock mismatch %#x' % va
        image[foff:foff + ln] = new
    for va, ln, kind, old, new, reloc in ld:
        foff = va - RW_BIAS
        assert bytes(image[foff:foff + ln]) == old, 'ld stock mismatch %#x' % va
        image[foff:foff + ln] = new
        if reloc is not None:                          # base-0 emulator: the addend equals the final target
            assert bytes(image[reloc:reloc + ln]) == old
            image[reloc:reloc + ln] = new
    return bytes(image)


def _b16(bs):
    bs = bytes(bs) + b'\x00' * (16 - len(bs))
    return '{ ' + ','.join('0x%02x' % x for x in bs) + ' }'


def header(av, lm, ld, cave_va, data_va, build='dsqmenu_v7_a7r5_v2'):
    def row(s):
        va, ln, kind, old, new, reloc = s
        return '    { 0x%x, %d, %d, %s, %s },' % (va, ln, kind, _b16(old), _b16(new))
    av_lines = '\n'.join(row(s) for s in av)
    lm_lines = '\n'.join(row(s) for s in lm)
    ld_lines = '\n'.join(row(s) for s in ld)
    ld_foff = ', '.join('0x%xUL' % (va - RW_BIAS) for va, *_ in ld)
    mp_max = max(256, len(lm) + 8)
    # kind 2 (reloc-aware pointer) exists only in mp_ld and only in an engine built with MP_RELOC (AL readcheck.c + our merge):
    # the header asks for it itself, so a design with kind-2 sites cannot be built without the code that handles them.
    assert not any(s[2] == 2 for s in av + lm), 'kind-2 sites are only supported in mp_ld'
    reloc_line = ('#define MP_RELOC                              /* mp_ld has kind-2 (relocated pointer) sites */\n'
                  if any(s[2] == 2 for s in ld) else '')
    return f'''/* {build} (A7R V 4.00) -- De-Squeeze Display menu, camera loader (readcheck MP path).
 * Cave at 0x{cave_va:x} (the 0xff RX run) carries the self-contained block (header + code + 9 rows); it
 * self-locates (self_base() = &H - 0x{cave_va:x}) and keeps its data page at 0x{data_va:x} (RW final-page
 * slack, zeroed at cold boot, block-initialized -- NOT engine-delivered). The block self-delivers the 8
 * tree reparents and mints the 6 runtime labels; neither is an engine site. Static seg0 sites (M-row,
 * M-ckey) are RX kind-1; the leaf M-desc + the 5 callback pointers + the leaf row count are RW (pointers
 * kind-2 reloc-aware: the live pointer holds base+stock, the engine adds the load base). Two counts last:
 * custom-key group 5->6 (last in lm), leaf row count 3->9 (last in ld). Sparse byte diff of 41bd8f4c
 * appFw.so; RAM only; reverts on battery pull.
 */
#define MP_DESIGN "{build}"
#define MP_MAX {mp_max}                             /* cave delivered as 16-byte chunks (> default 96) */
#define MP_AV_FIRST 0x{MP_AV_FIRST:x}UL
#define MP_AV_BYTES 0x{MP_AV_BYTES:x}UL
#define MP_LM_ORDERED
#define MP_LD
{reloc_line}struct mp_site {{ u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; }};

static const struct mp_site mp_av[] = {{
{av_lines}
}};

/* apply order (MP_LM_ORDERED): guard, cave ({(len(lm))} entries incl. guard), seg0 M-row/M-ckey sites,
 * then the custom-key group count 5->6 last. Putback reverses. */
static const struct mp_site mp_lm[] = {{
{lm_lines}
}};

/* appFw.so data segment (mp_ld): off = ELF virtual address; mp_ld_foff[] = matching file offset.
 * kind 2 = reloc-aware (live pointer holds base+stock; engine adds the load base). Leaf row count last. */
static const struct mp_site mp_ld[] = {{
{ld_lines}
}};
static const u64 mp_ld_foff[] = {{ {ld_foff} }};
'''


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stock', type=Path)
    ap.add_argument('out_header', type=Path)
    ap.add_argument('out_image', type=Path, help='patched appFw.so for the emulator (new path)')
    ap.add_argument('--build', default='dsqmenu_v7_a7r5_v2',
                    help='build id: dsqmenu_v7_a7r5_v2 (stock geometry) or dsqmenu_v7_a7r5_v2og (open gate)')
    a = ap.parse_args()
    DESIGN_JSON, BLOCK_BIN = HERE / (a.build + '.json'), HERE / (a.build + '_block.bin')
    if a.out_image.exists():
        ap.error('use a new out_image path')
    stock = a.stock.read_bytes()
    if hashlib.sha256(stock).hexdigest() != STOCK_SHA:
        raise SystemExit('Requires original ILCE-7RM5 4.00 appFw.so')
    design = json.loads(DESIGN_JSON.read_text())
    block = BLOCK_BIN.read_bytes()
    assert design['design'] == a.build and hashlib.sha256(block).hexdigest() == design['block']['sha256'], \
        'design / block mismatch for %s' % a.build
    cave_va = int(design['block']['cave_va'], 16)
    data_va = int(design['block']['data_va'], 16)

    av, lm, ld = collect(stock, block, design)
    a.out_header.write_text(header(av, lm, ld, cave_va, data_va, a.build))
    a.out_image.write_bytes(emu_image(stock, lm, ld))

    cave_chunks = sum(1 for s in lm if s[2] == 1 and s[0] >= cave_va and s[0] < cave_va + len(block))
    print('cave %d B @ %#x (%d chunks)  data page @ %#x (block-seeded, not delivered)'
          % (len(block), cave_va, cave_chunks, data_va))
    print('mp_av %d  mp_lm %d  mp_ld %d  (ld kind-2 pointers: %d)'
          % (len(av), len(lm), len(ld), sum(1 for s in ld if s[2] == 2)))
    print('emulator image sha', hashlib.sha256(a.out_image.read_bytes()).hexdigest()[:16])
    print('header', a.out_header)
