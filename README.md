# Canon G1010 on Linux: stop the bottom of A4 pages from being chewed off

If you print on a Canon PIXMA G1010 under Linux, you have probably noticed that the bottom of a full page comes out missing. Not a margin you can see, just gone. This repo is the fix I ended up with after measuring what the printer actually does.

Everything here was tested on one machine: openSUSE, CUPS, Gutenprint 5.3.5, plain A4 paper in the rear tray, USB.

## What's actually happening

The Gutenprint PPD for this printer claims the whole sheet is printable:

```
*ImageableArea A4/A4:  "0.000 0.000 595.000 842.000"
*HWMargins:            0.000 0.000 0.000 0.000
```

So CUPS thinks there is no dead zone, and `StpiShrinkOutput=Shrink` has nothing to shrink. The hardware disagrees. Canon's spec sheet says 5 mm bottom margin for bordered A4. On my printer the real number is worse.

I found it by printing a calibration sheet (`tools/margin_calibration.py`), with labelled lines at 5, 10, 15, 20, 25 and 30 mm from each edge. On the bottom edge the 15 mm line was absent, its label at 16 mm was there, and the 20 mm line was intact. Top and sides were fine down to 5 mm. So the bottom dead zone is around 15.5 mm, and anything within about an inch of the bottom edge is a gamble.

That is why a symmetric 8.5 mm margin is not enough, and why the page still came out clipped when I thought I had left room.

## The fix

A CUPS filter (`filter/g1010-fit`) that puts the content inside a safe box before rasterizing:

| Edge | Margin |
|---|---|
| top | 10 mm |
| right | 8 mm |
| bottom | 20 mm |
| left | 8 mm |

It handles PDF, PostScript, JPEG, PNG and TIFF, so it fires whether you print from LibreOffice, Firefox, GIMP or an image viewer. The page is scaled only when it needs to be, and the content is centred inside the box rather than the page.

Images get special treatment: the JPEG is written into the PDF as-is (`/DCTDecode`), and the position and size go in the content stream, so nothing is re-encoded or resampled on the way in. My first version resized the bitmap onto a 300 dpi canvas and let Ghostscript shrink it afterwards. That resampled twice and recompressed the JPEG, and it showed: at 600 dpi the content area measured a Laplacian variance of 20 against 325 for the direct path, about 16 times duller. PNG and TIFF go in lossless (Flate) with the same placement.

```bash
sudo ./install.sh      # filter + five MIME rules, then restarts CUPS
sudo ./uninstall.sh    # back to stock
```

After installing, print something and check the log:

```bash
sudo journalctl -t g1010-fit -n 5
# kind=pdf scale=0.934 a4=True   -> fitted
# kind=pdf scale=1.000 a4=True   -> already fine, left untouched
# kind=raster passthrough        -> already rasterized upstream, copied through
```

## Two things that do not work

Worth knowing if you try this yourself, because both cost me hours.

**Editing `*ImageableArea` in the PPD.** A smaller imageable area does not scale the page, it crops it. I set the bottom to 15.5 mm and the raster came back 98,973,750 bytes instead of 104,420,928, exactly the strip that disappeared. Content gone. There is no `print-scaling` or `fit-to-page` support in `gstoraster`, `pdftoraster`, `universal` or `rastertogutenprint` on this system, so CUPS cannot fit a PDF into a smaller printable box by itself.

**Declaring the filter in the PPD.** With `*cupsFilter2: application/pdf application/vnd.cups-raster` in the queue PPD, cupsd treats your filter as the last one and drops `rastertogutenprint` from the chain. The printer receives raw CUPS raster: 208 MB for a two-page document, against 346 KB for the stock chain. Pages come out blank, or the job dies.

The arrangement that works is the one cups-filters uses for its own `universal` filter: five rules in `/usr/share/cups/mime/cupsfilters-universal.convs` mapping those source types to `application/vnd.cups-raster` via `g1010-fit`, with the stock `universal-input` shortcuts for the same types commented out. The chain becomes `input -> g1010-fit -> CUPS raster -> rastertogutenprint -> printer`, and two pages cost 402 KB in 9 seconds instead of 208 MB.

That file belongs to the cups-filters package. A package update puts it back, and `install.sh` is what you run again afterwards.

## Details that bit me

A text file printed through the queue arrives at the filter already rasterized, because `universal` ran first. The filter sees a `RaS` blob of about 104 MB. Copy it through; converting it again fails the job.

A file already inside the safe box must come out byte for byte identical, otherwise every reprint shrinks the page a little more. The filter measures the content bounding box first and rasterizes the original bytes when nothing needs to move. Checked by comparing the md5 of the raster with and without the filter.

If anything in the fitting path throws (Ghostscript, Pillow, the measurement), the filter falls back to printing the same page without fitting. A printer that prints an uncentred page beats a printer that refuses to print.

Logs go through `logger`, because the CUPS service runs with `PrivateTmp=true` and anything a filter writes to `/tmp` is invisible from your session.

## A different failure with the same symptom: Wine holds the printer

While chasing the clipping I hit jobs that sat at `Sending data to printer` with no error and no paper coming out. Nothing to do with the filter. A Wine game (MTG Arena in my case) had claimed the printer's USB device through `wineusb`, and CUPS was blocked writing to it.

```bash
sudo fuser -v /dev/bus/usb/001/003     # find the node with lsusb first
# ... youruser  12345 F.... winedevice.exe
```

Setting the `wineusb` service to `Start=4` in the prefix, which sounds like the obvious fix, was not enough: Wine still opened the device while a Windows program was running. What does work is a udev rule plus removing your desktop user from the `lp` group:

```bash
sudo cp udev/70-g1010-cups-only.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=usb
sudo gpasswd -d "$USER" lp     # takes effect after you log in again
```

The printer node ends up `root:lp 0660`. CUPS keeps printing because it runs as `lp`, and Wine, running as your user, cannot open it. Gamepads are unaffected, they go through `winebus`, not `wineusb`.

If you would rather keep access from Wine, skip the group removal and quit the game before printing. Killing the leftover `winedevice.exe` processes after it exits also frees the device.

## Files

| File | What it does |
|---|---|
| `filter/g1010-fit` | the CUPS filter: fitting, passthrough, fail-open, syslog logging |
| `install.sh` / `uninstall.sh` | installs or removes the filter and the MIME rules |
| `udev/70-g1010-cups-only.rules` | keeps the printer USB node out of your user's reach |
| `tools/margin_calibration.py` | builds the calibration sheet so you can measure your own printer |
| `tools/a4_fit.py` | same fitting offline, for documents you want to pre-shape; reports measured margins |
| `docs/debugging-notes.md` | every measurement and dead end, with numbers |
| `docs/plan.md` | the plan and the guarantees that were checked before installing |

## If your printer is different

Print the calibration sheet first. If your bottom dead zone is 5 mm, you do not need any of this. If it is 16 mm, change `SAFE_BOTTOM_MM` near the top of the filter to something comfortably above it and reinstall.

```bash
python3 tools/margin_calibration.py --out calibration.pdf
lp -d G1010 calibration.pdf
```
