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
