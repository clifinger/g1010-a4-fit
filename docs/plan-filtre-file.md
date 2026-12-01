# Plan — cadrage automatique au niveau de la file (G1010)

## Objectif

Tout job A4 envoyé à G1010 est cadré dans la boîte sûre (haut 10, droite 8, bas 20, gauche 8 mm), **sans jamais pouvoir bloquer une impression**.

## Garanties non négociables

| Id | Garantie | Vérification |
|---|---|---|
| G1 | Fail-open : toute erreur du filtre laisse le job s'imprimer, non cadré | test d'entrée corrompue + journal `fallback` |
| G2 | Idempotence : un fichier déjà cadré traverse inchangé | test bbox, sortie identique octet pour octet |
| G3 | Aucune régression de type : texte, PDF multipage, PS, JPEG, PNG, TIFF | 6 cas de test |
| G4 | Retour arrière vérifié avant de laisser la config en place | exercice install → uninstall → install |
| G5 | Volumes mesurés : taille raster et durée par page | chronométrage sur file d'essai |

## Phase 0 — Verrouiller l'état de départ

- `sudo cp` des sauvegardes PPD et convs déjà en place ; relever `md5sum` des deux fichiers.
- Vérifier : `sudo grep -c cupsFilter2 /etc/cups/ppd/G1010.ppd` = 0 ; `grep -c g1010 /usr/share/cups/mime/cupsfilters-universal.convs` = 0.
- Vérifier qu'aucun processus ne tient `/dev/bus/usb/001/0NN` (`sudo fuser -v`), file vide, imprimante idle.
- **Passage** : les quatre relevés correspondent à la config d'origine, USB libre.

## Phase 1 — Filtre v2, fail-open

Un seul filtre `g1010-fit` qui accepte `application/pdf`, `application/postscript`, `image/jpeg|png|tiff` et sort `application/vnd.cups-raster`.

1. Normalisation en PDF A4 (images via Pillow, PS/PDF via gs `-dPDFFitPage -dFIXEDMEDIA`).
2. bbox = rendu 72 dpi seuillé à 240, union des pages ; si dans la boîte → aucune modification.
3. Sinon deux passes gs (page réduite puis `PageOffset`), centrage de la bbox du contenu.
4. Rasterisation par `pdftoraster` avec les options du job.
5. `try/except` global avec remise en chemin nominal : PDF → `pdftoraster` brut, image/PS → `universal`. Sortie 0 si un raster valide est produit.
6. `timeout` sur chaque appel externe (120 s) et journalisation syslog (`logger -t g1010-fit`) : `fit scale=… bbox=…` ou `fallback reason=…`.

- **Passage** : les 6 cas de test produisent un raster valide (`RaS`/`3SaR`), le cas « déjà cadré » est byte-identique, le cas corrompu déclenche `fallback` et sort en 0.

## Phase 2 — File d'essai, aucune feuille consommée

- File `G1010T` vers `socket://127.0.0.1:9101` + `nc -l -p 9101 > recv.prn`, PPD = copie avec les `*cupsFilter2`.
- Convs : commenter `image/*` et `application/pdf|postscript` → `universal-input`, ajouter `image/jpeg|png|tiff` → `application/vnd.cups-raster` via `g1010-fit`.

- **Passage** : `cupsfilter -d G1010T --list-filters` montre la chaîne attendue ; un JPG, un PDF multipage, un PS produisent des données reçues non vides ; le log montre le filtre et son `scale` ; un fichier déjà cadré donne `scale=1`.

## Phase 3 — Mesures avant de toucher G1010

- Chronométrer un JPG A4 et un PDF 3 pages sur `G1010T` ; relever taille raster et durée.
- Décision DPI consignée : 600 dpi conservé si ≤ 45 s/page et données < 150 Mo, sinon 300 dpi (comme l'ancienne chaîne).

## Phase 4 — Installation sur G1010

- Sauvegardes vérifiées (`*.pre-fit2`), copie du PPD et de la convs, `systemctl restart cups`.
- **Passage** : `Started filter /usr/lib/cups/filter/g1010-fit` dans le log pour un JPG, un PDF et un texte (le texte ne doit pas passer par le filtre) ; trois impressions réelles : JPG cadré, PDF cadré, page texte intacte.

## Phase 5 — Retour arrière

- `uninstall.sh` : restauration des deux fichiers, suppression des filtres, restart, vérification `cupsFilter2=0`.
- Réinstaller ensuite et revérifier une impression réelle.

## Phase 6 — Documentation

- README et `docs/mesures.md` du repo mis à jour avec la chaîne retenue, les mesures et la procédure de retour arrière ; skill d'impression aligné.

## Risques tranchés

- **Conv s appartient à cups-filters** : une mise à jour l'écrase → `install.sh` réapplique, et la vérification de phase 5 le détecte.
- **Raster 600 dpi volumineux** : tranché par la mesure de phase 3, pas par intuition.
- **PPD en cache** : toujours redémarrer cups et relire `Started filter` après modification.
