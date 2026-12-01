#!/usr/bin/env python3
"""Generate a one-page A4 calibration sheet for a border-clipping printer.

Print it with the real job options (same paper, media type, shrink setting),
then read off which labelled band survived on each edge. The sheet marks
lines at 5,10,15,20,25,30 mm from every edge and a 10 mm ruler grid, plus
corner crosses so skew is visible. No dependencies beyond ghostscript.

Usage:
    margin_calibration.py --out ~/print/calibration.pdf
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

W_MM, H_MM = 210.0, 297.0
BANDS = (5, 10, 15, 20, 25, 30)


def ps_code() -> str:
    lines = [
        "%!PS-Adobe-3.0",
        "<< /PageSize [595.276 841.89] >> setpagedevice",
        "/Helvetica findfont 9 scalefont setfont",
        "/mm { 72 mul 25.4 div } bind def",
        "1 setlinewidth 0 setgray",
    ]
    # every band, all four edges: full-length hairline with a label
    for band in BANDS:
        v = f"{band} mm"
        lines += [
            f"newpath 0 mm {band} mm moveto 210 mm {band} mm lineto stroke",
            f"newpath 0 mm {297 - band} mm moveto 210 mm {297 - band} mm lineto stroke",
            f"newpath {band} mm 0 mm moveto {band} mm 297 mm lineto stroke",
            f"newpath {210 - band} mm 0 mm moveto {210 - band} mm 297 mm lineto stroke",
            f"{band + 1} mm {band + 1} mm moveto ({v} bas) show",
            f"{band + 1} mm {296 - band} mm moveto ({v} haut) show",
        ]
    # thicker emphasis every 10 mm on the bottom edge
    for band in (10, 20, 30):
        lines += [
            "4 setlinewidth",
            f"newpath 0 mm {band} mm moveto 210 mm {band} mm lineto stroke",
        ]
    lines.append("1 setlinewidth")
    # ruler ticks every 5 mm along left and bottom, numbered every 10 mm
    for x in range(5, 206, 5):
        ln = 3 if x % 10 == 0 else 1.5
        lines += [
            f"newpath {x} mm 0 mm moveto {x} mm {ln} mm lineto stroke",
            f"newpath {x} mm 297 mm moveto {x} mm {297 - ln} mm lineto stroke",
        ]
        if x % 10 == 0:
            lines.append(f"{x - 4} mm 4 mm moveto ({x}) show")
    for y in range(5, 291, 5):
        ln = 3 if y % 10 == 0 else 1.5
        lines += [
            f"newpath 0 mm {y} mm moveto {ln} mm {y} mm lineto stroke",
            f"newpath 210 mm {y} mm moveto {210 - ln} mm {y} mm lineto stroke",
        ]
    # corner crosses to read skew and shift
    for cx, cy in ((15, 15), (195, 15), (15, 282), (195, 282), (105, 148.5)):
        lines += [
            "2 setlinewidth",
            f"newpath {cx - 6} mm {cy} mm moveto {cx + 6} mm {cy} mm lineto stroke",
            f"newpath {cx} mm {cy - 6} mm moveto {cx} mm {cy + 6} mm lineto stroke",
        ]
    lines += [
        "1 setlinewidth",
        "105 mm 170 mm moveto (CALIBRATION A4 - noter les lignes visibles) dup stringwidth pop 2 div neg 0 rmoveto show",
        "105 mm 163 mm moveto (bas / haut / gauche / droite : premiere ligne coupee ?) dup stringwidth pop 2 div neg 0 rmoveto show",
        "showpage",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate an A4 margin calibration sheet.")
    parser.add_argument("--out", default="~/print/calibration.pdf")
    args = parser.parse_args()

    if not shutil.which("gs"):
        raise SystemExit("ghostscript (gs) is required")
    dst = Path(args.out).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        ps = Path(tmp) / "cal.ps"
        ps.write_text(ps_code())
        subprocess.run(
            ["gs", "-q", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite",
             "-dFIXEDMEDIA", "-dDEVICEWIDTHPOINTS=595.276", "-dDEVICEHEIGHTPOINTS=841.89",
             "-dAutoRotatePages=/None", f"-sOutputFile={dst}", str(ps)],
            check=True,
        )
    print(dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
