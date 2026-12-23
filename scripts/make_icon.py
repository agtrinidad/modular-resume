"""Draws the app icon from icon/ResumeSubmission.svg: the .ico for the Windows program and the browser.

Run it after changing the drawing, then launcher/build.py. Pillow comes with pdfplumber.
"""

import io
import re
import tempfile
from pathlib import Path

import typst
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OBSIDIAN = "#14110f"
ALABASTER = "#f3ece3"
SCALE = 8

# The drawing's own coordinates: 768 wide and high.
EYES = ((199.5, 594.5), (276.0, 593.0))
EYE_RADIUS = 24
ROBOT = (102.0, 446.0, 272.0)  # left, top, side: the robot on the front of the desk
SCENE = (-72.0, -72.0, 912.0)  # everything, with a margin

TARGETS = {
    # The whole scene turns to specks below 48 pixels, so small sizes show only the robot.
    ROOT / "launcher" / "app.ico": (16, 20, 24, 32, 40, 48, 64, 128, 256),
    ROOT / "frontend" / "public" / "favicon.ico": (16, 32, 48),
}


def view(svg: str, box: tuple[float, float, float], ink: str, robot: str, extra: str = "") -> str:
    left, top, side = box
    svg = re.sub(r'viewBox="[^"]+"', f'viewBox="{left} {top} {side} {side}"', svg, count=1)
    svg = svg.replace("#000000", ink).replace("#ffffff", robot)
    return svg.replace("</svg>", f"{extra}</svg>")


def tile(size: int, svg: str) -> Image.Image:
    if size < 48:
        # The desk takes the tile's color, so the robot stands alone.
        # Its ringed eyes blur at this size and are filled in.
        eyes = "".join(
            f'<circle cx="{x}" cy="{y}" r="{EYE_RADIUS}" fill="{OBSIDIAN}"/>' for x, y in EYES
        )
        art = view(svg, ROBOT, OBSIDIAN, ALABASTER, eyes)
    else:
        art = view(svg, SCENE, ALABASTER, OBSIDIAN)
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "art.svg").write_text(art, encoding="utf-8")
        page = Path(folder) / "icon.typ"
        page.write_text(
            "#set page(width: 100pt, height: 100pt, margin: 0pt, fill: none)\n"
            f'#box(width: 100pt, height: 100pt, radius: 18pt, clip: true, fill: rgb("{OBSIDIAN}"),'
            ' image("art.svg", width: 100pt))\n',
            encoding="utf-8",
        )
        png = typst.compile(str(page), format="png", ppi=72 * size * SCALE / 100)
    drawn = Image.open(io.BytesIO(png)).convert("RGBA")
    return drawn.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    svg = (ROOT / "icon" / "ResumeSubmission.svg").read_text(encoding="utf-8")
    for target, sizes in TARGETS.items():
        target.parent.mkdir(exist_ok=True)
        images = [tile(size, svg) for size in sizes]
        images[-1].save(target, sizes=[(s, s) for s in sizes], append_images=images[:-1])
        print(target)


if __name__ == "__main__":
    main()
