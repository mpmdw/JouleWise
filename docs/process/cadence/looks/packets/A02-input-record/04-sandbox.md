# 04. Sandboxed A02 seat and copy-in

**Binds:** RL-244 §C (RLD:30091-30112) and RL-232 §1 (RLD:29084-29107).

1. **Allowlist.** Run `seat_allowlist.py build --role executing --launch-record ⟨draft⟩ --span-dirs ⟨map⟩ --support ⟨named support checksums⟩`.
   Keep its sorted `sha256  path` output. It covers the 18 receipts, 36 rostered leg records, 18 inventories, row 7's Q1 and desk-final evidence, five sampled hand tables and named support files.
2. **Copy-in.** The steward copies exactly those files under their logical paths in `<seat dir>/inputs/`. From the seat directory, with `allow` set to the absolute allowlist path, both checks must pass.

   ```bash
   (cd inputs && shasum -a 256 -c "$allow")
   diff -u <(cut -c 67- "$allow" | sed 's|^|inputs/|') <(find inputs -type f | LC_ALL=C sort)
   ```

3. **Source.** The original files sit under a root denied by `mythos-seat.sb`. Name that root in the launch note and send the note to the research lead.
4. **Launch.** Use the standard `sol_builder` route for Sol 6.2. The whole process tree runs under `sandbox-exec -f mythos-seat.sb`, with the seat profile as the fence. Use the brief in 03, with `inputs/` as its only data path.
   The profile denies `/Volumes/JW-EXT/mbp-archive`, `/Volumes/JW-EXT/scratch/mbp-pack` and `/Volumes/JW-EXT/bytes-release`.
   Its SHA-256 is `6b489b3a0e300a360c5f2c33f98849383e1091426cc4b7fc0ec5be3bfd519734`.
5. **Three pins.** `brief_sha256` pins the launch brief, `output_sha256` pins the seat's output and `sandbox_sha256` pins the exact allowlist used at launch (RLD:29088, 30101).
6. **Typed account.** Record each opened evidence file's logical root, relative path and SHA-256 in `files_opened`, with commands in `header.command`.
7. **Reader.** Use one fresh Mythos seat under `mythos_seat.sh` with the record-review materials in 07 and no custody copy-in. It checks the three pins, derives the allowlist again with `seat_allowlist.py check` and binds each declared path and digest. It checks the writer shapes at `2d347f721` and the five hand-table comparisons, then writes one page ending ACCEPT or RETURN.
8. **After the seat exits.** Before the reader starts, move `inputs/` under the denied root or delete it. Retain the allowlist and the record-review materials named in 07.
