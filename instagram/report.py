"""Günlük Instagram erişim raporu (12-23 kullanıcı: takılan/artan/azalan erişimi her gün izle, öğren, öner).

GitHub Actions (instagram-report.yml) her gece çalıştırır; IG_TOKEN ister. Çıktılar `ig-report` dalına yazılır
(dalda önceki dosyalar korunur, ör. bulut ajanının learnings.md'si):
  media.csv            tüm reels: zaman, tür, tahmini arka plan, süre aralığı, izlenme/erişim/izleme süresi/paylaşım...
  daily.csv            hesap günlük: erişim, profil görüntüleme, link dokunuşu, yeni takip, takipçi
  report-<gün>.md      o günün özeti: dünün reels'leri, takılanlar, 7 gün kıyası, saat/tür/zemin kırılımı
Takılan: 24 saati geçmiş ve izlenme < 400 (11-22 analizindeki eşik).

    IG_TOKEN=... python3 instagram/report.py [--dry]
"""
import csv
import io
import json
import os
import re
import statistics as st
import subprocess
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOKEN = os.environ.get("IG_TOKEN") or (Path.home() / ".instagram" / "hakyol.token").read_text().strip()
USER = "17841441445490981"
API = "https://graph.facebook.com/v23.0"
TSI = timezone(timedelta(hours=3))
STUCK = 400
NOW = datetime.now(TSI)

sys.path.insert(0, str(HERE))
import bulk  # noqa: E402  (key/strip_cta: açıklamadan sıradaki öğeyi bulmak için)
import sky  # noqa: E402


def get(path, **p):
    p["access_token"] = TOKEN
    url = path if path.startswith("http") else f"{API}/{path}?{urllib.parse.urlencode(p)}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def all_reels():
    out, url = [], None
    page = get(f"{USER}/media", fields="id,timestamp,media_product_type,caption,permalink", limit=100)
    while True:
        out += [m for m in page["data"] if m.get("media_product_type") == "REELS"]
        url = page.get("paging", {}).get("next")
        if not url:
            return out
        page = get(url)


METRICS = "views,reach,ig_reels_avg_watch_time,shares,saved,likes,comments"


def insights(m):
    try:
        return {i["name"]: i["values"][0]["value"] for i in get(f"{m['id']}/insights", metric=METRICS)["data"]}
    except Exception:  # noqa: BLE001  (eski/silinmiş medya)
        return {}


def bg_name(item_id, pool=None, when=None):
    return sky.pick(item_id, pool, when)


def bg_cat(name):
    return ("gokyuzu" if name.startswith("bg") else name.split("-")[0] if "-" in name else "mixkit-su") if name else ""


def classify(caption, by_key, when=None):
    cap = caption or ""
    if "hediyeli kampanya" in cap:  # 12-25 Ramazan kampanyası ön duyurusu (22:00)
        return "hediye", "", ""
    if cap.startswith("Bu duayı sevdiğine gönder."):  # 12-30 kullanıcı: 3 gün günde 2 ek dua reels (extra.json)
        return "sevdigine", "", ""
    if "yoruma İNDİR yazın" in cap:
        return "tanitim", "", ""
    if "Cumanız" in cap or "Hayırlı Cumalar" in cap:
        return "cuma", "", ""
    item = by_key.get(bulk.key(bulk.strip_cta(cap.strip())))
    if not item:
        return "diger", "", ""
    kind = "tekrar" if item.get("slot") == "tekrar" or cap.startswith("Bir kez daha") else item["kind"]
    bg = bg_name(item["id"], item.get("bg") if item["kind"] == "single" else None, when)
    return kind, bg, bg_cat(bg)


def account_day(d):
    s = int(datetime(d.year, d.month, d.day, tzinfo=TSI).timestamp())
    row = {"gun": str(d)}
    for m in ("reach", "profile_views", "website_clicks", "follows_and_unfollows"):
        extra = {"breakdown": "follow_type"} if m == "follows_and_unfollows" else {}
        try:
            tv = get(f"{USER}/insights", metric=m, period="day", metric_type="total_value", since=s, until=s + 86400,
                     **extra)["data"][0]["total_value"]
        except Exception:  # noqa: BLE001
            continue
        if m == "follows_and_unfollows":
            for b in tv.get("breakdowns", []):
                for x in b.get("results", []):
                    row["takip" if x["dimension_values"] == ["FOLLOWER"] else "birakan"] = x["value"]
        else:
            row[m] = tv.get("value", 0)
    return row


def med(xs):
    return int(st.median(xs)) if xs else 0


def table(rows, field, min_n=3):
    g = defaultdict(list)
    for r in rows:
        g["?" if r[field] in ("", None) else r[field]].append(r["views"])
    lines = [f"| {k} | {len(v)} | {med(v)} | {round(100 * sum(x < STUCK for x in v) / len(v))}% |"
             for k, v in sorted(g.items(), key=lambda kv: -med(kv[1])) if len(v) >= min_n]
    return [f"| {field} | adet | medyan izlenme | takılan |", "|---|---|---|---|", *lines]


def reach_line(reach):
    """12-26: 12-25 erişim 16.8k -> 6.8k (kuyruk kesintisi) raporda vardı ama uyarı değildi. Dünkü erişim, ig-report
    daily.csv'deki önceki 7 günün medyanının %70'inin altındaysa UYARI."""
    try:
        git("fetch", "-q", "origin", "ig-report")
        old = git("show", "FETCH_HEAD:daily.csv").splitlines()[1:]
        prev = [int(r.split(",")[1]) for r in old if r.split(",")[1].isdigit()][-7:]
    except Exception:  # noqa: BLE001
        prev = []
    if not isinstance(reach, int) or not prev:
        return f"ERİŞİM: dün {reach}"
    base = med(prev)
    warn = "UYARI: " if reach < 0.7 * base else ""
    return f"{warn}ERİŞİM: dün {reach}, önceki 7 gün medyanı {base} (%{round(100 * reach / base)})."


def version_line():
    """12-30: iOS 2.1.1 12-13'te yayına girdi, Android 2.1 hiç gönderilmedi; 17 gün fark edilmedi (kullanıcı Android
    telefondan gördü). İki mağazanın canlı sürümü her raporda; farklıysa UYARI."""
    def fetch(url):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    try:
        ios = json.loads(fetch("https://itunes.apple.com/lookup?id=6794740149&country=tr"))["results"][0]["version"]
    except Exception:  # noqa: BLE001
        ios = "?"
    try:
        m = re.search(r'\[\[\["(\d+\.\d+(?:\.\d+)?)"\]\]',
                      fetch("https://play.google.com/store/apps/details?id=com.bahadir.hakyol&hl=tr&gl=TR"))
        play = m.group(1) if m else "?"
    except Exception:  # noqa: BLE001
        play = "?"
    warn = "UYARI: " if ios != play else ""
    return f"{warn}SÜRÜM: App Store {ios}, Play {play}."


def queue_line(queue, yday_count):
    """12-26: kuyruk 12-25 13:33'te sessizce tükendi, ~1 gün reels çıkmadı. Kalan normal akış öğesi ve dünkü sayı
    her raporun başında; eşik altıysa UYARI (bulut rutini e-postada en üste taşır)."""
    try:
        keys = bulk.sent_ids() | bulk.published()[0]
    except Exception as e:  # noqa: BLE001
        return f"KUYRUK: okunamadı ({e})"
    fresh = [q for q in queue if q["kind"] != "pack" and bulk.key(q["caption"]) not in keys and q.get("eski") not in keys
             and q.get("slot") not in ("sabah", "test", "gonder", "kandil", "tekrar")]
    days = len(fresh) / 19
    warn = "UYARI: " if days < 4 or yday_count < 15 else ""
    return f"{warn}KUYRUK: normal akışta {len(fresh)} taze öğe kaldı (~{days:.1f} gün); dün {yday_count} reels."


def main():
    queue = json.loads((HERE / "queue.json").read_text())
    by_key = {bulk.key(i["caption"]): i for i in queue}
    by_key.update({i["eski"]: i for i in queue if i.get("eski") and i["eski"] not in by_key})  # 12-29 eski meal
    reels = all_reels()
    with ThreadPoolExecutor(8) as ex:
        ins = list(ex.map(insights, reels))
    rows = []
    for m, v in sorted(zip(reels, ins), key=lambda mv: mv[0]["timestamp"]):
        t = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(TSI)
        kind, bg, cat = classify(m.get("caption"), by_key, t.strftime("%Y-%m-%d %H:%M"))
        first = next((p for p in bulk.strip_cta((m.get("caption") or "").strip()).split("\n\n") if p.strip()), "")[:70].replace("\n", " ")
        rows.append({"id": m["id"], "zaman": t.strftime("%Y-%m-%d %H:%M"), "gun": str(t.date()), "saat": t.hour,
                     "haftagunu": t.weekday(), "yas_saat": int((NOW - t).total_seconds() // 3600), "tur": kind,
                     "zemin": bg, "zemin_kat": cat, "views": v.get("views", 0), "reach": v.get("reach", 0),
                     "izleme_ms": v.get("ig_reels_avg_watch_time", 0), "shares": v.get("shares", 0),
                     "saved": v.get("saved", 0), "likes": v.get("likes", 0), "comments": v.get("comments", 0),
                     "ilk_satir": first, "link": m.get("permalink", "")})
    prev = None
    for r in rows:
        t = datetime.strptime(r["zaman"], "%Y-%m-%d %H:%M")
        r["onceki_dk"] = int((t - prev).total_seconds() // 60) if prev else ""
        prev = t
    mature = [r for r in rows if r["yas_saat"] >= 24]
    yday = (NOW - timedelta(days=1)).date()
    yrows = [r for r in rows if r["gun"] == str(yday)]
    w1 = [r["views"] for r in mature if NOW.date() - timedelta(days=8) <= datetime.strptime(r["gun"], "%Y-%m-%d").date() < NOW.date() - timedelta(days=1)]
    w0 = [r["views"] for r in mature if NOW.date() - timedelta(days=15) <= datetime.strptime(r["gun"], "%Y-%m-%d").date() < NOW.date() - timedelta(days=8)]
    recent = [r for r in mature if datetime.strptime(r["gun"], "%Y-%m-%d").date() >= NOW.date() - timedelta(days=14)]

    acct = [account_day(NOW.date() - timedelta(days=i)) for i in (1, 2)]
    followers = get(USER, fields="followers_count").get("followers_count")
    acct[0]["takipci"] = followers

    md = [f"# Instagram raporu {NOW.date()} (veri {NOW:%H:%M} TSİ)", "",
          f"Takipçi {followers}. Dün ({yday}): hesap erişimi {acct[0].get('reach', '?')}, profil {acct[0].get('profile_views', '?')}, "
          f"link {acct[0].get('website_clicks', '?')}, yeni takip {acct[0].get('takip', '?')}, bırakan {acct[0].get('birakan', '?')} "
          f"(önceki gün erişim {acct[1].get('reach', '?')}, takip {acct[1].get('takip', '?')}).", "",
          f"Reels medyan izlenme (24 sa+): son 7 gün {med(w1)} (n={len(w1)}), önceki 7 gün {med(w0)} (n={len(w0)}).", "",
          queue_line(queue, len(yrows)), "",
          reach_line(acct[0].get("reach")), "",
          version_line(), "",
          f"## Dün yayınlanan {len(yrows)} reels (izlenme henüz olgunlaşmadı, ~{max([r['yas_saat'] for r in yrows] or [0])} sa)", "",
          "| saat | tür | zemin | izlenme | erişim | izleme sn | paylaşım | önceki reels dk | ilk satır |", "|---|---|---|---|---|---|---|---|---|"]
    md += [f"| {r['zaman'][11:]} | {r['tur']} | {r['zemin']} | {r['views']} | {r['reach']} | {r['izleme_ms'] / 1000:.1f} | "
           f"{r['shares']} | {r['onceki_dk']} | {r['ilk_satir'][:50]} |" for r in yrows]
    stuck = [r for r in mature if r["views"] < STUCK and r["yas_saat"] < 24 * 4]
    md += ["", f"## Takılan (24 sa+, < {STUCK} izlenme, son 3 gün): {len(stuck)}", ""]
    md += [f"- {r['zaman']} {r['tur']} {r['zemin']} {r['views']} izlenme, önceki reels {r['onceki_dk']} dk önce — {r['link']}" for r in stuck]
    md += ["", "## Son 14 gün kırılımı (24 sa+)", ""]
    for f in ("saat", "tur", "zemin_kat", "zemin"):
        md += table(recent, f, 2 if f != "zemin" else 3) + [""]
    gaps = defaultdict(list)
    for r in recent:
        if r["onceki_dk"] != "":
            gaps["<40" if r["onceki_dk"] < 40 else "40-59" if r["onceki_dk"] < 60 else "60-89" if r["onceki_dk"] < 90 else "90+"].append(r["views"])
    md += ["| önceki reels arası | adet | medyan | takılan |", "|---|---|---|---|"]
    md += [f"| {k} | {len(v)} | {med(v)} | {round(100 * sum(x < STUCK for x in v) / len(v))}% |" for k, v in sorted(gaps.items())]
    top = sorted(recent, key=lambda r: -r["views"])[:5]
    md += ["", "## Son 14 günün en iyi 5'i", ""] + [f"- {r['views']} {r['zaman']} {r['tur']} {r['zemin']} — {r['ilk_satir'][:60]}" for r in top]
    return rows, acct, "\n".join(md) + "\n"


def to_csv(rows, fields):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def git(*a, inp=None):
    return subprocess.run(["git", *a], cwd=ROOT, input=inp, capture_output=True, text=True, check=True).stdout.strip()


def save(files):
    """ig-report dalına yazar; dalda olup burada verilmeyen dosyalar (learnings.md vb.) korunur."""
    old = {}
    if subprocess.run(["git", "fetch", "-q", "origin", "ig-report"], cwd=ROOT).returncode == 0:
        for line in git("ls-tree", "FETCH_HEAD").splitlines():
            meta, name = line.split("\t", 1)
            old[name] = meta
        parent = ["-p", git("rev-parse", "FETCH_HEAD")]
        if "daily.csv" in old and "daily.csv" in files:  # günlük satırlar birikir
            prev = {r["gun"]: r for r in csv.DictReader(io.StringIO(git("show", "FETCH_HEAD:daily.csv")))}
            new = {r["gun"]: r for r in csv.DictReader(io.StringIO(files["daily.csv"]))}
            prev.update({k: v for k, v in new.items() if k not in prev or v.get("takipci") or len(v) >= len(prev[k])})
            files["daily.csv"] = to_csv(sorted(prev.values(), key=lambda r: r["gun"]), DAILY)
    else:
        parent = []
    for name, text in files.items():
        old[name] = f"100644 blob {git('hash-object', '-w', '--stdin', inp=text)}"
    tree = git("mktree", inp="".join(f"{meta}\t{name}\n" for name, meta in old.items()))
    commit = git("commit-tree", tree, *parent, "-m", f"rapor {NOW.date()}")
    git("push", "-q", "origin", f"{commit}:refs/heads/ig-report")


FIELDS = ["id", "zaman", "gun", "saat", "haftagunu", "yas_saat", "tur", "zemin", "zemin_kat", "onceki_dk", "views", "reach",
          "izleme_ms", "shares", "saved", "likes", "comments", "ilk_satir", "link"]
DAILY = ["gun", "reach", "profile_views", "website_clicks", "takip", "birakan", "takipci"]

if __name__ == "__main__":
    rows, acct, md = main()
    if "--dry" in sys.argv:
        print(md)
        sys.exit()
    save({"media.csv": to_csv(rows, FIELDS), "daily.csv": to_csv(acct, DAILY), f"report-{NOW.date()}.md": md})
    print("ig-report dalına yazıldı", len(rows), "reels")
