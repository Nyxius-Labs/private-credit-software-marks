"""Render figures/blog/*.svg to PNG with matplotlib and flag any text outside the 660x360 viewBox.

Run: python3 code/svg_preview.py figures/blog figures/blog/preview
"""
import sys, re, pathlib
import xml.etree.ElementTree as ET
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
out = pathlib.Path(sys.argv[2]); out.mkdir(exist_ok=True)
for f in sorted(pathlib.Path(sys.argv[1]).glob("*.svg")):
    root = ET.parse(f).getroot()
    W, H = 660, 360
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor="black")
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off"); ax.set_facecolor("black")
    texts = []
    for el in root:
        t = el.tag.split("}")[-1]; a = el.attrib
        if t == "line":
            ax.plot([float(a["x1"]), float(a["x2"])], [float(a["y1"]), float(a["y2"])], color=a["stroke"], lw=float(a.get("stroke-width", 1)))
        elif t == "rect":
            ax.add_patch(plt.Rectangle((float(a["x"]), float(a["y"])), float(a["width"]), float(a["height"]), color=a["fill"]))
        elif t == "polyline":
            pts = [tuple(map(float, p.split(","))) for p in a["points"].split()]
            ax.plot(*zip(*pts), color=a["stroke"], lw=float(a["stroke-width"]), ls="--" if "stroke-dasharray" in a else "-")
        elif t == "circle":
            ax.plot(float(a["cx"]), float(a["cy"]), "o", color=a["fill"], ms=float(a["r"]) * 1.5)
        elif t == "text":
            ha = {"start": "left", "middle": "center", "end": "right"}[a.get("text-anchor", "start")]
            texts.append(ax.text(float(a["x"]), float(a["y"]), el.text, color=a["fill"], fontsize=float(a["font-size"]) * 0.75, ha=ha, va="baseline", family="serif"))
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    bad = []
    for tx in texts:
        bb = tx.get_window_extent(r)
        if bb.x0 < 0 or bb.x1 > W or bb.y0 < 0 or bb.y1 > H:
            bad.append(tx.get_text())
    fig.savefig(out / (f.stem + ".png"), facecolor="black")
    plt.close(fig)
    print(f.name, "clipped:" if bad else "ok", bad)
