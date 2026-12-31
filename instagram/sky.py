"""Gökyüzü videolu reels (11-20, kullanıcının uçaktan çektiği görüntüler): video arka plan, yazı satır satır belirir.

    python3 instagram/sky.py SOURCE.MOV START_SN CROP_X AYET_KEY OUT.mp4 [--kicker "Hayırlı Cumalar"]

Kaynak yatay 1920x1080; dikey 608x1080 parça (CROP_X soldan piksel) 1080x1920'ye büyütülür, SPEED kat hızlandırılır (11-20 kullanıcı 3x ile 2x'i izleyip 2x'i seçti).
Lacivert örtü yazıyı okunur kılar. Yazı üç katman (başlık, meal, kaynak + takip) şeffaf PNG, sırayla belirir.
Açıklama OUT.txt'ye yazılır. Kaynak videolar repoda değil: media/bulut/raw (gitignore).
"""
import html
import random
import subprocess
import sys
from pathlib import Path

import render as R
from places import MUSIC

SECS = 10
SPEED = int(__import__("os").environ.get("SKY_SPEED", 2))
LAYER_CSS = """
html,body{width:1080px;height:1920px;background:transparent!important}
body{color:#F5F3EC;font-family:'Manrope',sans-serif;position:relative;text-shadow:0 2px 18px rgba(4,8,20,.75)}
.box{position:absolute;left:90px;right:90px;text-align:center;display:flex;flex-direction:column;align-items:center}
.top{top:420px}
.mid{top:640px;bottom:640px;justify-content:center}
.bot{bottom:330px}
.kicker{font-size:26px}
.title{font-size:92px}
.meal{font-size:58px;font-style:italic}
.ref{font-size:26px;color:#E6E9F0;margin-top:0}
.follow{position:static;margin-top:44px}
.follow div{background:rgba(11,18,32,.55)}
.shade{position:absolute;left:-200px;right:-200px;top:520px;bottom:520px;background:radial-gradient(ellipse at center,rgba(6,16,12,.6) 0%,rgba(6,16,12,.35) 45%,transparent 72%)}
.frame{inset:44px}
"""


def layer(body, png):
    src = R.CACHE / (png.stem + ".html")
    R.CACHE.mkdir(exist_ok=True)
    fit = """<script>document.fonts.ready.then(function(){var m=document.querySelector('.mid');var t=m&&m.firstElementChild;
for(var i=0;t&&i<40&&t.scrollHeight>m.clientHeight;i++){t.style.fontSize=(parseFloat(getComputedStyle(t).fontSize)-2)+'px'}})</script>"""
    src.write_text(f'<!doctype html><meta charset="utf-8"><style>{R.CSS}{LAYER_CSS}</style>{body}{fit}')
    subprocess.run([R.chrome(), "--headless=new", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                    "--default-background-color=00000000", "--window-size=1080,1920", "--virtual-time-budget=5000",
                    f"--screenshot={png}", f"file://{src}"], check=True, capture_output=True)


def build(source, start, crop_x, key, mp4, kicker="Hayırlı Cumalar"):
    raise SystemExit("12-31: ayetli videoda müzik yok; build() müzikli. card_reel kullanın.")
    vs = R.verses(key)
    meal = " ".join(dict.fromkeys(v[1] for v in vs))
    sura, nums = key.split(":")
    ref = f"{R.sura_name(sura)} Suresi {nums.replace('-', '–')}. ayet"
    stem = mp4.stem
    layers = [R.CACHE / f"{stem}-{i}.png" for i in range(3)]
    layer(f'<div class="frame"></div><div class="box top"><div class="kicker">Hakyol</div><div class="title">{html.escape(kicker)}</div></div>', layers[0])
    layer(f'<div class="shade"></div><div class="box mid"><div class="meal">{html.escape(R.tirnak(meal))}</div></div>', layers[1])
    layer(f'<div class="box bot"><div class="ref">{html.escape(ref)}</div>'
          f'<div class="follow"><div>Günlük ayetler için takip edin.</div></div></div>', layers[2])

    rnd = random.Random(stem)
    track = rnd.choice(MUSIC)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                               capture_output=True, text=True, check=True).stdout)
    a_start = rnd.uniform(5, dur - SECS - 5)
    fades = [(0.3, 0.9), (1.4, 1.0), (3.0, 0.9)]  # (başlangıç, süre): başlık, meal, kaynak
    inputs = ["-ss", str(start), "-t", str(SECS * SPEED + 1), "-i", str(source)]
    for p in layers:
        inputs += ["-loop", "1", "-framerate", "30", "-t", str(SECS), "-i", str(p)]
    inputs += ["-ss", f"{a_start:.1f}", "-t", str(SECS), "-i", str(track)]
    fc = (f"[0:v]setpts=(PTS-STARTPTS)/{SPEED},fps=30,crop=608:1080:{crop_x}:0,scale=1080:1920:flags=lanczos,"
          f"drawbox=c=0x07110D@0.28:t=fill,trim=duration={SECS}[bg];")
    last = "bg"
    for i, (st, d) in enumerate(fades):
        fc += f"[{i + 1}:v]format=rgba,fade=t=in:st={st}:d={d}:alpha=1[l{i}];[{last}][l{i}]overlay=0:0[v{i}];"
        last = f"v{i}"
    fc += (f"[{last}]format=yuv420p[v];"  # 11-22 kullanıcı: sonda karartma yok, arka plan görünsün
           f"[4:a]loudnorm=I=-16:TP=-1.5,afade=t=in:d=1.2,afade=t=out:st={SECS - 1.5}:d=1.5,aresample=44100[a]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-t", str(SECS), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", str(mp4)], check=True)
    cap = f"{R.tirnak(meal)}\n({ref}, {R.MEAL_SOURCE})"
    prefix = f"{kicker}." if kicker else ""
    mp4.with_suffix(".txt").write_text(
        f"{prefix}\n\n{cap}\n\n{R.follow_caption(cap)}\n\n{R.CTA}\n\n{R.TAGS['cuma' if 'Cuma' in kicker else 'ayet']}\n")
    return mp4


# Normal akış (11-20 kullanıcı: kart arka planı yerine gökyüzü videoları): hazır 10 sn'lik dikey arka planlar
# ig-sky dalında (media/bulut/bg.txt ile kesildi, kokpit/silecek/çerçeve görünmeyen bölümler). Kartın kendisi
# (bulk öğesinin gövdesi) üç şeffaf katman olarak üstüne biner: başlık, ayet/meal, kaynak + takip.
SKY_RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/ig-sky"
BACKGROUNDS = [f"bg{i:02d}" for i in range(1, 11)]
# 11-30 kullanıcı: arka planı çeşitlendir. Uygulamanın kart zeminleri (hakyol/marketing/kart-zeminleri: cami, su, doğa;
# Unsplash License) yavaş yakınlaşmayla 10 sn klip + Mixkit şelale/akarsu videoları (Mixkit Free License). Hepsine
# yukarıdan aşağı koyulaşan karartma işli (media/bg2, grad.png); bu yüzden üstteki lacivert örtü daha hafif.
BACKGROUNDS += [f"cami-{i}" for i in range(1, 9)] + [f"su-{i}" for i in (1, 2, 3, 4, 5, 6, 8)] + [f"doga-{i}" for i in range(1, 9)]
BACKGROUNDS += [f"v{i}" for i in (10993, 11060, 11185, 14319, 1710, 18162, 19501)]
# 12-01 kullanıcı: daha çok su (şelale, dere, akarsu, damla). Yalnız "Mixkit Stock Video Free License" olanlar (KAYNAKLAR-bg2.md).
BACKGROUNDS += [f"v{i}" for i in (2186, 25542, 50566, 572, 523, 51600, 51665, 51599, 51596, 51598, 51601, 529,
                                  4374, 50137, 51590, 570, 51592, 106, 18312, 2206, 2208, 3897, 51033, 2716)]


def dim(bg):
    return 0.28 if bg.stem.startswith("bg") else 0.20
CARD_CSS = """
html,body{background:transparent!important}.pattern{display:none}
body{text-shadow:0 2px 18px rgba(4,8,20,.8)}
.follow div{background:rgba(11,18,32,.55)}
"""
GROUPS = [
    ".inner>*:not(.kicker):not(.title),.follow,.foot{visibility:hidden}",
    ".frame,.kicker,.title,.ref,.follow,.foot{visibility:hidden}"
    "body:before{content:'';position:absolute;left:-200px;right:-200px;top:380px;bottom:420px;"
    "background:radial-gradient(ellipse at center,rgba(6,16,12,.6) 0%,rgba(6,16,12,.35) 45%,transparent 72%)}",
    ".frame,.inner>*:not(.ref){visibility:hidden}",
]


def card_layers(body, stem):
    R.CACHE.mkdir(exist_ok=True)
    out = []
    for i, g in enumerate(GROUPS):
        src, png = R.CACHE / f"{stem}-k{i}.html", R.CACHE / f"{stem}-k{i}.png"
        src.write_text(R.page(body, story=True).replace("</style>", CARD_CSS + g + "</style>", 1))
        subprocess.run([R.chrome(), "--headless=new", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--default-background-color=00000000", "--window-size=1080,1920", "--virtual-time-budget=5000",
                        f"--screenshot={png}", f"file://{src}"], check=True, capture_output=True)
        out.append(png)
    # 12-23: gölge katmanı (GROUPS[1]) başlığın üstüne biniyor, başlığı soluklaştırıyordu; gölge en alta.
    return [out[1], out[0], *out[2:]]


# 12-23 günlük rapor (kullanıcı onayı): bu 6 zemin 9-22 Ara arası 25 reels'te %80 takıldı (diğerleri %13). Havuzdan çıktı.
# 12-25 (kullanıcı onayı, günlük rapor önerisi): v51601 de çıktı (5 reels'te 2-3 takılma).
# Liste BACKGROUNDS'ta kalır: report.py eski reels'in zeminini yayın saatine göre (o andaki havuzla) hesaplar.
EXCLUDED = {**{n: "2026-12-23 18:00" for n in ("v570", "v572", "v51600", "bg06", "bg07", "bg09")},
            "v51601": "2026-12-25 11:15"}  # ad -> TSİ çıkış anı
EXCLUDED_FROM = min(EXCLUDED.values())
# 12-25 (kullanıcı onayı, günlük rapor önerisi): 16:00 ve 18:00 reels'leri en çok takılan saatler (%35 / %25).
# Bir haftalık deney: o saatlerde yalnız 4-22 Ara arası 24 sa+ hiç takılmamış zeminler (en az 4 reels). Kandil vb.
# havuzlu öğeler etkilenmez. Ölçüm: 16 ve 18 takılma oranı deney öncesi/sonrası (changes.md).
HOUR_BEST = {"doga-6", "doga-3", "v51033", "v2186", "v4374", "v51598", "v11060", "su-3", "bg03", "doga-2", "su-1",
             "cami-1", "su-2", "v51592", "cami-8", "cami-5", "bg08", "doga-1"}
HOUR_BEST_HOURS = {16, 18}
HOUR_BEST_FROM, HOUR_BEST_TO = "2026-12-25 11:15", "2027-01-01 23:59"


def pick(seed, pool=None, when=None):
    """Zemin adı. when: TSİ 'YYYY-MM-DD HH:MM' (yok: şimdi). Havuz o andaki kurallarla (çıkarılanlar, saat deneyi)."""
    import zlib
    from datetime import datetime, timedelta, timezone
    if when is None:
        when = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M")
    names = [b for b in BACKGROUNDS if b.startswith(pool)] if pool else list(BACKGROUNDS)
    names = [b for b in names if not (b in EXCLUDED and when >= EXCLUDED[b])] or names
    if not pool and HOUR_BEST_FROM <= when <= HOUR_BEST_TO and int(when[11:13]) in HOUR_BEST_HOURS:
        names = [b for b in names if b in HOUR_BEST] or names
    return names[zlib.crc32(seed.encode()) % len(names)]


def background(seed, cache, pool=None):
    """Öğeye göre sabit bir arka plan klibi (indirip önbellekte tutar). pool: ad öneki ya da önek demeti ("cami": kandil kartları)."""
    import urllib.request
    name = pick(seed, pool)
    f = cache / f"{name}.mp4"
    if not f.exists():
        cache.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"{SKY_RAW}/{name}.mp4", f)
    return f


# 11-22 analizi: ort. izleme 4 sn, 10 sn'lik reels çoğunlukla yarıda bırakılıyordu. Kart reels'i 6 sn; yazı ilk
# kareden ekranda (sırayla belirme yok), sonda karartma yok: sonuna kadar izlenip başa sarması (döngü) için.
CARD_SECS = 6


def compose(bg, layers, mp4, seed, secs=CARD_SECS, audio=None):
    """audio: ayet sesi (places.ayet_audio; 12-31'den beri ayette müzik yok). Video sesin sonuna kadar uzar."""
    import places as PL
    if audio:
        secs = max(secs, round(PL.duration(audio) + 1.5, 1))
        inputs = ["-stream_loop", "-1", "-i", str(bg)]
    else:
        rnd = random.Random(seed)
        track = rnd.choice(MUSIC)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                                   capture_output=True, text=True, check=True).stdout)
        a_start = rnd.uniform(5, dur - secs - 5)
        inputs = ["-i", str(bg)]
    for p in layers:
        inputs += ["-loop", "1", "-framerate", "30", "-t", str(secs), "-i", str(p)]
    inputs += ["-i", str(audio)] if audio else ["-ss", f"{a_start:.1f}", "-t", str(secs), "-i", str(track)]
    fc = f"[0:v]drawbox=c=0x07110D@{dim(bg)}:t=fill,trim=duration={secs},setpts=PTS-STARTPTS[bg];"
    last = "bg"
    for i in range(len(layers)):
        fc += f"[{last}][{i + 1}:v]overlay=0:0[v{i}];"
        last = f"v{i}"
    a = len(layers) + 1
    fc += f"[{last}]format=yuv420p[v];"
    fc += (f"[{a}:a]adelay=500|500,apad,loudnorm=I=-16:TP=-1.5,aresample=44100[a]" if audio else
           f"[{a}:a]loudnorm=I=-16:TP=-1.5,afade=t=in:d=0.4,afade=t=out:st={secs - 0.8}:d=0.8,aresample=44100[a]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-t", str(secs), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", str(mp4)], check=True)
    return mp4


def card_reel(body, mp4, seed, pool=None):
    import places as PL
    key = PL.text_key(body)  # 12-31: ayet kartı -> Besmele + tilavet, müzik yok; hadis/dua kartı -> ney
    audio = PL.ayet_audio(key, R.CACHE / f"{mp4.stem}-ses.mp3", PL.MAX_CARD) if key else None
    return compose(background(seed, R.CACHE / "sky", pool), card_layers(body, mp4.stem), mp4, seed, audio=audio)


# 11-23 test B (kullanıcı onayı): 15-30 sn'lik uzun pasaj (Âyetü'l-Kürsî, İnşirah...). Başlık, kaynak ve davet ilk
# kareden ekranda; meal yazılır gibi harf harf belirir (11-26 kullanıcı: kelime kelime akış takibi zorlaştırıyordu).
# Metin bir kez çizilir, harf konumları tarayıcıda ölçülür; maske harf harf açılır (Pillow, ham kareler ffmpeg'e).
CPS = 22  # saniyede harf. 12-31 kullanıcı: 16 yavaştı, harf harf (daktilo) çıkış gözü yoruyordu; örtü kalkar gibi akış
FEATHER = 160  # akışın yumuşak kenarı (px): örtü satır üzerinden kayarak kalkar
FLOW_LEAD, FLOW_HOLD = 1.3, 2.6
# 12-01 kullanıcı onayı: yazı akmadan önce ilk ~1 sn ortada kanca cümlesi (izleyici kaydırmadan dursun), sonra meal akar.
HOOK_SECS = 1.1
HOOKS = ["Bu {obj} bilmeyen kalmasın", "Sonuna kadar oku"]
FLOW_CSS = """
html,body{width:1080px;height:1920px;overflow:hidden}
body{background:transparent!important;color:#F5F3EC;font-family:'Manrope',sans-serif;position:relative;text-shadow:0 2px 18px rgba(4,8,20,.8)}
.box{position:absolute;left:90px;right:90px;text-align:center;display:flex;flex-direction:column;align-items:center}
.top{top:250px}
.title{font-size:84px;margin-top:18px}
.mid{top:520px;bottom:640px;justify-content:center}
.meal{font-size:56px;line-height:1.42;font-style:italic}
.bot{bottom:420px}
.ref{font-size:26px;color:#E6E9F0;margin-top:0}
.follow{position:static;margin-top:28px}
.follow div{background:rgba(11,18,32,.55)}
.send svg{width:64px;height:64px;margin-left:18px;vertical-align:-6px;color:#D4AF37}
.hook{font-family:'Playfair Display',serif;font-size:80px;font-weight:700;color:#F2D58C;line-height:1.2}
.shade{position:absolute;left:-200px;right:-200px;top:420px;bottom:560px;background:radial-gradient(ellipse at center,rgba(6,16,12,.62) 0%,rgba(6,16,12,.38) 50%,transparent 76%)}
"""
# Önce sığdır (yazı küçülür), sonra her harfin kutusunu ölç: [[sol, üst, sağ, alt], ...] boşluklar hariç.
FLOW_JS = """<script>document.fonts.ready.then(function(){var m=document.querySelector('.mid'),t=m.firstElementChild;
for(var i=0;i<40&&t.scrollHeight>m.clientHeight;i++){t.style.fontSize=(parseFloat(getComputedStyle(t).fontSize)-2)+'px'}
var n=t.firstChild,r=document.createRange(),out=[];
for(var k=0;k<n.length;k++){if(/\\s/.test(n.data[k]))continue;r.setStart(n,k);r.setEnd(n,k+1);var b=r.getBoundingClientRect();
out.push([Math.floor(b.left),Math.floor(b.top),Math.ceil(b.right),Math.ceil(b.bottom)])}
var p=document.createElement('pre');p.id='rects';p.textContent=JSON.stringify(out);document.body.appendChild(p);p.style.display='none'})</script>"""


def flow_html(title, ref, meal, send, part, kicker="Hakyol"):
    """part: "base" (meal gizli) ya da "text" (yalnız meal). kicker "Hakyol" dışındaysa gönder reels'i (11-30):
    başlık "Bu duayı annene gönder" + gönder simgesi; altta Âmin daveti ve dua takibi."""
    dua = kicker != "Hakyol"
    icon = f'<span class="send">{R.SEND_SVG}</span>' if dua else ""
    head = (f'<div class="shade"></div><div class="box top"><div class="kicker">{html.escape(kicker)}</div>'
            f'<div class="title">{html.escape(title)}{icon}</div></div>')
    small = f"<p>{html.escape(send)}</p>" if dua else f"<p>{html.escape(send)}{R.SEND_SVG}</p>"
    big = "Her gün bir dua için takip edin." if dua else "Günlük ayetler için takip edin."
    foot = (f'<div class="box bot"><div class="ref">{html.escape(ref)}</div><div class="follow">'
            f'{small}<div>{big}{R.FOLLOW_SVG}</div></div></div>')
    if part == "hook":
        hook = R.pick(HOOKS, meal).format(obj="duayı" if dua else "ayeti")
        return (f'<!doctype html><meta charset="utf-8"><style>{R.CSS}{FLOW_CSS}</style>'
                f'<div class="box mid"><div class="hook">{html.escape(hook)}</div></div>')
    hide = ".meal{visibility:hidden}" if part == "base" else ".shade,.top,.bot{visibility:hidden}"
    return (f'<!doctype html><meta charset="utf-8"><style>{R.CSS}{FLOW_CSS}{hide}</style>{head}'
            f'<div class="box mid"><div class="meal">{html.escape(R.tirnak(meal))}</div></div>{foot}{FLOW_JS}')


def flow_layers(title, ref, meal, send, stem, kicker="Hakyol"):
    import json as J
    import re as RE
    R.CACHE.mkdir(exist_ok=True)
    out = {}
    for part in ("base", "text", "hook"):
        src, png = R.CACHE / f"{stem}-{part}.html", R.CACHE / f"{stem}-{part}.png"
        src.write_text(flow_html(title, ref, meal, send, part, kicker))
        args = [R.chrome(), "--headless=new", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                "--default-background-color=00000000", "--window-size=1080,1920", "--virtual-time-budget=5000"]
        subprocess.run(args + [f"--screenshot={png}", f"file://{src}"], check=True, capture_output=True)
        out[part] = png
        if part == "text":
            dom = subprocess.run(args + ["--dump-dom", f"file://{src}"], check=True, capture_output=True, text=True).stdout
            rects = J.loads(html.unescape(RE.search(r'<pre id="rects"[^>]*>(.*?)</pre>', dom, RE.S).group(1)))
    return out["base"], out["text"], rects, out["hook"]


def flow_secs(meal):
    return round(FLOW_LEAD + len(meal.replace(" ", "")) / CPS + FLOW_HOLD, 1)


def flow_reel(title, ref, meal, send, mp4, seed, kicker="Hakyol"):
    from PIL import Image, ImageDraw
    base, text, rects, hook = flow_layers(title, ref, meal, send, mp4.stem, kicker)
    import places as PL
    key = PL.text_key(ref)  # 12-31: ayet -> Besmele + tilavet (uzunsa yalnız Besmele), müzik yok
    audio = PL.ayet_audio(key, R.CACHE / f"{mp4.stem}-ses.mp3", PL.MAX_FLOW) if key else None
    secs = max(flow_secs(meal), round(PL.duration(audio) + 1.5, 1)) if audio else flow_secs(meal)
    txt = Image.open(text).convert("RGBA")
    clear = Image.new("RGBA", txt.size, (0, 0, 0, 0))
    hook_frame = Image.open(hook).convert("RGBA").tobytes()
    mask = Image.new("L", txt.size, 0)
    draw = ImageDraw.Draw(mask)
    bg = background(seed, R.CACHE / "sky")
    if not audio:
        rnd = random.Random(seed)
        track = rnd.choice(MUSIC)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                                   capture_output=True, text=True, check=True).stdout)
        a_start = rnd.uniform(5, dur - secs - 5)
    # 10 sn'lik gökyüzü klibi yarı hızda (20 sn) ve döngüde: uzun pasajda da arka plan akar.
    fc = (f"[0:v]setpts=2.0*PTS,fps=30,drawbox=c=0x07110D@{dim(bg) + 0.02:.2f}:t=fill,trim=duration={secs},setpts=PTS-STARTPTS[bg];"
          f"[bg][1:v]overlay=0:0[b];[b][2:v]overlay=0:0,format=yuv420p[v];"
          + (f"[3:a]adelay=500|500,apad,loudnorm=I=-16:TP=-1.5,aresample=44100[a]" if audio else
             f"[3:a]loudnorm=I=-16:TP=-1.5,afade=t=in:d=0.6,afade=t=out:st={secs - 1.2}:d=1.2,aresample=44100[a]"))
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(bg),
                             "-loop", "1", "-framerate", "30", "-t", str(secs), "-i", str(base),
                             "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{txt.size[0]}x{txt.size[1]}", "-r", "30", "-i", "-",
                             *(["-i", str(audio)] if audio else ["-ss", f"{a_start:.1f}", "-t", str(secs), "-i", str(track)]),
                             "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", str(secs),
                             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
                             "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE)
    # 12-31 kullanıcı: harf harf değil, kapalı metnin üstünden örtü kalkar gibi. Harf kutuları satırlara toplanır; yumuşak
    # kenarlı bir silme satır satır soldan sağa akar (bir satırın kuyruğu sönerken sonraki başlar). Hız CPS ile aynı
    # okuma süresi; tilavet daha uzunsa yazı yine bu hızda biter, kalan sürede metin ekranda durur.
    lines = []
    for left, top, right, bottom in rects:
        if lines and abs(top - lines[-1][1]) < (bottom - top) / 2:
            ln = lines[-1]
            ln[0], ln[1], ln[2], ln[3] = min(ln[0], left), min(ln[1], top), max(ln[2], right), max(ln[3], bottom)
        else:
            lines.append([left, top, right, bottom])
    starts, total = [], 0
    for ln in lines:
        starts.append(total)
        total += ln[2] - ln[0]
    speed = (total + FEATHER) / max(1.0, len(rects) / CPS)  # px/sn
    ramp = Image.linear_gradient("L").rotate(-90).resize((FEATHER, 1))  # sol açık (255) -> sağ kapalı (0)
    frame, last_pos = clear.tobytes(), -1
    for f in range(int(secs * 30) + 1):
        pos = int(max(0.0, f / 30 - FLOW_LEAD) * speed)
        if pos != last_pos and last_pos <= total + FEATHER:
            last_pos = pos
            draw.rectangle([0, 0, *mask.size], fill=0)
            for (left, top, right, bottom), st in zip(lines, starts):
                if pos <= st:
                    break
                x0, x1, y0, y1 = left - 6, right + 3, top - 4, bottom + 4  # italik taşma payı
                edge = left + pos - st
                solid = edge - FEATHER
                if solid >= x1:
                    draw.rectangle([x0, y0, x1, y1], fill=255)
                    continue
                if solid > x0:
                    draw.rectangle([x0, y0, solid, y1], fill=255)
                g0, g1 = max(0, x0 - solid), min(FEATHER, x1 - solid)
                if g1 > g0:
                    mask.paste(ramp.crop((g0, 0, g1, 1)).resize((g1 - g0, y1 - y0)), (solid + g0, y0))
            frame = Image.composite(txt, clear, mask).tobytes()
        proc.stdin.write(hook_frame if f / 30 < HOOK_SECS else frame)
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg akan pasaj")
    return mp4, secs


if __name__ == "__main__":
    a = sys.argv[1:]
    kick = a[a.index("--kicker") + 1] if "--kicker" in a else "Hayırlı Cumalar"
    print(build(Path(a[0]), float(a[1]), int(a[2]), a[3], Path(a[4]), kick))
