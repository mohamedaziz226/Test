import argparse, json, re, time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pytesseract
from PIL import Image
from ocr_pipeline import FIELDS, LABELS, clean, extract

def norm(s):
    if not s: return ""
    s = clean(s).replace("،", ",")
    return re.sub(r"\s*,\s*", ", ", s)

def levenshtein(a, b):
    prev = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j]+1, cur[-1]+1, prev[j-1]+(x != y)))
        prev = cur
    return prev[-1]

def baseline(path, lang):
    
    text = pytesseract.image_to_string(Image.open(path), lang="fra" if lang == "fr" else "ara")
    out = {f: None for f in FIELDS}
    for line in text.splitlines():
        for f in FIELDS:
            for lab in LABELS[lang][f]:
                m = re.search(re.escape(lab) + r"\s*[:：]?\s*(.+)", line, re.I)
                if m and not out[f]: out[f] = m.group(1)
    return out

def one(item):
    root, path, gt = item
    t = time.time(); pred = extract(root/path); dt = time.time()-t
    return path, gt, pred, baseline(root/path, gt["lang"]), dt

def summarize(rows, key):
    n = len(rows)*len(FIELDS)
    ok = sum(norm(r[key][f]) == norm(r["gt"][f]) for r in rows for f in FIELDS)
    err = sum(min(levenshtein(norm(r[key][f]), norm(r["gt"][f])), len(norm(r["gt"][f]))) for r in rows for f in FIELDS)
    chars = sum(len(norm(r["gt"][f])) for r in rows for f in FIELDS)
    per = {f: f"{sum(norm(r[key][f]) == norm(r['gt'][f]) for r in rows)}/{len(rows)}" for f in FIELDS}
    return {"documents": len(rows), "champs_exacts": f"{ok}/{n}", "exactitude_pct": round(100*ok/n, 1),
            "cer_pct": round(100*err/chars, 2), "par_champ": per}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", default="data"); ap.add_argument("--out", default="results")
    a = ap.parse_args(); root, out = Path(a.data), Path(a.out); out.mkdir(exist_ok=True)
    truth = json.loads((root/"verite_terrain.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(one, [(root, p, g) for p, g in truth.items()]))
    rows = [dict(path=p, gt=g, pred=pr, base=b, dt=d) for p, g, pr, b, d in res]
    rep = {"global": {}, "details": []}
    for jeu in ("fiches", "variantes", "test_aleatoire"):
        sel = [r for r in rows if r["gt"]["jeu"] == jeu]
        for lang in ("fr", "ar", None):
            s = [r for r in sel if lang in (None, r["gt"]["lang"])]
            rep["global"][f"{jeu}|{lang or 'total'}"] = {"pipeline": summarize(s, "pred"), "base": summarize(s, "base")}
    byv = defaultdict(list)
    for r in rows: byv[r["gt"]["variante"]].append(r)
    rep["par_variante"] = {v: {"pipeline": summarize(s, "pred"), "base": summarize(s, "base")} for v, s in byv.items()}
    for r in rows:
        for f in FIELDS:
            if norm(r["pred"][f]) != norm(r["gt"][f]):
                rep["details"].append(dict(image=r["path"], champ=f, attendu=r["gt"][f], obtenu=r["pred"][f],
                                           signale=r["pred"]["validation_humaine_requise"],
                                           confiance=r["pred"]["confiance"][f]))
    ok_flag = [r for r in rows if not r["pred"]["validation_humaine_requise"]]
    rep["validation"] = {"documents": len(rows), "acceptes_automatiquement": len(ok_flag),
        "acceptes_avec_erreur": sum(any(norm(r["pred"][f]) != norm(r["gt"][f]) for f in FIELDS) for r in ok_flag),
        "temps_moyen_s": round(sum(r["dt"] for r in rows)/len(rows), 2)}
    for jeu in ("fiches", "variantes", "test_aleatoire"):
        sel = [r for r in rows if r["gt"]["jeu"] == jeu]
        acc = [r for r in sel if not r["pred"]["validation_humaine_requise"]]
        rep["validation"][jeu] = {"documents": len(sel), "acceptes_automatiquement": len(acc),
            "acceptes_avec_erreur": sum(any(norm(r["pred"][f]) != norm(r["gt"][f]) for f in FIELDS) for r in acc)}
    (out/"evaluation.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    main_json = [r["pred"] for r in rows if r["gt"]["jeu"] == "fiches"]
    (out/"extraction_fiches.json").write_text(json.dumps(main_json, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in rep["global"].items(): print(k, "\n   pipeline", v["pipeline"], "\n   base    ", v["base"])
    print(rep["validation"])
    return rep

if __name__ == "__main__":
    main()
