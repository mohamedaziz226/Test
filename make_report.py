import argparse, base64, html, io, json, re
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("--nom", default=""); args = ap.parse_args()
R = json.loads(Path("results/evaluation.json").read_text(encoding="utf-8"))
X = json.loads(Path("results/extraction_fiches.json").read_text(encoding="utf-8"))
G, V = R["global"], R["validation"]
e = html.escape

def img(p, w=1100):
    im = Image.open(p).convert("RGB"); im.thumbnail((w, w)); b = io.BytesIO(); im.save(b, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

AR = re.compile("[\u0621-\u064a]")

def cell(c):
    return f'<td dir="rtl" style="text-align:right">{c}</td>' if AR.match(re.sub(r"[^A-Za-z\u0621-\u064a]", "", str(c))[:1]) else f"<td>{c}</td>"

def json_html(obj):
    
    t = e(json.dumps(obj, ensure_ascii=False, indent=2), quote=False)
    return re.sub(r'"([^"\n]*[\u0621-\u064a][^"\n]*)"', r'"<bdi dir="rtl">\1</bdi>"', t)

def table(head, rows):
    return ("<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(cell(c) for c in r) + "</tr>" for r in rows) + "</tbody></table>")

def pct(x): return f'{x["champs_exacts"]} ({x["exactitude_pct"]} %)'.replace(".", ",")
def num(x): return str(x).replace(".", ",")

main_rows = []
for jeu, label in (("fiches", "Les 2 fiches demandées"), ("variantes", "12 variantes dégradées des 2 fiches"),
                   ("test_aleatoire", "30 fiches aléatoires, jeu de test retenu")):
    for lang, l in (("fr", "FR"), ("ar", "AR"), (None, "Total")):
        g = G[f"{jeu}|{lang or 'total'}"]
        main_rows.append([label if lang == "fr" else "", l, pct(g["pipeline"]), num(g["pipeline"]["cer_pct"]) + " %", pct(g["base"])])
T = G["test_aleatoire|total"]["pipeline"]
field_rows = [[f, *[G[f"test_aleatoire|{l}"]["pipeline"]["par_champ"][f] for l in ("fr", "ar", "total")]]
              for f in ("nom_entreprise", "matricule_fiscal", "adresse")]
names = {"propre": "Propre", "rotation": "Rotation 3,5°", "flou": "Flou gaussien", "bruit": "Bruit fort",
         "ombre": "Ombre", "basse_res": "Basse résolution + JPEG", "photo_mixte": "Photo simulée (cumul)"}
var_rows = [[names[v], x["pipeline"]["champs_exacts"], num(x["pipeline"]["cer_pct"]) + " %", x["base"]["champs_exacts"]]
            for v, x in R["par_variante"].items()]
err_rows = [[e(d["image"].split("/")[1][:-4]), d["champ"], e(d["attendu"]), e(d["obtenu"] or "—"),
             "oui" if d["signale"] else "<b>non</b>"] for d in R["details"]]
show = [{k: v for k, v in r.items() if k != "pretraitement"} for r in X]
vt = V["test_aleatoire"]
code = "".join(f"<h3>{f}</h3><pre class='code'>{e(Path(f).read_text(encoding='utf-8'))}</pre>"
               for f in ("ocr_pipeline.py", "generate_data.py", "evaluate.py"))
title = "ING-02 – Onboarding intelligent par OCR"

doc = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{title}</title><style>
body{{font-family:'DejaVu Sans',sans-serif;font-size:9.6pt;line-height:1.5;color:#1c2330;margin:0}}
h1{{font-size:19pt;color:#16487a;margin:0 0 2px}} h2{{font-size:12.5pt;color:#16487a;border-bottom:2px solid #16487a;padding-bottom:2px;margin:18px 0 8px;break-after:avoid}}
h3{{font-size:10pt;margin:10px 0 4px;break-after:avoid}} p{{margin:5px 0}} li{{margin:2px 0}}
table{{border-collapse:collapse;width:100%;font-size:8.4pt;margin:6px 0}} th,td{{border:1px solid #c9d2de;padding:3px 6px;text-align:left}}
th{{background:#e9eff6}} tr{{break-inside:avoid}}
pre{{background:#f4f6f9;border:1px solid #dde3ec;padding:8px;font-family:'DejaVu Sans Mono',monospace;font-size:7.8pt;white-space:pre-wrap;direction:ltr;text-align:left}}
pre.code{{font-size:6.6pt;line-height:1.35}}
figure{{margin:6px 0;break-inside:avoid}} figure img{{width:100%;border:1px solid #c9d2de}} figcaption{{font-size:8pt;color:#566;text-align:center}}
.fiche img{{width:66%;display:block;margin:auto}} .key{{background:#eef6ee;border-left:4px solid #2e7d4f;padding:7px 10px;margin:10px 0}}
.new{{break-before:page}}</style></head><body>
<h1>{title}</h1>
<p>Test PFE – ING-02{" – " + e(args.nom) if args.nom else ""} · Toutes les données sont fictives.</p>
<div class="key"><b>Résultat.</b> Sur les 2 fiches demandées : <b>{G['fiches|total']['pipeline']['champs_exacts']} champs exacts</b>.
Sur 30 fiches aléatoires non consultées pendant la mise au point : <b>{pct(T)}</b>, taux d'erreur caractère (CER) {num(T['cer_pct'])} %.
Les données sont synthétiques et partagent la même mise en page : ces chiffres ne présagent pas de la précision sur de vrais documents.</div>

<h2>1. Les deux fiches fictives</h2>
<div><figure class="fiche"><img src="{img('data/fiches/fiche_fr.png')}"><figcaption>Fiche en français</figcaption></figure>
<figure class="fiche"><img src="{img('data/fiches/fiche_ar.png')}"><figcaption>Fiche en arabe</figcaption></figure></div>
<p>Générées par script (Pillow + libraqm pour la mise en forme arabe de droite à gauche). Matricule au format tunisien supposé
(7 chiffres / lettre / lettre / lettre / 3 chiffres). Chaque fiche contient aussi des champs distracteurs (forme juridique, activité, téléphone, e-mail).</p>

<h2>2. Architecture du pipeline</h2>
<pre>Image → Prétraitement → Détection de langue → Libellés → Zones de valeur → OCR par zone → Validation → JSON</pre>
{table(["Étape", "Technique"], [
 ["Prétraitement", "Débruitage conditionnel, mise à l'échelle (largeur 2000 px), redressement par profil de projection, correction des ombres (division par le fond)"],
 ["Langue", "Passe Tesseract ara+fra, puis comptage des caractères arabes et latins"],
 ["Libellés", "Boîtes de mots, correspondance floue (difflib, seuil 0,68), plusieurs passes en arabe"],
 ["Zones de valeur", "Projection de l'encre à côté du libellé ; adresses multi-lignes"],
 ["OCR par zone", "fra / ara ; deux rendus (gris et Otsu), le plus confiant est retenu"],
 ["Matricule", "Relecture avec le modèle eng et une liste blanche, correction O/0, I/1, S/5 selon la position, contrôle par expression régulière, recherche du motif en repli"],
 ["Validation", "Confiance par champ ; validation humaine demandée si valeur absente, format invalide, confiance inférieure à 0,75 ou matricule trouvé sans libellé"]])}
<p>Outils : Python, Tesseract 5.3.4 (LSTM), pytesseract, OpenCV, Pillow. Exécution locale sur CPU, sans API externe : les documents ne quittent pas la machine.
Temps moyen mesuré : {num(V['temps_moyen_s'])} s par image (4 processus en parallèle).</p>

<h2>3. Sortie JSON obtenue sur les deux fiches</h2>
<pre>{json_html(show)}</pre>
<p>La fiche arabe est correctement extraite, mais la confiance du nom et de l'adresse est sous le seuil : le système demande donc une vérification humaine.</p>

<h2>4. Précision obtenue</h2>
<p><b>Métriques.</b> Exactitude stricte : un champ compte seulement s'il est identique à la vérité terrain (seuls les espaces, la ponctuation de bord et la virgule arabe/latine sont normalisés).
CER : distance de Levenshtein rapportée au nombre de caractères attendus.</p>
<p><b>Protocole.</b> La mise au point a utilisé les 2 fiches, leurs variantes et 30 fiches aléatoires (graine 7). Le jeu de test de 30 fiches (graine 2026) n'a été évalué qu'une fois le code des règles figé
(seule modification ensuite : l'affichage de l'angle « -0.0 » et l'ajout de statistiques). Les 2 fiches et leurs variantes ne sont donc pas des mesures indépendantes.</p>
{table(["Jeu", "Langue", "Pipeline : champs exacts", "Pipeline : CER", "Base naïve : champs exacts"], main_rows)}
<p>Base naïve : Tesseract sur la page entière, sans prétraitement, puis recherche textuelle « libellé : valeur » (la langue lui est fournie).</p>
<h3>Par champ (jeu de test retenu)</h3>{table(["Champ", "FR", "AR", "Total"], field_rows)}
<h3>Par type de dégradation (les {V['documents']} images)</h3>{table(["Dégradation", "Pipeline : champs exacts", "CER", "Base naïve"], var_rows)}
<h3>Fiabilité du signal de validation</h3>
<p>Jeu de test retenu : {vt['acceptes_automatiquement']} documents sur {vt['documents']} acceptés automatiquement, dont {vt['acceptes_avec_erreur']} avec une erreur.
Sur les {V['documents']} images : {V['acceptes_automatiquement']} acceptées, {V['acceptes_avec_erreur']} avec erreur. La contrepartie est qu'environ la moitié des documents passent en revue humaine.
Ce résultat sur un petit échantillon ne garantit pas l'absence d'erreurs silencieuses : pendant la mise au point, « Tunis » a été lu « Tünis » avec une confiance de 0,89.</p>

<h2>5. Erreurs restantes (toutes les images évaluées)</h2>
{table(["Image", "Champ", "Attendu", "Obtenu", "Signalée"], err_rows)}

<h2>6. Difficultés rencontrées et solutions</h2>
{table(["Difficulté observée", "Solution appliquée"], [
 ["Le titre « FICHE D'ENTREPRISE » était confondu avec le libellé « nom de l'entreprise »", "Contrôle de la position du libellé, valeur obligatoire, meilleur score retenu"],
 ["Arabe : les mots triés de gauche à droite inversaient les libellés", "Reconstitution dans l'ordre de lecture droite-à-gauche"],
 ["La détection de mots oubliait des valeurs entières (adresse, matricule arabes)", "Localisation des valeurs par projection de l'encre"],
 ["Arabe : le premier chiffre du numéro de rue disparaissait (15 lu 5)", "Mode « ligne brute » de Tesseract (--psm 13) avec repli"],
 ["Mélange arabe / latin dans le matricule", "Relecture dédiée avec modèle anglais et liste blanche"],
 ["Libellés non reconnus sur images arabes bruitées ou en basse résolution", "Plusieurs passes d'analyse et recherche du motif du matricule"],
 ["Guillemets et symboles parasites issus des bords et filets", "Suppression des filets et nettoyage des extrémités"],
 ["Arabe : confusion de lettres qui diffèrent par leurs points (<bdi>ن</bdi> et <bdi>ت</bdi>, <bdi>ي</bdi> et <bdi>ب</bdi>)", "Non résolu : champ généralement signalé par une confiance faible"]])}

<h2>7. Limites et améliorations</h2>
<ul>
<li><b>Limites :</b> une seule mise en page et une seule police, texte imprimé, dégradations simulées ; pas de photo réelle avec perspective, de tampon, de manuscrit ni de chiffres arabes orientaux testés. Les libellés doivent figurer dans une liste connue. La clé du matricule n'est pas vérifiée.</li>
<li><b>Données :</b> constituer un jeu de scans et de photos variés (avec des données fictives ou autorisées), avec mises en page multiples.</li>
<li><b>Modèles :</b> comparer avec PaddleOCR ou un Tesseract affiné sur l'arabe ; puis un modèle de compréhension de documents (LayoutLMv3, Donut) ou un modèle vision-langage pour les mises en page libres.</li>
<li><b>Post-correction :</b> référentiel des villes et codes postaux (corrigerait « تابل » en « نابل »).</li>
<li><b>Produit :</b> redressement de perspective, API REST, écran où l'utilisateur confirme les champs signalés avant la création du compte.</li>
</ul>

<h2>8. Reproduire</h2>
<pre>pip install -r requirements.txt      # + Tesseract 5 avec les langues ara, fra, eng
python generate_data.py              # fiches, variantes, jeu de test, vérité terrain
python ocr_pipeline.py data/fiches/*.png -o resultat.json
python evaluate.py                   # précision
python make_report.py --nom "Prénom Nom"</pre>

<h2 class="new">Annexe – Code source</h2>{code}
</body></html>"""

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); pg.set_content(doc, wait_until="load")
    pg.pdf(path="results/Test_PFE_ING-02.pdf", format="A4", print_background=True,
           margin=dict(top="14mm", bottom="16mm", left="14mm", right="14mm"), display_header_footer=True,
           header_template="<span></span>",
           footer_template="<div style='font-size:7px;width:100%;text-align:center;color:#777'><span class='pageNumber'></span> / <span class='totalPages'></span></div>")
    b.close()
print("results/Test_PFE_ING-02.pdf")
