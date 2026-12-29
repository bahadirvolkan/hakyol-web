"""Tanıtım reels'i sürümleri (12-23 kullanıcı: her akşam 20:00 bir tane; başta Besmele; birkaç paylaşımda bir metin ve
zemin değişsin). Yerelde çalışır, çıktılar commit'lenir: promo/tanitim_<n>.mp4 + tanitim_<n>.txt.
Akış: açılış kartı (Besmele + başlık) hareketli zemin üstünde -> App Store önizleme videosu -> kapanış kartı (İNDİR çağrısı).
12-24: 29 sn'lik uzun sürüm reels'te 1,9 sn izlendi (555 izlenme); kullanıcı onayıyla reels kısa (~9 sn: kart 3 sn +
sürümün konusuna uygun tek uygulama ekranı + kapanış 3 sn) -> tanitim_<n>.mp4. Uzun sürüm hikâye için: tanitim_<n>_uzun.mp4.
12-25 (kullanıcı onayı, günlük rapor önerisi): kısa sürümde açılış kancası Diyanet mealinden sürümün konusuna uygun tek,
tam ayet (Besmele üstte); başlık kapanış kartında. Açılış süresi ayet uzunluğuna göre (okunabilsin). Hedef ort. izleme >2,5 sn.
Sıra bulk.promo_n(): her sürüm PROMO_DAYS gün üst üste.

    cd instagram && python3 promo/make.py [--uzun] [n ...]
"""
import html
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import render as R  # noqa: E402
import sky  # noqa: E402

APP_VIDEO = Path("/Volumes/WORK/Projects/hakyol/marketing/aso/screenshots-2.1/video_out/tr.mp4")
OPEN_SECS, CLOSE_SECS, SPEED = 3.2, 3.5, 1.15  # uzun
SHORT_OPEN, SHORT_CLOSE = 3.0, 3.0
# Önizleme videosunda (25,85 sn) bölümler: 0-3 vakit/ezan, 3-12 kart, 12-15 dualar, 15,6-18 kıble, 18,2-21,9 Kur'an,
# 22,2-25,8 Esma-ül Hüsna. Sürüm -> (başlangıç, süre), konuyla eşleşir.
CLIPS = {1: (0.1, 2.8), 2: (15.7, 2.3), 3: (0.1, 2.8), 4: (18.3, 3.4), 5: (0.1, 2.8), 6: (22.2, 3.5)}
BESMELE = ('<div style="font-family:\'Playfair Display\',serif;font-style:italic;font-size:44px;color:#f3ead2;'
           'margin-bottom:56px">Bismillâhirrahmânirrahîm</div>')
KICKER = '<div class="kicker">Hakyol · Namaz Vakti Uygulaması</div>'

# (başlık, alt satır, zemin, açıklamanın ilk paragrafı). Yalnız uygulamada gerçekten olan özellikler.
# AYET: sürüm -> açılış ayeti (sure:ayet); metin render.verses ile Diyanet İşleri mealinden (kendimiz yazmıyoruz).
AYET = {1: "2:238", 2: "2:149", 3: "17:78", 4: "54:17", 5: "20:14", 6: "2:152"}
VARIANTS = [
    ("Vakit girince ezan sesiyle haber verir", "Ücretsiz · üyelik yok · 81 il ve 973 ilçe", "cami-2",
     "Vakit girince ezan sesiyle haber veren uygulama: Hakyol."),
    ("Kıble nerede? Tek dokunuşla bulun", "Kıble bulucu · namaz vakitleri · ücretsiz", "doga-3",
     "Kıbleyi tek dokunuşla bulun, namaz vakitlerini kaçırmayın: Hakyol."),
    ("Namaz vakitleri ilçenize göre", "81 il ve 973 ilçe · ücretsiz · üyelik yok", "v50566",
     "Bulunduğunuz ilçenin namaz vakitleri, vakit girince ezan sesiyle: Hakyol."),
    ("Kur'an-ı Kerim ve dualar yanınızda", "Kur'an'daki dualar · Esma-ül Hüsna · zikirmatik", "cami-5",
     "Kur'an-ı Kerim, Kur'an'daki dualar ve Esma-ül Hüsna tek uygulamada: Hakyol."),
    ("Namazınızı vaktinde kılın", "Ezan sesiyle hatırlatma · ücretsiz · üyelik yok", "doga-1",
     "Vakti kaçırmamak için ezan sesiyle hatırlatan uygulama: Hakyol."),
    ("Zikirmatik ve Esma-ül Hüsna bir arada", "Kıble · Kur'an-ı Kerim · dualar · zikirmatik", "doga-5",
     "Zikirmatik, Esma-ül Hüsna, kıble ve namaz vakitleri bir arada: Hakyol."),
]
CAPTION_REST = """Namaz vakitleri (81 il, 973 ilçe), kıble bulucu, Kur'an-ı Kerim, Kur'an'daki dualar, Esma-ül Hüsna ve zikirmatik bir arada. Ücretsiz, üyelik yok.

İndirme linki için yoruma İNDİR yazın, mesajla gönderelim.

#hakyol #namazvakti #ezan #kıble #kuran #dua #islam #müslüman"""


def card(bg, layers, start, secs, out):
    """Hareketli zemin + saydam kart katmanları (sky.card_layers sırası: gölge en altta), sessiz."""
    inputs = ["-ss", str(start), "-i", str(bg)]
    for p in layers:
        inputs += ["-loop", "1", "-framerate", "30", "-t", str(secs), "-i", str(p)]
    fc = f"[0:v]drawbox=c=0x07110D@{sky.dim(bg)}:t=fill,trim=duration={secs},setpts=PTS-STARTPTS,scale=1080:1920,setsar=1[l];"
    last = "l"
    for i in range(len(layers)):
        fc += f"[{last}][{i + 1}:v]overlay=0:0[v{i}];"
        last = f"v{i}"
    fc += f"[{last}]fps=30,format=yuv420p[v]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-t", str(secs),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-an", str(out)], check=True)
    return out


def ayet(n):
    key = AYET[n]
    meal = " ".join(dict.fromkeys(v[1] for v in R.verses(key)))
    sura, num = key.split(":")
    if meal.startswith('"') and meal.endswith('"'):  # mealin kendi tırnağı varsa ikinci tırnak eklenmez
        meal = meal[1:-1]
    return meal, f"{R.sura_name(sura)} Suresi {num}. ayet"


def make(n, short=True):
    title, sub, bg_name, lead = VARIANTS[n - 1]
    bg = sky.background(bg_name, R.CACHE / "sky", bg_name)
    body = f'{KICKER}<div class="title">{title}</div><div class="ref" style="margin:18px 0 0">{sub}</div>'
    tmp = R.CACHE / "promo"
    tmp.mkdir(parents=True, exist_ok=True)
    op, cl = (SHORT_OPEN, SHORT_CLOSE) if short else (OPEN_SECS, CLOSE_SECS)
    meal, ref = ayet(n)
    if short:  # açılış: Besmele + ayet; ~24 harf/sn okuma + 1 sn
        op = round(min(6.5, max(SHORT_OPEN, len(meal) / 24 + 1.0)), 1)
        opening = (f'{BESMELE}{KICKER}<div class="meal" style="margin-top:40px">{html.escape(R.tirnak(meal))}</div>'
                   f'<div class="ref">{html.escape(ref)}</div>')
    else:
        opening = BESMELE + body
    a = card(bg, sky.card_layers(opening, f"promo{n}a"), 0, op, tmp / f"{n}a.mp4")
    c = card(bg, sky.card_layers(body, f"promo{n}c"), 5, cl, tmp / f"{n}c.mp4")
    track = random.Random(f"promo{n}").choice(sky.MUSIC)
    if short:
        start, dur = CLIPS[n]
        app_in, speed, total = ["-ss", str(start), "-t", str(dur), "-i", str(APP_VIDEO)], 1, op + dur + cl
        out = HERE / f"tanitim_{n}.mp4"
    else:
        app_in, speed, total = ["-i", str(APP_VIDEO)], SPEED, op + 25.85 / SPEED + cl
        out = HERE / f"tanitim_{n}_uzun.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(a), *app_in, "-i", str(c), "-i", str(track),
                    "-filter_complex",
                    f"[0:v]fade=t=out:st={op - 0.3}:d=0.3[a];"
                    f"[1:v]setpts=(PTS-STARTPTS)/{speed},scale=-2:1920,pad=1080:1920:(ow-iw)/2:0:color=0x0b1916,setsar=1,fps=30,"
                    "format=yuv420p,fade=t=in:d=0.3[b];"
                    "[2:v]fade=t=in:d=0.4[c];[a][b][c]concat=n=3:v=1:a=0[v];"
                    f"[3:a]atrim=0:{total:.2f},afade=t=in:d=1,afade=t=out:st={total - 2.2:.2f}:d=2.2,volume=0.8[au]",
                    "-map", "[v]", "-map", "[au]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac",
                    "-b:a", "128k", "-movflags", "+faststart", "-shortest", str(out)], check=True)
    verse = f"{R.tirnak(meal)}\n({ref}, {R.MEAL_SOURCE})\n\n" if short else ""
    (HERE / f"tanitim_{n}.txt").write_text(f"{verse}{lead}\n\n{CAPTION_REST}\n")
    print(out.name, bg_name, track.stem, title)


if __name__ == "__main__":
    nums = [int(x) for x in sys.argv[1:] if x.isdigit()] or range(1, len(VARIANTS) + 1)
    for n in nums:
        make(n, short="--uzun" not in sys.argv)
