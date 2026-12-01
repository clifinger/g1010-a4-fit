#!/bin/bash
set -euo pipefail

QUEUE=${QUEUE:-G1010}
PPD=/etc/cups/ppd/$QUEUE.ppd
CONVS=/usr/share/cups/mime/cupsfilters-universal.convs
FILTERS=/usr/lib/cups/filter

[ "$(id -u)" -eq 0 ] || { echo "root requis"; exit 1; }

[ -f "$PPD.pre-g1010" ] && cp -a "$PPD.pre-g1010" "$PPD"
[ -f "$CONVS.pre-g1010" ] && cp -a "$CONVS.pre-g1010" "$CONVS"
rm -f "$FILTERS/g1010-fit" "$FILTERS/g1010-prepdf"
systemctl restart cups
sleep 3
echo "retour arrière effectué, file $QUEUE restaurée"
