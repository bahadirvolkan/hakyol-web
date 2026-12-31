"""ig/<tarih>.mp4 + .txt'yi (reels, ızgarada da) ya da ig/<tarih>-s<N>.mp4'ü (hikâye) @hakyol.app'te yayınlar.

    IG_TOKEN=... python3 instagram/publish.py [YYYY-AA-GG] [--story N]

Görsel URL'si raw.githubusercontent'teki ig-daily dalı (repo herkese açık); workflow dosyayı
yayından önce oraya iter.
Token: Meta "Hakyol Paylaşım" uygulaması (1147129041141985), Unified login sistem kullanıcısı
token'ı, süresiz. Yerelde ~/.instagram/hakyol.token, Actions'ta IG_TOKEN secret.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# 12-15 kullanıcı onayı: marka araması yaratmak için her reels açıklamasının 2. paragrafı Google çağrısı
# (Search Console'da "hakyol" aramasından hiç gösterim yok). Yalnız yayın anında eklenir; strip_google geri soyar,
# böylece tekrar denetimleri (bulk.published, cuma, extra, kandil) eski açıklamalarla aynı kalır.
GOOGLE_CTA = "Ramazan imsakiyesi ve namaz vakitleri için Google'da \u00abhakyol\u00bb diye aratın."


def add_google(caption):
    caption = caption.strip()
    if GOOGLE_CTA in caption:
        return caption
    first, sep, rest = caption.partition("\n\n")
    return f"{first}\n\n{GOOGLE_CTA}" + (f"\n\n{rest}" if sep else "")


def strip_google(caption):
    return caption.replace(f"\n\n{GOOGLE_CTA}", "", 1)

ROOT = Path(__file__).resolve().parent.parent
IG_USER = "17841441445490981"
API = "https://graph.facebook.com/v23.0"
RAW = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/ig-daily"


def token():
    t = os.environ.get("IG_TOKEN")
    return t or (Path.home() / ".instagram/hakyol.token").read_text().strip()


def call(method, path, **params):
    params["access_token"] = token()
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    req = urllib.request.Request(url, data=data) if method == "POST" else urllib.request.Request(f"{url}?{data.decode()}")
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path}: HTTP {e.code} {e.read().decode()[:400]}")


DUA_PREFIX = "Bu duayı sevdiğine gönder."


def wait_gap(minutes=60):
    """11-22 analizi: 40 dk'dan sık atılan reels'in %26'sı dağıtım almadı (Cuma 30 dk'lık seri: 5'in 4'ü).
    Son reels'ten bu yana en az `minutes` dk geçmesini bekler (hikâyeler sayılmaz)."""
    last = call("GET", f"{IG_USER}/media", fields="timestamp,caption", limit=1).get("data", [])
    if not last or minutes <= 0:
        return
    if (last[0].get("caption") or "").startswith(DUA_PREFIX):  # 12-31 kullanıcı (seçenek 2): dua denemesi zinciri kaydırmasın
        return
    ago = datetime.now(timezone.utc) - datetime.strptime(last[0]["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
    wait = timedelta(minutes=minutes) - ago
    if wait.total_seconds() > 0:
        print(f"son reels {int(ago.total_seconds() // 60)} dk önce, {int(wait.total_seconds() // 60)} dk bekleniyor")
        time.sleep(wait.total_seconds())


def main():
    tr_today = datetime.now(timezone(timedelta(hours=3))).date()
    args = [a for a in sys.argv[1:] if re.fullmatch(r"\d{4}-\d\d-\d\d", a)]
    d = date.fromisoformat(args[0]) if args else tr_today
    story = "--story" in sys.argv
    name = f"{d}-s{sys.argv[sys.argv.index('--story') + 1]}" if story else f"{d}"

    # Workflow yeniden çalıştırılırsa aynı içeriği iki kez paylaşma.
    if story:
        params = {"media_type": "STORIES"}
        now = datetime.now(timezone.utc)
        live = call("GET", f"{IG_USER}/stories", fields="timestamp").get("data", [])
        if any(now - datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") < timedelta(minutes=90) for m in live):
            print(f"{name}: son 90 dakikada hikâye var, atlandı")
            return
    else:
        params = {"media_type": "REELS", "caption": add_google((ROOT / "ig" / f"{name}.txt").read_text())}
        recent = call("GET", f"{IG_USER}/media", fields="caption", limit=50).get("data", [])
        if any((m.get("caption") or "").strip() == params["caption"] for m in recent):
            print(f"{name} zaten paylaşılmış, atlandı")
            return

    url = f"{RAW}/{name}.mp4"
    # Hediye kampanyası: her gün 1. hikâye kampanya videosu (ig-campaign dalı). 11-20..25 seccade; 12-02..17 Üç Aylar
    # (1 gram altın, kura yok; 12-01 kullanıcı onayı).
    if story and sys.argv[sys.argv.index("--story") + 1] == "1" and date(2026, 12, 2) <= d <= date(2026, 12, 17):
        url = "https://raw.githubusercontent.com/bahadirvolkan/hakyol-web/ig-campaign/ucaylar.mp4"
    for _ in range(10):  # raw.githubusercontent push'tan hemen sonra 404 verebilir
        try:
            urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20)
            break
        except urllib.error.HTTPError:
            time.sleep(15)

    container = call("POST", f"{IG_USER}/media", video_url=url, **params)["id"]
    for _ in range(72):  # video işleme dakikalar sürebilir
        status = call("GET", container, fields="status_code")["status_code"]
        if status == "FINISHED":
            break
        if status == "ERROR":
            sys.exit(f"medya işlenemedi: {call('GET', container, fields='status')}")
        time.sleep(5)
    media = call("POST", f"{IG_USER}/media_publish", creation_id=container)["id"]
    print(f"yayınlandı: {name} {'' if story else call('GET', media, fields='permalink')['permalink']}")


if __name__ == "__main__":
    main()
