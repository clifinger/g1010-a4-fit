# G1010 — impression A4 sans coin mordu

Corrige le rognage du bas à l'impression sur Canon PIXMA G1010 (pilote Gutenprint 5.3.5, CUPS), au niveau de la file d'impression : plus besoin de préparer chaque fichier.

## Le problème

Le PPD Gutenprint du G1010 déclare une zone imprimable égale à la page entière :

```
*ImageableArea A4/A4:  "0.000 0.000 595.000 842.000"
*HWMargins:            0.000 0.000 0.000 0.000
```

Résultat : `StpiShrinkOutput=Shrink` n'a rien à réduire et ne fait rien, tandis que le matériel coupe. Une feuille de calibration imprimée donne la vraie limite :

| Mesure | Valeur |
|---|---|
| bas réellement imprimable | **~15,5–16 mm** (ligne 15 mm absente, texte 16 mm présent, ligne 20 mm intacte) |
| haut et côtés | acceptent au moins 5 mm |
| spec Canon annoncée | haut 3 mm, bas 5 mm, côtés 3,4 mm |

Avec un cadrage symétrique à 8,5 mm, le bas était mordu : 3,4 mm de marge seulement par rapport à la limite réelle.

## Ce qui est fait

Boîte sûre asymétrique : **haut 10 mm, droite 8 mm, bas 20 mm, gauche 8 mm**.

Deux filtres CUPS, déclarés dans le PPD de la file :

| Filtre | Rôle |
|---|---|
| `g1010-prepdf` | `image/jpeg`, `image/png`, `image/tiff`, `application/postscript` → PDF A4 |
| `g1010-fit` | PDF → raster CUPS, après réduction du contenu dans la boîte sûre |

Chaîne effective pour un JPG : `g1010-prepdf` → `g1010-fit` → `pdftoraster` → `rastertogutenprint` → USB.
Pour un PDF : `g1010-fit` → `pdftoraster` → …

`g1010-fit` ne réduit **que si** le contenu sort de la boîte : un document déjà bon traverse intact, et réimprimer ne rétrécit pas l'image à chaque fois. La bbox est calculée sur un rendu seuillé à 72 dpi (le `bbox` de Ghostscript compte le bruit de fond JPEG et renverrait une page pleine), et le contenu est centré dans la boîte, pas la page.

## Installer

```bash
sudo ./install.sh
```

Le script installe les filtres, sauvegarde puis modifie le PPD de la file, et adapte `/usr/share/cups/mime/cupsfilters-universal.convs` : sans ça, `image/jpeg` part dans `application/vnd.universal-input` et CUPS n'appelle jamais le filtre du PPD.

Retour arrière :

```bash
sudo ./uninstall.sh
```

## Vérifier

Hors papier, sans consommer de feuille :

```bash
cupsfilter -P /etc/cups/ppd/G1010.ppd -m application/vnd.cups-raster photo.jpg > /dev/null
sudo cupsctl LogLevel=debug && lp -d G1010 photo.jpg && journalctl -u cups | grep g1010-fit
sudo cupsctl LogLevel=warn
```

Preuve déjà obtenue : `Started filter /usr/lib/cups/filter/g1010-fit … exited with no errors`.

Mesurer une sortie : `tools/a4_fit.py` écrit un PDF et rapporte les marges réelles mesurées.

```bash
python3 tools/a4_fit.py --out a4_safe photo.jpg rapport.pdf
```

## Calibrer une autre imprimante

```bash
python3 tools/margin_calibration.py --out calibration.pdf
lp -d G1010 calibration.pdf
```

La feuille porte des lignes étiquetées à 5, 10, 15, 20, 25 et 30 mm des quatre bords ; noter la première ligne coupée donne la marge réelle.

## Outils fournis

| Fichier | Rôle |
|---|---|
| `filter/g1010-fit` | filtre principal, boîte sûre |
| `filter/g1010-prepdf` | images et PostScript vers PDF A4 |
| `tools/a4_fit.py` | même cadrage en pré-traitement, mesure les marges du PDF produit |
| `tools/margin_calibration.py` | feuille de calibration des bords |
| `ppd/cupsfilter2-lines.txt` | lignes à ajouter au PPD |
| `docs/mesures.md` | relevés, essais, impasses |

## Limites connues

- Le rendu se fait à 600 dpi (défaut du PPD) ; `pdftoraster` ignore `Resolution=` passé en option. Si la file devient lente sur de grandes images, c'est le point à regarder.
- `cupsfilters-universal.convs` est fourni par le paquet cups-filters : une mise à jour le réécrit, il faut relancer `install.sh` (le script est idempotent).
- `PrivateTmp` du service CUPS : les traces écrites dans `/tmp` par un filtre n'apparaissent pas côté utilisateur.
