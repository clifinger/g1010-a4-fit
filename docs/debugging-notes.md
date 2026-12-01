# Measurements

Numbers behind the fix, taken on a Canon PIXMA G1010, plain A4 in the rear tray, CUPS with Gutenprint 5.3.5.

## Where the dead zone is

Sheet from `tools/margin_calibration.py`, printed with the stock queue options.

Bottom edge: the 15 mm line is missing, only its label at 16 mm printed, the 20 mm line is intact. Top, left and right accept 5 mm.

The bottom is unusable up to roughly 15.5 mm, hence the 20 mm margin in the filter.

## Editing `*ImageableArea`

PPD set to `*ImageableArea A4/A4: "0.000 43.940 595.000 842.000"` (43.94 pt = 15.5 mm).

The raster shrinks from 104,420,928 to 98,973,750 bytes, exactly the bottom strip removed. Content is cropped, not scaled, so this approach loses data.

`*HWMargins` in the PPD is ignored by this chain: the filters derive the printable area from `*ImageableArea`. The Ghostscript command still shows `.HWMargins[0 0 0 0]` after the edit.

## Scaling support

No usable `print-scaling` or `fit-to-page`: neither `gstoraster`, `pdftoraster`, `universal` nor `rastertogutenprint.5.3` mentions them. Nothing in the stock chain can fit a page into a smaller printable box, which is why a filter was needed.

## Where the filter has to sit

Declared in the PPD (`*cupsFilter2: pdf -> application/vnd.cups-raster`), cupsd treats it as the last filter and drops `rastertogutenprint`. The printer then receives raw CUPS raster: 208,841,852 bytes for two pages, magic `3SaR`.

Wired in `cupsfilters-universal.convs` instead, the chain is `input -> g1010-fit -> CUPS raster -> rastertogutenprint -> printer`:

| Test (socket queue, no paper) | This chain | Stock chain |
|---|---|---|
| two-page PDF | 402,654 bytes of printer data, 9 s, magic `3c3f786d` | 346,338 bytes |
| A4 JPEG | 2,941,640 bytes, 6 s | - |
| already fitted PDF | scale 1.000, raster byte-identical | - |

## Raster resolution

The stock chain is not uniform: an image goes through `imagetopdf` and lands as a 300 dpi raster (27,490,392 bytes for A4 RGB), a PDF goes through `pdftopdf` and Ghostscript and lands at 600 dpi (208,841,852 bytes for two pages).

Rasterising images at 600 dpi changes Gutenprint's dithering on plain paper: the print comes out lighter, blacks dull, colours pale.

| Input | Raster | Bytes |
|---|---|---|
| JPEG / PNG / TIFF | 300 dpi | 26,090,796 (stock: 27,490,392) |
| PDF / PostScript | 600 dpi | 208,745,312 for two pages (stock: 208,841,852) |

## Image sharpness

Resizing the bitmap onto a 300 dpi canvas with Pillow (a 2.8x upscale for an 816 px wide photo), saving it as JPEG, then letting Ghostscript shrink the page means two resamplings and one lossy re-encode.

Shipping the original JPEG bytes as a `/DCTDecode` image and placing it with the content-stream matrix leaves a single sampling pass from the original pixels. Measured at 600 dpi over the content area, variance of a 3x3 Laplacian:

| Path | Variance | PDF size |
|---|---|---|
| resize then shrink | 19.9 | 751,560 bytes |
| direct embed | 325.3 | 112,548 bytes |

PNG and TIFF use the same placement with a Flate stream.
