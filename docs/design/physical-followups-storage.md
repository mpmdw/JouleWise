# T17 and I17 · Adopted storage condition and earlier eligibility · December 17, 2026

Ed authorized adoption and the earliest safe start. For the [exploratory follow-ups](physical-followups.md) only, this amends item 187's unplug requirement and the original eligibility dates in item 809. Each separate span release must name its span and bind the storage configuration. Other studies and the original N1 publication record remain unchanged.

The new T17 queue opens the smoke check on December 17. The four counted spans have earliest dates of December 18, 18, 19 and 19 Pacific. The December 24 11 am Pacific expiry, blackout windows, kit digests, assignments, seed, 12 uncounted requests and separate review of smoke results stand. Dates are lower bounds. I17 can proceed independently once its own release and guards are in place. Never overlap the two pilots. Start the T17 smoke first when both are ready.

The Air and Pro hold the v2 packet on their internal disks. Use its followup.json and the queue it identifies. Preserve the private v1 storage specification as reviewed. Its preparation-only flags and the packet's offline flags confer no launch permission. The typed lead ruling adopts the condition. A separate live release must cover the actual driver, receipts and current readiness. No change to launcher code or external logging policy.

| Record | SHA-256 |
|---|---|
| Storage specification | c2a2797712fdd65613600c5e91e18fb10f99009e992b02f5f036c2c9f97b01d6 |
| Storage tools inventory | e22f4a3392aa9335cea4fafa97a129cf94501ac2b17c0ed9c69da47d4eb9442d |
| Revised packet inventory | 837ca2ebbe406e360f358112ce9690c02e604b3258ab8ecbd5303ad617e68d32 |
| Revised followup.json | 1c38a00dae8efe8a677781d600bcfb9c4baa22b705364553d289a30e043d8bce |
| Revised T17 queue | bc7ec0bce7bbaf45ff78d7bec5df89a43cfef015c1888e2a532b0df747928cf7 |
| Unchanged I17 assignments | edfca7f30973b213d7a762f2a0f234b4833a3396d7883b4efd84cdac96d67696 |

## What changes

For the T17 exploratory smoke, any subsequently released T17 counted spans, and separately released I17 sessions only, permit the one identified external SSD to remain cabled to the same Pro port throughout. Use the same condition across all arms. Keep external logging off. No external volume, image or network share may be mounted. Keep the Air controller and receipts on the Air's internal disk. Use internal Pro storage for every input, model, temp file, log, checkout and output. Resolve symlinks and check available space on the actual destinations before each span, including the 25 GB S1 minimum. Insufficient space means hold. No cleanup or offload inside a fence.

## Evidence required for each span

1. Before soak, the single clean driver checks the current release, veto, STOP, approved dates, AC, clock policy and frequency, environment, agent census, competing work and all ordinary guards. Resolve the volume by UUID, match the physical store and controller, refuse any sibling volume or second external disk. Close applications using disk images and remove the T3 installer and Antigravity mounts before the census. Preserve open work. Confirm that unrelated mounts are gone. Check open files before an ordinary unmount. A busy device, inaccessible evidence or identity mismatch means hold. Never force, fully eject or change power settings. Allow at least 60 seconds of settling after unmount before the pre-soak check, identically for all arms. Record the elapsed time. Keep the full scheduled soak.
2. After unmount and before soak, record the local Pro boot session, driver instance, device chain, NVMe power state index, mount census and four cumulative block counters for reads and writes in bytes and operations. Use the tested inventory (ssd_inventory.py, SHA-256 prefix 98ad613c), with counters read from the registry. Keep this check outside the pinned launcher. Bind each receipt to its unique pilot, span and attempt. Preserve T17's existing volume census at start, before soak, before each request and at close. Require equivalent coverage in the I17 guard. No new polling, agent, SSH or indexing activity during the fence. After close, any available system mount logs can supplement the census. Record log gaps as limitations. Neither snapshots nor system logs establish continuous absence of mounts.
3. After terminal close and before remount, repeat the local checks. Require the same boot, driver and chain, no observed external mount or attachment change and complete required receipts. Report all four counter differences. Hold an unexplained nonzero difference or reset for review before inspecting outcomes. Flag power state changes. The 12 uncounted smoke requests test the feasibility of undisturbed storage over a longer interval. Review the counters before considering counted work. If a guard fails during a span, use the existing safe stop. Otherwise quarantine a failed span at close. Preserve attempts, failures and assigned losses. No automatic span retry. The one permitted I17 idle-admission retry remains part of the assigned request.
4. Restore by original volume UUID only after the last fenced work in a reservation, including on refusal once safe. Verify original path, identity, mount options and disabled indexing locally. The Air can coordinate restoration over SSH after clearance. Its remote shell cannot currently read files on JW-EXT. Verify the experiment packet against internal copies before a release. Record recovery failure and stop if restoration cannot be verified.

## Inference

Label each record and result “JW-EXT connected and unmounted”. Compare arms only within that condition. No pooling with detached-drive runs or original N1. The drive may draw power, affect heat or interact with workload length while idle. Unchanged I/O counters cannot bound those effects. Do not subtract an assumed wattage or treat desktop observations as qualification. Report any departures alongside losses. Existing smoke, analysis, custody and independent release gates stay separate. This exception ends with these pilots and never extends the timing queue.
