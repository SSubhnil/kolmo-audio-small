"""Shared grid helpers for the arm figures.

Columns are trials, grouped into blocks (one block per arm). Rows are the 14 full mixes,
the 7 separated above the 7 plain. Filled square = that trial made that full mix exact.
"""
from figlib import *

# Full mixes of blog/kolmo-audio-ctl2-v2, by half (source: blog/kolmo-audio-ctl2-v2/README.md, halves table).
SEPARATED_FULL = ["28", "30", "31", "32", "35", "36", "37"]
PLAIN_FULL = ["25", "26", "27", "29", "33", "34", "38"]


def arm_grid(blocks, out, pitch=30, size=22, block_gap=50, left=104, top=78):
    """blocks: list of (line1, line2, [set of exact full-mix numbers per trial]).
    Draws the grid and saves it to `out` (SVG plus PNG)."""
    rows = SEPARATED_FULL + PLAIN_FULL
    group_gap = 18
    ncols = sum(len(b[2]) for b in blocks)
    width_used = left + ncols * pitch + (len(blocks) - 1) * block_gap
    assert width_used <= 712, f"grid too wide: {width_used}"
    h = top + 14 * pitch + group_gap + 4
    s = Svg(720, h)

    def row_y(i):
        return top + i * pitch + (group_gap if i >= 7 else 0)

    # group labels at the left, centred on their 7 rows, with a thin bracket
    for gi, name in enumerate(("separated", "plain")):
        y0 = row_y(gi * 7)
        y1 = row_y(gi * 7 + 6) + size
        s.line(left - 14, y0 + 2, left - 14, y1 - 2, color=RULE, width=2)
        s.text(left - 24, (y0 + y1) / 2 + 5, name, cls="label", anchor="end")

    x = left
    for line1, line2, trials in blocks:
        bw = len(trials) * pitch - (pitch - size)
        cx = x + bw / 2
        s.text(cx, top - (38 if line2 else 19), line1, cls="note", anchor="middle", extra=f'style="fill:{INK};font-size:14px"')
        if line2:
            s.text(cx, top - 19, line2, cls="note", anchor="middle", extra=f'style="fill:{INK};font-size:14px"')
        for t, exact in enumerate(trials):
            tx = x + t * pitch
            for i, f in enumerate(rows):
                s.square(tx, row_y(i), size, filled=f in exact)
        x += len(trials) * pitch + block_gap
    s.save(out)
    return s
