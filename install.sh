#!/bin/bash
set -euo pipefail

FILTERS=/usr/lib/cups/filter
CONVS=/usr/share/cups/mime/cupsfilters-universal.convs

[ "$(id -u)" -eq 0 ] || { echo "root requis"; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)

install -m 755 -o root -g root "$here/filter/g1010-fit" "$FILTERS/g1010-fit"

[ -f "$CONVS.pre-g1010" ] || cp -a "$CONVS" "$CONVS.pre-g1010"

python3 - "$CONVS" <<'PY'
import sys
path = sys.argv[1]
lines = open(path).read().splitlines(keepends=True)
lines = [l for l in lines if "g1010-fit" not in l and "G1010 :" not in l]
targets = ("image/jpeg", "image/png", "image/tiff", "application/pdf", "application/postscript")
for index, line in enumerate(lines):
    parts = line.split()
    if parts and parts[0] in targets and not line.lstrip().startswith("#"):
        lines[index] = "# " + line
anchor = next(i for i, l in enumerate(lines) if l.startswith("# Input formats")) + 2
add = [
    "# G1010 : cadrage dans la zone reellement imprimable avant rasterisation\n",
    "application/pdf application/vnd.cups-raster 0 g1010-fit\n",
    "application/postscript application/vnd.cups-raster 0 g1010-fit\n",
    "image/jpeg application/vnd.cups-raster 0 g1010-fit\n",
    "image/png application/vnd.cups-raster 0 g1010-fit\n",
    "image/tiff application/vnd.cups-raster 0 g1010-fit\n",
]
lines[anchor:anchor] = add
open(path, "w").writelines(lines)
PY

systemctl restart cups
sleep 4
grep -c g1010-fit "$CONVS"
echo "installe. verifier : sudo journalctl -t g1010-fit -n 5"
