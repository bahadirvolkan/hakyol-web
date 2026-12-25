"""Ramazan kampanyası ön duyurusu (12-25, kullanıcı metni ve onayı). 27 Ara - 2 Oca her akşam 22:00 (special.json).
Ölçüm denemesi: ödül miktarı yazılmadan ilgi (indirme, link, yorum) ölçülür; sonuca göre yarım / çeyrek altın.
Üç zemin dönüşümlü (aynı video her gece tekrar etmesin). Yerelde çalışır, çıktılar commit'lenir.

    cd instagram && python3 special/teaser.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import render as R  # noqa: E402
import sky  # noqa: E402

TEXT = "Ramazan'a özel altın hediyeli kampanyamız çok yakında Hakyol uygulamasında."
BESMELE = ('<div style="font-family:\'Playfair Display\',serif;font-style:italic;font-size:44px;color:#f3ead2;'
           'margin-bottom:56px">Bismillâhirrahmânirrahîm</div>')
BODY = (f'{BESMELE}<div class="kicker">Hakyol · Ramazan Hediyesi</div>'
        f'<div class="title" style="font-size:68px;line-height:1.18">{TEXT}</div>')
CAPTION = """Bismillâhirrahmânirrahîm.

Ramazan'a özel altın hediyeli kampanyamız çok yakında Hakyol uygulamasında. Katılım uygulamadan olacak; şimdiden indirin, ilk duyan siz olun.

İndirme linki için yoruma İNDİR yazın, mesajla gönderelim.

#hakyol #ramazan #hediye #namazvakti #ezan #kıble #dua #islam"""
BGS = ["cami-2", "doga-6", "su-3"]
SECS = 8

if __name__ == "__main__":
    for i, name in enumerate(BGS, 1):
        bg = sky.background(name, R.CACHE / "sky", name)
        mp4 = HERE / f"hediye_{i}.mp4"
        sky.compose(bg, sky.card_layers(BODY, f"hediye{i}"), mp4, f"hediye{i}", secs=SECS)
        print(mp4.name, name)
    (HERE / "hediye.txt").write_text(CAPTION + "\n")
