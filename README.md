# Canon G1010 on Linux: stop the bottom of A4 pages from being chewed off

If you print on a Canon PIXMA G1010 under Linux, you have probably noticed that the bottom of a full page comes out missing. Not a margin you can see, just gone. This repo is the fix.

Tested on one machine: openSUSE, CUPS, Gutenprint 5.3.5, plain A4 paper in the rear tray, USB.

## What's happening

The Gutenprint PPD claims the whole sheet is printable:

```
*ImageableArea A4/A4:  "0.000 0.000 595.000 842.000"
*HWMargins:            0.000 0.000 0.000 0.000
```

So CUPS thinks there is no dead zone and `StpiShrinkOutput=Shrink` has nothing to shrink. The hardware disagrees. Canon's spec sheet says 5 mm bottom margin for bordered A4; on my printer the real number is worse.

I measured it by printing a calibration sheet (`tools/margin_calibration.py`), with labelled lines at 5, 10, 15, 20, 25 and 30 mm from each edge. On the bottom edge the 15 mm line was absent, its label at 16 mm was there, and the 20 mm line was intact. Top and sides were fine down to 5 mm. So the bottom dead zone is around 15.5 mm.

That is why a symmetric 8.5 mm margin is not enough and the page still came out clipped.

## The fix

A CUPS filter (`filter/g1010-fit`) that puts the content inside a safe box before rasterizing:

| Edge | Margin |
|---|---|
| top | 10 mm |
| right | 8 mm |
| bottom | 20 mm |
| left | 8 mm |

It handles PDF, PostScript, JPEG, PNG and TIFF, so it fires whether you print from LibreOffice, Firefox, GIMP or an image viewer. The page is scaled only when it needs to be, and the content is centred inside the box rather than the page.

```bash
sudo ./install.sh      # filter + five MIME rules, then restarts CUPS
sudo ./uninstall.sh    # back to stock
```

After installing, print something and check the log:

```bash
sudo journalctl -t g1010-fit -n 5
# kind=pdf scale=0.934 a4=True   -> fitted
# kind=pdf scale=1.000 a4=True   -> already fine, left untouched
# kind=jpeg embed box dpi=300    -> image placed without resampling
```

## Why a filter

Two obvious approaches do not work, and both are worth knowing before you try this yourself.

Editing `*ImageableArea` in the PPD does not scale the page, it crops it. I set the bottom to 15.5 mm and the raster came back 98,973,750 bytes instead of 104,420,928, exactly the strip that disappeared. There is no `print-scaling` or `fit-to-page` support in `gstoraster`, `pdftoraster`, `universal` or `rastertogutenprint` on this system, so CUPS cannot fit a page into a smaller printable box on its own.

Declaring the filter in the PPD (`*cupsFilter2: application/pdf application/vnd.cups-raster`) makes cupsd treat it as the last filter and drop `rastertogutenprint` from the chain. The printer receives raw CUPS raster: 208 MB for a two-page document against 346 KB for the stock chain.

So the filter is wired the way cups-filters wires its own `universal`: five rules in `/usr/share/cups/mime/cupsfilters-universal.convs` mapping those source types to `application/vnd.cups-raster` via `g1010-fit`, with the stock `universal-input` shortcuts for the same types commented out. The chain becomes `input -> g1010-fit -> CUPS raster -> rastertogutenprint -> printer`, and two pages cost 402 KB in 9 seconds.

That file belongs to the cups-filters package. A package update puts it back, and `install.sh` is what you run again afterwards.

## Keeping the print looking right

Images are rasterized at 300 dpi and documents at 600 dpi, which is what the stock chain does. Rasterizing images at 600 dpi changes Gutenprint's dithering on plain paper and the page comes out visibly lighter, with dull blacks and pale colours.

Images are also placed without resampling: the original JPEG goes into the PDF as a `/DCTDecode` image and the position and size live in the content stream. Resizing the bitmap onto a canvas and letting Ghostscript shrink it afterwards resamples twice and recompresses the JPEG; the content area measured a Laplacian variance of 20 that way against 325 for the direct path. PNG and TIFF go in lossless (Flate) with the same placement.

## Files

| File | What it does |
|---|---|
| `filter/g1010-fit` | the CUPS filter: fitting, passthrough, fail-open, syslog logging |
| `install.sh` / `uninstall.sh` | installs or removes the filter and the MIME rules |
| `tools/margin_calibration.py` | builds the calibration sheet so you can measure your own printer |
| `tools/a4_fit.py` | same fitting offline, for documents you want to pre-shape; reports measured margins |
| `docs/debugging-notes.md` | the measurements, with numbers |

## If your printer is different

Print the calibration sheet first. If your bottom dead zone is 5 mm, you do not need any of this. If it is 16 mm, change `SAFE_BOTTOM_MM` near the top of the filter to something comfortably above it and reinstall.

```bash
python3 tools/margin_calibration.py --out calibration.pdf
lp -d G1010 calibration.pdf
```
