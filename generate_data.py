import io, json, random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, features

assert features.check("raqm"), "Pillow doit être compilé avec libraqm (rendu arabe)."
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
W, H = 1600, 1100

def font(size, bold=False):
    return ImageFont.truetype(str(FONT_DIR / f"DejaVuSans{'-Bold' if bold else ''}.ttf"), size)

MAIN = {
    "fiche_fr": {"lang": "fr",
        "nom_entreprise": "Atlas Numérique Services SARL",
        "matricule_fiscal": "1548723/K/A/M/000",
        "adresse": "27, Avenue des Oliviers, Immeuble Le Jasmin, 3000 Sfax, Tunisie"},
    "fiche_ar": {"lang": "ar",
        "nom_entreprise": "شركة النخيل للحلول الذكية",
        "matricule_fiscal": "0926415/B/P/M/000",
        "adresse": "15 شارع الياسمين، حي الزيتون، 4000 سوسة، تونس"},
}

TXT = {
    "fr": dict(title="FICHE D'ENTREPRISE", nom="Raison sociale", mf="Matricule fiscal",
               adr="Adresse", forme=("Forme juridique", "Société à responsabilité limitée"),
               act=("Activité", "Développement de logiciels"), tel=("Téléphone", "+216 00 000 000"),
               mail=("E-mail", "contact@exemple.test"), foot="Document fictif - SPECIMEN - usage de test uniquement"),
    "ar": dict(title="بطاقة تعريف المؤسسة", nom="اسم الشركة", mf="المعرف الجبائي",
               adr="العنوان", forme=("الشكل القانوني", "شركة ذات مسؤولية محدودة"),
               act=("النشاط", "تطوير البرمجيات"), tel=("الهاتف", "+216 00 000 000"),
               mail=("البريد الإلكتروني", "contact@example.test"), foot="وثيقة وهمية - نموذج للاختبار فقط"),
}

def wrap(d, text, f, maxw, kw):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if d.textlength(t, font=f, **kw) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    return lines + [cur]

def render(rec, accent=(22, 72, 120)):
    lang, rtl = rec["lang"], rec["lang"] == "ar"
    t = TXT[lang]
    kw = dict(direction="rtl", language="ar") if rtl else dict(direction="ltr", language="fr")
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 170], fill=accent)
    d.text((W/2, 85), t["title"], font=font(58, True), fill="white", anchor="mm", **kw)
    d.rectangle([30, 195, W-30, H-30], outline=accent, width=3)
    rows = [(t["nom"], rec["nom_entreprise"]), t["forme"], (t["mf"], rec["matricule_fiscal"]),
            (t["adr"], rec["adresse"]), t["act"], t["tel"], t["mail"]]
    y, lab_f, val_f = 260, font(34, True), font(34)
    for label, value in rows:
        ltr_value = value[:1].isascii() and not any("؀" <= c <= "ۿ" for c in value)
        vkw = dict(direction="ltr") if ltr_value else kw
        lines = wrap(d, value, val_f, 950, vkw)
        if rtl:
            d.text((W-80, y), label + " :", font=lab_f, fill=accent, anchor="ra", **kw)
            for i, ln in enumerate(lines):
                d.text((1080, y + i*52), ln, font=val_f, fill="black", anchor="ra", **vkw)
        else:
            d.text((80, y), label + " :", font=lab_f, fill=accent, anchor="la", **kw)
            for i, ln in enumerate(lines):
                d.text((520, y + i*52), ln, font=val_f, fill="black", anchor="la", **vkw)
        y += 52*len(lines) + 36
        d.line([70, y-18, W-70, y-18], fill=(215, 220, 228), width=2)
    d.text((W/2, H-70), t["foot"], font=font(24), fill=(110, 110, 110), anchor="mm", **kw)
    return img


def rotate(im, a):  return im.rotate(a, expand=True, fillcolor="white", resample=Image.BICUBIC)
def lowres(im, s):  return im.resize((int(im.width*s), int(im.height*s)), Image.LANCZOS)
def blur(im, r):    return im.filter(ImageFilter.GaussianBlur(r))
def noise(im, sd, seed=0):
    a = np.asarray(im).astype(float)
    a += np.random.default_rng(seed).normal(0, sd, a.shape[:2])[..., None]
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))
def shadow(im, low):
    a = np.asarray(im).astype(float)
    g = np.linspace(1.0, low, a.shape[1])[None, :, None]
    return Image.fromarray((a*g).clip(0, 255).astype(np.uint8))
def jpeg(im, q):
    b = io.BytesIO(); im.save(b, "JPEG", quality=q); b.seek(0)
    return Image.open(b).convert("RGB")

VARIANTS = {
    "propre":     lambda im: im,
    "rotation":   lambda im: rotate(im, 3.5),
    "flou":       lambda im: blur(im, 1.6),
    "bruit":      lambda im: noise(im, 28),
    "ombre":      lambda im: shadow(im, 0.40),
    "basse_res":  lambda im: jpeg(lowres(im, 0.55), 55),
    "photo_mixte":lambda im: jpeg(noise(shadow(blur(rotate(lowres(im, .75), -2.5), .8), .55), 12), 50),
}


POOL = {
 "fr": dict(a=["Horizon","Méditerranée","Cèdre","Orion","Carthage","Lumière","Saphir","Boréal"],
            b=["Logistique","Conseil","Industries","Technologies","Agroalimentaire","Énergie"],
            f=["SARL","SA","SUARL"],
            rue=["Rue des Palmiers","Avenue de la Liberté","Rue Ibn Khaldoun","Boulevard de l'Environnement"],
            ville=[("1002","Tunis"),("3000","Sfax"),("4000","Sousse"),("7000","Bizerte"),("8000","Nabeul")], pays="Tunisie", sep=", "),
 "ar": dict(a=["الأمل","الفجر","الياقوت","المنار","الواحة","الريادة","البركة","السلام"],
            b=["للتجارة","للخدمات","للصناعات الغذائية","للنقل","للبناء","للتكنولوجيا"],
            f=["شركة","مؤسسة"],
            rue=["شارع الحرية","نهج ابن خلدون","شارع البيئة","نهج النخيل"],
            ville=[("1002","تونس العاصمة"),("3000","صفاقس"),("4000","سوسة"),("7000","بنزرت"),("8000","نابل")], pays="تونس", sep="، "),
}

def random_record(lang, rng):
    p = POOL[lang]
    a, b, f = rng.choice(p["a"]), rng.choice(p["b"]), rng.choice(p["f"])
    name = f"{a} {b} {f}" if lang == "fr" else f"{f} {a} {b}"
    mf = f"{rng.randrange(10**7):07d}/{rng.choice('ABCDEFGHJKLMNPQRSTVWXYZ')}/{rng.choice('ABPDN')}/{rng.choice('MPCNE')}/000"
    cp, v = rng.choice(p["ville"])
    n = rng.randint(1, 180)
    num = f"{n}, " if lang == "fr" else f"{n} "
    adr = p["sep"].join([num + rng.choice(p["rue"]), f"{cp} {v}", p["pays"]])
    return dict(lang=lang, nom_entreprise=name, matricule_fiscal=mf, adresse=adr)

def build(out="data", n_random=15, seed=2026):
    out = Path(out); truth = {}
    for sub in ("fiches", "variantes", "test_aleatoire"):
        (out/sub).mkdir(parents=True, exist_ok=True)
    for key, rec in MAIN.items():
        im = render(rec)
        im.save(out/"fiches"/f"{key}.png")
        truth[f"fiches/{key}.png"] = {**rec, "variante": "propre", "jeu": "fiches"}
        for vname, fn in VARIANTS.items():
            if vname == "propre": continue
            p = f"variantes/{key}_{vname}.png"
            fn(im).save(out/p); truth[p] = {**rec, "variante": vname, "jeu": "variantes"}
    rng = random.Random(seed)
    colors = [(22,72,120),(20,100,80),(110,40,60),(60,60,70)]
    names = list(VARIANTS)
    for lang in ("fr", "ar"):
        for i in range(n_random):
            rec = random_record(lang, rng); v = names[i % len(names)]
            p = f"test_aleatoire/{lang}_{i:02d}_{v}.png"
            VARIANTS[v](render(rec, rng.choice(colors))).save(out/p)
            truth[p] = {**rec, "variante": v, "jeu": "test_aleatoire"}
    (out/"verite_terrain.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    print(len(truth), "images générées")

if __name__ == "__main__":
    build()
