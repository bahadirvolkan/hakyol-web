"""Tanıtım reels'i sürümleri (12-23 kullanıcı: her akşam 20:00 bir tane; başta Besmele; birkaç paylaşımda bir metin ve
zemin değişsin). Yerelde çalışır, çıktılar commit'lenir: promo/tanitim_<n>.mp4 + tanitim_<n>.txt.
Akış: açılış kartı (Besmele + başlık) hareketli zemin üstünde -> App Store önizleme videosu -> kapanış kartı (İNDİR çağrısı).
Sıra bulk.promo_video(): her sürüm PROMO_DAYS gün üst üste.

    cd instagram && python3 promo/make.py [n ...]
"""
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import render as R  # noqa: E402
import sky  # noqa: E402

APP_VIDEO = Path("/Volumes/WORK/Projects/hakyol/marketing/aso/screenshots-2.1/video_out/tr.mp4")
OPEN_SECS, CLOSE_SECS, SPEED = 3.2, 3.5, 1.15
BESMELE = ('<div style="font-family:\'Playfair Display\',serif;font-style:italic;font-size:44px;color:#f3ead2;'
           'margin-bottom:56px">Bismillâhirrahmânirrahîm</div>')
KICKER = '<div class="kicker">Hakyol · Namaz Vakti Uygulaması</div>'

# (başlık, alt satır, zemin, açıklamanın ilk paragrafı). Yalnız uygulamada gerçekten olan özellikler.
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
    """Hareketli zemin + saydam kart katmanları, sessiz. Gölge katmanı (Besmele de onda) başlığın altına alınır;
    sky.GROUPS sırasıyla gölge başlığı soluklaştırıyordu."""
    layers = [layers[1], layers[0], *layers[2:]]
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


def make(n):
    title, sub, bg_name, lead = VARIANTS[n - 1]
    bg = sky.background(bg_name, R.CACHE / "sky", bg_name)
    body = f'{KICKER}<div class="title">{title}</div><div class="ref" style="margin:18px 0 0">{sub}</div>'
    tmp = R.CACHE / "promo"
    tmp.mkdir(parents=True, exist_ok=True)
    a = card(bg, sky.card_layers(BESMELE + body, f"promo{n}a"), 0, OPEN_SECS, tmp / f"{n}a.mp4")
    c = card(bg, sky.card_layers(body, f"promo{n}c"), 5, CLOSE_SECS, tmp / f"{n}c.mp4")
    track = random.Random(f"promo{n}").choice(sky.MUSIC)
    total = OPEN_SECS + 25.85 / SPEED + CLOSE_SECS
    out = HERE / f"tanitim_{n}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(a), "-i", str(APP_VIDEO), "-i", str(c), "-i", str(track),
                    "-filter_complex",
                    f"[0:v]fade=t=out:st={OPEN_SECS - 0.3}:d=0.3[a];"
                    f"[1:v]setpts=PTS/{SPEED},scale=-2:1920,pad=1080:1920:(ow-iw)/2:0:color=0x0b1916,setsar=1,fps=30,"
                    "format=yuv420p,fade=t=in:d=0.3[b];"
                    "[2:v]fade=t=in:d=0.4[c];[a][b][c]concat=n=3:v=1:a=0[v];"
                    f"[3:a]atrim=0:{total:.2f},afade=t=in:d=1,afade=t=out:st={total - 2.2:.2f}:d=2.2,volume=0.8[au]",
                    "-map", "[v]", "-map", "[au]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac",
                    "-b:a", "128k", "-movflags", "+faststart", "-shortest", str(out)], check=True)
    (HERE / f"tanitim_{n}.txt").write_text(f"{lead}\n\n{CAPTION_REST}\n")
    print(out.name, bg_name, track.stem, title)


if __name__ == "__main__":
    for n in [int(x) for x in sys.argv[1:]] or range(1, len(VARIANTS) + 1):
        make(n)
