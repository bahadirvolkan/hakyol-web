"""Diyanet İşleri Başkanlığı meali -> instagram/data/diyanet_meal.json (render.verses).

12-29 kullanıcı: "Bundan sonraki turlar ve bütün mealler referans verebileceğimiz, doğru referans verebileceğimiz
bir yerden gelsin" (yorumlara kaynağı gösterip itiraz edebilmek için).

Kaynak: Diyanet'in Kur'an portalı kuran.diyanet.gov.tr, Görünüm ayarları -> MEAL KAYNAĞI "Diyanet İşleri Başkanlığı"
(portalın varsayılanı Diyanet Vakfı mealidir; o başka bir çeviri). Metin, portalın ekranda gösterdiği haliyle alınır:
diyanet_portal.js sayfa sayfa (0-604) açar, ayet başlığını (title="19:96", birleşik ayet "1:2-4") ve metni okur.
Portalın veri servisi şifreli; servis çözülmez, yalnız ekrandaki metin okunur.

Referans: https://kuran.diyanet.gov.tr/kuran?sure=<sure>&ayet=<ayet>&mode=kuran-meal (meal kaynağı "Diyanet İşleri Başkanlığı").

Yeniden üretmek:
  npm i puppeteer-core@23.11.1   (geçici bir dizinde)
  CH=<chrome yolu> node instagram/diyanet_portal.js portal.json 0 604
  python3 instagram/diyanet_meal.py portal.json
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "diyanet_meal.json"
TITLE = re.compile(r"^(\d+):(\d+)(?:-(\d+))?$")


def build(portal):
    meal, bad_src = {}, []
    for page in sorted(portal, key=lambda k: int(k[1:])):
        v = portal[page]
        if v["src"] != ["DİYANET İŞLERİ BAŞKANLIĞI"]:
            bad_src.append(page)
        for r in v["rows"]:
            m = TITLE.match(r["t"])
            s, a, b = int(m[1]), int(m[2]), int(m[3] or m[2])
            for n in range(a, b + 1):
                meal[f"{s}:{n}"] = re.sub(r"\s+", " ", r["x"]).strip()
    return meal, bad_src


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    import render as R
    ch = R.cached("chapters_tr.json", "https://api.quran.com/api/v4/chapters?language=tr")["chapters"]
    counts = {c["id"]: c["verses_count"] for c in ch}
    meal, bad_src = build(json.loads(Path(sys.argv[1]).read_text()))
    bad = [s for s in range(1, 115) if sum(1 for k in meal if k.startswith(f"{s}:")) != counts[s]]
    print(len(meal), "ayet; kaynak etiketi tutmayan sayfa:", bad_src, "; ayet sayısı tutmayan sure:", bad)
    if not bad and not bad_src and len(meal) == 6236:
        OUT.write_text(json.dumps(meal, ensure_ascii=False, indent=0))
        print("yazıldı", OUT)
