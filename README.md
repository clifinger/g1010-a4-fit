# G1010 — cadrer les pages A4 sans coin mordu

Sur cette Canon PIXMA G1010, le bas de page est inutilisable jusqu'à **~15,5–16 mm** (mesuré à la feuille de calibration), alors que la spec Canon annonce 5 mm et que le PPD Gutenprint déclare la page entièrement imprimable — d'où des bas de page mangés.

La solution retenue est un **pré-cadrage des fichiers** : on place le contenu dans une boîte sûre asymétrique (haut 10 mm, droite 8 mm, bas 20 mm, gauche 8 mm) avant d'envoyer à l'imprimante. La file d'impression reste en configuration d'origine.

## Utilisation

```bash
python3 tools/a4_fit.py --out a4_safe photo.jpg rapport.pdf
lp -d G1010 -o media=A4 a4_safe/*.pdf
```

Le script écrit les PDF cadrés dans `a4_safe/`, laisse les originaux intacts, déduplique les fichiers identiques, et affiche pour chaque sortie les marges réellement mesurées (`bottom_mm`, `top_mm`, …). Si `bottom_mm` descend sous 16 mm, la page sera rognée : le problème est dans le fichier, pas dans l'imprimante.

Rien n'est automatique : un fichier envoyé directement à l'imprimante depuis une application garde son cadrage d'origine, donc son bas peut encore être mordu.

## Refaire la mesure (autre imprimante, autre papier)

```bash
python3 tools/margin_calibration.py --out calibration.pdf
lp -d G1010 calibration.pdf
```

La feuille porte des lignes étiquetées à 5, 10, 15, 20, 25 et 30 mm des quatre bords, des graduations en mm et des croix pour juger l'alignement. La première ligne coupée donne la marge réelle.

## Contenu

| Fichier | Rôle |
|---|---|
| `tools/a4_fit.py` | cadrage des PDF et images, marges asymétriques, mesure des marges produites |
| `tools/margin_calibration.py` | feuille de calibration des bords |
| `docs/mesures.md` | relevés, essais, pièges, approches abandonnées |

## Ce qui a été abandonné

Une correction au niveau de la file CUPS (filtres maison déclenchés par le PPD) a été construite puis retirée : raster 600 dpi trop volumineux, jobs cassés quand le filtre échouait, et aucun rapport avec la vraie panne rencontrée ce jour-là (le périphérique USB de l'imprimante était tenu par un processus Wine resté après une partie). Détail et impasses dans `docs/mesures.md`.
