#!/usr/bin/env python3
"""Fit PDFs and raster images onto a paper page, with a safe printable box.

PDFs go through Ghostscript twice: -dPDFFitPage into a reduced page, then
PageOffset onto the real page (the only way to get asymmetric margins).
Rasters are centred inside the same safe box on a white canvas at 300 dpi.
Byte-identical inputs are reported and only the first is converted.

Default margins (top,right,bottom,left in mm) are deliberately asymmetric:
gutenprint PPDs for Canon G-series declare ImageableArea = the whole page,
so nothing upstream reserves the hardware's unprintable bottom strip.

Usage:
    a4_fit.py --out a4_print *.pdf *.jpg
    a4_fit.py --out a4_print --margins 10,8,18,8 folder/*
    a4_fit.py --out a4_print --margins 12 --paper letter *.pdf

Prints a JSON report on stdout: per file source page size/pages, output page
size/pages, margins measured on the rendered output, and skipped duplicates.
"""

from __future__ import annotations

import argparse
import io
import zlib
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PAPERS = {  # points, 300 dpi pixels
    "a4": ((595.276, 841.89), (2480, 3508)),
    "letter": ((612.0, 792.0), (2550, 3300)),
    "legal": ((612.0, 1008.0), (2550, 4200)),
}
RASTER_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
DEFAULT_MARGINS_MM = "10,8,20,8"  # top,right,bottom,left; bottom measured on the G1010
DPI = 300


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mm_to_px(mm: float) -> int:
    return round(mm / 25.4 * DPI)


def mm_to_pt(mm: float) -> float:
    return mm * 72.0 / 25.4


def parse_margins(spec: str) -> tuple[float, float, float, float]:
    parts = [float(p) for p in spec.replace(" ", "").split(",") if p]
    if len(parts) == 1:
        t = r = b = l = parts[0]
    elif len(parts) == 4:
        t, r, b, l = parts
    else:
        raise ValueError("margins must be 'all' or 'top,right,bottom,left'")
    if min(t, r, b, l) < 0:
        raise ValueError("margins must be positive")
    return t, r, b, l


def pdfinfo(path: Path) -> dict:
    info: dict = {}
    if not shutil.which("pdfinfo"):
        return info
    out = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True)
    for line in out.stdout.splitlines():
        if line.startswith("Pages:"):
            info["pages"] = int(line.split(":")[1].strip())
        elif line.startswith("Page size:"):
            info["page_size"] = line.split(":", 1)[1].strip()
    return info


def gs(args: list[str]) -> None:
    if not shutil.which("gs"):
        raise RuntimeError("ghostscript (gs) is required to refit PDFs")
    subprocess.run(["gs", "-q", "-dBATCH", "-dNOPAUSE", *args], check=True, capture_output=True)


def fit_pdf(src: Path, dst: Path, paper: str, margins: tuple[float, float, float, float]) -> None:
    size_pt = PAPERS[paper][0]
    t, r, b, l = margins
    inner_w = size_pt[0] - mm_to_pt(l) - mm_to_pt(r)
    inner_h = size_pt[1] - mm_to_pt(t) - mm_to_pt(b)
    if inner_w <= 0 or inner_h <= 0:
        raise RuntimeError("margins larger than the page")

    with tempfile.TemporaryDirectory() as tmp:
        inner = Path(tmp) / "inner.pdf"
        gs([
            "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", "-dFIXEDMEDIA",
            f"-dDEVICEWIDTHPOINTS={inner_w:.2f}", f"-dDEVICEHEIGHTPOINTS={inner_h:.2f}",
            "-dPDFFitPage", "-dAutoRotatePages=/None",
            f"-sOutputFile={inner}", str(src),
        ])
        gs([
            "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", "-dPDFSETTINGS=/prepress",
            "-dFIXEDMEDIA", "-dEmbedAllFonts=true",
            f"-dDEVICEWIDTHPOINTS={size_pt[0]:.2f}", f"-dDEVICEHEIGHTPOINTS={size_pt[1]:.2f}",
            f"-sOutputFile={dst}",
            "-c", f"<</PageOffset [{mm_to_pt(l):.2f} {mm_to_pt(b):.2f}]>> setpagedevice",
            "-f", str(inner),
        ])


def _pdf_objects(objects):
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode())
        out.write(body)
        out.write(b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def fit_image(src: Path, dst: Path, paper: str, margins: tuple[float, float, float, float]) -> None:
    from PIL import Image

    page_w, page_h = PAPERS[paper][0]
    top, right, bottom, left = (value * 72.0 / 25.4 for value in margins)
    box_w, box_h = page_w - left - right, page_h - top - bottom
    if box_w <= 0 or box_h <= 0:
        raise RuntimeError("margins larger than the page")

    raw = src.read_bytes()
    suffix = src.suffix.lower()
    if suffix in (".jpg", ".jpeg"):
        probe = Image.open(io.BytesIO(raw))
        width, height = probe.size
        space = "/DeviceCMYK" if probe.mode == "CMYK" else "/DeviceRGB"
        stream, filt = raw, b"/Filter /DCTDecode"
    else:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        width, height = image.size
        space = "/DeviceRGB"
        stream, filt = zlib.compress(image.tobytes()), b"/Filter /FlateDecode"

    ratio = min(box_w / width, box_h / height)
    draw_w, draw_h = width * ratio, height * ratio
    x = left + (box_w - draw_w) / 2.0
    y = bottom + (box_h - draw_h) / 2.0
    content = f"q {draw_w:.4f} 0 0 {draw_h:.4f} {x:.4f} {y:.4f} cm /Im0 Do Q\n".encode()
    image_body = (
        f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} "
        f"/ColorSpace {space} /BitsPerComponent 8 ".encode()
        + filt + f" /Length {len(stream)} >>\nstream\n".encode()
        + stream + b"\nendstream"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.3f} {page_h:.3f}] "
         f"/Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>").encode(),
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"endstream",
        image_body,
    ]
    dst.write_bytes(_pdf_objects(objects))


def measure_margins(pdf: Path, dpi: int = 100) -> dict | None:
    """Render page 1 and measure the real ink margins, in mm."""
    if not shutil.which("pdftoppm"):
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "p"
        subprocess.run(
            ["pdftoppm", "-r", str(dpi), "-png", "-f", "1", "-l", "1", "-singlefile", str(pdf), str(out)],
            check=True, capture_output=True,
        )
        im = Image.open(out.with_suffix(".png")).convert("L")
    w, h = im.size
    mask = im.point(lambda v: 255 if v < 240 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return {"ink": False}
    left, top, right, bottom = bbox
    to_mm = lambda px: round(px / dpi * 25.4, 1)
    return {
        "ink": True,
        "top_mm": to_mm(top),
        "bottom_mm": to_mm(h - bottom),
        "left_mm": to_mm(left),
        "right_mm": to_mm(w - right),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("files", nargs="+", help="PDFs and/or raster images")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--paper", default="a4", choices=sorted(PAPERS))
    parser.add_argument(
        "--margins", default=DEFAULT_MARGINS_MM,
        help="safe margins in mm as top,right,bottom,left (or a single value)",
    )
    args = parser.parse_args(argv)

    margins = parse_margins(args.margins)
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    report: dict = {
        "output_dir": str(out_dir),
        "paper": args.paper,
        "margins_mm": dict(zip(("top", "right", "bottom", "left"), margins)),
        "files": [],
        "duplicates": [],
        "errors": [],
    }
    seen: dict[str, Path] = {}

    for raw in args.files:
        src = Path(raw).expanduser()
        if not src.is_file():
            report["errors"].append({"file": str(src), "error": "not a file"})
            continue

        digest = md5(src)
        if digest in seen:
            report["duplicates"].append({"file": src.name, "identical_to": seen[digest].name})
            continue
        seen[digest] = src

        suffix = src.suffix.lower()
        dst = out_dir / f"{src.stem} ({args.paper.upper()}).pdf"
        entry: dict = {"file": src.name, "output": dst.name}
        try:
            if suffix == ".pdf":
                entry["source"] = pdfinfo(src)
                fit_pdf(src, dst, args.paper, margins)
            elif suffix in RASTER_SUFFIXES:
                fit_image(src, dst, args.paper, margins)
            else:
                raise RuntimeError(f"unsupported type {suffix}")
            entry["result"] = pdfinfo(dst)
            entry["measured"] = measure_margins(dst)
            report["files"].append(entry)
        except Exception as exc:  # noqa: BLE001 - surfaced in the report
            report["errors"].append({"file": src.name, "error": str(exc)})

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
