# 04. A02 offline VM, copy-in and launch receipt

**Binds:** RL-242 item 1 (RLD:29681-29683) and SPEC-V2 §2. RL-232 §1 otherwise stands
(RLD:29084-29107). The lead settles the seat's eligibility (03) and admits the guest-only tool
route or serial relay before dispatch. Both seats require this procedure.

## 1. Admit the base and the two role manifests

Use a free Air slot outside quiet-window work. A running VM holds this launch. Use one fresh
copy of a lead-admitted Debian ARM64 qcow2 per seat. The base receipt pins a clean image with EFI
fallback boot, guest administration on `ttyAMA0`, GNU coreutils, Python and a non-admin `align`
account. Check the base has no backing or external data file, retained review data, credentials or
persistent data mounts. The guest has the OS disk, one read-only input device and an operator serial
console. Use the launch argv below, with zero NICs and no file shares, host disks, clipboard, port
forwards or guest agent. No SSH.

The steward runs 01's canonical record and public verifier, pins and projection, and 06's checks on
the authorized copy. Keep the launch-time draft and exact projection-derived attempt-to-directory
JSON. Each inventory and its pinned receipt and leg-record entries supply the independent digests.
Row 7 supplies the other evidence digests. Resolve every reference, including selectors on shared
files. Copy each distinct approved logical path once.

Independently list the individually authorized support files as sorted GNU SHA-256 lines
(`<digest>  <path>`, sorted by path in C locale). Under `meta/`, put `launch-record.json`,
`span-dirs.json` and `absent-roots.txt`. The last lists absolute guest spellings of the host owner's
home, host volume root and every protected mount or root alias the steward records, one path per
line. It includes `/Users/edr` and `/Volumes/JW-EXT`. Name each ruling or public RUN_STATE excerpt
and source input individually. Under `source/`, keep exact source paths relative to their pinned
trees. Include the canonical validator and its directly needed imports, the packet tool, and
the brief's exact writer files at their pins. Preserve commit and path for their line citations.
Give the seat no repository checkout, whole source directory, archive, owner-home copy or
credentials.

From the packet checkout on the Air (role is `executing` or `reader`):

```sh
taskpolicy -c utility python3 -I -B docs/process/cadence/looks/packets/A02-input-record/seat_allowlist.py build \
  --role "$role" --launch-record "$launch_record" --span-dirs "$span_dirs" --support "$support" > "$allow"
```

For the executing seat the manifest adds exactly 18 receipts and their 36 rostered leg records
under `restore/`, 18 inventories under `sums/`, and row 7's Q1, desk-final and five sampled hand-table
references under `evidence/`. For the fresh reader prepare its separate support list as specified
in 07. Its manifest contains only record-review metadata, named launch materials and source. It
carries no files from the three evidence roots. The approved private source has ordinary
directories and regular files, matching the exact logical paths. The operator owns it exclusively
during staging.

## 2. Copy-in and boot (Air operator)

Set the absolute paths from the admission records. Keep scratch private. The following command
runs one 2-vCPU, 2-GiB process at utility priority. Save its expanded argv and version to the receipt.

```bash
# Host, in bash. Set run, base, base_sha, approved and allow from the lead's receipt.
set -euo pipefail
export LC_ALL=C
umask 077
qemu=/opt/homebrew/bin/qemu-system-aarch64
firmware=/opt/homebrew/share/qemu/edk2-aarch64-code.fd

printf '%s  %s\n' "$base_sha" "$base" | /usr/bin/shasum -a 256 -c -
mkdir "$run"
mkdir -p "$run/image/files"
awk '
  NF != 2 || length($1) != 64 || $1 ~ /[^0-9a-f]/ ||
  $0 != $1 "  " $2 || $2 !~ /^[A-Za-z0-9_.-]+(\/[A-Za-z0-9_.-]+)*$/ ||
  $2 ~ /(^|\/)\.\.?($|\/)/ || seen[tolower($2)]++ { exit 1 }
  { print $2 }
  END { if (NR == 0) exit 1 }
' "$allow" > "$run/paths"
sort -c "$run/paths"
while IFS= read -r path; do
  parent=$(dirname "$approved/$path")
  while test "$parent" != /; do
    test -d "$parent" && test ! -L "$parent" || exit 1
    parent=$(dirname "$parent")
  done
  test -f "$approved/$path" && test ! -L "$approved/$path" || exit 1
  mkdir -p "$run/image/files/$(dirname "$path")"
  cat "$approved/$path" > "$run/image/files/$path"
done < "$run/paths"
cp "$allow" "$run/image/SHA256SUMS"
(cd "$run/image/files" && /usr/bin/shasum -a 256 -c ../SHA256SUMS)
hdiutil makehybrid -iso -joliet -o "$run/inputs.iso" "$run/image"
cp -p "$base" "$run/guest.qcow2"
/usr/bin/shasum -a 256 "$run/image/SHA256SUMS" "$run/inputs.iso" "$firmware"

taskpolicy -c utility "$qemu" -machine virt,accel=hvf -cpu host -smp 2 -m 2048 \
  -bios "$firmware" -nodefaults -display none -serial stdio -monitor none \
  -nic none -no-reboot \
  -drive "if=none,id=os,file=$run/guest.qcow2,format=qcow2" \
  -device virtio-blk-device,drive=os \
  -drive "if=none,id=inputs,file=$run/inputs.iso,format=raw,readonly=on" \
  -device virtio-blk-device,drive=inputs,serial=ALIGNINPUTS
```

## 3. Guest preflight and command account (serial console)

Use the independently recorded manifest digest. Run the guest block as the operator, before
giving the seat its prompt or running any seat command. Inventory comparison comes before payload
hashing. The final check tests path existence, including dangling symlinks.

```bash
# Guest operator, after boot. Set manifest_sha from the trusted host receipt.
set -euo pipefail
export LC_ALL=C
install -d -m 0755 /mnt/align
mount -t iso9660 -o ro,nosuid,nodev,noexec,norock,mode=0444,dmode=0555 \
  /dev/disk/by-id/virtio-ALIGNINPUTS /mnt/align
cd /mnt/align
top=$(find . -mindepth 1 -maxdepth 1 -printf '%f\n' | sort)
test "$top" = "$(printf 'SHA256SUMS\nfiles')"
test -f SHA256SUMS && test ! -L SHA256SUMS || exit 1
test -d files && test ! -L files || exit 1
printf '%s  SHA256SUMS\n' "$manifest_sha" | sha256sum --strict -c -
odd=$(find files -mindepth 1 ! -type f ! -type d -print -quit)
empty=$(find files -mindepth 1 -type d -empty -print -quit)
test -z "$odd" && test -z "$empty" || exit 1
check_dir=$(mktemp -d /run/align-check.XXXXXXXX)
cut -c 67- SHA256SUMS > "$check_dir/expected"
find files -type f -printf '%P\n' | sort > "$check_dir/actual"
diff -u "$check_dir/expected" "$check_dir/actual"
(cd files && sha256sum --strict --status -c ../SHA256SUMS)
printf 'COPY-IN OK %s\n' "$manifest_sha"

grep -Fxq /Users/edr files/meta/absent-roots.txt
grep -Fxq /Volumes/JW-EXT files/meta/absent-roots.txt
while IFS= read -r root || test -n "$root"; do
  case "$root" in /*) ;; *) exit 1 ;; esac
  test ! -e "$root" && test ! -L "$root" || exit 1
done < files/meta/absent-roots.txt
printf 'RESTRICTED ROOTS ABSENT\n'
su - align </dev/tty
```

Any launch, mount, inventory, hash or absence failure holds the seat before dispatch. Record the
failing step and code. The guest uses `/mnt/align/files` for all declared inputs. In the `align`
shell, `cd /mnt/align/files`. If the lead has accepted the serial relay, use a clean model session
with general tools disabled. The lead relays its shell requests only to the guest serial console,
returns admitted output and relays the one typed report or reader page back. The privileged guest
login and host console controls stay with the operator. At completion exit the `align` shell and
power off from the operator console with `systemctl poweroff`. Wait for QEMU to exit before reusing
the slot. Retain the authorized artifacts and start the other seat from a fresh base copy.

## 4. VM receipt template (one per launch)

```text
A02 OFFLINE VM RECEIPT (RL-242)
Role ⟨executing / reader⟩. Operator ⟨⟩. Launch slot ⟨⟩.
Lead admission ⟨base receipt⟩. Base SHA-256 ⟨⟩. Firmware SHA-256 ⟨⟩.
QEMU version ⟨⟩. Exact expanded launch argv ⟨⟩.
VM boundary ⟨no NIC, shares or persistent data mounts; two block devices; serial console⟩.
Launch record SHA-256 ⟨⟩. Exact span-directory map SHA-256 ⟨⟩.
Role support list SHA-256 ⟨⟩. Staged allowlist SHA-256 ⟨⟩. Input ISO SHA-256 ⟨⟩.
Guest preflight ⟨verbatim COPY-IN OK line⟩
Guest preflight ⟨verbatim RESTRICTED ROOTS ABSENT line⟩
Guest command account ⟨align identity and approved guest-only command route⟩.
Synthetic rehearsal receipt ⟨⟩.
```

Hash the completed executing receipt's exact bytes for `sandbox_sha256`. Hash the launch brief
and seat output independently for the other two pins. The reader's own receipt travels with its
reader-page evidence. The lead supplies its two preflight lines before its commands too.

## 5. Acceptance rehearsal on synthetic inputs

Rehearse a fresh boot with the exact synthetic manifest and the two preflight lines. Separately
boot a fresh copy with an off-list synthetic file in the input ISO. It must fail the inventory
comparison before any payload hash read. Include fresh boots with a payload hash mismatch and
with a listed synthetic root deliberately present. Both must stop before dispatch. Reuse the
Air slot serially, one VM at a time. Retain only verdicts, command configuration and hashes.
Any failed or unavailable required rehearsal holds launch.
