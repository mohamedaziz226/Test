import argparse, json, re, sys, unicodedata
from difflib import SequenceMatcher
from pathlib import Path
import cv2
import numpy as np
import pytesseract
from pytesseract import Output

FIELDS = ("nom_entreprise", "matricule_fiscal", "adresse")
LABELS = {
    "fr": {"nom_entreprise": ["raison sociale", "nom de l'entreprise", "dénomination sociale"],
           "matricule_fiscal": ["matricule fiscal", "identifiant fiscal"],
           "adresse": ["adresse", "siège social"],
           "_autre": ["forme juridique", "activité", "téléphone", "e-mail"]},
    "ar": {"nom_entreprise": ["اسم الشركة", "اسم المؤسسة", "التسمية الاجتماعية"],
           "matricule_fiscal": ["المعرف الجبائي", "المعرف الضريبي"],
           "adresse": ["العنوان", "المقر الاجتماعي"],
           "_autre": ["الشكل القانوني", "النشاط", "الهاتف", "البريد الإلكتروني"]},
}
TESS_LANG = {"fr": "fra", "ar": "ara"}

LAYOUT_PASSES = {"fr": [("fra", 11)], "ar": [("ara+eng", 11), ("ara", 11), ("ara", 4)]}
MF_RE = re.compile(r"(\d{7})/?([A-Z])/?([A-Z])/?([A-Z])/?(\d{3})")


def estimate_skew(gray):
    
    small = cv2.resize(gray, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)
    bw = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    h, w = bw.shape
    def score(a):
        m = cv2.getRotationMatrix2D((w/2, h/2), a, 1)
        p = cv2.warpAffine(bw, m, (w, h), flags=cv2.INTER_NEAREST).sum(axis=1, dtype=float)
        return np.sum(np.diff(p)**2)
    best = max(np.arange(-8, 8.01, 0.5), key=score)
    return float(max(np.arange(best-0.4, best+0.41, 0.1), key=score))

def noise_level(gray):
    return float(np.median(np.abs(gray.astype(float) - cv2.medianBlur(gray, 3))[::3, ::3]))

def preprocess(path):
    img = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"Image illisible : {path}")
    info = {"bruit": round(noise_level(img), 2)}
    if info["bruit"] >= 4:                       
        img = cv2.fastNlMeansDenoising(img, None, h=22, templateWindowSize=7, searchWindowSize=21)
    s = 2000 / img.shape[1]                      
    img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    angle = estimate_skew(img)
    info["inclinaison_corrigee_deg"] = round(angle, 1) + 0.0     
    if abs(angle) >= 0.2:
        h, w = img.shape
        m = cv2.getRotationMatrix2D((w/2, h/2), angle, 1)
        img = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    
    bg = cv2.medianBlur(cv2.dilate(cv2.resize(img, None, fx=.25, fy=.25), np.ones((7, 7))), 21)
    bg = cv2.resize(bg, (img.shape[1], img.shape[0]))
    img = cv2.divide(img, bg, scale=255)
    return img, info


def norm_label(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"[^a-zء-ي]", "", s)

def match_label(text, lang):
    t, best = norm_label(text), (None, 0.0)
    for field, variants in LABELS[lang].items():
        for v in variants:
            r = SequenceMatcher(None, t, norm_label(v)).ratio()
            if r > best[1]:
                best = (field, r)
    return best if best[1] >= 0.68 else (None, best[1])

def words_of(img, lang, psm=11):
    d = pytesseract.image_to_data(img, lang=lang, config=f"--psm {psm}", output_type=Output.DICT)
    return [dict(t=d["text"][i].strip(), x=d["left"][i], y=d["top"][i], w=d["width"][i], h=d["height"][i])
            for i in range(len(d["text"]))
            if d["text"][i].strip() and float(d["conf"][i]) > 15 and d["height"][i] > 8]

def rows_of(words):
    if not words:
        return [], 0
    hm = float(np.median([w["h"] for w in words]))
    rows = []
    for w in sorted(words, key=lambda w: w["y"] + w["h"]/2):
        cy = w["y"] + w["h"]/2
        if rows and abs(cy - rows[-1]["cy"]) < 0.75*hm:
            r = rows[-1]; r["words"].append(w)
            r["cy"] = float(np.mean([q["y"] + q["h"]/2 for q in r["words"]]))
        else:
            rows.append({"cy": cy, "words": [w]})
    return rows, hm

def segments(row, hm):
    """Découpe une ligne en blocs séparés par un grand blanc (colonne libellé / valeur)."""
    ws = sorted(row["words"], key=lambda w: w["x"])
    segs = [[ws[0]]]
    for w in ws[1:]:
        prev = segs[-1][-1]
        if w["x"] - (prev["x"] + prev["w"]) > 2.0*hm: segs.append([w])
        else: segs[-1].append(w)
    return segs

def box(ws):
    return (min(w["x"] for w in ws), min(w["y"] for w in ws),
            max(w["x"]+w["w"] for w in ws), max(w["y"]+w["h"] for w in ws))

def ink_mask(img):
    """Pixels d'encre, sans les filets/cadres ni les petits points de bruit."""
    bw = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    soft = ((img < 235) * 255).astype(np.uint8)           # pour attraper les filets pâles
    lines = cv2.morphologyEx(soft, cv2.MORPH_OPEN, np.ones((1, 220), np.uint8)) \
          | cv2.morphologyEx(soft, cv2.MORPH_OPEN, np.ones((140, 1), np.uint8))
    bw[cv2.dilate(lines, np.ones((5, 5))) > 0] = 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(bw)
    keep = st[:, cv2.CC_STAT_AREA] >= 14; keep[0] = False
    return keep[lab]

def value_boxes(ink, label_box, y_max, hm, rtl, multiline):
    """Zone(s) de valeur à côté d'un libellé, trouvées par projection de l'encre
    (indépendant de la détection de mots, qui peut « oublier » une ligne)."""
    lx0, ly0, lx1, ly1 = label_box
    x0, x1 = (int(0.03*ink.shape[1]), int(lx0-1.5*hm)) if rtl else (int(lx1+1.5*hm), int(0.97*ink.shape[1]))
    top = max(int(ly0-0.5*hm), 0)
    bottom = int(min(y_max, ly0+6*hm) if multiline else ly1+0.5*hm)
    sub = ink[top:bottom, x0:x1]
    ys = np.flatnonzero(sub.sum(axis=1) > 2)
    if not len(ys):
        return []
    runs = np.split(ys, np.flatnonzero(np.diff(ys) > 3)+1)
    boxes, prev = [], None
    for r in runs:
        if len(r) < 0.35*hm:
            continue
        if prev is not None and r[0]-prev > 1.4*hm:
            break
        xs = np.flatnonzero(sub[r[0]:r[-1]+1].sum(axis=0))
        boxes.append((x0+int(xs[0]), top+int(r[0]), x0+int(xs[-1])+1, top+int(r[-1])+1))
        prev = r[-1]
    return boxes if multiline else boxes[:1]

def find_labels(img, lang, tess_lang, psm):
    rows, hm = rows_of(words_of(img, tess_lang, psm))
    rtl, W, labels = lang == "ar", img.shape[1], []
    for row in rows:
        segs = segments(row, hm)
        lab = segs[-1] if rtl else segs[0]
        ordered = sorted(lab, key=lambda w: w["x"], reverse=rtl)      # ordre de lecture
        field, score = match_label(" ".join(w["t"] for w in ordered), lang)
        bx = box(lab)
        # un libellé commence du côté lecture de la page (écarte p. ex. le titre centré)
        if field and (bx[2] > 0.7*W if rtl else bx[0] < 0.25*W):
            labels.append((field, score, bx))
    return labels, hm

def locate_fields(img, lang):
    """Repère les libellés (correspondance floue) puis les zones de valeur."""
    labels, heights, rtl = [], [], lang == "ar"
    for tess_lang, psm in LAYOUT_PASSES[lang]:
        l, h = find_labels(img, lang, tess_lang, psm)
        labels += l
        if h: heights.append(h)
        if set(FIELDS) <= {x[0] for x in labels}:
            break
    hm = float(np.median(heights)) if heights else 40.0
    ink, found = ink_mask(img), {}
    for field, score, bx in labels:
        if field not in FIELDS or (field in found and found[field]["label_score"] >= score):
            continue
        below = [b[1] for _, _, b in labels if b[1] > bx[3]]
        y_max = min(below) - 0.5*hm if below else img.shape[0]
        found[field] = {"boxes": value_boxes(ink, bx, y_max, hm, rtl, field == "adresse"),
                        "label_score": score, "label_box": bx}
    return found

# ------------------------------------------------------------------ OCR de zone
def crop(img, b, pad=14):
    x0, y0, x1, y1 = b
    c = img[max(y0-pad, 0):y1+pad, max(x0-pad, 0):x1+pad]
    return cv2.copyMakeBorder(c, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)

def ocr_line(img, lang, extra="", psm=7):
    """OCR d'une ligne sur 2 rendus (gris / binaire Otsu) ; garde le plus confiant."""
    best = ("", -1.0)
    for im in (img, cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]):
        cfg = f"--psm {psm} {extra}"
        d = pytesseract.image_to_data(im, lang=lang, config=cfg, output_type=Output.DICT)
        conf = [float(c) for c, t in zip(d["conf"], d["text"]) if t.strip()]
        if conf and np.mean(conf) > best[1]:
            text = pytesseract.image_to_string(im, lang=lang, config=cfg).strip()
            best = (text, float(np.mean(conf)))
    return best

def clean(s):
    s = re.sub(r"[‎‏‪-‮⁦-⁩]", "", unicodedata.normalize("NFC", s))
    s = re.sub(r"\s+", " ", s)
    junk = r"""[\s:|_\-—.,،;؛'"‘’“”<>«»~*•·٠]"""        # résidus de bords / filets
    return re.sub(rf"^{junk}+|{junk}+$", "", s)

def repair_mf(raw):
    """Normalise le matricule et corrige les confusions OCR selon la position."""
    s = raw.upper().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    s = re.sub(r"[^A-Z0-9/]", "", s)
    parts = s.split("/")
    if len(parts) == 5:
        digit = str.maketrans("OQDILZSBG", "000112586")
        alpha = str.maketrans("0158", "DISB")
        parts = [parts[0].translate(digit), *[p.translate(alpha) for p in parts[1:4]], parts[4].translate(digit)]
        s = "/".join(parts)
    m = MF_RE.search(s)
    return "/".join(m.groups()) if m else None

def read_matricule(img, boxes):
    # Le matricule est latin : on le relit avec le modèle anglais + liste blanche,
    # ce qui évite le mélange de sens d'écriture dans les fiches arabes.
    wl = "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/"
    c = crop(img, boxes[0])
    for scale in (1.0, 1.5, 0.75):
        text, conf = ocr_line(cv2.resize(c, None, fx=scale, fy=scale), "eng", wl)
        mf = repair_mf(text)
        if mf:
            return mf, conf, True
    return clean(text) or None, conf, False

def search_matricule(img):
    """Repli si le libellé n'est pas reconnu : recherche du motif sur toute la page."""
    for scale, psm in ((1.0, 11), (0.7, 11), (1.0, 4)):
        text = pytesseract.image_to_string(cv2.resize(img, None, fx=scale, fy=scale),
                                           lang="eng", config=f"--psm {psm}")
        for token in text.split():
            mf = repair_mf(token)
            if mf:
                return mf
    return None

# ------------------------------------------------------------------ pipeline
def detect_language(img):
    t = pytesseract.image_to_string(img, lang="ara+fra", config="--psm 11")
    ar = len(re.findall(r"[ء-ي]", t)); la = len(re.findall(r"[A-Za-zÀ-ÿ]", t))
    return "ar" if ar > la else "fr"

def extract(path):
    img, info = preprocess(path)
    lang = detect_language(img)
    found = locate_fields(img, lang)
    data, conf, alerts = {}, {}, []
    for f in FIELDS:
        info_f = found.get(f)
        if not info_f or not info_f["boxes"]:
            mf = search_matricule(img) if f == "matricule_fiscal" else None
            if mf:
                data[f], conf[f] = mf, 0.6
                alerts.append("matricule_fiscal : trouvé par motif seul (libellé non reconnu)")
                continue
            data[f], conf[f] = None, 0.0
            alerts.append(f"{f} : libellé ou valeur non détecté")
            continue
        if f == "matricule_fiscal":
            value, c, ok = read_matricule(img, info_f["boxes"])
            if not ok:
                alerts.append("matricule_fiscal : format 7 chiffres/L/L/L/3 chiffres non respecté")
                c = min(c, 40.0)
        else:
            # arabe : mode « ligne brute » (psm 13), car psm 7 perd souvent le 1er chiffre
            parts = []
            for b in info_f["boxes"]:
                p = ocr_line(crop(img, b), TESS_LANG[lang], psm=13 if lang == "ar" else 7)
                if not clean(p[0]):                              # repli sur l'autre mode
                    p = ocr_line(crop(img, b), TESS_LANG[lang], psm=7 if lang == "ar" else 13)
                parts.append(p)
            value = clean(" ".join(p[0] for p in parts))
            c = min(p[1] for p in parts)
            if lang == "ar" and f == "adresse":      # ponctuation arabe normalisée
                value = re.sub(r"\s*[,،؛:.]\s+", "، ", value)
        data[f], conf[f] = value or None, round(max(c, 0)/100, 2) if value else 0.0
        if not value:
            alerts.append(f"{f} : valeur non lue")
        elif c < 75 and f != "matricule_fiscal":
            alerts.append(f"{f} : confiance faible")
    return {"fichier": Path(path).name, "langue": lang, **data,
            "confiance": conf, "validation_humaine_requise": bool(alerts),
            "alertes": alerts, "pretraitement": info}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("images", nargs="+"); ap.add_argument("-o", "--output")
    a = ap.parse_args()
    out = json.dumps([extract(p) for p in a.images], ensure_ascii=False, indent=2)
    if a.output: Path(a.output).write_text(out, encoding="utf-8")
    sys.stdout.write(out + "\n")

if __name__ == "__main__":
    main()
