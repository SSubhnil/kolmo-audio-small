"""Shared figure style for the audio post. Every figure uses this module.

Usage:
    from figlib import *
    s = Svg(720, 300)                       # viewBox width is always 720
    s.text(20, 30, "Unaided", cls="label")  # words next to marks
    s.square(40, 60, 14, filled=True)       # filled = exact, hollow = not exact
    s.save("../figures/name.svg")           # also writes name.png for checking

Rules: no legend boxes, no title inside the image, no gridlines, text >= 12 px,
TEAL = exact / works, AMBER = where recovery breaks (use sparingly), INK and MUTED for the rest.
"""
import html, subprocess, os

INK   = "#1c2430"   # main text and strong marks
MUTED = "#7a8594"   # secondary text, neutral marks
RULE  = "#cfd6de"   # hairlines, hollow outlines
FAINT = "#eef1f4"   # background bands
TEAL  = "#0f8a80"   # exact / reproduced / works
AMBER = "#d9822b"   # where recovery breaks
BG    = "#ffffff"
FONT  = "'Schibsted Grotesk','Inter','Helvetica Neue',Arial,sans-serif"

CSS = f"""
text{{font-family:{FONT};fill:{INK}}}
.label{{font-size:15px;font-weight:600}}
.note{{font-size:13px;fill:{MUTED}}}
.small{{font-size:12px;fill:{MUTED}}}
.big{{font-size:18px;font-weight:700}}
.teal{{fill:{TEAL}}} .amber{{fill:{AMBER}}} .muted{{fill:{MUTED}}}
.ghead{{font-size:16px;font-weight:600}}
.glabel{{font-size:17px;font-weight:600}}
.gsub{{font-size:15px;fill:{MUTED}}}
.gnote{{font-size:14px;fill:{MUTED}}}
.gmark{{font-size:14px;font-weight:700;fill:{TEAL}}}
"""

class Svg:
    def __init__(self, w=720, h=300):
        self.w, self.h, self.el = w, h, []
    def add(self, s): self.el.append(s); return self
    def text(self, x, y, t, cls="note", anchor="start", extra=""):
        return self.add(f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" {extra}>{html.escape(str(t))}</text>')
    def line(self, x1, y1, x2, y2, color=RULE, width=1, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        return self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"{d} stroke-linecap="round"/>')
    def rect(self, x, y, w, h, fill=FAINT, stroke="none", sw=1, rx=2):
        return self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    def square(self, x, y, size=14, filled=True, color=TEAL):
        """Outcome mark. filled = exact; hollow = not exact."""
        if filled: return self.rect(x, y, size, size, fill=color, rx=2)
        return self.rect(x + .75, y + .75, size - 1.5, size - 1.5, fill=BG, stroke=RULE, sw=1.5, rx=2)
    def circle(self, cx, cy, r=5, fill=TEAL, stroke="none", sw=1.5):
        return self.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    def path(self, d, color=INK, width=2, fill="none", dash=None):
        dd = f' stroke-dasharray="{dash}"' if dash else ""
        return self.add(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{width}"{dd} stroke-linejoin="round" stroke-linecap="round"/>')
    def polyline(self, pts, color=INK, width=2, dash=None):
        return self.path("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts), color, width, dash=dash)
    def arrow(self, x1, y1, x2, y2, color=MUTED, width=1.5):
        import math
        a = math.atan2(y2 - y1, x2 - x1); L = 7
        self.line(x1, y1, x2, y2, color, width)
        for da in (2.6, -2.6):
            self.line(x2, y2, x2 + L * math.cos(a + da), y2 + L * math.sin(a + da), color, width)
        return self
    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img">'
                f'<style>{CSS}</style><rect width="{self.w}" height="{self.h}" fill="{BG}"/>' + "".join(self.el) + "</svg>")
    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        open(path, "w").write(self.svg())
        png = path[:-4] + ".png"
        try:
            import cairosvg
            cairosvg.svg2png(bytestring=self.svg().encode(), write_to=png, scale=2)
        except Exception as e:
            print("png render failed:", e)
        print("wrote", path)


# ---- Shared outcome grid (Figures 3 and 4) --------------------------------------------------------------------
# One square per file and trial: filled teal = exact, hollow = not exact (Svg.square). Every grid figure uses these
# constants and helpers, so the same square, gaps and label sizes appear in each grid. Labels sit ABOVE a block of
# rows (stacked), never in a left column, so the squares can use the width and the figure reads at 375 px.
GRID_SQ = 20          # side of one square
GRID_PITCH = 26       # column pitch (square plus a 6 px gap)
GRID_ROW = 25         # row pitch (square plus a 5 px gap)
GRID_GROUP_GAP = 18   # extra horizontal gap between two groups of columns (e.g. plain | separated)
GRID_BLOCK_GAP = 22   # vertical gap after a block of rows
GRID_LEFT = 24        # x of the first column and of every stacked label


def grid_cols(groups, x0=GRID_LEFT, pitch=GRID_PITCH, gap=GRID_GROUP_GAP):
    """x of every column. groups: column counts per group, e.g. [7, 7]. Returns (xs, spans), where
    spans[i] = (x_first, x_last_right_edge) of group i."""
    xs, spans, x = [], [], x0
    for n in groups:
        first = x
        for _ in range(n):
            xs.append(x); x += pitch
        spans.append((first, x - pitch + GRID_SQ))
        x += gap
    assert spans[-1][1] <= 712, f"grid too wide: right edge {spans[-1][1]}"
    return xs, spans


def grid_group_head(s, span, y, text):
    """Group heading centred over its columns, with a hairline under it (baseline at y, line at y + 10)."""
    x0, x1 = span
    s.text((x0 + x1) / 2, y, text, "ghead", anchor="middle")
    s.line(x0, y + 10, x1, y + 10, color=RULE, width=2)
    return y + 10


def grid_block_label(s, y, name, sub=None, x=GRID_LEFT):
    """Stacked label above a block of rows: name (bold), then an optional grey line. Returns the y of the
    first row of squares below the label."""
    s.text(x, y + 17, name, "glabel")
    if sub:
        s.text(x, y + 38, sub, "gsub")
        return y + 48
    return y + 27


def grid_row(s, xs, y, filled, size=GRID_SQ):
    """One row of squares at the column positions xs. filled: one bool per column."""
    filled = list(filled)
    assert len(filled) == len(xs)
    for x, f in zip(xs, filled):
        s.square(x, y, size, filled=f)
    return y + GRID_ROW


def grid_mark(s, x, y, text, cls="gmark"):
    """Short text beside a row (e.g. "passes"), vertically centred on the square at row top y."""
    return s.text(x, y + GRID_SQ / 2 + 5, text, cls)
