#!/usr/bin/env python3
"""Draw the four-stage measurement and verification protocol."""

from build_fig_p1s_overlap_floor import Figure, Printed, write_figure


MACHINE = Printed("M3 Max", 48, 17)  # paper1-short.md:48, measurement machine
DIGEST = Printed("SHA-256", 252, 28)  # paper1-short.md:252, digest algorithm
STUDY = Printed("Study 2", 186, 28)  # paper1-short.md:186, commitment study identifier
COMMIT_DATE = Printed("12, 2026", 252, 28)  # paper1-short.md:252, November commitment date
PRIMARY_DAY = Printed("8", 186, 27)  # paper1-short.md:186, primary release in November
REPLICATION_DAY = Printed("13", 186, 27)  # paper1-short.md:186, replication release in November
HELD_OUT_DATE = Printed("3, 2026", 186, 27)  # paper1-short.md:186, December release date
TIMING_FIRST = Printed("27", 298, 91)  # paper1-short.md:298, first October timing read
TIMING_SECOND = Printed("28", 298, 91)  # paper1-short.md:298, second October timing read
HELD_OUT = Printed("Llama-3.3-70B-Instruct†", 298, 91)  # paper1-short.md:298, timing read model
FLOOR_READ_DAY = Printed("3", 186, 91)  # paper1-short.md:186, December fit-set floor read
DEFECTS = Printed("six", 299, 91)  # paper1-short.md:299, primary comparator defects
REPAIRS = Printed("two", 299, 91)  # paper1-short.md:299, primary comparator repairs
CLOCK_FIX = Printed("August 2026", 300, 91)  # paper1-short.md:300, early clock fix date
FULL_TABLE = Printed("Table 11", 954, 38, "paper1.md")  # paper1.md:954, full report controls table
FULL_SECTION = Printed("Section 8.3", 296, 38)  # paper1-short.md:296, full report failure section


def draw():
    figure = Figure("Four-stage measurement and verification protocol", 364)
    legend_y = 25
    figure.rect(24, 13, 17, 15, "blue", 'stroke-width="2"')
    figure.label(48, legend_y, "Mechanical gate (automated check or stop)")
    figure.rect(332, 13, 17, 15, "orange", 'stroke-width="2" stroke-dasharray="4 3"')
    figure.label(356, legend_y, "Partly rule-based boundary")
    figure.rect(540, 13, 17, 15, "red", 'stroke-width="2" rx="3"')
    figure.label(564, legend_y, "Documented failure")
    figure.line(708, 20, 731, 20, "arrow")
    figure.label(739, legend_y, "Protocol sequence")

    for x in (24, 242, 678):
        figure.rect(x, 44, 196, 174, "blue", 'rx="6" stroke-width="2"')
    figure.rect(460, 44, 196, 83, "orange", 'rx="6" stroke-width="2" stroke-dasharray="5 4"')
    figure.rect(460, 135, 196, 83, "blue", 'rx="6" stroke-width="2"')
    figure.line(220, 130, 239, 130, "arrow")
    figure.path("M438 130 H448 V87 H457", 'class="arrow"')
    figure.path("M448 130 V174 H457", 'class="arrow"')
    figure.path("M656 87 H667 V174 H656", 'class="axis"')
    figure.line(667, 130, 675, 130, "arrow")

    figure.label(35, 67, "Pre-registration", style="heading")
    figure.label(35, 86, "and pinning", style="heading")
    figure.label(35, 110, "Rules, floors and exclusions")
    figure.label(35, 127, "fixed before collection")
    figure.label(35, 150, DIGEST, " checks before and")
    figure.label(35, 167, "after: model files, tokenizer,")
    figure.label(35, 184, "runtime and sampler")
    status(figure, 122, "None documented")

    figure.label(253, 67, "Unattended ", MACHINE, style="heading")
    figure.label(253, 94, "Physical hazard probes:")
    figure.label(253, 111, "clock, battery, heat,")
    figure.label(253, 128, "contention, disk and sampler")
    figure.label(253, 153, "Agent-process census halts")
    figure.label(253, 170, "primary or pauses replication")
    figure.label(253, 187, "and ", STUDY, " for a live agent.")
    status(figure, 340, "Mechanical gate")

    figure.label(471, 67, "Pre-release masking", style="heading")
    figure.label(471, 88, "Energies, intervals and floors")
    figure.label(471, 105, "withheld until dated releases")
    figure.label(471, 122, "(restricted paths and rules).")
    figure.label(471, 157, "Second implementation", style="bold")
    figure.label(471, 178, "Recomputes core arithmetic")
    figure.label(471, 195, "on shared inputs. Replication")
    figure.label(471, 212, "floors are single-source.")

    figure.label(689, 67, "Commitment and", style="heading")
    figure.label(689, 86, "releases", style="heading")
    figure.label(689, 110, STUDY, " fit lines hashed and")
    figure.label(689, 127, "pushed to protected branch")
    figure.label(689, 144, "Nov ", COMMIT_DATE, " (GitHub log).")
    figure.label(689, 167, "Releases: Nov ", PRIMARY_DAY, ", Nov ", REPLICATION_DAY, ",")
    figure.label(689, 184, "and Dec ", HELD_OUT_DATE, ".")
    status(figure, 776, "None documented")

    # Failure leaders connect the callouts to the relevant control.
    figure.path("M340 218 V230 M460 115 H451 V230 M604 218 V223 H778 V230",
                'fill="none" stroke="#c53030" stroke-dasharray="3 3"')
    for left, width in ((226, 207), (440, 223), (670, 204)):
        figure.rect(left, 231, width, 110, "red", 'rx="5"')
    figure.label(236, 250, "Agent census", style="bold")
    figure.label(236, 268, "Agent processes cost")
    figure.label(236, 285, "sessions. A leaked test")
    figure.label(236, 302, "process went uncounted")
    figure.label(236, 319, "until later.")
    figure.label(449, 250, "Masking", style="bold")
    figure.label(449, 268, "Oct ", TIMING_FIRST, "–", TIMING_SECOND, ": timing read for")
    figure.label(449, 285, HELD_OUT)
    figure.label(449, 302, "(no energy). Dec ", FLOOR_READ_DAY, ": fit-set")
    figure.label(449, 319, "attribution floors (entered")
    figure.label(449, 336, "no interval or verdict).")
    figure.label(680, 250, "Comparator (caught)", style="bold")
    figure.label(680, 268, "Primary halted on ", DEFECTS, " defects")
    figure.label(680, 285, "fixed in ", REPAIRS, " repairs.")
    figure.label(680, 302, STUDY, " comparator caught")
    figure.label(680, 319, "its own fault before release.")

    figure.label(450, 357, "Schematic, no measured data. Equal-clock-rate bug caught ", CLOCK_FIX, ". Full report, ",
                 FULL_TABLE, " and ", FULL_SECTION, ".", style="note", anchor="middle")
    return figure.svg()


def status(figure, center, message):
    figure.rect(center - 78, 190, 156, 22, "green", 'rx="10"')
    figure.label(center, 206, message, anchor="middle")


if __name__ == "__main__":
    write_figure(draw, "fig_p1s_protocol_pipeline.svg")
