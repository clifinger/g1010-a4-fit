# Relevés et impasses

## Calibration des bords

Feuille générée par `tools/margin_calibration.py`, imprimée sur G1010, papier ordinaire, `StpiShrinkOutput=Shrink`.

Relevé : sur le bord bas, la ligne à 15 mm n'apparaît pas (seul son texte à 16 mm est visible), la ligne à 20 mm est entière ; haut, gauche et droite acceptent au moins 5 mm.

Conclusion : bas inutilisable jusqu'à ~15,5–16 mm. Marge de sécurité retenue : 20 mm.

## Essais sur `*ImageableArea`

PPD modifié avec `*ImageableArea A4/A4: "0.000 43.940 595.000 842.000"` (43,94 pt = 15,5 mm).
Le raster produit passe de 104 420 928 à 98 973 750 octets, soit exactement la bande basse retirée : le contenu est **rogné**, pas réduit. Inutilisable.

`*HWMargins` dans le PPD est ignoré par la chaîne : les filtres déduisent la zone de `*ImageableArea` (le raster gs montre `.HWMargins[0 0 0 0]` inchangé après modification du PPD).

## Options de mise à l'échelle

Aucun `print-scaling` ni `fit-to-page` exploitable : ni `gstoraster`, ni `pdftoraster`, ni `universal`, ni `rastertogutenprint.5.3` ne les mentionnent. D'où les filtres maison.

## Routage MIME

Sans modification, `image/jpeg`, `image/png`, `image/tiff`, `application/pdf` et `application/postscript` sont redirigés par `cupsfilters-universal.convs` vers `application/vnd.universal-input`, traité en interne par le filtre `universal`. Les lignes `*cupsFilter2` du PPD sont alors ignorées pour les images : seul un PDF déclenche le filtre du PPD.

Correctif retenu : les types image et PostScript sont convertis en PDF par `g1010-prepdf` (règle ajoutée dans ce même fichier convs), le PDF empruntant ensuite la voie PPD déjà fonctionnelle.

## Pièges rencontrés

- `universal` relit le PPD de la file, y voit `application/pdf → raster via g1010-fit`, en déduit « filtre déjà en place » et renvoie le PDF tel quel : boucle. Remplacé par `pdftoraster` dans le filtre.
- `gs` ne sait pas ouvrir un JPEG comme un document (`Unrecoverable error`) : conversion via Pillow.
- Le `bbox` de Ghostscript compte le bruit JPEG : bbox pleine page, réduction infinie. Détection par rendu seuillé à 240.
- Scaler la page autour de son centre repousse le contenu plein cadre hors de la boîte : centrer la bbox du contenu.
- `PrivateTmp` du service CUPS : les traces `/tmp` d'un filtre sont invisibles côté utilisateur.
- `FileDevice` désactivé : pas de file de test vers un fichier ; vérifier via `cupsfilter -P` et `sudo cupsctl LogLevel=debug`.
- `cupsctl` redémarre cupsd : un `lp` immédiat échoue avec « printer does not exist », attendre une seconde.
- 600 dpi par défaut (`601x600dpi`) : job volumineux ; `pdftoraster` ignore `Resolution=` passé en option.
