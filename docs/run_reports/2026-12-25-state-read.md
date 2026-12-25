# Reading one RUN_STATE item

24 December 2026. Every session must read the highest numbered item in
`RUN_STATE.md`. The file is 5,766,303 bytes and 39,223 lines at commit
`4019ebc1c`. The new read-only command
[`scripts/run_state_show.py`](../../scripts/run_state_show.py) prints the stop
card, the global gates and one item. It changes no item, rule or parser.
The command refuses a missing gates section, an empty or unknown status,
and an intake marker hidden inside a Markdown example. If the card is valid
but the item lookup fails, the card and gates are still printed. Check the
exit code before consuming an item. The state generator remains responsible
for checking the contents against the current kernel.

```bash
python3 scripts/run_state_show.py            # highest item
python3 scripts/run_state_show.py 723        # one item
python3 scripts/run_state_show.py 692 --head # heading, pointer and header only
```

## What existed

No command printed an item. `run_state_items.py status` lists all 411 typed
items without their text (20,630 bytes). `CURRENT.json` holds the pointer
fields and open items, without the body. `render_item_packet.py` renders new
items.

## Measured output

Sizes are bytes written to the terminal on the file above.

| Read | Bytes |
|---|---:|
| Whole file | 5,766,303 |
| `rg -n` on all numbered headings, before reading any item | 426,851 |
| `rg -no`, heading numbers only | 13,393 |
| `rg -m1 -A60` from the typed-items marker (no stop card) | 7,625 |
| `awk` from the marker to the next heading (no stop card) | 2,472 |
| `sed` for the stop card alone | 232 |
| **New command, item 815 with stop card and gates** | **2,771** |
| **New command, item 815, `--head`** | **1,067** |
| **New command, item 692, the largest typed item** | **100,414** |
| **New command, item 701 (74,673 bytes), `--head`** | **1,243** |

The large saving is against reading the file or listing its headings.
A reader who already knows the right `awk` and `sed` commands saves no
bytes on item 815. For that reader the gains are one call instead of
two and a correct end of item. Two typed items contain numbered bold
lists that look like item headings. A cut at the next heading keeps 11 of
item 723's 27 lines and 16 of item 701's 1,444 lines, with no warning.
The new command uses the parser's item list and prints both in full.

The command takes 0.11 s, of which the existing check takes about 0.07 s.
It reduces output. Parsing and validating still require the full local file.

## What it reports

- **Typed item:** current status, the superseding item if any, line range and
  size, then the item's exact lines.
- **Legacy item:** prose from before the cutover, with no marked end. It is cut
  at the next numbered heading and the summary line names that heading. A list
  inside a legacy item can still cut it early, so read on in the file if
  the named heading looks like a list entry.
- **Absent number:** exit 3. A list number inside a typed item counts as
  absent.
- **Ambiguous number:** exit 4 with every heading's line, as for item 387.
- **Malformed file, or a missing or unknown stop-card section:** exit 2 and no
  item. One bad typed item anywhere blocks every lookup, the same rule as
  `run_state_items.py status`. Read the file directly in that case.

An active stop card is printed first and still overrides the item. The command
reads the checkout it runs in, so it is only as current as that checkout.
`CURRENT.json` remains a separate required read.

## Limits

The command calls four private helpers, three in `run_state_items.py` and one in
`gen_state.py`, instead of copying their rules. A rename there breaks this
command and its tests. Large items still print in full unless `--head` is used.
Actual token use by past sessions was not measured.

Eight tests were added to `tests/test_run_state_items.py`, which is already in
the quick tier. Refreshing the old 0.025 s scheduling hint to 7.643 s initially
dropped this module from the quick tier. The existing state-only workflow
test caught it. The scheduler now keeps the three timed state readers
regardless of duration, alongside the existing docs fence. An exclusive,
split or untimed module still cannot enter quick through this rule. The
new selection test exercises all three exclusions. The selected module set
on this checkout stays the same. The PR records integrated checks.
