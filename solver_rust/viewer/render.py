#!/usr/bin/env python3
"""python viewer/render.py <input.json> <output.json> -o out.svg [--scale 0.2]
Draws the sheet, every piece coloured by set_id, and a 0.5 mm half-gap outline. Pure stdlib.
Pose → vertices uses the web convention (area centroid, R = max |v-G|)."""
import argparse, colorsys, json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "checker"))
from verify import load_input, match_piece, pose_vertices  # noqa: E402


def colour(k):
    h = (k * 0.61803398875) % 1.0
    r, g, b = colorsys.hls_to_rgb(h, 0.62, 0.55)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def render(inp, out, scale=0.2, title=""):
    L, W, g, pieces = load_input(inp)
    o = json.load(open(out)) if isinstance(out, str) else out
    pad = 10
    w, h = L * scale + 2 * pad, W * scale + 2 * pad + 18
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.1f} {h:.1f}">',
         f'<rect x="0" y="0" width="{w:.1f}" height="{h:.1f}" fill="#fff"/>',
         f'<g transform="translate({pad},{pad + W * scale}) scale({scale},{-scale})">',
         f'<rect x="0" y="0" width="{L}" height="{W}" fill="#f4f1ea" stroke="#333" stroke-width="{1 / scale:.2f}"/>']
    sets = set()
    area = 0.0
    for pl in o["placements"]:
        pid = match_piece(pieces, pl["piece_id"])
        P = pieces[pid]
        c = colour(pl["set_id"]); sets.add(pl["set_id"])
        if "r" in P:
            cx, cy = pl["center"]
            s.append(f'<circle cx="{cx:.3f}" cy="{cy:.3f}" r="{P["r"]}" fill="{c}" stroke="#222" stroke-width="{0.4 / scale:.2f}"/>')
            area += math.pi * P["r"] ** 2
        else:
            v = pose_vertices(P["v"], pl["rotation"], pl["x"], pl["y"])
            pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in v)
            s.append(f'<polygon points="{pts}" fill="{c}" stroke="#222" stroke-width="{0.4 / scale:.2f}"/>')
            area += abs(sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))) / 2
    s.append("</g>")
    util = area / (L * W)
    s.append(f'<text x="{pad}" y="{h - 5:.0f}" font-family="sans-serif" font-size="13">{title} sets={len(sets)} pieces={len(o["placements"])} util={util:.3f}</text>')
    s.append("</svg>")
    return "\n".join(s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("output"); ap.add_argument("-o", default="out.svg")
    ap.add_argument("--scale", type=float, default=0.2); ap.add_argument("--title", default="")
    a = ap.parse_args()
    open(a.o, "w").write(render(a.input, a.output, a.scale, a.title or os.path.basename(a.input)))
