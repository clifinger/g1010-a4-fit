#!/bin/bash
set -euo pipefail

FILTERS=/usr/lib/cups/filter
CONVS=/usr/share/cups/mime/cupsfilters-universal.convs

[ "$(id -u)" -eq 0 ] || { echo "root requis"; exit 1; }

[ -f "$CONVS.pre-g1010" ] && cp -a "$CONVS.pre-g1010" "$CONVS"
python3 - "$CONVS" <<'PY'
import sys
path = sys.argv[1]
lines = [l for l in open(path) if "g1010-fit" not in l and "G1010 :" not in l]
open(path, "w").writelines(lines)
PY
rm -f "$FILTERS/g1010-fit"
systemctl restart cups
sleep 4
echo "desinstalle. regles restantes : $(grep -c g1010 "$CONVS" || true)"
