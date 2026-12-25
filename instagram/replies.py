"""Kendi gönderilerimizdeki kısa, olumlu yorumlara kısa cevap (Âmin, Allah razı olsun).

    IG_TOKEN=... python3 instagram/replies.py [--dry]

Yalnız kalıba uyan kısa yorumlar (âmin, elhamdülillah, maşallah, sübhanallah, Allahu ekber,
sadakallah, Allah razı olsun, yalnız kalp/el) cevaplanır. Soru, tartışma, uzun yorum cevapsız
kalır. Bir yoruma ancak bir kez cevap verilir (cevap altında hakyol.app varsa atlanır).
Cevaplarda emoji yok. bulk.py her yayından sonra çağırır.

Şehir isteği (11-15): açıklamada "yoruma şehrinizi ya da ilçenizi yazın" çağrısı var. Yorum yalnız bir il/ilçe
adıysa ("Konya", "Of Trabzon", "Selçuklu lütfen") yorumcuya özel mesajla (private reply, yorum başına
bir kez, 7 gün içinde) o sayfanın linki gider, yoruma da kısa açık cevap yazılır (tekrar göndermeyi önler).
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import publish as P

ME = "hakyol.app"
MAX_PER_RUN = 15
# Hediye kampanyası (11-19..25): bu gönderideki her dua yorumuna "Âmin" (11-20 kullanıcı onayı). Gönderi
# sabitli ama son 25 gönderinin dışına düşer, ayrıca taranır. Yalnız etiket ya da soru olan yorum cevapsız.
CAMPAIGN = "18353685235248704"  # 12-01 Üç Aylar Hediyesi (eski: 18040455986900331, 11-19..25)
CAMPAIGN_REPLY = "Âmin. Allah kabul etsin."
MENTION = re.compile(r"@[\w.]+")


# 11-20 kullanıcı: öne çıkarılan gönderide yorum sabitlenemiyor; her 10 katılımcı yorumunda katılım notu yeniden yazılır.
NOTE_PREFIX = "Katılım notu:"
NOTE = ("Katılım notu: Yoruma duanızı yazın ve 3 sevdiğinizi etiketleyin. Çekiliş değildir, kura yoktur; "
        "17 Aralık 23.59'da en çok kalp alan dua kazanır. Kısa ya da kopyalanmış dualar değerlendirilmez. "
        "Gelen dualardan bazılarını isimsiz olarak hikâyemizde paylaşıyoruz.")


def campaign_note(comments, dry=False):
    users = sum(1 for c in comments if c.get("username") != ME)
    notes = sum(1 for c in comments if c.get("username") == ME and (c.get("text") or "").startswith(NOTE_PREFIX))
    if notes < 1 + users // 10:
        print("kampanya katılım notu", users, "yorum,", notes, "not")
        if not dry:
            P.call("POST", f"{CAMPAIGN}/comments", message=NOTE)


def campaign_answer(text):
    rest = MENTION.sub(" ", text)
    if "?" in rest or len(re.findall(r"[^\W\d_]{2,}", rest)) < 2:
        return None
    return CAMPAIGN_REPLY

# (desen, cevap) — ilk eşleşen kazanır; desenler aksansız küçük harf metne uygulanır.
RULES = [
    (r"\ba+m+i+y*n+\b|\bamen\b", "Âmin. Allah razı olsun."),
    (r"elhamd", "Elhamdülillah. Allah razı olsun."),
    (r"masa+l+ah", "Maşallah. Allah razı olsun."),
    (r"allah razi", "Cümlemizden razı olsun."),
    (r"s[uü]b?h?ana?l+ah|allah[u -]*ekber|allahuekber|sadakallah", "Allah razı olsun, hayırlı günler."),
]
ONLY_HEARTS = re.compile(r"^[\s❤️\U0001F49A-\U0001F49F\U0001F90D\U0001F90E\U0001F932\U0001F64F\U0001F33A\U0001F339\U0001F3FB-\U0001F3FF\u200d♥]+$")


SITE = "https://hakyol.app/namaz-vakitleri"
UTM = "utm_source=instagram&utm_medium=dm&utm_campaign=sehir"
# Yorumda il/ilçe adının yanında kalabilecek dolgu sözcükler; başka sözcük varsa şehir isteği sayılmaz.
FILLER = set("""namaz namazi vakti vakitleri vakitler vakit ezan saatleri saati il ili ilce ilcesi ilcem ilim merkez merkezi
sehir sehrim sehri memleket lutfen lutfen rica ederim selam selamun aleykum aleykumselam esselamu aleykum
hocam abi abla kardesim sevgiler tesekkurler sagol icin bana gonderir misiniz atar misiniz da de ve""".split())
# Tek başına günlük sözcük olan ilçe adları: ancak il adıyla birlikte yazılırsa eşleşir ("Of Trabzon").
COMMON = {"of", "pazar", "kale", "saray", "merkez", "bayat", "sur", "kemer", "yenice", "ulubey", "gonen"}


def norm(text):
    t = text.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def answer(text):
    if "?" in text or len(text) > 60:
        return None
    if ONLY_HEARTS.match(text):
        return "Allah razı olsun."
    n = norm(text)
    for pat, reply in RULES:
        if re.search(pat, n):
            return reply
    return None


def _places():
    il, ilce = {}, {}
    for p in json.loads((Path(__file__).resolve().parent / "places.json").read_text()):
        il[norm(p["name"])] = (p["name"], p["slug"])
        for x in p["ilceler"]:
            ilce.setdefault(norm(x["name"]), []).append((x["name"], p["slug"], x["slug"], p["name"]))
    return il, ilce


IL, ILCE = _places()


def place_for(text):
    """Yorum yalnız il/ilçe adıysa (ad, url); değilse None."""
    if len(text) > 50:
        return None
    words = re.sub(r"[^a-z0-9 ]+", " ", norm(text)).split()
    if not words or len(words) > 6:
        return None
    used, il_hit, ilce_hits = set(), None, []
    for n in (3, 2, 1):  # çok sözcüklü adlar önce ("Mustafakemalpaşa" tek, "Bozcaada" tek; "Afyon karahisar" gibi)
        for i in range(len(words) - n + 1):
            if any(j in used for j in range(i, i + n)):
                continue
            w = " ".join(words[i:i + n])
            if w in IL and not il_hit:
                il_hit = IL[w]
                used |= set(range(i, i + n))
            elif w in ILCE:
                ilce_hits.append(w)
                used |= set(range(i, i + n))
    if any(w not in FILLER for j, w in enumerate(words) if j not in used):
        return None
    cands = [c for w in ilce_hits for c in ILCE[w] if not il_hit or c[1] == il_hit[1]]
    cands = [c for c in cands if il_hit or (norm(c[0]) not in COMMON)]
    if len(cands) == 1:
        name, il_slug, slug, il_name = cands[0]
        return f"{name} ({il_name})", f"{SITE}/{il_slug}/{slug}/?{UTM}"
    if il_hit:
        return il_hit[0], f"{SITE}/{il_hit[1]}/?{UTM}"
    return None


# 12-23: tanıtım reels'i "yoruma İNDİR yazın". Bağlantı hakyol.app/indir?k=<kod> (tık + mağaza kampanyası sayılır,
# marketing/scripts/ig_attrib.py). Kod medya başına; listede yoksa genel "ig_dm".
INDIR_WORDS = {"indir", "indirme", "link", "linki", "linkini", "indirme linki", "uygulama", "uygulamayi", "indir lutfen"}
PROMO = {}  # medya id -> kod (elle); yoksa tanıtım açıklamalı reels "ig_tanitim_<aagg>", diğerleri "ig_dm"
PROMO_MARK = "yoruma İNDİR yazın"


def promo_kod(m):
    if m["id"] in PROMO:
        return PROMO[m["id"]]
    day = m.get("timestamp", "")[5:10].replace("-", "")
    if "hediyeli kampanya" in (m.get("caption") or ""):  # 12-25 Ramazan kampanyası ön duyurusu
        return "ig_hediye_" + day
    if PROMO_MARK in (m.get("caption") or ""):
        return "ig_tanitim_" + day
    return "ig_dm"


def wants_link(text):
    return re.sub(r"[^a-z ]", "", norm(text)).strip() in INDIR_WORDS


def send_link(c, kod):
    text = (f"Hakyol'u ücretsiz indirin: https://hakyol.app/indir?k={kod}\n\n"
            "Vakit girince ezan sesiyle haber verir; üyelik yok. Hayırlı ibadetler.")
    P.call("POST", f"{P.IG_USER}/messages", recipient=json.dumps({"comment_id": c["id"]}), message=json.dumps({"text": text}))
    P.call("POST", f"{c['id']}/replies", message="İndirme linkini mesaj kutunuza gönderdik. Hayırlı ibadetler.")


def send_city(c, place):
    name, url = place
    text = (f"{name} namaz vakitleri: {url}\n\n"
            "Sayfayı telefonunuzun ana ekranına eklerseniz vakitler her gün tek dokunuşla açılır. Hayırlı ibadetler.")
    P.call("POST", f"{P.IG_USER}/messages", recipient=json.dumps({"comment_id": c["id"]}), message=json.dumps({"text": text}))
    P.call("POST", f"{c['id']}/replies", message=f"{name.split(' (')[0]} vakitlerini mesaj kutunuza gönderdik. Hayırlı ibadetler.")


def run(dry=False, media_limit=25):
    done = 0
    media = P.call("GET", f"{P.IG_USER}/media", fields="id,comments_count,caption,timestamp", limit=media_limit)["data"]
    if not any(m["id"] == CAMPAIGN for m in media):
        media.append({"id": CAMPAIGN, "comments_count": 1})
    for m in media:
        if not m.get("comments_count"):
            continue
        comments = P.call("GET", f"{m['id']}/comments", fields="id,text,username,replies{username}", limit=100)["data"]
        if m["id"] == CAMPAIGN:
            try:
                campaign_note(comments, dry)
            except SystemExit as e:
                print("katılım notu hatası:", e)
        for c in comments:
            if c.get("username") == ME or any(r.get("username") == ME for r in c.get("replies", {}).get("data", [])):
                continue
            if m["id"] == CAMPAIGN:
                reply = campaign_answer(c.get("text") or "")
                if reply:
                    print("kampanya", repr(c["text"][:40]), "->", reply)
                    if not dry:
                        P.call("POST", f"{c['id']}/replies", message=reply)
                    done += 1
                    if done >= MAX_PER_RUN:
                        return done
                continue
            if wants_link(c.get("text") or ""):
                kod = promo_kod(m)
                print("link", repr(c["text"][:40]), "->", kod)
                if not dry:
                    try:
                        send_link(c, kod)
                    except SystemExit as e:
                        print("link mesajı hatası:", e)
                        continue
                done += 1
                if done >= MAX_PER_RUN:
                    return done
                continue
            place = place_for(c.get("text") or "")
            if place:
                print("şehir", repr(c["text"][:40]), "->", place[1])
                if not dry:
                    try:
                        send_city(c, place)
                    except SystemExit as e:  # mesaj izni yoksa/7 gün geçtiyse yayını düşürmesin
                        print("şehir mesajı hatası:", e)
                        continue
                done += 1
                if done >= MAX_PER_RUN:
                    return done
                continue
            reply = answer(c.get("text") or "")
            if not reply:
                continue
            print("cevap", repr(c["text"][:40]), "->", reply)
            if not dry:
                P.call("POST", f"{c['id']}/replies", message=reply)
            done += 1
            if done >= MAX_PER_RUN:
                return done
    return done


if __name__ == "__main__":
    print(run(dry="--dry" in sys.argv), "yorum cevaplandı")
