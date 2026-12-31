"""İl/ilçe vakit kartları, yerel etiketler ve müzikli reels videosu.

places.json build-cities.js'ten gelir (sitedeki il/ilçe eşleştirmesinin aynısı + nüfus).
Etiketler: yerin kendi adı ve vakit etiketleri, ilin büyük ilçeleri (nüfusa göre), genel
etiketler; Instagram sınırı 30.
"""
import html
import json
import random
import re
import subprocess
import urllib.request
from datetime import date
from pathlib import Path

import render as R

HERE = Path(__file__).resolve().parent
PLACES = json.loads((HERE / "places.json").read_text())
# Kullanıcının seçtiği Pixabay parçaları (11-12); Desert Sunrise Ney favori, iki kat sık çalar.
# 11-20 kullanıcı: hareketli, oyun havası gibi parçalar dini içerikte hoş karşılanmıyor; yalnız yavaş ney/flüt/sufi.
# atlas-turkey ve turkish-classical bu yüzden silindi, bir daha eklenmez.
MUSIC = sorted((HERE / "music").glob("*.mp3"))
MUSIC += [m for m in MUSIC if m.stem == "desert-sunrise-ney"]
GENERIC = ["#namazvakitleri", "#ezanvakti", "#namaz", "#ezan", "#islam", "#hakyol"]
ASCII = str.maketrans("çğıöşüâîû", "cgiosuaiu")
NAMES = ["İmsak", "Güneş", "Öğle", "İkindi", "Akşam", "Yatsı"]


def il(slug):
    return next(x for x in PLACES if x["slug"] == slug)


def word(name):
    return re.sub(r"[^0-9a-zçğıöşüâîû]", "", name.replace("I", "ı").replace("İ", "i").lower())


def tags(il_rec, ilce=None):
    out = []

    def add(*ts):
        for t in ts:
            if t not in out and len(out) < 30:
                out.append(t)

    for place in ([ilce] if ilce else []) + [il_rec]:
        w = word(place["name"])
        add(f"#{w}", f"#{w}namazvakitleri", f"#{w}ezanvakti")
        if w.translate(ASCII) != w:
            add(f"#{w.translate(ASCII)}")
    add(f"#{word(il_rec['name'])}ezanvakitleri", f"#{word(il_rec['name'])}namazvakti")
    big = sorted(il_rec["ilceler"], key=lambda x: -x["nufus"])
    room = 30 - len(out) - len(GENERIC)
    for x in big[: max(room, 0)]:
        add(f"#{word(x['name'])}")
    add(*GENERIC)
    return " ".join(out)


def card(d, il_rec, ilce=None):
    """(gövde, açıklama) ya da o gün veri yoksa None."""
    pid = ilce["id"] if ilce else il_rec["centerId"]
    rows = json.loads((R.ROOT / "data/vakitler.json").read_text())["ilce"].get(pid, [])
    row = next((r for r in rows if r[0] == d.isoformat()), None)
    if not row:
        return None
    name = ilce["name"] if ilce else il_rec["name"]
    sub = f"{il_rec['name']} · {row[8]}" if ilce else row[8]
    trs = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in zip(NAMES, row[1:7]))
    body = (
        f'<div class="kicker">{R.tr_date(d)}</div><div class="title">{html.escape(name)}<br>Namaz Vakitleri</div>'
        f'<div class="ref" style="margin-top:20px">{html.escape(sub)}</div>'
        f'<div class="rule" style="margin:30px auto 10px"></div><table>{trs}</table>'
    )
    times = "\n".join(f"{a}: {b}" for a, b in zip(NAMES, row[1:7]))
    where = f"{name}, {il_rec['name']}" if ilce else name
    note = (f"\nDiyanet {name} için ayrı vakit yayımlamaz; {il_rec['name']} merkez vakitleri geçerlidir."
            if ilce and ilce["viaCenter"] else "")
    url = f"hakyol.app/namaz-vakitleri/{il_rec['slug']}/" + (f"{ilce['slug']}/" if ilce else "")
    cap = (f"{where} namaz vakitleri, {R.tr_date(d)}\n\n{times}{note}\n\nKaynak: Diyanet İşleri Başkanlığı. "
           f"30 günlük vakitler: {url}\n\n{R.CTA}\n\n{tags(il_rec, ilce)}")
    return body, cap


def secs_for(body):
    """Reels süresi 6-8 sn (11-19 analiz: süre ne olursa olsun ort. izlenme ~4 sn; kısa video = yüksek tamamlanma, döngü)."""
    m = re.search(r'class="meal"[^>]*>(.*?)</div>', body, re.S)
    n = len(re.sub(r"<[^>]+>", "", m.group(1))) if m else 300
    return max(6, min(8, round(5 + n / 100)))


RECITER = "https://everyayah.com/data/Alafasy_128kbps"  # Mişari Raşid el-Afasi (Quran.com tilavet 7)
MAX_RECITATION = 7  # 11-19: yalnız kısa ayetler tilavetli (reels 6-9 sn); uzunlar kısa ney (12-31'den beri kullanılmıyor)
# 12-31 kullanıcı (DM eleştirisi birden fazla): ayetli hiçbir videoda müzik yok (ney/flüt dahil). Ses: başta Besmele
# kıraati + ayetin Arapça tilaveti; tilavet sınırı aşarsa yalnız Besmele, sonrası sessiz. Tevbe'de Besmele okunmaz.
# Hadis/dua (ayet olmayan) videolarında yavaş ney kalır. Sınırlar: kart reels'i kısa kalsın (11-22: ort. izleme 4 sn).
MAX_CARD, MAX_FLOW = 25, 45  # 12-31 kullanıcı: 16 sn ile ayetlerin %59u yalnız Besmele kalıyordu; 25 sn ~%77 tilavetli


def verse_key(caption):
    """Açıklamadaki '(Bakara Suresi 186. ayet)' -> '2:186'; ayet yoksa (hadis) None."""
    # Yalnız ilk paragraf: alttaki takip cümlesinde de bir ayet atfı (Ra'd 28) var.
    # Sabah/dua açıklamalarında ilk paragraf "Hayırlı sabahlar…" ya da "Kur'an'daki dualar." olur: atlanır.
    paras = [p for p in caption.split("\n\n") if not p.startswith(("Hayırlı sabahlar", "Kur'an'daki dualar"))]
    m = re.search(r"\(([^()]+?) Suresi (\d+)(?:[–-](\d+))?\. ayet[,)]", paras[0] if paras else "")
    if not m:
        return None
    names = {c["translated_name"]["name"]: c["id"] for c in R.cached("chapters_tr.json", "https://api.quran.com/api/v4/chapters?language=tr")["chapters"]}
    sura = names.get(m.group(1))
    return f"{sura}:{m.group(2)}" + (f"-{m.group(3)}" if m.group(3) else "") if sura else None


def duration(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                capture_output=True, text=True, check=True).stdout)


def recitation(key, out, limit=None):
    """Ayetin Arapça tilaveti (müziksiz). Çok ayetliyse uç uca. Çok uzunsa None (ney'e düşülür)."""
    sura, rng = key.split(":")
    a, _, b = rng.partition("-")
    parts = []
    for n in range(int(a), int(b or a) + 1):
        f = out.parent / f"tilavet-{int(sura):03d}{n:03d}.mp3"
        if not f.exists():
            req = urllib.request.Request(f"{RECITER}/{int(sura):03d}{n:03d}.mp3", headers={"User-Agent": "hakyol.app"})
            f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        parts.append(f)
    if len(parts) > 1:
        lst = out.with_suffix(".txt")
        lst.write_text("".join(f"file '{x}'\n" for x in parts))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "libmp3lame", "-q:a", "2", str(out)], check=True)
    else:
        out.write_bytes(parts[0].read_bytes())
    return out if duration(out) <= (limit or MAX_RECITATION) else None


def text_key(text):
    """Ekrandaki ya da açıklamadaki kaynak satırından ayet anahtarı ("Tâhâ Suresi 25–26. ayet" -> "20:25-26"); yoksa None."""
    import html as H
    t = H.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    names = {c["translated_name"]["name"]: c["id"] for c in R.cached("chapters_tr.json", "https://api.quran.com/api/v4/chapters?language=tr")["chapters"]}
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    m = re.search(rf"({alt}) Suresi (\d+)(?:\s*[–-]\s*(\d+))?\. ayet", t)
    return f"{names[m[1]]}:{m[2]}" + (f"-{m[3]}" if m[3] else "") if m else None


def _join(parts, out, gap=0.4):
    ins, fc = [], ""
    for i, f in enumerate(parts):
        ins += ["-i", str(f)]
        fc += f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={gap}[a{i}];"
    fc += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[a]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", fc, "-map", "[a]", "-c:a", "libmp3lame", "-q:a", "2", str(out)], check=True)
    return out


def ayet_audio(key, out, limit):
    """12-31: ayet videosunun sesi (müzik yok). Besmele + tilavet; tilavet `limit` sn'yi aşarsa yalnız Besmele.
    Tevbe (9) Besmelesiz, İstiâze ile; Fâtiha 1. ayetten başlıyorsa Besmele zaten ayetin kendisi. Ses kalmazsa 1 sn sessizlik."""
    sura, rng = key.split(":")
    first = int(rng.partition("-")[0])
    besmele = int(sura) != 9 and not (int(sura) == 1 and first == 1)
    # Tevbe'de Besmele okunmaz; yerine İstiâze (Eûzü). 12-31: ilk Tevbe reels'i (9:121, uzun) tamamen sessiz çıktı.
    name = "001001.mp3" if besmele else "audhubillah.mp3" if int(sura) == 9 else None
    parts = []
    if name:
        b = out.parent / f"tilavet-{name}"
        if not b.exists():
            req = urllib.request.Request(f"{RECITER}/{name}", headers={"User-Agent": "hakyol.app"})
            b.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        parts.append(b)
    til = recitation(key, out.with_name(out.stem + "-ayet.mp3"), limit)
    if til:
        parts.append(til)
    if not parts:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1",
                        "-c:a", "libmp3lame", "-q:a", "2", str(out)], check=True)
        return out
    print("ses:", key, name or "", "tilavet" if til else "(tilavet uzun, yalnız giriş)")
    return _join(parts, out)


def reel_recited(jpg, mp4, audio):
    """Kart + tilavet: süre tilavet kadar (+0.5 sn baş, +1 sn son), yavaş yakınlaşma, müzik yok."""
    secs = max(6, round(duration(audio) + 1.5))
    frames = secs * 30
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(jpg), "-i", str(audio), "-t", str(secs),
        "-filter_complex",
        f"[0:v]scale=1620:-1,zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s=1080x1920:fps=30,format=yuv420p[v];"
        f"[1:a]adelay=500|500,apad,loudnorm=I=-16:TP=-1.5,aresample=44100[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(mp4),
    ], check=True)
    return secs


def reel(jpg, mp4, secs=15, seed=None):
    """Durağan kartı yavaş yakınlaşan, fon müzikli dikey videoya çevirir (Instagram sessiz içerik istemiyoruz)."""
    rnd = random.Random(seed if seed is not None else jpg.name)
    track = rnd.choice(MUSIC)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                               capture_output=True, text=True, check=True).stdout)
    start = rnd.uniform(5, dur - secs - 5)
    frames = secs * 30
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(jpg),
        "-ss", f"{start:.1f}", "-i", str(track), "-t", str(secs),
        "-filter_complex",
        f"[0:v]scale=1620:-1,zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s=1080x1920:fps=30,format=yuv420p[v];"
        f"[1:a]loudnorm=I=-16:TP=-1.5,afade=t=in:d=1.5,afade=t=out:st={secs - 2}:d=2,aresample=44100[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(mp4),
    ], check=True)
