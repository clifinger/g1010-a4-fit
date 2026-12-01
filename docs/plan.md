# Plan and verification record

How the queue-level filter was built and what was checked before letting it near a real printer, after an earlier attempt broke jobs.

## Goal

Every A4 job sent to the printer lands inside the safe box (top 10, right 8, bottom 20, left 8 mm) and can never turn a printable job into a failed one.

## Guarantees

| Id | Guarantee | How it was checked |
|---|---|---|
| G1 | Fail-open: any filter error still prints the page, unfitted | simulated exception in the fitting step, raster produced, exit 0 |
| G2 | Idempotence: an already fitted file passes through untouched | raster md5 identical with and without the filter |
| G3 | No format regression: text, multi-page PDF, PS, JPEG, PNG, TIFF | six cases, each producing a valid `RaS` raster |
| G4 | Rollback works before the config is left in place | install, uninstall, install again |
| G5 | Volumes measured, not guessed | bytes received on a socket queue, wall clock per job |

## Phase 0: freeze the starting state

Record `md5sum` of the PPD and the MIME convs file, confirm the queue is stock (`cupsFilter2` count 0, no `g1010` rule), confirm nothing holds the USB node (`sudo fuser -v`), queue empty, printer idle.

## Phase 1: one filter, fail-open

A single `g1010-fit` accepting `application/pdf`, `application/postscript`, `image/jpeg|png|tiff` and emitting `application/vnd.cups-raster`.

1. Normalise to A4 PDF: images through Pillow, PS/PDF through `gs -dPDFFitPage -dFIXEDMEDIA`.
2. Bounding box from a 72 dpi render thresholded at 240, union over pages. Inside the box means no change at all.
3. Otherwise two `gs` passes (reduced page, then `PageOffset`), centring the content box.
4. Rasterise with `pdftoraster` using the job options.
5. Global `try/except` with a nominal fallback path, and a second fallback through `universal`; exit 0 whenever a valid raster exists.
6. `timeout` on every external call, syslog logging through `logger -t g1010-fit`.

## Phase 2: test queue, no paper

A `G1010T` queue pointing at `socket://127.0.0.1:PORT`, drained by `nc`, with the filter wired in the MIME database. Check the chain in the log, bytes received, and the journal line showing `scale`.

## Phase 3: measure before touching the real queue

Time an A4 JPEG and a multi-page PDF on the test queue, record payload size and duration. Keep 600 dpi when a page stays under roughly 45 s and the payload stays sane, otherwise drop to 300 dpi as the stock chain does.

## Phase 4: install on the real queue

Backups verified, filter and MIME rules in place, `systemctl restart cups`, then `Started filter /usr/lib/cups/filter/g1010-fit` in the log for a PDF and a JPEG, and a text job that must go through untouched. Real prints afterwards to confirm the framing on paper.

## Phase 5: rollback drill

`uninstall.sh`, check `cupsFilter2=0` and no `g1010` rule left, print again to prove the stock path still works, then reinstall.

## Phase 6: documentation

README, this record and the debugging notes kept in step with what the code actually does.

## Decisions and risks

- `cupsfilters-universal.convs` belongs to the cups-filters package and a package update rewrites it. `install.sh` re-applies the rules; the stock file is kept as `*.pre-g1010`.
- A 600 dpi A4 raster is 104 MB uncompressed. The measurement above decides whether that is acceptable; the printer compresses it downstream, so the payload on the wire stays small.
- CUPS caches the PPD in memory. Always restart cups after touching filters and re-read `Started filter` rather than trusting the files on disk.
- `ErrorPolicy=stop-printer` means a filter failure disables the queue. That is why fail-open matters more than perfect fitting.
