#!/usr/bin/env python3
"""Print the current stop card, global gates and one validated RUN_STATE item.

With no argument, print the highest numbered item. The stop card and the global
gates come first, because an active stop card overrides every item. Then one
`[run_state_show]` line gives the item's kind, status, line range and size, and
the item's own lines follow. `--head` stops after the item's heading, pointer
block and header.

The command prints the stop card and gates before looking up the item. They
remain on stdout even when the lookup fails. Check the exit code before using
the output. The file is read locally, including the unprinted items.
The checks and item boundaries come from scripts/run_state_items.py. A legacy
item (below the cutover) is prose with no marked end. It is printed up to the
next numbered heading, which may be a list inside the item, so its summary line
names that heading.

Exit codes: 0 printed; 2 unreadable or malformed RUN_STATE; 3 no such item;
4 the number has more than one heading.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

if __package__:
    from . import gen_state, run_state_items as items
else:
    import gen_state
    import run_state_items as items


class Lookup(Exception):
    def __init__(self, code: int, detail: str):
        super().__init__(detail)
        self.code = code


def stop_card(text: str, path: str) -> str:
    """Return the generated stop card and global gates, or refuse if they cannot be found."""
    start, end = gen_state._find_region(text, gen_state.RS_BEGIN, gen_state.RS_END, path)
    card, lanes, _ = text[start + len(gen_state.RS_BEGIN):end].partition("\n## Restart By Machine-State Lane\n")
    stop, gates, rules = card.partition("\n## Active Global Work-Selection Gates\n")
    status = stop.removeprefix("\n## ACTIVE_STOP_CARD\n\nStatus: ").split("\n", 1)[0]
    state, _, detail = status.partition(" — ")
    if (not lanes or state not in {"ACTIVE", "NONE"} or not detail.strip()
            or not gates or not rules.strip() or gates in rules):
        raise ValueError("the stop card or global gates are missing or have an unknown form")
    # A marker quoted in an example is not the generated region.
    if not any(line.text == gen_state.RS_BEGIN for line in items._scan(text[:end])):
        raise ValueError("the stop card is not in a visible generated region")
    return card.strip()


def show(text: str, wanted: str | None, as_of_epoch_s: int, head: bool = False) -> str:
    parsed = items.parse(text)
    if errors := items.validate(parsed):
        raise ValueError("RUN_STATE is malformed; no item was printed\n" + "\n".join(map(str, errors)))
    scan = list(items._scan(text))
    legacy_marker = next((line.number for line in scan if line.kind == "legacy"), None)
    lines = text.split("\n")
    typed = {str(item.number): item for item in parsed.items}
    # Numbered headings inside the typed region belong to the item above them.
    legacy = [(line.number, "".join(items.HEADING.match(line.text).groups())) for line in scan
              if line.kind == "heading"
              and not (legacy_marker and parsed.top_line < line.number < legacy_marker)]
    if wanted is None:
        # Valid typed items descend, and all of them are above every legacy number.
        wanted = (str(parsed.items[0].number) if parsed.items else
                  max((key for _, key in legacy), default=None,
                      key=lambda key: (int(key.rstrip("abcdefghijklmnopqrstuvwxyz")), key)))
        if wanted is None:
            raise Lookup(3, "RUN_STATE has no numbered item")

    if wanted in typed:
        item = typed[wanted]
        start = item.line
        end = next((later.line for later in parsed.items if later.line > start), legacy_marker)
        states, superseded_by = items._replay(parsed, list(parsed.items), [])
        kind = f"typed status={items._derive(parsed, states, as_of_epoch_s)[item.number]}"
        if item.number in superseded_by:
            kind += f" superseded_by={superseded_by[item.number]}"
    else:
        found = [number for number, key in legacy if key == wanted]
        if not found:
            raise Lookup(3, f"no item {wanted}")
        if len(found) > 1:
            raise Lookup(4, f"item {wanted} is ambiguous: legacy headings on lines "
                         + ", ".join(map(str, found)))
        start = found[0]
        stops = [(number, f"heading {key}") for number, key in legacy if number > start]
        if parsed.top_line and parsed.top_line > start:
            stops.append((parsed.top_line, "the typed region"))
        stops.extend((line.number, "the generated region") for line in scan
                     if line.number > start and line.text == gen_state.RS_BEGIN)
        end, stop = min(stops, default=(len(lines) + 1, "the end of the file"))
        kind = f"legacy status=none (prose, end not marked; cut at {stop})"

    while end - 1 > start and not lines[end - 2].strip():
        end -= 1
    size = len("\n".join(lines[start - 1:end - 1]).encode("utf-8"))
    summary = f"[run_state_show] item {wanted} {kind} lines={start}-{end - 1} bytes={size}"
    if head:
        end = start + 1
        for line in scan:
            if line.number > start and line.kind != "blank":
                if line.kind not in ("pointer", "item"):
                    break
                end = line.number + len(line.content) + 2
                if line.kind == "item":
                    break
        summary += " (head only)"
    return summary + "\n" + "\n".join(lines[start - 1:end - 1])


def _reference(value: str) -> str:
    if not items.REFERENCE.fullmatch(value):
        raise argparse.ArgumentTypeError("expected an item number such as 815 or 256b")
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("item", nargs="?", type=_reference, help="item number; default is the highest")
    parser.add_argument("--head", action="store_true", help="omit the body")
    parser.add_argument("--run-state", type=Path, default=items.ROOT / "RUN_STATE.md")
    args = parser.parse_args(argv)
    try:
        text = args.run_state.read_text(encoding="utf-8")
        print(stop_card(text, str(args.run_state)) + "\n", flush=True)
        print(show(text, args.item, int(time.time()), args.head))
    except Lookup as error:
        print(f"run_state_show: {error}", file=sys.stderr)
        return error.code
    except (OSError, ValueError, gen_state.KernelError) as error:
        print(f"run_state_show: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
