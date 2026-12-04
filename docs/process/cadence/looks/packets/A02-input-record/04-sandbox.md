# 04. Sandboxed A02 seat and copy-in

**Binds:** RL-244 §C (RLD:30091-30112) and RL-232 §1 (RLD:29084-29107).

1. **Allowlist.** Run `seat_allowlist.py build --role executing --launch-record ⟨draft⟩ --span-dirs ⟨map⟩ --support ⟨named support checksums⟩`.
   Keep its sorted `sha256  path` output. It covers the 18 receipts, 36 rostered leg records, 18 inventories, row 7's Q1 and desk-final evidence, five sampled hand tables and named support files.
2. **Copy-in.** The steward copies exactly those files under their logical paths in `<seat dir>/inputs/`. From the seat directory, with `allow` set to the absolute allowlist path, both checks must pass.

   ```bash
   found=$(find inputs ! -type d \( -type f -print -o -exec printf 'non-regular %s\n' {} + \)) || exit 1
   diff -u <(cut -c 67- "$allow" | sed 's|^|inputs/|') <(printf '%s\n' "$found" | LC_ALL=C sort) &&
     (cd inputs && shasum -a 256 -c "$allow")
   ```

3. **Source.** The original files sit under a root denied by `mythos-seat.sb`. Name that root in the launch note and send the note to the research lead.
4. **Launch.** Use `/Volumes/JW-EXT/scratch/mythos-sandbox/sol_seat.sh` for the read-only Sol 6.2 review (RL-244 §C item 4). The launcher runs Codex and its children under `sandbox-exec -f mythos-seat.sb`. Use the brief in 03, with `inputs/` as its only data path.
   The profile denies `/Volumes/JW-EXT/mbp-archive`, `/Volumes/JW-EXT/scratch/mbp-pack` and `/Volumes/JW-EXT/bytes-release`.
   Check its SHA-256 immediately before launch and record the matching line in the launch note. Refuse launch on any error or mismatch.

   ```sh
   profile_hash=$(shasum -a 256 /Volumes/JW-EXT/scratch/mythos-sandbox/mythos-seat.sb) || exit 1
   test "${profile_hash%% *}" = 6b489b3a0e300a360c5f2c33f98849383e1091426cc4b7fc0ec5be3bfd519734 || exit 1
   printf '%s\n' "$profile_hash"
   ```

   The steward verifies that the seat made no commit or push and that `git status` on its repo copy is unchanged, or records that it had no checkout.
5. **Three pins.** `brief_sha256` pins the launch brief, `output_sha256` pins the seat's output and `sandbox_sha256` pins the exact allowlist used at launch (RLD:29088, 30101).
6. **Typed account.** Record each opened evidence file's logical root, relative path and SHA-256 in `files_opened`, with commands in `header.command`.
7. **Reader.** Use one fresh Mythos seat under `mythos_seat.sh` with the record-review materials in 07 and no custody copy-in. It checks the three pins, derives the allowlist again with `seat_allowlist.py check` and binds each declared path and digest. It checks the writer shapes at `2d347f721` and the five hand-table comparisons, then writes one page ending ACCEPT or RETURN.
8. **After the seat exits.** Before the reader starts, move `inputs/` under the denied root or delete it. Retain the allowlist and the record-review materials named in 07.
