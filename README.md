# ING-02 – Onboarding intelligent par OCR

Extraction du **nom de l'entreprise**, du **matricule fiscal** et de l'**adresse** depuis des fiches en français et en arabe, avec sortie JSON.
Toutes les données sont fictives.

## Résultats (données synthétiques)
| Jeu | Champs exacts |
|---|---|
| 2 fiches demandées | 6/6 |
| 12 variantes dégradées | 34/36 |
| Test retenu, 30 fiches (FR) | 45/45 |
| Test retenu, 30 fiches (AR) | 38/45 |
| Test retenu, total | 83/90 (92.2 %, CER 0.74 %) |

## Installation
Tesseract 5 avec les langues `ara`, `fra`, `eng` (Ubuntu : `sudo apt install tesseract-ocr tesseract-ocr-ara tesseract-ocr-fra`), puis :

    pip install -r requirements.txt
    playwright install chromium   # uniquement pour le rapport PDF

La génération des images utilise les polices DejaVu (`/usr/share/fonts/truetype/dejavu`, Linux) et Pillow avec libraqm.

## Utilisation
    python generate_data.py
    python ocr_pipeline.py data/fiches/*.png -o resultat.json
    python evaluate.py
    python make_report.py --nom "Prénom Nom"

## Contenu
- `ocr_pipeline.py` : prétraitement, OCR, extraction, validation
- `generate_data.py` : fiches fictives, dégradations, vérité terrain
- `evaluate.py` : exactitude, CER, comparaison à une base naïve
- `data/`, `results/` : images, JSON, évaluation, rapport PDF

Limites et difficultés : voir le rapport `results/Test_PFE_ING-02.pdf`.

## Fonctionnement de chaque fichier .py

- **`generate_data.py`** : Génère des images fictives de cartes d’identité (fiches), applique 12 variantes de dégradation et crée les données de vérité terrain (ground‑truth).
- **`ocr_pipeline.py`** : Pipeline principal : prétraitement des images, OCR (Tesseract avec `ara`, `fra`, `eng`), extraction du nom d’entreprise, numéro fiscal et adresse (français & arabe), et sortie vers un fichier JSON (`resultat.json`).
- **`evaluate.py`** : Évalue les résultats de l’extraction : précision, taux d’erreur de caractères (CER), comparaison à une base naïve, et production de métriques (ex. : 92,2 % de précision, CER 0,74 %).
- **`make_report.py`** : Génère un rapport PDF à partir des données d’évaluation, des résultats JSON et des images contenues dans `results/`. Accepte l’argument `--nom "Prénom Nom"`.
- **`requirements.txt`** : Liste des dépendances Python à installer (`pip install -r requirements.txt`).
- **`data/`** : Dossier contenant les images générées (`fiches/*.png`) et les données de référence.
- **`results/`** : Dossier de sortie contenant les JSON d’OCR, les rapports d’évaluation et le rapport PDF final.

## Pipeline du projet

Le projet s’exécute séquentiellement selon les étapes suivantes (tel que décrit dans la section **Utilisation** du README) :

1. **Génération de données synthétiques**  
   ```bash
   python generate_data.py
   ```  
   Crée les images dans `data/fiches/` et le ground‑truth correspondant.

2. **Exécution du pipeline OCR**  
   ```bash
   python ocr_pipeline.py data/fiches/*.png -o resultat.json
   ```  
   Prétraitement, OCR (Tesseract) et extraction des champs demandés ; le JSON de résultat est sauvegardé.

3. **Évaluation des résultats**  
   ```bash
   python evaluate.py
   ```  
   Compare les extractions au ground‑truth, calcule la précision globale et le CER, et affiche les métriques (ex. : 83/90 correctes, 92,2 % de précision, CER 0,74 %).

4. **Génération du rapport PDF**  
   ```bash
   python make_report.py --nom "Prénom Nom"
   ```  
   Produit un rapport PDF dans `results/` regroupant les tables d’extraction, les métriques et des exemples d’images/OCR.

## Comment fonctionne ce projet

- **Moteur OCR** : Tesseract 5 avec les langues arabe (`ara`), française (`fra`) et anglaise (`eng`). Sous Ubuntu, les langues s’installent via `sudo apt install tesseract-ocr tesseract-ocr-ara tesseract-ocr-fra` ; sous Windows, il faut ajouter le binaire au PATH.
- **Dépendances Python** : `pip install -r requirements.txt` (couvre Pillow, pytesseract, playwright, etc.).
- **Génération de PDF** : Utilise **Playwright** pour lancer Chromium (`playwright install chromium`).
- **Polices d’images** : Utilise les polices DejaVu (Linux) ou équivalent avec Pillow + `libraqm` pour le traitement de l’écriture arabe.
- **Données fictives** : Toutes les cartes d’identité et les données générées sont fictives ; le pipeline sert de terrain d’essai pour l’extraction OCR sur des cartes françaises et arabes.

