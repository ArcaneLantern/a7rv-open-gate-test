/* SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 * A7R V port (De-Squeeze Display, dsqmenu_v7_a7r5_v3 / _v3og) of Arcane Lantern's dsqmenu block, 2026-12. */
/* dsqmenu_pp: the code block behind the De-Squeeze Display menu item on the A7C II menu branch (the FX2 1.01's appFw.so now; the A7C II
 * becomes a build entry of build/build_dsqmenu_pp.py later). Built by build/build_dsqmenu_pp.py, which writes pool.h for one build;
 * modding/FX2_PORT_DSQMENU.md.
 *
 * The A7 IV's dsqmenu_v7 (build/dsqmenu_v7/menu.c, modding/DSQMENU_V7.md) ported, same nine states and the same n/d:
 *   0 3:2 (fill)   1 2:1   2 2.25:1   3 2.4:1   4 2.55:1   (letterbox)   5 1.33V   6 1.5V   7 1.6V   8 1.7V   (pillarbox, a lens turned 90 degrees)
 * one setting for movie and stills (system modes 3 and 2), greyed in any other mode; the getter shows the state of the mode the camera is in
 * (movie: line B; stills: the constants SK). What is not the A7 IV's:
 *   lines    every coprocessor word at the build's own address (pool.h), checked against its cpapp-b.bin and its fit and ratio functions run
 *            in Unicorn. Line B is the branch's conditional form (`it eq; moveq.w lr, #n` / `it eq; moveq r0, #d`: the ratio function takes
 *            100/235 instead when a flag argument is set, which this block leaves alone). A word pair that straddles two 64-byte lines is two
 *            descriptors (one word each). There is no C3 routine on this body: the block alone writes the movie lines; the screen step (on
 *            the FX2 lcd32dsq_fx2_v1) leaves line A and the frame entries in the 3:2 state, so without it line A holds no state and the movie
 *            lines are refused (the stills lines do not depend on it).
 *   native   Sony's own De-Squeeze Display is shown on this body; while it is on, the coprocessor lays the picture out with its de-squeeze
 *            calculator instead of the ratio function these lines are in. The commit therefore first brings Sony's setting to Off with Sony's
 *            own leaf getter and commit (the stock callbacks of the leaf this block replaces), called as the menu calls them, the commit with
 *            the alias of Sony's Off row. Their first eight code words are checked first (nothing is called when one differs).
 *   rows     rows are 0xb8 bytes in the data segment; their condition and inhibit functions are pointers. The block has a fifth entry, the
 *            condition of the borrowed rows (always 1). Labels are written into the rows in the data segment through /proc/self/mem.
 * The block's header is first; the builder writes the entry offsets and the rows offset; the helper writes base and data.
 *
 * Freestanding and position independent: no relocations, no data section (pool.h holds only numbers and fixed char arrays).
 */
typedef unsigned long u64;
typedef unsigned int u32;
typedef unsigned short u16;

typedef void *(*dlsym_t)(void *handle, const char *name);
typedef u32 *(*mode_t_)(void);
typedef void (*layout_t)(void *in, void *out);
typedef u64 (*alloc_t)(u32 size, u32 *handle);
typedef u64 (*free_t)(u32 handle);
typedef u32 (*xfer_t)(u32 dir, u64 src, u64 dst, u32 size);
typedef int (*mktext_t)(void *table, const char *text, void *record_ptr);
typedef u32 (*sget_t)(void);
typedef void (*scommit_t)(u32 alias);

struct desc { u32 line; unsigned char base, ng, ncand, nw; u16 g, c; };
struct label { u32 row, text, help; char s[12]; };     /* a row (virtual address in appFw), its file's text and help ids, the label */
#include "pool.h"      /* MAGIC, the appFw / libObj offsets, STATES, NLABELS, NDESC, D_*, POOL[], DESC[], ALIAS[], LABELS[], G_*[] */

struct hdr {
    u32 magic, version;
    u64 base;                  /* load base of appFw.so in this process (helper) */
    u64 data;                  /* address of the data page (helper) */
    u32 e_avail, e_get, e_set, e_commit, rows, nrows;
    u32 e_cond, e_opt, e_res, og;      /* e_opt: op-0x147 preview trampoline dsq_opt (PRV-3). e_res: D2
                                        * resolver-entry trampoline dsq_res_thunk (off 56; loader reads it).
                                        * og (off 60): DSQ_OG_MAGIC in the open-gate build (assemble_block_a7r5.py
                                        * --opengate), 0 otherwise. Read at runtime from the cave's own bytes. */
};
#define DSQ_OG_MAGIC 0x3233474fu       /* "OG32": the block is for Arcane Lantern's open gate (3:2 sensor area) */
/* the data page: staged, gets, commits, last; label (0 not tried, 9 in progress, 1 done, 2 libObj not found or not the expected code, 3 no
 * record made, 4 a row not as expected, 5 a write failed), the first label's id; native: the last Sony-setting step (0 already Off, 1 turned
 * Off, 2 Sony's code not as expected, 3 still on after its commit, 4 not tried: refused), natives: how often it turned Sony's setting Off;
 * the RecordPtrs (two words each), never released */
struct data { u32 staged, gets, commits, last, label, label_id, native, natives, preview, reparent; u64 rec[2 * NLABELS]; };

__attribute__((section(".text.0hdr"), used)) static const volatile struct hdr H = { MAGIC, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

/* Self-contained addressing (MP engine delivers a flat cave; it does NOT fix H.base/H.data up).
 * The cave is installed into a stock 0xff RX run at DSQ_CAVE_VA, so at runtime its load address is
 * appFw_base + DSQ_CAVE_VA. &H is PC-relative under -fPIE, so it resolves to that same runtime
 * address; subtracting DSQ_CAVE_VA recovers the appFw load base with no helper and no relocation.
 * The data lives in writable final-page slack (zeroed at cold boot), at base + DSQ_DATA_VA.
 * 2026-12-07 FIX: DSQ_DATA_VA was 0x8e83000, but .bss ends at 0x8e832c0 (memsz end): struct data overlapped
 * the last 0x88 bytes of lib::create_thread's thread table (0x8e82298, 78 x 0x30, lib_thread.cpp) = thread
 * ids 71..74 (priority, handle, entry fn). Now 0x8e83300 (past .bss, in the page's zero slack, as the
 * earlier movie_selector used); the two rings keep their absolute VAs (0x8e83800 / 0x8e83d40). */
#ifndef DSQ_CAVE_VA
#define DSQ_CAVE_VA 0x3755b18UL
#endif
#ifndef DSQ_DATA_VA
#define DSQ_DATA_VA 0x8e83300UL
#endif
/* TRACE instrument (PREVIEW_REWIRE_SPEC: locate the 0x815 value-window gate). The availability resolver
 * (0x1be12fc) is redirected to dsq_res_thunk, which logs each DISTINCT resolver object into a ring at the
 * data page +DSQ_CAP_RES_OFF; the level-18 reader (built with -DDSQ_CAP_VA) dumps it. Read-only; menu
 * behavior unchanged. (The earlier dsq_commit frame-chain capture is removed -- it has served its purpose.) */
#ifdef DSQ_PB
/* PB build (dsqmenu_v7_a7r5_v3*, Arcane Lantern's readcheck.c levels 36/37/38): the helper maps the block in an anonymous
 * read+execute mapping and writes H.base (appFw.so's load base) and H.data (a fresh zeroed read+write page), exactly as AL's own
 * dsqmenu blocks expect. No cave, no fixed data address. */
static inline u64 self_base(void) { return H.base; }
#define DATA() ((volatile struct data *)H.data)
#else
static inline u64 self_base(void) { return (u64)&H - DSQ_CAVE_VA; }
#define DATA() ((volatile struct data *)(self_base() + DSQ_DATA_VA))
#endif

#define FN(type, addr) ((type)(self_base() + (addr)))

#define NONE 99u
#define ANY 98u
#define READ 97u

static inline long sc1(long n, long a)
{
    register long x8 __asm__("x8") = n, x0 __asm__("x0") = a;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory", "cc");
    return x0;
}
static inline long sc3(long n, long a, long b, long c)
{
    register long x8 __asm__("x8") = n, x0 __asm__("x0") = a, x1 __asm__("x1") = b, x2 __asm__("x2") = c;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory", "cc");
    return x0;
}
static inline long sc4(long n, long a, long b, long c, long d)
{
    register long x8 __asm__("x8") = n, x0 __asm__("x0") = a, x1 __asm__("x1") = b, x2 __asm__("x2") = c, x3 __asm__("x3") = d;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory", "cc");
    return x0;
}

static u32 sysmode(void)
{
    u32 *m = FN(mode_t_, APPFW_SYSTEM_MODE)();
    return m ? *m : 0;
}

/* The selection store. This is the RAM-only A7R V build: the coprocessor preview transform (the full
 * dsqmenu_v7 block's /dev/mem + sen_dma_transfer path, plus the POOL/DESC geometry) is removed, so the
 * block opens no /dev/mem and carries no DMA. The selection lives in the data page: READ returns the
 * stored state; a target is stored and echoed. The picture de-squeeze will be reintroduced later
 * through the stock Movie serializer (not DMA); the removed path is in git history (pre-RAM-only). */
__attribute__((noinline)) static u32 lines(u32 target)
{
    volatile struct data *d = DATA();
    if (target == READ) return d->last < STATES ? d->last : 0;
    d->last = target;
    return target;
}

/* The labels: one runtime text record per entry (libObj's own maker), each id written into its row's text and help. Returns the label code. */
__attribute__((noinline)) static u32 label_make(void)
{
    static const char s_inst[] = "_ZN2ux6resmgr15ResourceManager15sys_getInstanceEv";
    static const char s_pm[] __attribute__((aligned(8))) = "/proc/self/mem";
    volatile struct data *d = DATA();
    u64 a = (u64)FN(dlsym_t, APPFW_DLSYM)(0, s_inst);
    u64 lb = a - LIBOBJ_INST;
    if (!a || (lb & 0xfff)) return 2;
    for (u32 k = 0; k < 7; k++)
        if (((const volatile u32 *)(lb + LIBOBJ_INST))[k] != G_INST[k]) return 2;
    for (u32 k = 0; k < 8; k++)
        if (((const volatile u32 *)(lb + LIBOBJ_MKTEXT))[k] != G_MKTEXT[k]) return 2;
    u64 impl = *(const volatile u64 *)(lb + LIBOBJ_IMPL);
    u64 table = impl ? *(const volatile u64 *)(impl + 0x20) : 0;
    if (!table) return 3;
    for (u32 k = 0; k < NLABELS; k++) {                                  /* every row as expected before anything is made or written */
        u64 row = self_base() + LABELS[k].row;
        u32 t = *(const volatile u32 *)(row + 8), h = *(const volatile u32 *)(row + 0x10);
        if (!(t == LABELS[k].text || (t >> 24) == 1) || !(h == LABELS[k].help || (h >> 24) == 1)) return 4;
    }
    long fd = sc3(56, -100, (long)s_pm, 2);                                 /* openat(AT_FDCWD, "/proc/self/mem", O_RDWR) */
    if (fd < 0) return 5;
    u32 code = 1;
    for (u32 k = 0; k < NLABELS && code == 1; k++) {
        int id = ((mktext_t)(lb + LIBOBJ_MKTEXT))((void *)table, LABELS[k].s, (void *)&d->rec[2 * k]);
        if (id == -1 || ((u32)id >> 24) != 1) { code = 3; break; }
        if (!k) d->label_id = (u32)id;
        volatile u32 v = (u32)id;
        u64 row = self_base() + LABELS[k].row;
        if (sc4(68, fd, (long)&v, 4, (long)(row + 8)) != 4 || sc4(68, fd, (long)&v, 4, (long)(row + 0x10)) != 4) code = 5;
    }
    sc1(57, fd);
    return code;
}

/* The group reparents the proven dsqmenu_v7 design delivers through the MP engine's tree engine. On the
 * A7R V we deliver them from the block itself (in-process RAM writes) because the kit's MP engine cannot
 * walk a std::map. Each entry is a value in a tree the start-up code built: root at container+0x10, node
 * key +0x20, value +0x24, left +0x10 / right +0x18 -- walked exactly as the library's own lookup walks it
 * (see upstream_c2/readcheck.c pb_tree). Six donor option->group (0xDC4..0xDC9 into De-Squeeze's group
 * 1066) + two Finder-Magnification event->menu-id (1051 -> 1066). Container at self_base() + va; the node
 * pointers inside are absolute runtime (heap) addresses. Values MUST match the design's trees[]. */
#ifndef DSQ_PB                           /* PB build: the eight values are pb_trees entries of the design (the helper writes them) */
struct reparent { u32 va; int key, old, newv; };
static const struct reparent REPARENT[8] = {
    { 0x75460a0, 34996396, 1051, 1066 },   /* Finder-Mag press  -> De-Squeeze menu id */
    { 0x75460a0, 34996397, 1051, 1066 },   /* Finder-Mag release -> De-Squeeze menu id */
    { 0x7545fe0, 3524, 1121, 1066 },       /* option 0xDC4 -> De-Squeeze group */
    { 0x7545fe0, 3525, 1121, 1066 },       /* option 0xDC5 */
    { 0x7545fe0, 3526, 1121, 1066 },       /* option 0xDC6 */
    { 0x7545fe0, 3527, 1121, 1066 },       /* option 0xDC7 */
    { 0x7545fe0, 3528, 1121, 1066 },       /* option 0xDC8 */
    { 0x7545fe0, 3529, 1121, 1066 },       /* option 0xDC9 */
};

/* Walk each container's red-black tree to the entry's key; only if the node still holds the stock group
 * set it to the De-Squeeze group. Returns how many of the eight hold the new value afterwards (already
 * set counts). A node not found, or holding neither the stock nor the new value, is left untouched. */
__attribute__((noinline)) static u32 dsq_reparent(void)
{
    u32 done = 0;
    for (u32 i = 0; i < 8; i++) {
        const struct reparent *t = &REPARENT[i];
        volatile int *slot = 0;
        u64 n = *(const volatile u64 *)(self_base() + t->va + 0x10);     /* root */
        for (u32 steps = 0; n && steps < 64; steps++) {
            int k = *(const volatile int *)(n + 0x20);
            if (k == t->key) { slot = (volatile int *)(n + 0x24); break; }
            n = *(const volatile u64 *)(n + (t->key < k ? 0x10 : 0x18));
        }
        if (!slot) continue;
        if (*slot == t->old) *slot = t->newv;
        if (*slot == t->newv) done++;
    }
    return done;
}
#endif

/* Once, on the first call of any entry but the condition. */
static void label(void)
{
    volatile struct data *d = DATA();
    if (d->label) return;
    d->label = 9;
    d->label = label_make();
#ifndef DSQ_PB
    d->reparent = dsq_reparent();
#endif
}

static u32 shooting(void)
{
    u32 m = sysmode();
    return m == 2 || m == 3;
}

/* Sony's own De-Squeeze Display to Off (see the head of this file): 0 it was Off, 1 turned Off, 2 Sony's getter or commit is not the file's
 * code (nothing called), 3 still on after Sony's commit. */
__attribute__((noinline)) static u32 native_off(void)
{
    for (u32 k = 0; k < 8; k++)
        if (((const volatile u32 *)(self_base() + SONY_GET))[k] != G_SGET[k] || ((const volatile u32 *)(self_base() + SONY_COMMIT))[k] != G_SCOMMIT[k])
            return 2;
    if (!FN(sget_t, SONY_GET)()) return 0;
    FN(scommit_t, SONY_COMMIT)(OFF_ALIAS);
    return FN(sget_t, SONY_GET)() ? 3 : 1;
}

/* ---- PRV-3: menu-gated live-preview rewire (the proven opt_hook, merged into the block) ----------
 * The stock op-0x147 LCD options-table send at 0x352318c is redirected (by the loader) to dsq_opt, the
 * naked trampoline below. dsq_opt preserves the serializer ABI (x0-x4, x30), calls dsq_hook_c with the
 * 584-byte packet, then tail-branches to the stock serializer transmit (0x352135c). No DMA, no /dev/mem:
 * the options table is rewritten in place and rides the live compositor -- the exact mechanism owner
 * watched desqueeze the LCD live in dsq_opt_a7r5_v1 (PREVIEW_REWIRE_SPEC §3a). What is NOT v1: the rewrite
 * follows OUR stored selection d->last (v1 was unconditional; v6 read Sony's store):
 *   last==0 (3:2) or out of range  -> no rewrite (stock framing restored on the next publish); in the
 *                                     open-gate build, last==0 -> the whole panel (see dsq_hook_c);
 *   last 1..4 (letterbox)          -> narrow the LCD-16:9 row's dst HEIGHT, centred (x/w kept);
 *   last 5..8 (V, lens turned 90)  -> narrow its dst WIDTH, centred (y/h kept; open-gate build: y=0, h=480).
 * Geometry is computed from the row's OWN stock dst, so it is correct whether this body's 16:9 LCD row is
 * 404 or 360 high (§3b); for a 404 row it reproduces Arcane Lantern's dsqmenu_v7 rectangles. Gated on Movie
 * (sysmode()==3), LCD-only row (flags==1); side-effect-free (never calls label()). No notify in dsq_commit:
 * notify(0x815) does not republish this table (§3c); the selection lands on the next natural publish
 * (eye-sensor/DISP, or a Playback round trip), exactly as the confirmed v1/v6 relied on. */

/* per-state (1..8) factor p/q.  letterbox: new_h = evenUp(h0*p/q);  V: new_w = evenDown(w0*p/q).
 * letterbox p/q = (16*n)/(9*d) from AL RATIOS n/d; V p/q = w0-fraction (3/4, 2/3, 5/8, 10/17). */
static const u16 DSQ_P[STATES]   = { 0, 16, 64, 80, 320,  3, 2, 5, 10 };
static const u16 DSQ_Q[STATES]   = { 0, 18, 81, 108, 459, 4, 3, 8, 17 };
static const unsigned char DSQ_V[STATES] = { 0, 0, 0, 0, 0, 1, 1, 1, 1 };   /* 1 => V (width), else letterbox (height) */

/* OPEN-GATE BUILD (H.og == DSQ_OG_MAGIC; dsqmenu_v7_a7r5_v2og). Under Arcane Lantern's open gate the 16:9 live
 * view holds the whole 3:2 sensor area (squeezed 32/27), so a picture of the true sensor aspect fills the 3:2
 * panel's whole 640x480 grid. That changes two things, and only two (AL's own open-gate rectangles,
 * movie_selector.c dsq_movie_destinations[]):
 *   state 0 (3:2)  -> explicit (0,0,640,480): the whole sensor area, correct with or without the S16 lcdfill
 *                     step (with S16 it equals S16's automatic fill; without it, it replaces the 16:9 letterbox);
 *   V (5..8)       -> width narrowed from the FULL panel (0,0,640,480): y=0, h=480 (the stock 404 row would
 *                     squeeze the 3:2 picture by 480/404 = 1.19x).
 * Letterbox states 1..4 are unchanged: h = 404*p/q = 720/R is the target aspect R on the 3:2 panel whatever
 * the source, and equals AL's open-gate rectangles (360/320/300/282). The stock build (H.og == 0) is unchanged.
 * There is no runtime open-gate detector: every open-gate change lives in coprocessor RAM, which this block
 * never reads (no /dev/mem). The build is chosen to match the kit run (apply = open gate -> dsqv2og). */
__attribute__((used, noinline)) static void dsq_hook_c(unsigned char *buf)
{
    volatile struct data *d = DATA();
    u32 sel = d->last;
    u32 og = H.og == DSQ_OG_MAGIC;
    if (sel >= STATES || (sel < 1 && !og)) return;                /* invalid, or stock-build Off: leave the table stock */
    if (sysmode() != 3) return;                                    /* Movie only (owner: Movie first) */
    if (*(const volatile u16 *)(buf + 2) != 0x147) return;         /* op field */

    unsigned char *found = 0;
    for (unsigned char *row = buf + 8; row < buf + 584; row += 32) {
        if (row[0] != 1 || row[1] != 1 || row[3] != 1) continue;   /* LCD-only, automatic, 16:9 */
        const volatile u16 *s = (const volatile u16 *)(row + 4);   /* src */
        if (s[0] || s[1] || s[2] != 640 || s[3] != 480) continue;  /* src must be full (0,0,640,480) */
        const volatile u16 *q = (const volatile u16 *)(row + 12);  /* dst */
        if (q[0] != 0 || q[2] != 640 || !((q[1] == 38 && q[3] == 404) || (q[1] == 60 && q[3] == 360)))
            continue;
        if (found) return;                                         /* >1 match: refuse (send unchanged) */
        found = row;
    }
    if (!found) return;

    volatile u16 *dst = (volatile u16 *)(found + 12);
    u32 x0 = dst[0], y0 = dst[1], w0 = dst[2], h0 = dst[3];
    if (og && (sel == 0 || DSQ_V[sel])) {                         /* open gate: the 3:2 sensor area = the whole panel */
        x0 = 0; y0 = 0; w0 = 640; h0 = 480;
    }
    u32 p = DSQ_P[sel], q = DSQ_Q[sel];
    if (sel == 0) {                                               /* open gate 3:2: the whole panel, explicit */
        dst[0] = (u16)x0; dst[1] = (u16)y0; dst[2] = (u16)w0; dst[3] = (u16)h0;
    } else if (DSQ_V[sel]) {                                      /* V: narrow width, round DOWN to even */
        u32 w = (w0 * p / q) & ~1u;
        if (w == 0 || w > w0) return;
        dst[0] = (u16)(x0 + (w0 - w) / 2);
        dst[1] = (u16)y0;
        dst[2] = (u16)w;
        dst[3] = (u16)h0;
    } else {                                                      /* letterbox: narrow height, round UP to even */
        u32 h = ((h0 * p / q) + 1) & ~1u;
        if (h == 0 || h > h0) return;
        dst[1] = (u16)(y0 + (h0 - h) / 2);
        dst[3] = (u16)h;
    }
    found[1] = 0;                                                 /* mode: automatic -> explicit */
}

/* Naked trampoline: entered via the loader's redirect at 0x352318c (replacing `bl 0x352135c`).
 * On entry x0-x4 = serializer args, x1 = &packet, x30 = return into the sender. Preserve them across
 * the C call, then tail-branch to transmit = self_base()+0x352135c (PC-relative via &H, no absolute
 * appFw address -- the same safe addressing self_base()/FN() use). x16/x17 (IP0/IP1) are scratch. */
__asm__(
    "   .text\n"
    "   .globl dsq_opt\n"
    "   .type  dsq_opt, %function\n"
    "dsq_opt:\n"
    "   stp x0, x1, [sp, #-0x30]!\n"
    "   stp x2, x3, [sp, #0x10]\n"
    "   stp x4, x30, [sp, #0x20]\n"
    "   mov x0, x1\n"
    "   bl  dsq_hook_c\n"
    "   ldp x4, x30, [sp, #0x20]\n"
    "   ldp x2, x3, [sp, #0x10]\n"
    "   ldp x0, x1, [sp], #0x30\n"
    "   adrp x16, H\n"
    "   add  x16, x16, :lo12:H\n"          /* x16 = &H (runtime) */
#ifdef DSQ_PB
    "   ldr  x16, [x16, #8]\n"             /* x16 = H.base = appFw load base (the helper wrote it) */
#else
    "   movz x17, #0x5b18\n"
    "   movk x17, #0x375, lsl #16\n"       /* x17 = DSQ_CAVE_VA 0x3755b18 */
    "   sub  x16, x16, x17\n"              /* x16 = appFw load base */
#endif
    "   movz x17, #0x135c\n"
    "   movk x17, #0x352, lsl #16\n"       /* x17 = transmit off 0x352135c */
    "   add  x16, x16, x17\n"
    "   br   x16\n"
);

/* ---- D2 TRACE (capture-only): availability-resolver object capture -------------------------------
 * The resolver 0x1be12fc(obj) decides a menu item's availability status from a per-(setting,value)
 * object: count = [obj+0x7c], key-id = [obj+0x6c], table-id = [obj+0x78] (all halfwords/words the
 * resolver itself dereferences), and the live key->result table base = *(0x5069238 + table-id*8)
 * (a relocated pointer; the resolver reaches it the same way via helper 0x1c5ff50). Logging the three
 * ids + the first rows lets us read the (static) table offline and see which De-Squeeze values route
 * "real" (non-0x335). Browsing the De-Squeeze menu exercises this for its rows. Additive, read-only,
 * bounded: every deref here is a strict subset of what stock already reads at this object, plus one
 * guarded static-array read. Ring at the data page +DSQ_CAP_RES_OFF; records never released. */
#define DSQ_CAP_RES_OFF 0x500u        /* resolver ring at DSQ_DATA_VA +0x500 = absolute 0x8e83800 (unchanged) */
#define DSQ_RES_RECS 40u              /* ring capacity; record = 8 u32 = 32 bytes; 4+40*32 = 1284 B -> ends 0xD04 */
#define DSQ_RES_ARR 0x5069238UL       /* static (relocated) table-base array, indexed by table-id */
/* INSTRUMENT v2 (full-9 deep RE): the earlier capture bounded `obj` to appFw's own mapping
 * ([b+0x1000, b+0x10000000)), which SKIPS heap-allocated per-value objects -- the documented residual
 * (two captures saw only the in-image parent). This version accepts ANY non-null `obj` (the resolver is
 * only ever entered with a valid object, so the derefs the resolver itself performs are safe), logs the
 * FULL 64-bit object and table-base addresses (heap or image), and dedups on the full pointer. If the
 * key-selector greys per value via the resolver, the per-value (likely heap) objects now appear here
 * alongside the in-image parent; if nothing new appears, the resolver is definitively not the window gate.
 * record (8 u32): {obj_lo, obj_hi, keyid|tid<<16, cnt, base_lo, base_hi, row0_key@+0x64, row0_result@+0x00} */
#ifndef DSQ_PB
__attribute__((used, noinline)) void dsq_res_log(u64 obj)
{
    u64 b = self_base();
    volatile u32 *cap = (volatile u32 *)(b + DSQ_DATA_VA + DSQ_CAP_RES_OFF);
    u32 n = cap[0];
    if (n >= DSQ_RES_RECS) return;                                 /* ring full */
    if (obj < 0x10000u) return;                                    /* null-ish guard only (heap allowed) */
    u32 ol = (u32)obj, oh = (u32)(obj >> 32);
    for (u32 j = 0; j < n; j++)                                    /* DEDUP on the full 64-bit object */
        if (cap[1u + j * 8u] == ol && cap[1u + j * 8u + 1u] == oh) return;
    u32 cnt = *(const volatile u32 *)(obj + 0x7c);                 /* resolver reads +0x7c next */
    if (cnt == 0u || cnt > 4096u) return;                          /* sanity (wide) */
    u32 keyid = *(const volatile u16 *)(obj + 0x6c);
    u32 tid   = *(const volatile u16 *)(obj + 0x78);
    u64 base = 0; u32 r0k = 0, r0r = 0;
    if (tid < 0x400u) {                                            /* bound tid before indexing the static array */
        base = *(const volatile u64 *)(b + DSQ_RES_ARR + (u64)tid * 8u);
        if (base >= 0x10000u) {                                    /* valid pointer: mirror the resolver's own reads */
            r0k = *(const volatile u32 *)(base + 0x64);            /* row0 key    @+0x64 */
            r0r = *(const volatile u32 *)(base + 0x00);            /* row0 result @+0x00 */
        }
    }
    volatile u32 *r = cap + 1u + n * 8u;
    r[0] = ol;                                                     /* object address (full 64-bit) */
    r[1] = oh;
    r[2] = (keyid & 0xffffu) | (tid << 16);                        /* keyid (lo16) | tableid (hi16) */
    r[3] = cnt;
    r[4] = (u32)base;                                              /* table base (full 64-bit) */
    r[5] = (u32)(base >> 32);
    r[6] = r0k;
    r[7] = r0r;
    cap[0] = n + 1u;
}

/* Naked trampoline for the resolver-entry redirect (0x1be12fc). Entered via `b` (so x30 = the
 * resolver's own caller, preserved untouched). x0 = resolver object. Preserve x0-x4,x30 across the C
 * call, re-execute the displaced `ldr w1,[x0,#0x7c]`, then branch to the resolver body at 0x1be1300
 * (PC-relative via &H - DSQ_CAVE_VA; no absolute appFw address). x16/x17 scratch. */
__asm__(
    "   .text\n"
    "   .globl dsq_res_thunk\n"
    "   .type  dsq_res_thunk, %function\n"
    "dsq_res_thunk:\n"
    "   stp x0, x1, [sp, #-0x30]!\n"
    "   stp x2, x3, [sp, #0x10]\n"
    "   stp x4, x30, [sp, #0x20]\n"
    "   bl  dsq_res_log\n"                 /* x0 already = resolver object */
    "   ldp x4, x30, [sp, #0x20]\n"
    "   ldp x2, x3, [sp, #0x10]\n"
    "   ldp x0, x1, [sp], #0x30\n"
    "   ldr w1, [x0, #0x7c]\n"             /* displaced original instruction */
    "   adrp x16, H\n"
    "   add  x16, x16, :lo12:H\n"          /* x16 = &H (runtime) */
    "   movz x17, #0x5b18\n"
    "   movk x17, #0x375, lsl #16\n"       /* x17 = DSQ_CAVE_VA 0x3755b18 */
    "   sub  x16, x16, x17\n"              /* x16 = appFw load base */
    "   movz x17, #0x1300\n"
    "   movk x17, #0x1be, lsl #16\n"       /* x17 = return VA 0x1be1300 (insn after the displaced ldr) */
    "   add  x16, x16, x17\n"
    "   br   x16\n"
);
#else
/* PB build: the leaf-node availability condition pointer (0x5848fa8) goes to Sony's always-1 stub 0x1c5fe6c. AL's pb_ptr can only
 * target the block, so the pointer targets this three-instruction trampoline, which tail-branches to H.base + 0x1c5fe6c. */
__asm__(
    "   .text\n"
    "   .globl dsq_cond_stub\n"
    "   .type  dsq_cond_stub, %function\n"
    "dsq_cond_stub:\n"
    "   adrp x16, H\n"
    "   add  x16, x16, :lo12:H\n"
    "   ldr  x16, [x16, #8]\n"             /* H.base */
    "   movz x17, #0xfe6c\n"
    "   movk x17, #0x1c5, lsl #16\n"       /* 0x1c5fe6c */
    "   add  x16, x16, x17\n"
    "   br   x16\n"
);
#endif

/* +0xa8 and the nine rows' inhibit functions (+0x98): nonzero greys. Movie and stills; greyed in any other mode. */
u32 dsq_avail(void)
{
    label();
    return !shooting();
}

/* +0x58 of the six borrowed rows: the row is shown (Sony's own rows use a function that returns 1). */
u32 dsq_cond(void)
{
    return 1;
}

/* D2 FULL-9 (confirmed on body 2026-12-06): Sony's 0x815 setting hard-claims wire values {0,1,2} (keyed
 * on the record +0x34 selector value, NOT the alias -- proven: natives on 9/10/11 gave "disabled"/no Log,
 * natives on 0/1/2 gave Log error). So the 3 native rows carry +0x34 = 9/10/11 (out of Sony's claimed
 * range, like the donors at 3..8), and the block maps wire<->state so the geometry/state space (0..8) is
 * unchanged. The earlier 9/10/11 build failed ONLY because the leaf count was 9 -> 9/10/11 were outside
 * the selectable window (value < count); this build bumps the leaf count to 12 (9->12) so 9/10/11 are
 * in-window and selectable. Wire range is contiguous [3, 3+STATES) = [3,11]. */
static inline u32 st2wire(u32 s) { return s < 3u ? s + 9u : s; }    /* 0->9 1->10 2->11; 3..8 unchanged */
static inline u32 wire2st(u32 w) { return w >= 9u ? w - 9u : w; }   /* inverse; valid wire in [3,11] */

/* +0x78: the wire value staged while browsing, else the wire value of the state held now. */
u32 dsq_get(void)
{
    volatile struct data *d = DATA();
    label();
    u32 s = d->staged;
    d->gets++;
    if (s) return st2wire(s - 1);                     /* s-1 is the staged state -> its wire value */
    u32 now = lines(READ);
    d->last = now;
    return st2wire(now < STATES ? now : 0);           /* radio matches the row's +0x34 wire value */
}

/* +0x80: the menu stages the browsed value (a wire selector value); stored as its state. Full-9:
 * valid wire range is [3, 3+STATES) = [3,11] (3..8 donors, 9/10/11 natives). */
void dsq_set(u32 raw)
{
    label();
    if (raw >= 3u && raw < 3u + STATES) DATA()->staged = wire2st(raw) + 1;
}

/* D2 commit-path capture. When a row is confirmed, record what the block did -- alias, the matched
 * state t, native_off() result n, the lines(t) result r, shooting(), and the running commit count --
 * into a ring at the data page +DSQ_CAP_CMT_OFF. Full-9: this confirms the 3 natives (now on wire
 * 9/10/11, aliases 0xCC9/CCA/CCB) reach our dsq_commit and apply states 0/1/2, instead of Sony
 * claiming them. Additive, bounded, read-only to firmware state. */
#define DSQ_CAP_CMT_OFF 0xA40u        /* commit ring at DSQ_DATA_VA +0xA40 = absolute 0x8e83d40 (unchanged; resolver ring ends 0x8e83d04) */
_Static_assert(sizeof(struct data) <= DSQ_CAP_RES_OFF, "struct data runs into the resolver ring");
#define DSQ_CMT_RECS 12u
_Static_assert(DSQ_CAP_CMT_OFF + 4u + 12u * 24u <= 0x1000u, "the commit ring must fit the one data page");              /* record = 6 u32 = 24 bytes; 4 + 12*24 = 292 B -> ends 0xE64 */
__attribute__((used, noinline)) static void dsq_commit_log(u32 alias, u32 t, u32 n, u32 r, u32 sh)
{
#ifdef DSQ_PB
    volatile u32 *c = (volatile u32 *)((u64)DATA() + DSQ_CAP_CMT_OFF);   /* the helper's data page (one page) */
#else
    volatile u32 *c = (volatile u32 *)(self_base() + DSQ_DATA_VA + DSQ_CAP_CMT_OFF);
#endif
    u32 m = c[0];
    if (m >= DSQ_CMT_RECS) return;
    volatile u32 *e = c + 1u + m * 6u;
    e[0] = alias; e[1] = t; e[2] = n; e[3] = r; e[4] = sh; e[5] = DATA()->commits;
    c[0] = m + 1u;
}

/* +0x88: the confirmed row's alias -> the state, written for movie and stills (in either of the two modes), after Sony's own setting is
 * brought to Off. The native apply ignores the result; the stage is always cleared. */
u32 dsq_commit(u32 alias)
{
    volatile struct data *d = DATA();
    label();
    u32 t = NONE;
    for (u32 k = 0; k < STATES; k++)
        if (ALIAS[k] == alias) t = k;
    d->staged = 0;
    d->commits++;
    if (t >= STATES || !shooting()) {
        d->native = 4;
        dsq_commit_log(alias, t, 4u, NONE, shooting());
        return 0;
    }
    u32 n = native_off();
    d->native = n;
    if (n == 1) d->natives++;
    u32 r = lines(t);
    d->last = r;
    dsq_commit_log(alias, t, n, r, 1u);
    return r == t;
}
