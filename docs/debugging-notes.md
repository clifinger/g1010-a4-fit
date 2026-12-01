# Debugging notes

Raw measurements and dead ends from getting this printer to stop eating the bottom of A4 pages. All numbers come from one G1010, plain A4 paper in the rear tray, USB, CUPS with Gutenprint 5.3.5.

## Edge calibration

Sheet produced by `tools/margin_calibration.py`, printed with the stock queue options (`StpiShrinkOutput=Shrink`).

Bottom edge: the 15 mm line is missing, only its label at 16 mm printed, the 20 mm line is intact. Top, left and right accept at least 5 mm.

So the bottom is unusable up to roughly 15.5–16 mm. Safety margin chosen: 20 mm.

## What `*ImageableArea` does

PPD edited to `*ImageableArea A4/A4: "0.000 43.940 595.000 842.000"` (43.94 pt = 15.5 mm).

The raster shrinks from 104,420,928 to 98,973,750 bytes, exactly the bottom strip removed. Content is cropped, not scaled. Unusable.

`*HWMargins` in the PPD is ignored by this chain: the filters derive the printable area from `*ImageableArea`. The Ghostscript command still shows `.HWMargins[0 0 0 0]` after the edit.

## Scaling options

No usable `print-scaling` or `fit-to-page`: neither `gstoraster`, `pdftoraster`, `universal` nor `rastertogutenprint.5.3` mentions them on this system. That is why a filter was needed at all.

## MIME routing

Unmodified, `image/jpeg`, `image/png`, `image/tiff`, `application/pdf` and `application/postscript` are redirected by `cupsfilters-universal.convs` to `application/vnd.universal-input`, handled internally by the `universal` filter. `*cupsFilter2` lines in the PPD are then ignored for images: only a PDF triggers the PPD filter.

First attempt converted images and PostScript to PDF with a helper filter (`g1010-prepdf`) so the PDF path would fire. Superseded: one filter in the MIME database does the whole job, which is what ships here.

## Traps

- `universal` re-reads the queue PPD, sees `application/pdf -> raster via g1010-fit`, concludes the filter is already in place and passes the PDF through untouched. Switching the child rasterizer to `pdftoraster` avoids the loop.
- `gs` cannot open a JPEG as a document (`Unrecoverable error`). Images go through Pillow.
- Ghostscript's `bbox` device counts JPEG background noise, so it reports a full-page box and the page would shrink forever. Detection uses a 72 dpi render thresholded at 240.
- Scaling the page about its centre pushes full-bleed content back out of the box. Centre the content bounding box instead.
- `PrivateTmp=true` on the CUPS service: a filter's `/tmp` traces are invisible from the user session. Use `logger` and `journalctl -t g1010-fit`.
- `FileDevice` is disabled in `cups-files.conf`, so there is no file-backed test queue. Test with a socket queue (`socket://127.0.0.1:PORT` drained by `nc`) or `cupsfilter -P`, and diagnose with `sudo cupsctl LogLevel=debug`.
- `cupsctl` restarts cupsd: an `lp` issued immediately after fails with "printer does not exist". Wait a second.
- `pdftoraster` renders at the PPD default (`601x600dpi`) and ignores `Resolution=` in the options string. A 600 dpi A4 raster is 104 MB uncompressed.

## Image sharpness

First implementation resized the bitmap onto a 300 dpi A4 canvas with Pillow (a 2.8× upscale from an 816 px wide photo), saved it as JPEG at quality 95, then let Ghostscript shrink the page by 0.913 for the safe box. Two resamplings and one lossy re-encode.

The shipped version writes the original JPEG bytes into the PDF as a `/DCTDecode` image and places it with the content stream matrix (`q w 0 0 h x y cm /Im0 Do Q`), so the rasterizer does a single sampling pass from the original pixels.

Measured at 600 dpi on the content area, variance of a 3×3 Laplacian:

| Path | Variance | PDF size |
|---|---|---|
| old, Pillow resize + gs shrink | 19.9 | 751,560 bytes |
| direct embed | 325.3 | 112,548 bytes |

PNG and TIFF use the same placement with a Flate stream, so nothing is lost there either.

## The chain that works

Attempt 1, filter declared in the PPD (`*cupsFilter2: pdf -> application/vnd.cups-raster`): cupsd replaced `rastertogutenprint` instead of chaining to it. The printer received raw CUPS raster, 208,841,852 bytes for two pages, magic `3SaR`.

Attempt 2, filter wired in `cupsfilters-universal.convs` like `universal`: the chain is `source -> g1010-fit -> raster -> rastertogutenprint`.

| Test (socket queue, no paper) | This chain | Stock chain |
|---|---|---|
| two-page PDF | 402,654 bytes, 9 s, magic `3c3f786d` | 346,338 bytes |
| A4 JPEG | 2,941,640 bytes, 6 s | - |
| plain text | 52,663 bytes, raster passthrough | 346 KB |
| already fitted PDF | `scale=1.000`, raster byte-identical | - |
| real prints | jobs 76/77, 27 s and 31 s, `scale=0.913`, pages correct | - |

Trap found here: for a text job the filter receives an already rasterized stream from `universal` (magic `3SaR`, 104 MB). Hence the rule "raster in, copy through". Without it, text jobs failed.

## Wine claiming the printer

Symptom: job stuck at `Sending data to printer`, backend holding `/dev/bus/usb/001/013`, `wchar` frozen, no CUPS error.

Cause: `sudo fuser -v /dev/bus/usb/001/013` names `winedevice.exe`. A Wine session (a game, or what is left of one) holds the device, and CUPS cannot write.

`wineusb` set to `Start=4` in every prefix (`Start=0x4` confirmed) was not enough: Wine still opened the device while a Windows program was running, verified with `fuser` during a run.

What works: a udev rule making the node `root:lp 0660`, plus removing the desktop user from group `lp`. With those groups, opening the node is refused to the user while CUPS keeps printing. Group changes apply at the next login.

Never kill the `wineserver` of a live session. It ends the user's game. Only the `winedevice.exe` / `services.exe` leftovers of a closed session are safe to remove, and only with the user's agreement.
