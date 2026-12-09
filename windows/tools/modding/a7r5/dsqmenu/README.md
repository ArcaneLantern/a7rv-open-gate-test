# De-Squeeze Display for the A7R V 4.00 (`dsqmenu_v7_a7r5_v3`, `dsqmenu_v7_a7r5_v3og`)

A port of Arcane Lantern's A7 IV `dsqmenu_v7` (and its A7C II block, `dsqmenu_c2_v1`) to the A7R V. It adds
**MENU > Setup > Display Option > De-Squeeze Display** with nine ratios, and the rear-screen preview shows the picture
unsqueezed. It changes the display only: the recording is not changed (desqueeze in post).

It is delivered by `helper/readcheck.c` levels 36/37/38 exactly as the Big 6 is (no engine change):

| step | level | library | header |
|---|---|---|---|
| A36 / A37 / A38 | check / apply / put back | `libJit_a7r5_A3x.so` | `expected_pb_dsqmenu_v7_a7r5_v3.h` (stock gate) |
| O36 / O37 / O38 | check / apply / put back | `libJit_a7r5_O3x.so` | `expected_pb_dsqmenu_v7_a7r5_v3og.h` (open gate: 3:2 preview rectangles) |

Each header: 52 `appFw.so` sites (an ELF-header guard and a version guard; a 40-byte preview stub in a run of 0xff bytes and the
branch at 0x352318c that calls it; 34 option-row and custom-key sites; 12 label slots the block fills at run time), 5 data words,
9 pointers into a 3856-byte block that the library maps itself, and 8 menu-tree links. The stub calls Sony's original routine
until the pointer it reads is rebound, so every point of the apply and the put back is safe.

## On the body (A7R V, firmware 4.00, 2026-12-09)

- Stock gate: A36 READY, A37 DONE, the menu, all nine ratios and the preview checked on the camera, A36 APPLIED, A38 DONE,
  A36 READY again (byte-for-byte stock).
- Open gate: the steps of `apply --full-window --dsq` (check, R5, C16, L16, L19, I19, S16, **O37**; that run also carried a
  clip-XML step that is not in this kit yet) all DONE in one session, recording at 3840x2560, no restart; the put back all DONE,
  then the read-only dump READY with the sensor stock.
- The same sites ran first (2026-12-07/08) as an earlier build delivered by a modified engine; v3 changes exactly the same bytes
  of `appFw.so` (the headers are generated from that build's site lists, `dsqmenu_v7_a7r5_v2[og].json`).

**The preview:** after picking a ratio, cover the eye sensor (by the viewfinder) for a moment: the rear screen is set up again
and then shows the picture unsqueezed.

Never switch between `dsq` and `dsq-og` in one power-on: put one back (or cold boot) first.

## Rebuilding

```
python -I assemble_block_a7r5.py <stock appFw.so 4.00> --pb [--opengate]   # menu_a7r5.c + pool_a7r5.h -> the block (zig cc)
python -I gen_pb_v3_a7r5.py <stock appFw.so 4.00> [--opengate]            # -> ../../../camera_tests/CT6_memory_read_check/helper/expected_pb_*.h
```

then `helper_a7r5/build_a7r5_write.sh` (steps A and O). Both blocks (sha256 `f7431c4b…` / `341864a1…`) and both headers
rebuild byte for byte with ziglang 0.17.1 (the block's compiler); the six libraries rebuild byte for byte with
`build_a7r5_write.sh` and ziglang 0.13.0 (clang 18.1.6, the compiler of this kit's own pins).
`build_dsqmenu_loader.py` is imported for `collect()` (the validated site list of the design); `pool_a7r5.h` was generated from
the stock 4.00 `cpapp-b.bin` / `appFw.so`. The firmware files are passed as arguments and are not part of this repository.
