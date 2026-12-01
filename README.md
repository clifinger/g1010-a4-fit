# G1010 — cadrer les pages A4 sans coin mordu

Sur cette Canon PIXMA G1010, le bas de page est inutilisable jusqu'à **~15,5–16 mm** (mesuré à la feuille de calibration), alors que la spec Canon annonce 5 mm et que le PPD Gutenprint déclare la page entièrement imprimable — d'où des bas de page mangés.

Le correctif est un **filtre CUPS** : tout job A4 (PDF, PostScript, JPEG, PNG, TIFF) est réduit dans une boîte sûre asymétrique — haut 10 mm, droite 8 mm, bas 20 mm, gauche 8 mm — avant rasterisation. Le PPD de la file n'est pas modifié ; le filtre est branché dans la base MIME, comme le filtre `universal` de cups-filters.

## Installer

```bash
sudo ./install.sh     # filtre + 5 règles MIME, puis redémarrage de cups
sudo ./uninstall.sh   # retour à la configuration d'origine
```

Vérification après installation :

```bash
sudo journalctl -t g1010-fit -n 5     # "kind=… scale=…" ou "fallback"
lp -d G1010 photo.jpg                 # doit sortir cadrée, bas intact
```

## Garanties du filtre

| Cas | Comportement |
|---|---|
| contenu qui dépasse la boîte | réduit (échelle < 1) et centré sur la boîte |
| contenu déjà dans la boîte | traverse **inchangé**, raster identique octet pour octet |
| page déjà rendue en raster par un autre filtre | recopiée telle quelle (pas de double conversion) |
| erreur interne (gs, Pillow, mesure) | repli : même page, sans cadrage — jamais de job perdu |
| format non géré (texte brut) | laissé au filtre standard, sortie normale |
| format autre qu'A4 | pas de cadrage |

Mesures relevées : PDF 2 pages → 402 Ko de données en 9 s (chaîne d'origine : 346 Ko) ; JPG A4 → 2,9 Mo en 6 s ; impression réelle confirmée avec `scale=0.913` et pages correctement cadrées.

## Refaire la mesure (autre imprimante, autre papier)

```bash
python3 tools/margin_calibration.py --out calibration.pdf
lp -d G1010 calibration.pdf
```

La feuille porte des lignes étiquetées à 5, 10, 15, 20, 25 et 30 mm des quatre bords. La première ligne coupée donne la marge réelle (sur cette machine : entre 15 et 16 mm).

## Outil complémentaire

`tools/a4_fit.py` fait le même cadrage hors impression, avec les marges mesurées dans son rapport — utile pour préparer un PDF à envoyer ailleurs :

```bash
python3 tools/a4_fit.py --out a4_safe photo.jpg rapport.pdf
```

## Piège connu : Wine capture l'imprimante

Un jeu lancé sous Wine réquisitionne le périphérique USB de l'imprimante (`wineusb`), et CUPS bloque alors sans écrire un octet. Remède appliqué sur cette machine, pour chaque préfixe :

```bash
WINEPREFIX=<préfixe> wine reg add 'HKLM\System\CurrentControlSet\Services\wineusb' /v Start /t REG_DWORD /d 4 /f
```

Mesuré : `Start=4` ne suffit pas, Wine ouvre quand même le périphérique pendant qu'un programme Windows tourne. Deux verrous complémentaires, appliqués et vérifiés sur cette machine :

1. `/etc/udev/rules.d/70-g1010-cups-only.rules` — le nœud USB de l'imprimante appartient à `root:lp` en `0660`, donc seul le groupe de CUPS peut l'ouvrir.
2. l'utilisateur du bureau est retiré du groupe `lp` (`sudo gpasswd -d julien lp`) : Wine, lancé avec cet utilisateur, n'a plus le droit d'ouvrir l'imprimante ; CUPS continue d'imprimer normalement (vérifié sur file factice, 50 Ko reçus).

Le retrait du groupe ne prend effet qu'à la prochaine ouverture de session. Retour arrière : `sudo gpasswd -a julien lp`. Les manettes passent par `winebus`, pas par `wineusb` : aucun jeu ne perd son support.

## Contenu

| Fichier | Rôle |
|---|---|
| `filter/g1010-fit` | filtre CUPS : cadrage, repli, journalisation syslog |
| `install.sh` / `uninstall.sh` | pose et retrait du filtre et des règles MIME |
| `tools/a4_fit.py` | même cadrage en pré-traitement, avec mesure des marges |
| `tools/margin_calibration.py` | feuille de calibration des bords |
| `docs/mesures.md` | relevés, impasses, pièges |
| `docs/plan-filtre-file.md` | plan suivi : phases et critères de vérification |
