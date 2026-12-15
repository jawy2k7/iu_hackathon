#!/usr/bin/env python3
"""Render a solution as SVG (y axis flipped so the sheet origin is bottom-left).

Usage: python viz.py input.json output.json out.svg [--scale PX_PER_MM]
"""
import argparse
import colorsys
import json
import zlib


def colour(key: str) -> str:
    h = (zlib.crc32(key.encode("utf-8")) % 360) / 360.0
    r, g, b = colorsys.hls_to_rgb(h, 0.6, 0.55)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def render(inst: dict, sol: dict, scale: float) -> str:
    L, W = inst["L"], inst["W"]
    radius = {p["id"]: p["radius"] for p in inst["pieces"] if "radius" in p}
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{L * scale:.0f}" height="{W * scale:.0f}" '
        f'viewBox="0 0 {L} {W}">',
        f'<rect x="0" y="0" width="{L}" height="{W}" fill="#f7f4ee" stroke="#333" stroke-width="2"/>',
        f'<g transform="translate(0,{W}) scale(1,-1)">',
    ]
    for pl in sol.get("placements", []):
        fill = colour(pl["piece_id"])
        if "center" in pl:
            x, y = pl["center"]
            out.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{radius[pl["piece_id"]]}" fill="{fill}" stroke="#222" stroke-width="0.6"/>')
        else:
            pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in pl["vertices"])
            out.append(f'<polygon points="{pts}" fill="{fill}" stroke="#222" stroke-width="0.6"/>')
    out.append("</g></svg>")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("svg")
    ap.add_argument("--scale", type=float, default=0.25)
    a = ap.parse_args()
    with open(a.input, encoding="utf-8") as f:
        inst = json.load(f)
    with open(a.output, encoding="utf-8") as f:
        sol = json.load(f)
    with open(a.svg, "w", encoding="utf-8") as f:
        f.write(render(inst, sol, a.scale))


if __name__ == "__main__":
    main()
