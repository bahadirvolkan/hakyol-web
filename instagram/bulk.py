"""queue.json'daki sıradaki reels'i üretip yayınlar (saat başı workflow: instagram-bulk.yml).

    IG_TOKEN=... python3 instagram/bulk.py [--dry] [--count N --gap SANİYE]

Durumsuz: son ~300 gönderinin içeriğine bakar, henüz paylaşılmamış ilk öğeyi seçer (sabah: dua + 3 sabah ayeti).
Tekli öğe: places.reel (yavaş yakınlaşma, 6-8 sn). Paket: kart başına kısa klipler, geçişli,
tek fon müziği. Video tek dosyalık ig-bulk dalına itilir (raw URL).
"""
import random
import re
import subprocess
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import places as PL
import publish as P
import render as R
import replies
import json

HERE = Path(__file__).resolve().parent
OUT = R.OUT / "bulk"
RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/ig-bulk"
TSI = timezone(timedelta(hours=3))


PREFIXES = ("Kur'an'daki dualar.", "Hayırlı sabahlar, hayırlı işler.", "Hayırlı Cumalar.")


# 12-01 kullanıcı onayı: açıklamanın ilk satırı paylaşım çağrısı (Instagram "devamı"ndan önce görünsün).
# Yalnız yayın anında eklenir; published() geri soyar, böylece tekrar anahtarı ve günlük sayaçlar (startswith) değişmez.
CAPTION_CTA = ["Gönder simgesine dokun, bu {obj} sevdiğine ilet.", "Bu {obj} bir sevdiğine gönder, hayrına ortak ol."]
CTA_RE = re.compile(r"^(Gönder simgesine dokun, bu \w+ sevdiğine ilet\.|Bu \w+ bir sevdiğine gönder, hayrına ortak ol\.)\n\n")


def with_cta(item):
    cap = item["caption"]
    if item.get("slot") in ("gonder", "kandil") or cap.startswith("Bu duayı "):  # başlığı zaten "Bu duayı annene gönder"
        return cap
    obj = ("duayı" if item.get("slot") == "dua" or cap.startswith("Kur'an'daki dualar") else
           "hadisi" if "Hadis-i Şerif" in cap.split("\n\n")[0] else "ayeti" if " ayet" in cap else "hatırlatmayı")
    return f"{R.pick(CAPTION_CTA, cap).format(obj=obj)}\n\n{cap}"


def strip_cta(caption):
    return CTA_RE.sub("", P.strip_google(caption), count=1)


def key(caption):
    """Aynı ayet/hadis farklı açıklama kalıbıyla (eski/yeni CTA, sabah, dua) ikinci kez paylaşılmasın: ilk içerik paragrafı."""
    paras = [p for p in caption.strip().split("\n\n") if p.strip() not in PREFIXES]
    return re.sub(r"\W+", "", paras[0].lower())[:80] if paras else ""


def published():
    """Son ~300 gönderi: (içerik anahtarları, bugün TSİ yayınlanan REELS'lerin açıklamaları).
    11-29: hediye kampanyası görsel/karusel gönderileri de sayılınca günlük 4 sınırı dolu sanıldı, 2 reels atlandı."""
    keys, today, params = set(), [], {"fields": "caption,timestamp,media_product_type", "limit": 100}
    tsi = lambda ts: datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z").astimezone(TSI)
    now = datetime.now(TSI)
    for _ in range(3):
        page = P.call("GET", f"{P.IG_USER}/media", **params)
        for m in page["data"]:
            cap = strip_cta((m.get("caption") or "").strip())
            keys.add(key(cap))
            if tsi(m["timestamp"]).date() == now.date() and m.get("media_product_type") == "REELS":
                today.append(cap)
        after = page.get("paging", {}).get("cursors", {}).get("after")
        if not page.get("paging", {}).get("next") or not after:
            break
        params["after"] = after
    return keys, today


# 12-03: kullanıcı takılan reels'leri uygulamadan arşivliyor; arşivlenen gönderi /media listesinde çıkmaz, ayeti
# yeniden "yayınlanmamış" sayılırdı. Yayınlanan her öğenin içerik anahtarı (key) ig-sent dalında (sent.txt) kalıcı
# tutulur; kimlik değil, çünkü series.py kuyruğu yeniden üretince q000.. numaraları kayar.
def sent_ids():
    if subprocess.run(["git", "fetch", "-q", "origin", "ig-sent"], cwd=R.ROOT).returncode:
        return set()
    out = subprocess.run(["git", "show", "FETCH_HEAD:sent.txt"], cwd=R.ROOT, capture_output=True, text=True)
    return set(out.stdout.split()) if out.returncode == 0 else set()


def mark_sent(item_key):
    ids = sent_ids() | {item_key}
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=R.ROOT, input="\n".join(sorted(ids)) + "\n",
                          capture_output=True, text=True, check=True).stdout.strip()
    tree = subprocess.run(["git", "mktree"], cwd=R.ROOT, input=f"100644 blob {blob}\tsent.txt\n", capture_output=True, text=True, check=True).stdout.strip()
    commit = subprocess.run(["git", "commit-tree", tree, "-m", "sent"], cwd=R.ROOT, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "push", "-fq", "origin", f"{commit}:refs/heads/ig-sent"], cwd=R.ROOT, check=True)


# 11-28..30 günde 4 reels testi: günlük toplam izlenme ~20k'den ~6k'ya düştü, reels başı tavan kırılmadı
# (maks 2,5k), takipçi artışı yavaşladı. Eski düzene dönüldü (kullanıcının önceden onayladığı kural).
KANDIL_HOURS = (8, 11, 14, 17, 19, 21)
# 12-09 kullanıcı: Üç Aylar ilk gecesi akşam 5, Regaip günü 8 reels (akşam yoğun).
KANDIL_HOURS_BY_DAY = {"2026-12-09": (19, 20, 21, 22, 23), "2026-12-10": (8, 11, 14, 17, 19, 20, 21, 22),
                       "2026-12-17": (11,)}  # 12-13 kullanıcı: kampanya son gün reels'i (series.son_gun)


def choose(queue, keys, today, hour, day=None):
    """Sabah (TSİ 05-11): önce bir dua, sonra 3 'Hayırlı sabahlar' ayeti; gün içinde normal sıra (ayet, ayet, dua)."""
    # 12-01 kullanıcı onayı: kandil günü (series.KANDIL) 08, 11, 14, 17, 19 ve 21'den sonra birer kandil mesajı reels'i.
    # Kandil açıklamaları aynı ilk paragrafla başlar; tekrar denetimi bugünkü tam açıklamayla.
    day = day or datetime.now(TSI).strftime("%Y-%m-%d")
    done = {c.strip() for c in today}
    kandil = [q for q in queue if q.get("slot") == "kandil" and q.get("date") == day]
    left = [q for q in kandil if q["caption"].strip() not in done]
    if left and len(kandil) - len(left) < sum(hour >= h for h in KANDIL_HOURS_BY_DAY.get(day, KANDIL_HOURS)):
        return left[0]
    fresh = [q for q in queue if q["kind"] != "pack" and key(q["caption"]) not in keys and q.get("eski") not in keys]
    if 5 <= hour < 11:  # gece yarısından sonraki son tur sabah sayılmasın (11-20: 01:52 "Hayırlı sabahlar")
        if not any(c.startswith("Kur'an'daki dualar") for c in today):
            dua = next((q for q in fresh if q.get("slot") == "dua"), None)
            if dua:
                return dua
        if sum(c.startswith("Hayırlı sabahlar") for c in today) < 3:
            sabah = next((q for q in fresh if q.get("slot") == "sabah"), None)
            if sabah:
                return sabah
    # 11-30 kullanıcı: günde en az 4 "Bu duayı annene/babana/oğluna gönder" reels'i (series.GONDER, harf harf);
    # gün içine yayılır: 09, 13, 17 ve 21'den sonra birer tane.
    # 12-08 kullanıcı: DURDURULDU. 12-05'ten beri gönder reels'lerinin hiçbiri 470 izlenmeyi geçmedi (orta ~170),
    # ayetler ~2.000. Yerine normal ayet sırası; günlük sayı (~20) aynı.
    GONDER_ON = False
    gonder = [q for q in fresh if q.get("slot") == "gonder"]
    sent = sum(c.startswith("Bu duayı ") for c in today)
    if GONDER_ON and gonder and sent < sum(hour >= h for h in (9, 13, 17, 21)):
        return gonder[0]
    # 12-08 kullanıcı: en çok izlenenlerin tekrarı (series.TEKRAR). 12-09: günde 6 (Test B'nin 2 yeri de buraya):
    # 10, 12, 14, 16, 19 ve 22'den sonra birer tane.
    rep = [q for q in fresh if q.get("slot") == "tekrar"]
    rep_keys = {key(q["caption"]) for q in queue if q.get("slot") == "tekrar"}
    if rep and sum(key(c) in rep_keys for c in today) < sum(hour >= h for h in (10, 12, 14, 16, 19, 22)):
        return rep[0]
    # 11-23 test (kullanıcı onayı): günde 2 test reels'i, 13:00'ten sonra ilki, 19:00'dan sonra ikincisi.
    # A (hedefli paylaşım duası) ve B (akan uzun pasaj) sırası güne göre değişir: saat etkisi iki teste eşit dağılsın.
    tests = [q for q in fresh if q.get("slot") == "test" and q.get("test") == "B"]
    test_keys = {key(q["caption"]) for q in queue if q.get("slot") == "test"}
    done = sum(key(c) in test_keys for c in today)
    # 12-09 kullanıcı: Test B DURDURULDU (iyi gidenler ~1.500-1.870, ayetin altında; 12-03'ten beri 5'i 50-200'de takıldı).
    TEST_B_ON = False
    if TEST_B_ON and tests and ((hour >= 13 and done < 1) or (hour >= 19 and done < 2)):
        # 11-28: A durdu (paylaşım 0,7/1k, normalin altı); yalnız B (harf harf).
        return next((q for q in tests if q["test"] == "B"), None) or next(
            (q for q in fresh if q.get("slot") not in ("sabah", "test", "gonder", "kandil", "tekrar")), None)
    return next((q for q in fresh if q.get("slot") not in ("sabah", "test", "gonder", "kandil", "tekrar")), None)


def pack_video(cards, mp4, seed):
    """Başlık 3.5 sn, ayet kartları 6 sn, son kart 4 sn; kartlar arası 0.5 sn geçiş, tek müzik."""
    clips, durs = [], []
    for i, body in enumerate(cards):
        jpg = OUT / f"{mp4.stem}-{i}.jpg"
        R.shoot(body, jpg, story=True)
        d = 3.5 if i == 0 else 4 if i == len(cards) - 1 else 6
        clip = OUT / f"{mp4.stem}-{i}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-t", str(d), "-i", str(jpg),
                        "-vf", f"fade=t=in:d=0.5,fade=t=out:st={d - 0.5}:d=0.5,format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", str(clip)], check=True)
        clips.append(clip)
        durs.append(d)
    lst = OUT / f"{mp4.stem}.list"
    lst.write_text("".join(f"file '{c}'\n" for c in clips))
    total = sum(durs)
    rnd = random.Random(seed)
    track = rnd.choice(PL.MUSIC)
    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                                  capture_output=True, text=True, check=True).stdout)
    start = rnd.uniform(5, max(6, length - total - 5))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-ss", f"{start:.1f}", "-i", str(track), "-t", f"{total}",
                    "-filter_complex", f"[1:a]loudnorm=I=-16:TP=-1.5,afade=t=in:d=1.5,afade=t=out:st={total - 2.5}:d=2.5,aresample=44100[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", str(mp4)], check=True)


EXTRA_RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/ig-extra"


def due_extra(today):
    """extra.json: hazır videolar (11-20 Cuma gökyüzü reels'i, sky.py), "at" (TSİ) geldiyse bugün henüz paylaşılmamış ilki.
    Video ig-extra dalında. Aynı ayet daha önce kartla paylaşılmış olabilir; tekrar denetimi bugünkü tam açıklamayla."""
    f = HERE / "extra.json"
    if not f.exists():
        return None
    # Yerel zamanlayıcı tam saatte EXTRA_LEAD=20 ile çalışır; Actions zinciri 20 dk sonra yedek olarak yakalar.
    import os
    now = (datetime.now(TSI) + timedelta(minutes=int(os.environ.get("EXTRA_LEAD", 0)))).strftime("%Y-%m-%dT%H:%M")
    done = {c.strip() for c in today}
    return next((x for x in json.loads(f.read_text()) if x["at"][:10] == now[:10] and x["at"] <= now
                 and x["caption"].strip() not in done), None)



def old_reel(item, mp4):
    jpg = OUT / f"{item['id']}.jpg"
    R.shoot(item["cards"][0], jpg, story=True)
    # Tilavet denemesi (11-15, kullanıcı onayı): ayet kartlarında ney yerine Arapça tilavet;
    # hadis ve dualarda ney kalır (öyle önerildi). Tilavet 60 sn'yi aşarsa ney.
    # 12-31 kullanıcı: ayetli videoda müzik yok (Kur'an'daki dualar da ayet): Besmele + tilavet, uzunsa yalnız Besmele.
    key = PL.verse_key(item["caption"]) if "Kırk Hadis" not in item["caption"] else None
    audio = PL.ayet_audio(key, OUT / f"{item['id']}-ses.mp3", PL.MAX_CARD) if key else None
    if audio:
        print("tilavet", key, PL.reel_recited(jpg, mp4, audio), "sn")
    else:
        PL.reel(jpg, mp4, secs=PL.secs_for(item["cards"][0]), seed=item["id"])

STORY_RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/ig-story"


def lead_story(sent):
    """12-13 kullanıcı: kampanya son günlerinde her akşam "Öne Çıkan Dualar" hikâyesi (instagram.yml hikâye cron'u saatlerce
    gecikiyordu). 20:00'den sonraki ilk turda bir kez; ig-sent'e "lead-<gün>" yazılır. Hata zinciri durdurmaz."""
    now = datetime.now(TSI)
    d = now.date()
    mark = f"lead-{d}"
    if not (R.CAMPAIGN_DAYS[0] <= d <= R.CAMPAIGN_DAYS[1]) or now.hour < 20 or mark in sent:
        return
    try:
        body = R.one_cikan(d)
        if not body:
            return
        OUT.mkdir(parents=True, exist_ok=True)
        jpg = OUT / f"{mark}.jpg"
        R.shoot(body, jpg, story=True)
        blob = subprocess.run(["git", "hash-object", "-w", str(jpg)], cwd=R.ROOT, capture_output=True, text=True, check=True).stdout.strip()
        tree = subprocess.run(["git", "mktree"], cwd=R.ROOT, input=f"100644 blob {blob}\t{jpg.name}\n", capture_output=True, text=True, check=True).stdout.strip()
        commit = subprocess.run(["git", "commit-tree", tree, "-m", f"story {jpg.name}"], cwd=R.ROOT, capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "push", "-fq", "origin", f"{commit}:refs/heads/ig-story"], cwd=R.ROOT, check=True)
        url = f"{STORY_RAW}/{jpg.name}"
        for _ in range(10):
            try:
                urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20)
                break
            except Exception:  # noqa: BLE001
                time.sleep(15)
        cid = P.call("POST", f"{P.IG_USER}/media", image_url=url, media_type="STORIES")["id"]
        for _ in range(24):
            if P.call("GET", cid, fields="status_code")["status_code"] == "FINISHED":
                break
            time.sleep(5)
        P.call("POST", f"{P.IG_USER}/media_publish", creation_id=cid)
        mark_sent(mark)
        print("öne çıkan dualar hikâyesi yayınlandı", mark)
    except BaseException as e:  # noqa: BLE001  (P.call hata verince sys.exit)
        print("öne çıkan hikâye hatası:", e)


PROMO_RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/main/instagram/promo"
PROMO_FROM = date(2026, 12, 24)  # 12-23 akşamı yerel olarak atıldı
PROMO_START, PROMO_DAYS, PROMO_COUNT = date(2026, 12, 23), 2, 6  # sürüm her 2 günde bir değişir (promo/make.py)


def promo_n(d):
    return (d - PROMO_START).days // PROMO_DAYS % PROMO_COUNT + 1


def promo_today(sent):
    """12-23 kullanıcı: tanıtım reels'i (instagram/promo/, 6 sürüm, Besmele ile açılır) her akşam 20:00. O günün normal ayet reels'inin yerine geçer;
    zincir 19:00-20:00 arasındaki turu 20:00'ye kaydırır. ig-sent'e "promo-<gün>" yazılır."""
    d = datetime.now(TSI).date()
    return d >= PROMO_FROM and f"promo-{d}" not in sent


SPECIAL_RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/main/instagram/special"


def special_today(sent):
    """12-23: tek seferlik özel reels (special/special.json, gün -> saat/video/açıklama). Yalnız approved=true olanlar
    (kullanıcı onayı). O saatten sonraki ilk turda normal reels'in yerine geçer; story=true ise aynı video hikâye de olur."""
    d = str(datetime.now(TSI).date())
    s = json.loads((HERE / "special" / "special.json").read_text()).get(d)
    return s if s and s.get("approved") and f"special-{d}" not in sent else None


def story_video(url):
    c = P.call("POST", f"{P.IG_USER}/media", media_type="STORIES", video_url=url)["id"]
    for _ in range(72):
        if P.call("GET", c, fields="status_code")["status_code"] in ("FINISHED", "ERROR"):
            break
        time.sleep(5)
    P.call("POST", f"{P.IG_USER}/media_publish", creation_id=c)


def main():
    queue = json.loads((HERE / "queue.json").read_text())
    keys, today = published()
    sent = sent_ids()
    lead_story(sent)
    sp = special_today(sent)
    if sp and datetime.now(TSI).hour >= sp["hour"]:
        mark = f"special-{datetime.now(TSI).date()}"
        print("özel reels", mark, sp["video"])
        if "--dry" not in sys.argv:
            url = f"{SPECIAL_RAW}/{sp['video']}"
            publish(url, (HERE / "special" / sp["caption"]).read_text().strip(), mark, "special", google=False)
            mark_sent(mark)
            if sp.get("story"):
                try:
                    story_video(url)
                    print("özel hikâye yayınlandı")
                except BaseException as e:  # noqa: BLE001
                    print("özel hikâye hatası:", e)
        return
    if datetime.now(TSI).hour >= 20 and promo_today(sent):
        mark = f"promo-{datetime.now(TSI).date()}"
        print("tanıtım reels'i", mark)
        if "--dry" not in sys.argv:
            n = promo_n(datetime.now(TSI).date())
            print("sürüm", n)
            publish(f"{PROMO_RAW}/tanitim_{n}.mp4", (HERE / "promo" / f"tanitim_{n}.txt").read_text().strip(), mark, "promo",
                    google=False)
            mark_sent(mark)
        return
    keys |= sent
    extra = None  # 11-20: ek videolar ayrı iş (extra.py, tam saatinde); zincir karışmaz
    if extra:
        print("ek video", extra["id"])
        if "--dry" not in sys.argv:
            publish(f"{EXTRA_RAW}/{extra['file']}", extra["caption"], extra["id"], "extra")
        return
    # Tema paketleri (çok kartlı, ~30 sn) 7/7 denemede 5-16 izlenmede kaldı; tek kartlar ~1500. Paket atlanır.
    item = choose(queue, keys, today, datetime.now(TSI).hour)
    if not item:
        print("sıra bitti")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    mp4 = OUT / f"{item['id']}.mp4"
    thumb = 1000
    if item["kind"] == "flow":
        import sky
        _, secs = sky.flow_reel(item["title"], item["ref"], item["meal"], item["send"], mp4, item["id"], item.get("kicker", "Hakyol"))
        thumb = int((secs - 1) * 1000)  # kapak: metnin tamamı
        print("akan pasaj", item["id"], secs, "sn")
    elif item["kind"] == "pack":
        pack_video(item["cards"], mp4, item["id"])
    else:
        # 11-20 kullanıcı: kart arka planı yerine kendi çektiği gökyüzü videoları (sky.py, ig-sky dalı). Tilavet
        # bu biçimde yok (11-19 analizi: tilavet ile ney arasında izlenme farkı çıkmadı). Hata olursa eski kart.
        try:
            import sky
            sky.card_reel(item["cards"][0], mp4, item["id"], item.get("bg"))
            print("gökyüzü", item["id"])
        except Exception as e:  # noqa: BLE001
            print("gökyüzü hatası, kart:", e)
            old_reel(item, mp4)
    print("üretildi", mp4)
    if "--dry" in sys.argv:
        return
    blob = subprocess.run(["git", "hash-object", "-w", str(mp4)], cwd=R.ROOT, capture_output=True, text=True, check=True).stdout.strip()
    tree = subprocess.run(["git", "mktree"], cwd=R.ROOT, input=f"100644 blob {blob}\t{mp4.name}\n", capture_output=True, text=True, check=True).stdout.strip()
    commit = subprocess.run(["git", "commit-tree", tree, "-m", f"media {mp4.name}"], cwd=R.ROOT, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "push", "-fq", "origin", f"{commit}:refs/heads/ig-bulk"], cwd=R.ROOT, check=True)
    publish(f"{RAW}/{mp4.name}", with_cta(item), item["id"], item["kind"], thumb)


def publish(url, caption, item_id, kind, thumb=1000, google=True, gap=60):
    caption = P.add_google(caption) if google else caption
    for _ in range(10):  # raw.githubusercontent push'tan hemen sonra 404 verebilir
        try:
            P.urllib.request.urlopen(P.urllib.request.Request(url, method="HEAD"), timeout=20)
            break
        except P.urllib.error.HTTPError:
            time.sleep(15)
    P.wait_gap(gap)
    for attempt in range(3):
        c = P.call("POST", f"{P.IG_USER}/media", media_type="REELS", video_url=url, caption=caption, thumb_offset=thumb)["id"]
        for _ in range(72):
            r = P.call("GET", c, fields="status_code,status")
            if r["status_code"] in ("FINISHED", "ERROR"):
                break
            time.sleep(5)
        if r["status_code"] == "FINISHED":
            P.call("POST", f"{P.IG_USER}/media_publish", creation_id=c)
            print("yayınlandı", item_id, kind)
            try:
                mark_sent(key(strip_cta(caption)))
            except Exception as e:  # noqa: BLE001  kayıt hatası yayını düşürmesin
                print("sent kaydı hatası:", e)
            try:
                replies.run()
            except (Exception, SystemExit) as e:  # yorum cevabı yayını asla düşürmesin
                print("yorum cevabı hatası:", e)
            return
        print("tekrar", item_id, r.get("status"))
        time.sleep(90)
    sys.exit(f"{item_id} yayınlanamadı")


def arg(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


if __name__ == "__main__":
    # GitHub saatlik cron'u güvenilmez (çoğu tetik düşüyor); bir çalışma aralıklı birkaç reels atar.
    count, gap = arg("--count", 1), arg("--gap", 0)
    # 12-01 deneme, 12-03 kullanıcı kararı kalıcı: günde ~20 reels (07-02 penceresi 19 sa / 20 ≈ 57 dk döngü).
    # Takılanları kullanıcı elle arşivliyor; takılma yüzünden sayı azaltılmaz.
    if gap > 3300:
        gap = 3300
    for i in range(count):
        if i:
            time.sleep(gap)
        tsi = time.gmtime(time.time() + 3 * 3600)
        if 2 <= tsi.tm_hour < 7:  # TSİ gece: yayın yok
            print("gece, tur bitti")
            break
        sent_now = sent_ids()
        sp = special_today(sent_now)
        if (tsi.tm_hour == 19 and promo_today(sent_now)) or (sp and tsi.tm_hour == sp["hour"] - 1):
            wait = 3600 - tsi.tm_min * 60 - tsi.tm_sec + 5  # tanıtım/özel reels tam saatinde çıksın (wait_gap 60 dk)
            print(f"tanıtım/özel için tam saat bekleniyor ({wait // 60} dk)")
            time.sleep(wait)
        if tsi.tm_wday == 4 and 7 <= tsi.tm_hour < 13:  # Cuma sabahı cuma.py'nin (11-22 kullanıcı: 07:30-12:30 saat başı)
            print("cuma penceresi, atlandı")
            continue
        main()
