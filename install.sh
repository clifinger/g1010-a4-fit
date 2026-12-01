#!/bin/bash
set -euo pipefail

QUEUE=${QUEUE:-G1010}
PPD=/etc/cups/ppd/$QUEUE.ppd
CONVS=/usr/share/cups/mime/cupsfilters-universal.convs
FILTERS=/usr/lib/cups/filter

[ "$(id -u)" -eq 0 ] || { echo "root requis"; exit 1; }
[ -f "$PPD" ] || { echo "PPD introuvable: $PPD"; exit 1; }

here=$(cd "$(dirname "$0")" && pwd)

install -m 755 -o root -g root "$here/filter/g1010-fit" "$FILTERS/g1010-fit"
install -m 755 -o root -g root "$here/filter/g1010-prepdf" "$FILTERS/g1010-prepdf"

if [ ! -f "$PPD.pre-g1010" ] || grep -q '^\*cupsFilter2:' "$PPD.pre-g1010"; then
    python3 - "$PPD" "$PPD.pre-g1010" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
lines = [l for l in open(src) if not l.startswith("*cupsFilter2:")]
open(dst, "w").writelines(lines)
PY
    chown root:lp "$PPD.pre-g1010"
    chmod 640 "$PPD.pre-g1010"
fi

python3 - "$PPD" "$here/ppd/cupsfilter2-lines.txt" <<'PY'
import sys
ppd, lines_file = sys.argv[1], sys.argv[2]
lines = [l.rstrip("\n") for l in open(lines_file) if l.strip() and not l.startswith("#")]
src = open(ppd).read()
kept = [l for l in src.splitlines(keepends=True) if not l.startswith("*cupsFilter2:")]
joined = "".join(kept)
anchor = "*cupsFilter:"
i = joined.index(anchor)
open(ppd, "w").write(joined[:i] + "\n".join(lines) + "\n" + joined[i:])
PY

if [ ! -f "$CONVS.pre-g1010" ]; then
    cp -a "$CONVS" "$CONVS.pre-g1010"
fi

python3 - "$CONVS" <<'PY'
import sys
path = sys.argv[1]
lines = open(path).read().splitlines(keepends=True)
lines = [l for l in lines if "g1010-prepdf" not in l and "G1010:" not in l]
for i, line in enumerate(lines):
    first = line.split()[:1]
    if first and first[0] in ("image/jpeg", "image/png", "image/tiff", "application/postscript"):
        if not line.lstrip().startswith("#"):
            lines[i] = "# " + line
idx = next(i for i, l in enumerate(lines) if l.startswith("# Input formats")) + 2
add = [
    "# G1010: images and PostScript normalised to PDF before the printer filter\n",
    "image/jpeg application/pdf 0 g1010-prepdf\n",
    "image/png application/pdf 0 g1010-prepdf\n",
    "image/tiff application/pdf 0 g1010-prepdf\n",
    "application/postscript application/pdf 0 g1010-prepdf\n",
]
lines[idx:idx] = add
open(path, "w").writelines(lines)
PY

systemctl restart cups
sleep 3
echo "installé. teste: lp -d $QUEUE fichier.jpg"
