# lm-ctl-01 DC-in certificates and rail-anchor tally

Execute once on the MBP after the lead issues the desk item and verifies an unarmed gap with enough time before the next arm. Before the gap, the lead prepares and names two local volumes and fills in the absolute paths. `source_root` directly contains the immutable verified extracts `cq-ctl-01-s01-a1` and `cq-ctl-01-s02-a1` from RS565 and RS570, with the original `SHA256SUMS` available for each. `private_root` is an existing empty mode-0700 directory with no ACL, owned by the operator, on the separate volume with ownership enforced. Keep outputs and stderr captures there.

Use a clean detached reader checkout at `cea83d6659d5701afa0f76610eb325bff567112b`, the merge commit on main that adds the tally to PR #985’s route. The same checkout supplies the public book and needs a refreshed `origin/main` with the complete first-parent history back through RS570. RS563 locates the issued kit at `docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/ctl-01/kits/cl-ctl-01.issued.json` under `QUEUE_KITS_ROOT`. Both receipts bind that kit and the runner `f45e22e4efa6b48dd05f099f39eb62246e324177` (`pin/cl-ctl-01-runner`, RS543/563/568). The earlier `043b972f999913d248769237f1901d78119ceb72` is the matching anchor-producer source pin cited by RL-234 §8. The CLI runner argument comes from the issued kit and both receipts.

| Attempt | Issue / Check | Checked encrypted archive SHA-256 |
| --- | --- | --- |
| `cq-ctl-01-s01-a1` | RS563 / RS565 | `f2a758e313441458b44b240feba8455af00f6dd1d6a6aa18611941c1cbea4be8` |
| `cq-ctl-01-s02-a1` | RS568 / RS570 | `1db4009d011cd749213814342f0f8119f5f7130d6dcd93f26523237fa3164625` |

If the extracts need staging from encrypted archives, the lead completes the download, ciphertext hash checks and extraction before the gap. The block verifies the local extracts against the Checked manifests and receipt hashes before invoking `pins`. It verifies the new pin-list digest before invoking `certify`.

Allow **20 minutes total desk time** with both extracts staged. This is an estimate for setup, two copy-wide opaque hash checks, and the certificate route. If the gap is too short, defer the entire operation. Any mismatch, refusal or interruption ends the attempt without a retry. Preserve any private files already written and report the stage and return code to the lead.

```zsh
(
  emulate -L zsh
  setopt PIPE_FAIL NO_UNSET
  umask 077
  unset PYTHONPATH PYTHONHOME

  reader='⟨READER_CHECKOUT⟩'
  merged='cea83d6659d5701afa0f76610eb325bff567112b'
  source_root='⟨VERIFIED_EXTRACTS_ROOT⟩'
  kit='⟨ISSUED_KIT_PATH⟩'
  pilot_manifest='⟨RS565_SHA256SUMS_PATH⟩'
  rest_manifest='⟨RS570_SHA256SUMS_PATH⟩'
  private_root='⟨EMPTY_PRIVATE_ROOT⟩'
  python_bin='⟨ABSOLUTE_PYTHON_3_13_PATH⟩'

  checks=5d021845d342fc5a506b39de3aecb4b0590bb471
  checks_sha=2d33bc9ddb3d09b8f199e69c9284008201470a50097533dfa9becbb6782f9dc7
  runner=f45e22e4efa6b48dd05f099f39eb62246e324177
  kit_sha=1d7d6f5fe8531b74401fb8d6e60b8fa17f068849e59ec3c241caaa6f523ff2bf
  pilot=cq-ctl-01-s01-a1
  rest=cq-ctl-01-s02-a1
  pilot_manifest_sha=8ccd32ff512d406e7abd5c5115e1bc4168503a0e166e59dce48f3969fe3f3e00
  rest_manifest_sha=6d7a3328e5062d74718eb858e72940b2725f3981a32fe35943e8a7e25a96d575
  pilot_receipt_sha=6064549c632f283f5a3945f6f8767bbeb50ebab300949fee7b7d10d29cbcae55
  rest_receipt_sha=9d072d77ef7adc4e56ffc0067b350079f078429d237511c487d3f02c236ebad8

  preflight_refusal() {
    print -r -- "preflight_rc=2 check=$1"
    exit 2
  }
  postflight_refusal() {
    print -r -- "postflight_rc=2 check=post_$1"
    exit 2
  }
  file_sha() {
    local hash_line
    hash_line=$(command shasum -a 256 < "$1") || return
    print -r -- "${hash_line%% *}"
  }
  stderr_line_count() {
    command awk 'END {print NR}' "$1" 2>/dev/null
  }
  closed_refusal() {
    LC_ALL=C command awk -v pattern="$refusal_shape" '
      $0 ~ pattern { token=$0; count++ }
      END { if (count == 1) print token }
    ' "$1" 2>/dev/null
  }

  for input_path in "$reader" "$source_root" "$kit" "$pilot_manifest" "$rest_manifest" "$private_root" "$python_bin"; do
    [[ $input_path == /* ]] || preflight_refusal paths
  done
  [[ -x $python_bin && -d $source_root && -d $private_root && ! -L $private_root && -O $private_root ]] ||
    preflight_refusal layout
  source_device=$(command stat -f '%d' "$source_root" 2>/dev/null) || preflight_refusal layout
  private_stat=$(command stat -f '%Lp:%d' "$private_root" 2>/dev/null) || preflight_refusal layout
  [[ ${private_stat%%:*} == 700 && ${private_stat#*:} != "$source_device" ]] || preflight_refusal layout
  private_entries=$(command ls -A "$private_root" 2>/dev/null) || preflight_refusal layout
  [[ -z $private_entries ]] || preflight_refusal layout
  cd -- "$reader" 2>/dev/null || preflight_refusal reader
  hex40='^[0-9a-f]{40}$'
  [[ $merged =~ $hex40 ]] || preflight_refusal reader_pin
  actual_head=$(command git --no-replace-objects rev-parse --verify HEAD 2>/dev/null) || preflight_refusal reader_pin
  checkout_state=$(command git --no-replace-objects status --porcelain --untracked-files=all 2>/dev/null) || preflight_refusal reader_clean
  [[ $actual_head == "$merged" && -z $checkout_state ]] || preflight_refusal reader_clean
  command git --no-replace-objects rev-list --first-parent refs/remotes/origin/main 2>/dev/null |
    command awk -v merged="$merged" -v checks="$checks" '$0 == merged {m=1} $0 == checks {c=1} END {exit !(m && c)}' ||
    preflight_refusal first_parent
  raw_checks_sha=$(command git --no-replace-objects show "${checks}:RUN_STATE.md" 2>/dev/null | command shasum -a 256) ||
    preflight_refusal checks_hash
  [[ ${raw_checks_sha%% *} == "$checks_sha" ]] || preflight_refusal checks_hash

  [[ $(file_sha "$kit" 2>/dev/null) == "$kit_sha" ]] || preflight_refusal kit_hash
  [[ $(file_sha "$pilot_manifest" 2>/dev/null) == "$pilot_manifest_sha" ]] || preflight_refusal rs565_manifest_hash
  [[ $(file_sha "$rest_manifest" 2>/dev/null) == "$rest_manifest_sha" ]] || preflight_refusal rs570_manifest_hash
  [[ $(file_sha "$source_root/$pilot/runner_receipt.json" 2>/dev/null) == "$pilot_receipt_sha" ]] || preflight_refusal rs565_receipt_hash
  [[ $(file_sha "$source_root/$rest/runner_receipt.json" 2>/dev/null) == "$rest_receipt_sha" ]] || preflight_refusal rs570_receipt_hash
  (cd -- "$source_root/$pilot" && command shasum -a 256 -c "$pilot_manifest") >/dev/null 2>&1 || preflight_refusal rs565_members
  (cd -- "$source_root/$rest" && command shasum -a 256 -c "$rest_manifest") >/dev/null 2>&1 || preflight_refusal rs570_members
  stderr_dir=$(command mktemp -d "$private_root/.dc-stderr.XXXXXXXX" 2>/dev/null) || preflight_refusal stderr_capture

  print -r -- "preflight_rc=0 reader_commit=$merged runner_commit=$runner checks_commit=$checks run_state_sha256=$checks_sha kit_sha256=$kit_sha"
  print -r -- "rs565_manifest_sha256=$pilot_manifest_sha rs570_manifest_sha256=$rest_manifest_sha rs565_receipt_sha256=$pilot_receipt_sha rs570_receipt_sha256=$rest_receipt_sha"

  typeset -a common_args
  common_args=(--source "$source_root" --book "$reader" --checks-commit "$checks" --runner-commit "$runner" --out "$private_root")
  refusal_shape='^REFUSE DC-CERT (USAGE|LAYOUT|BUSY|INPUT_BINDING|INPUT_CHANNELS|ROSTER_IDENTIFIER|INTERNAL)$'
  pins_stderr="$stderr_dir/pins.stderr"
  pin_line=$("$python_bin" -B -s -m joulewise.cadence_looks.controls_dc_certificates pins "${common_args[@]}" \
    --span "$pilot" 563 565 "$pilot_manifest" --span "$rest" 568 570 "$rest_manifest" 2>"$pins_stderr")
  pins_rc=$?
  print -r -- "pins_rc=$pins_rc"
  pins_stderr_lines=$(stderr_line_count "$pins_stderr") || postflight_refusal pins_stderr
  print -r -- "pins_stderr_lines=$pins_stderr_lines"
  if (( pins_rc != 0 )); then
    refusal_line=$(closed_refusal "$pins_stderr") || postflight_refusal pins_stderr
    [[ $refusal_line =~ $refusal_shape ]] && print -r -- "$refusal_line"
    exit "$pins_rc"
  fi
  pin_shape='^INPUT PINS spans=2 input_pins_sha256=[0-9a-f]{64}$'
  [[ $pin_line =~ $pin_shape ]] || postflight_refusal pins_output
  pins_sha=${pin_line##*=}
  [[ $(file_sha "$private_root/input-pins.json" 2>/dev/null) == "$pins_sha" ]] || postflight_refusal pins_hash
  print -r -- "$pin_line"

  certify_stderr="$stderr_dir/certify.stderr"
  result=$("$python_bin" -B -s -m joulewise.cadence_looks.controls_dc_certificates certify "${common_args[@]}" \
    --kit "$kit" --kit-sha256 "$kit_sha" --pins "$private_root/input-pins.json" --pins-sha256 "$pins_sha" 2>"$certify_stderr")
  certify_rc=$?
  print -r -- "certify_rc=$certify_rc"
  certify_stderr_lines=$(stderr_line_count "$certify_stderr") || postflight_refusal certify_stderr
  print -r -- "certify_stderr_lines=$certify_stderr_lines"
  tally_shape='rail_anchor\.bounded=[0-9]{1,2} rail_anchor\.unknown=[0-9]{1,2} rail_anchor_not_bounded=[0-9]{1,2} rail_anchor_missing=[0-9]{1,2}'
  if (( certify_rc != 0 )); then
    tally_only="^RAIL ANCHORS $tally_shape$"
    refusal_line=$(closed_refusal "$certify_stderr") || postflight_refusal certify_stderr
    if [[ $refusal_line =~ $refusal_shape ]]; then
      if (( certify_rc == 2 )) && [[ $result =~ $tally_only ]]; then
        print -r -- "$result"
      fi
      print -r -- "$refusal_line"
    fi
    exit "$certify_rc"
  fi
  code='(ok|meter_absent|stream_unclosed|anchor_unusable|half_width_over_cap|not_bracketed|boot_mismatch|ambiguous_overlap)'
  route='(research_lead_disposition|research_lead_referral|ed|rails_insufficient_legs)'
  routing_shape="^DC-IN CERTIFICATES ok=[0-9]{1,2} disposition=[0-9]{1,2} referral=[0-9]{1,2} not_dispatched=[0-9]{1,2}( code\\.$code=[0-9]{1,2})* disposition_route=(open|closed) dc_in_quorum=(yes|no) routes=(none|$route(,$route)*) $tally_shape routing_sha256=[0-9a-f]{64}$"
  [[ $result =~ $routing_shape ]] || postflight_refusal routing_output
  routing_sha=${result##*=}
  [[ $(file_sha "$private_root/dc-routing.json" 2>/dev/null) == "$routing_sha" ]] || postflight_refusal routing_hash
  print -r -- "$result"
)
```

Relay the printed return codes, stderr line counts, aggregate line and hashes to the lead. A `RAIL ANCHORS` line with `certify_rc=2` records the refused certification and the verified tally. A refusal without an aggregate line gives no anchor count. `rail_anchor_missing` counts undispatched positions and `rail_anchor_not_bounded` counts recorded non-bounded statuses. The lead uses the tally for RL-234 §8 and owns any subsequent referral. Keep the certificates, routing JSON and stderr captures on the private volume.
