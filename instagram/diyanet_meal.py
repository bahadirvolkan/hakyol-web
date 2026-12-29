"""Diyanet İşleri Başkanlığı güncel meali (Kur'an-ı Kerim Meali, "yeni") -> instagram/data/diyanet_meal.json.

12-29 kullanıcı: kartlardaki meal güncel Diyanet mealiyle birebir aynı olsun, kaynak gösterilebilsin. Eski kaynak
(Quran.com çeviri 77 = 1990'a kadarki eski Diyanet meali) yerine bu dosya kullanılır (render.verses).

Diyanet'in kendi portalı (kuran.diyanet.gov.tr) ayet verisini şifreli gönderiyor; metin oradan alınmaz. Kaynak:
kuranmeali.com "Diyanet İşleri Meali (Yeni)" (Mushaf sayfa sayfa, 604 sayfa). Açık Kuran'daki "Diyanet İşleri — Kur'an-ı
Kerim Türkçe Meali" ile karşılaştırıldı (bkz. build çıktısındaki örnekler).

Kullanım:  python3 instagram/diyanet_meal.py <sayfa_html_dizini>   (sayfalar: Sayfalar.php?meal=diyanetisleriyeni&sayfa=N)
"""
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "diyanet_meal.json"
NUM = re.compile(r"^(\d{1,3}(?:,\d{1,3})*)\.$")  # "96." ya da birleşik "2,3,4."
ARABIC = re.compile(r"[\u0600-\u06FF]")
FOOTNOTE = re.compile(r"\[\d+\]")


def tokens(page_html):
    t = html.unescape(re.sub(r"<[^>]+>", "\x00", page_html))
    return [p.strip() for p in t.split("\x00") if p.strip()]


def parse_page(page_html):
    """[([ayet_no, ...], metin), ...] sayfadaki sırayla. Diyanet bazı ardışık ayetleri tek metinde verir ("2,3,4.").
    Dipnot işaretleri ([4]) atılır; dipnot metinleri ("4. Hamd, ...", tek parça) ayet sayılmaz."""
    tk = tokens(page_html)
    tk = tk[tk.index("Satırarası Meal") + 1:] if "Satırarası Meal" in tk else tk
    out = []
    for i in range(len(tk) - 1):
        m = NUM.match(tk[i])
        if m and not NUM.match(tk[i + 1]) and not ARABIC.search(tk[i + 1]):
            text = re.sub(r"\s+", " ", FOOTNOTE.sub("", tk[i + 1])).strip()
            out.append(([int(x) for x in m.group(1).split(",")], text))
    return out


def build(pages_dir, counts):
    pages = sorted((p for p in Path(pages_dir).glob("*.html") if 1 <= int(p.stem) <= 604), key=lambda p: int(p.stem))
    meal, groups, sura, last = {}, {}, 1, None
    for p in pages:
        for nums, text in parse_page(p.read_text(encoding="utf-8", errors="replace")):
            if last is not None and nums[0] == 1:
                sura += 1
            elif last is not None and nums[0] <= last:  # sayfa sınırında tekrar
                continue
            for n in nums:
                meal[f"{sura}:{n}"] = text
            if len(nums) > 1:
                groups[f"{sura}:{nums[0]}-{nums[-1]}"] = text
            last = nums[-1]
    bad = [s for s in range(1, 115) if sum(1 for k in meal if k.startswith(f"{s}:")) != counts[s - 1]]
    return meal, groups, bad


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    import render as R
    ch = R.cached("chapters_tr.json", "https://api.quran.com/api/v4/chapters?language=tr")["chapters"]
    counts = [c["verses_count"] for c in sorted(ch, key=lambda c: c["id"])]
    meal, groups, bad = build(sys.argv[1], counts)
    print(len(meal), "ayet,", len(groups), "birleşik grup; sayısı tutmayan sureler:", bad)
    if not bad and len(meal) == 6236:
        OUT.write_text(json.dumps(meal, ensure_ascii=False, indent=0))
        print("yazıldı", OUT)
