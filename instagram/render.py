"""Hakyol Instagram günlük gönderisi: görsel (1080x1350 JPEG) + açıklama.

    python3 instagram/render.py [YYYY-AA-GG]     # varsayılan: bugün (TSİ)
    python3 instagram/render.py --all-verses     # ayet listesindeki her kartı önizle (taşma kontrolü)

    python3 instagram/render.py [YYYY-AA-GG] --story N   # N=0..3, 1080x1920 hikâye

Çıktı: ig/<tarih>.mp4 + .txt (reels), ig/<tarih>-s<N>.mp4 (hikâye); fon müzikli, bkz. places.reel. ig/ commit'lenmez;
workflow görseli tek dosyalık ig-daily dalına itip raw.githubusercontent üzerinden
Instagram'a verir (bkz. instagram/publish.py ve .github/workflows/instagram.yml).

Takvim durumsuz: gönderi türü haftanın gününden, sıradaki ayet/şehir START'tan bu yana
geçen gün sayısından çıkar. Cuma: Cuma mesajı; Salı/Perşembe/Pazar: şehir vakitleri;
Pazartesi/Çarşamba/Cumartesi: günün ayeti.

Ayet metni her zaman Quran.com'dan çekilir (meal 77 = Diyanet İşleri, Arapça Uthmani),
elle yazılmaz: dini içerikte yanlış alıntı riski. Kaynağı belli olmayan hadis kullanılmaz.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import zlib
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "instagram"
OUT = ROOT / "ig"
CACHE = HERE / ".cache"
START = date(2026, 11, 12)
# 11-11/12 toplu paylaşımlar VERSES[0:27]'yi kullandı; 11-14'ten itibaren her gün (Cuma hariç)
# günün ayeti bunlardan sonra devam etsin, ilk haftalarda aynı ayet ızgarada tekrar görünmesin.
AYET_START = date(2026, 11, 14)
VERSE_OFFSET = 27

# Bilinen, tek başına anlamı tam ayetler/ayet grupları. Sıra döner.
VERSES = [
    "94:5-6", "13:28", "2:152", "2:186", "39:53", "2:153", "4:103", "3:173",
    "14:7", "2:45", "29:45", "93:3-5", "2:201", "17:78", "49:10", "3:139", "40:60", "20:14",
    "51:56", "3:8", "33:41-42", "7:23", "103:1-3", "2:238", "21:87", "25:74", "112:1-4", "29:69",
    "11:114", "3:200", "49:13", "14:40-41", "7:55", "18:10", "67:1-2", "94:7-8", "17:80",
]
CUMA_VERSES = ["62:9", "62:10", "33:56", "2:152", "13:28", "39:53"]
# (Diyanet il adı, görünen ad, şehir sayfası yolu)
CITIES = [
    ("İSTANBUL", "İstanbul", "istanbul"), ("ANKARA", "Ankara", "ankara"), ("İZMİR", "İzmir", "izmir"),
    ("BURSA", "Bursa", "bursa"), ("KONYA", "Konya", "konya"), ("ANTALYA", "Antalya", "antalya"),
    ("GAZİANTEP", "Gaziantep", "gaziantep"), ("ŞANLIURFA", "Şanlıurfa", "sanliurfa"), ("KOCAELİ", "Kocaeli", "kocaeli"),
    ("ADANA", "Adana", "adana"), ("MERSİN", "Mersin", "mersin"), ("DİYARBAKIR", "Diyarbakır", "diyarbakir"),
    ("KAYSERİ", "Kayseri", "kayseri"), ("HATAY", "Hatay", "hatay"), ("SAMSUN", "Samsun", "samsun"),
    ("ESKİŞEHİR", "Eskişehir", "eskisehir"), ("ERZURUM", "Erzurum", "erzurum"), ("TRABZON", "Trabzon", "trabzon"),
    ("SAKARYA", "Sakarya", "sakarya"), ("MALATYA", "Malatya", "malatya"), ("DENİZLİ", "Denizli", "denizli"),
    ("MANİSA", "Manisa", "manisa"), ("KAHRAMANMARAŞ", "Kahramanmaraş", "kahramanmaras"), ("VAN", "Van", "van"),
    ("BALIKESİR", "Balıkesir", "balikesir"), ("SİVAS", "Sivas", "sivas"), ("ELAZIĞ", "Elazığ", "elazig"),
    ("TEKİRDAĞ", "Tekirdağ", "tekirdag"), ("MARDİN", "Mardin", "mardin"), ("ORDU", "Ordu", "ordu"),
]

MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
OLD_CTA = "Vakit girince ezan sesiyle haber veren uygulama Hakyol: ücretsiz, üyelik yok. İndirme linki profilde."
# Yorumdan şehir linki (11-15): replies.py il/ilçe adı yazan yorumcuya özel mesajla sayfa linkini gönderir.
CITY_ASK = "Şehrinizin ya da ilçenizin namaz vakitleri için yoruma adını yazın, linki mesajla gönderelim."
CTA = f"{CITY_ASK}\n\n{OLD_CTA}"
# Takibe davet (11-13, kullanıcı hepsini onayladı): kartta kısa satır, açıklamada uzun; içeriğe göre dönüşümlü.
# Hadis atfı her yerde "(Hadis-i Şerif)", derleyen adı değil.
CARD_FOLLOW = [
    "Her gün bir {tur} için takip edin. Allah razı olsun.",
    "Hayırlı bir paylaşıma vesile olun, takip edin.",
    "Günlük ayet ve hadisler için takipte kalın.",
    "Bu {tur}i paylaşın, sevaba ortak olun.",
    "Kaydedin, paylaşın; hayra vesile olun.",
]
CAPTION_FOLLOW = [
    "Her gün bir ayet, bir hadis. Takip edin ki akışınızda hayırlı bir hatırlatma olsun. Allah razı olsun.",
    "Bu hatırlatmayı sevdiklerinize gönderin. \u201cHayra vesile olan, onu yapan gibidir.\u201d (Hadis-i Şerif)",
    "\u201cBiliniz ki, kalpler ancak Allah\u2019ı anmakla huzur bulur.\u201d (Ra'd Suresi 28. ayet, Diyanet İşleri Başkanlığı meali) Günlük ayetler için @hakyol.app'i takip edin.",
]


FOLLOW_LINES_OLD = {c.format(tur=t) for c in CARD_FOLLOW if "takip" in c.lower() for t in ("ayet", "hadis")}


def pick(options, seed):
    return options[zlib.crc32(seed.encode()) % len(options)]


def follow_caption(cap):
    return pick(CAPTION_FOLLOW, cap)
TAGS = {
    "ayet": "#ayet #kuran #kuranıkerim #gününayeti #dua #islam #müslüman #hakyol",
    "cuma": "#hayırlıcumalar #cumamesajları #cuma #ayet #kuran #dua #islam #hakyol",
}


def tr_date(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}, {DAYS[d.weekday()]}"


def get(url):
    # Quran.com varsayılan urllib User-Agent'ına 403 veriyor.
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 hakyol.app"})
    return urllib.request.urlopen(req, timeout=20).read().decode()


def cached(name, url):
    f = CACHE / name
    if not f.exists():
        CACHE.mkdir(exist_ok=True)
        f.write_text(get(url))
    return json.loads(f.read_text())


# 12-29 kullanıcı: meal güncel Diyanet mealiyle birebir aynı olsun, kaynak gösterilebilsin. Türkçe metin artık
# Diyanet İşleri Başkanlığı meali, kuran.diyanet.gov.tr'de görünen haliyle (data/diyanet_meal.json, diyanet_meal.py). Arapça yine Quran.com.
# Eski metin (Quran.com 77 = 1990'a kadarki eski Diyanet meali + "tanrı"->"ilah") yalnız eski=True ile: daha önce
# paylaşılanların içerik anahtarı (bulk.key) onunla üretildi, yeniden paylaşım denetimi için gerekir.
DIYANET = HERE / "data" / "diyanet_meal.json"
_DIYANET = None


def diyanet(key):
    global _DIYANET
    if _DIYANET is None:
        _DIYANET = json.loads(DIYANET.read_text())
    return _DIYANET[key]


def verses(key, eski=False):
    """'94:5-6' -> [(arapça, meal), ...]"""
    sura, rng = key.split(":")
    a, _, b = rng.partition("-")
    out = []
    for n in range(int(a), int(b or a) + 1):
        v = cached(f"{sura}_{n}.json", f"https://api.quran.com/api/v4/verses/by_key/{sura}:{n}?translations=77&fields=text_uthmani")["verse"]
        if eski:
            meal = re.sub(r"<sup.*?</sup>|<[^>]+>", "", v["translations"][0]["text"])
            meal = ilah(html.unescape(meal).strip())
        else:
            meal = diyanet(f"{sura}:{n}")
        out.append((v["text_uthmani"], meal))
    return out


def tirnak(meal):
    """Meal tırnak içinde; metin kendi tırnağını içeriyorsa (Tâhâ 14 “Şüphe yok ki...”, Mülk 23 De ki: “...”) iç içe
    tırnak olmasın, metin olduğu gibi kalır."""
    if "\u201c" in meal or '"' in meal:  # metnin kendi tırnağı var (De ki: "..."): Diyanet noktalaması bozulmasın, dış tırnak yok
        return meal
    return f"\u201c{meal}\u201d"


# Quran.com'daki Diyanet meali bazı ayetlerde "tanrı" der (ör. Tâhâ 14); güncel Diyanet meali
# ve takipçiler "ilah" bekliyor (11-13 şikâyet, 11-25 kullanıcı kararı). Diyanet mealinde (77) geçen
# 28 çekimin tamamı elle eşlendi (ünlü/ünsüz uyumu: tanrıya → ilaha, Tanrı'dır → İlah'tır).
# Uygulamadaki hakyol/src/utils/trDeityTerm.js ile aynı tablo. Tabloda olmayan bir çekim çıkarsa
# yanlış metin yayınlamamak için hata verilir.
ILAH_FORMLARI = {
    "tanrı": "ilah", "tanrılar": "ilahlar", "tanrınız": "ilahınız", "tanrıları": "ilahları",
    "tanrısı": "ilahı", "tanrı'dır": "ilah'tır", "tanrılarımız": "ilahlarımız", "tanrıya": "ilaha",
    "tanrılarınıza": "ilahlarınıza", "tanrıdır": "ilahtır", "tanrıçalara": "ilahelere",
    "tanrınızın": "ilahınızın", "tanrılarımızı": "ilahlarımızı", "tanrının": "ilahın",
    "tanrılarınızı": "ilahlarınızı", "tanrılarına": "ilahlarına", "tanrısını": "ilahını",
    "tanrına": "ilahına", "tanrılarını": "ilahlarını", "tanrı'dan": "ilah'tan",
    "tanrılarımdan": "ilahlarımdan", "tanrısıdır": "ilahıdır", "tanrıyım": "ilahım",
    "tanrılarımıza": "ilahlarımıza", "tanrımız": "ilahımız", "tanrıların": "ilahların",
    "tanrılara": "ilahlara", "tanrılarımızdan": "ilahlarımızdan",
}


def ilah(text):
    def sub(m):
        word = m.group(0)
        key = word.replace("I", "ı").replace("İ", "i").lower()
        if key not in ILAH_FORMLARI:
            raise ValueError(f"'{word}' için ilah karşılığı tanımlı değil")
        repl = ILAH_FORMLARI[key]
        return ("İ" + repl[1:]) if word[0] == "T" else repl
    return re.sub(r"[A-Za-zÇĞİÖŞÜçğıöşüâîû']*[Tt]anr[ıi][A-Za-zÇĞİÖŞÜçğıöşüâîû']*", sub, text)


def sura_name(sura):
    return cached("chapters_tr.json", "https://api.quran.com/api/v4/chapters?language=tr")["chapters"][int(sura) - 1]["translated_name"]["name"]


def font(name, file, weight=""):
    return f"@font-face{{font-family:'{name}';{weight}src:url(file://{file})}}"


CSS = (
    font("Playfair Display", ROOT / "fonts/playfair-display-latin-ext-wght-normal.woff2", "font-weight:400 900;")
    + font("Playfair Display", ROOT / "fonts/playfair-display-latin-wght-normal.woff2", "font-weight:400 900;unicode-range:U+0000-00FF;")
    + font("Manrope", ROOT / "fonts/manrope-latin-ext-wght-normal.woff2", "font-weight:200 800;")
    + font("Manrope", ROOT / "fonts/manrope-latin-wght-normal.woff2", "font-weight:200 800;unicode-range:U+0000-00FF;")
    + font("Amiri Quran", HERE / "fonts/AmiriQuran.ttf")
    + """
*{margin:0;box-sizing:border-box}
html,body{width:1080px;height:1350px;overflow:hidden}
body{background:radial-gradient(ellipse at 50% 0%,#1C4A39 0%,#0B1916 55%,#06100C 100%);color:#F5F3EC;font-family:'Manrope',sans-serif;position:relative}
.pattern{position:absolute;inset:0;opacity:.07;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120' viewBox='0 0 120 120'%3E%3Cg fill='none' stroke='%23D4AF37' stroke-width='1.2'%3E%3Cpath d='M60 6l15 39 39 15-39 15-15 39-15-39L6 60l39-15z'/%3E%3Crect x='32' y='32' width='56' height='56' transform='rotate(45 60 60)'/%3E%3C/g%3E%3C/svg%3E")}
.frame{position:absolute;inset:44px;border:2px solid rgba(212,175,55,.45);border-radius:36px}
.frame:after{content:'';position:absolute;inset:12px;border:1px solid rgba(212,175,55,.18);border-radius:28px}
.wrap{position:absolute;inset:44px;padding:70px 90px 250px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center}
.inner{width:100%;display:flow-root;display:flex;flex-direction:column;align-items:center}
.kicker{font-size:24px;letter-spacing:.32em;color:#D4AF37;font-weight:700;text-transform:uppercase}
.title{font-family:'Playfair Display',serif;font-size:76px;font-weight:700;color:#F2D58C;line-height:1.1;margin-top:26px}
.rule{width:120px;height:2px;flex-shrink:0;background:linear-gradient(90deg,transparent,#D4AF37,transparent);margin:40px auto}
.ar{font-family:'Amiri Quran',serif;direction:rtl;font-size:52px;line-height:1.9}
.meal{font-family:'Playfair Display',serif;font-size:54px;line-height:1.45;font-style:italic}
.ref{margin-top:34px;font-size:24px;letter-spacing:.12em;color:#C9CEDA}
.foot{position:absolute;left:0;right:0;bottom:78px;display:flex;align-items:center;justify-content:center;gap:16px;font-size:26px;font-weight:700;color:#F2D58C;letter-spacing:.04em}
.foot img{width:52px;height:52px;border-radius:13px}
.foot span{color:#7C8AA3;font-weight:500}
.follow{position:absolute;left:0;right:0;bottom:150px;display:flex;flex-direction:column;align-items:center}
.follow p{margin-bottom:16px;font-size:30px;font-weight:700;color:#D4AF37;display:flex;align-items:center;gap:12px}
.follow p svg{width:34px;height:34px}
.follow div:has(svg){display:flex;align-items:center;gap:14px}
.follow div svg{width:38px;height:38px;flex:none}
.follow div{max-width:900px;padding:18px 40px;border:3px solid #D4AF37;border-radius:60px;background:rgba(212,175,55,.14);text-align:center;font-size:34px;line-height:1.3;font-weight:800;color:#F2D58C;letter-spacing:.01em}
table{width:100%;border-collapse:collapse;margin-top:8px}
td{padding:22px 10px;border-bottom:1px solid rgba(212,175,55,.18);font-size:40px}
td:first-child{text-align:left;color:#C9CEDA}
td:last-child{text-align:right;font-family:'Playfair Display',serif;font-weight:700;font-size:48px}
tr:last-child td{border-bottom:0}
"""
)

# Uzun ayetlerde yazıyı içerik çerçeveye sığana kadar küçült (önce meal, sonra Arapça).
FIT_JS = """<script>
document.fonts.ready.then(function(){
  var w=document.querySelector('.wrap'),m=document.querySelector('.meal'),a=document.querySelector('.ar');
  // Ortalanmış flex içerik taşınca scrollHeight artmaz; içeriği padding'li alana göre ölç.
  var inner=w.firstElementChild;
  // 12-01: takip kutusu iki satıra kayınca yukarı uzar; içerik alanının altını kutunun gerçek üst kenarına çek
  // (kaynak satırı "en sevdiklerine gönder" satırının üstüne biniyordu).
  var f=document.querySelector('.follow');
  if(f){var need=w.getBoundingClientRect().bottom-(f.getBoundingClientRect().top-36);
    if(need>parseFloat(getComputedStyle(w).paddingBottom))w.style.paddingBottom=need+'px';}
  function over(){var cs=getComputedStyle(w);return inner.offsetHeight>w.clientHeight-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom)}
  function px(e){return parseFloat(getComputedStyle(e).fontSize)}
  // 12-24 kullanıcı (takipçi "harfler büyük olsun"): 9:16 kartta meal öncelikli. Önce Arapça küçülür, meal 48 px
  // altına inmez; yine sığmazsa Arapça satır (ve bir çizgi) çıkar, en son meal küçülür. Feed kartı eski sırada.
  if(getComputedStyle(document.body).getPropertyValue('--meal-first').trim()){
    for(var i=0;i<60&&over()&&a&&px(a)>34;i++)a.style.fontSize=(px(a)-2)+'px';
    for(var i=0;i<60&&over()&&m&&px(m)>48;i++)m.style.fontSize=(px(m)-2)+'px';
    if(over()&&a){a.remove();a=null;var r=document.querySelector('.rule');if(r)r.remove();}
    for(var i=0;i<60&&over()&&m&&px(m)>30;i++)m.style.fontSize=(px(m)-2)+'px';
  }
  for(var i=0;i<60&&over();i++){
    if(m&&px(m)>30)m.style.fontSize=(px(m)-2)+'px';
    if(a&&px(a)>32)a.style.fontSize=(px(a)-2)+'px';
  }
  if(over()&&a)a.remove();
  document.body.setAttribute('data-done','1');
});
</script>"""


# Hikâye/reels 9:16; üst ve alttaki Instagram arayüzü (profil satırı, reels açıklaması) içeriği örtmesin.
# Takip daveti büyük kutu, alttan 520 px: reels açıklama katmanının üstünde kalır (11-14).
STORY_CSS = """
html,body{height:1920px}
body{--meal-first:1}
.meal{font-size:64px}
.ar{font-size:44px}
.wrap{padding:300px 90px 640px}
.foot{bottom:330px}
.follow{bottom:520px}
"""


# Feather Icons (MIT): send, user-plus
SEND_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>')
# Feather Icons (MIT): bookmark
SAVE_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>')
# 12-01 kullanıcı onayı: tek ayet/hadis/dua kartında üst satır ve takip kutusu dönüşümlü.
SHARE_LINES = [
    "Bu {obj} en sevdiklerine gönder.",
    "Bu {obj} 3 kişiye gönder, hayrına ortak ol.",
    "Kaydet, akşam yine oku.",
]
FOLLOW_LINES = [
    "Her gün bir {tur} için takip edin.",
    "Takip edin, yarın yeni bir {tur}.",
]
FOLLOW_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
              '<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/>'
              '<line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/></svg>')


def page(body, story=False):
    foot = f'<div class="foot"><img src="file://{ROOT / "icon.png"}"> hakyol.app <span>· ücretsiz</span></div>'
    tur = "hadis" if "Hadis-i Şerif" in body else "ayet"
    # "Bu ayeti/hadisi" yalnız tek ayet ya da hadis taşıyan kartta; vakit, başlık, son kartta genel davet.
    specific = 'class="ar"' in body or "Kırk Hadis" in body
    options = CARD_FOLLOW if specific else [c for c in CARD_FOLLOW if "{tur}" not in c]
    # Kutuda her zaman takip cümlesi; paylaşım cümleleri kutunun üstünde küçük satır (11-14).
    follows = [c for c in options if "takip" in c.lower()]
    shares = [c for c in options if "takip" not in c.lower()]
    small = pick(shares, body).format(tur=tur) if shares else ""
    big = pick(follows, body).format(tur=tur)
    # 11-19: dua kartı yorumda "Âmin" ister (dualar en çok yorumu alıyor); sabah kartı güne ayetle başlamaya davet.
    if "Kur&#x27;an&#x27;daki Dualar" in body or "Kur'an'daki Dualar" in body:
        small, big = "Her gün bir dua için takip edin.", "Duaya katılmak için yoruma Âmin yazın."
    elif "Sizin Duanız" in body:
        small, big = "Duanızı kime ediyorsanız onu etiketleyin.", "Siz de duanızı hediye gönderimize yazın."
    elif "Öne Çıkan Dualar" in body or "Üç Aylar Başladı" in body or '"title">Son Gün<' in body:
        small, big = "Çekiliş değil: en çok kalp alan dua kazanır.", "Siz de duanızı hediye gönderimize yazın."
    elif "Namaz Vakti Uygulaması</div>" in body:  # 12-23 uygulama tanıtım reels/hikâye açılış-kapanış kartı
        small = "Kıble, Kur'an-ı Kerim, dualar, zikirmatik."
        big = "Linke dokunun, ücretsiz indirin." if "<!--hikaye-->" in body else "İndirme linki için yoruma İNDİR yazın."
    elif "Ramazan Hediyesi</div>" in body:  # 12-25 Ramazan kampanyası ön duyurusu (kullanıcı metni)
        small, big = "Katılım uygulamadan olacak;", "şimdiden indirin, ilk duyan siz olun."
    elif '"title">Kazanan Cuma' in body:  # 12-23 sonuç günü duyurusu
        small, big = "Katılan herkese teşekkür ederiz. Dualarınız kabul olsun.", "Duyuru için takipte kalın."
    elif '"title">Kazanan<' in body:  # 12-18 kampanya sonucu hikâyesi
        small, big = "Katılan herkese teşekkür ederiz. Dualarınız kabul olsun.", "Kazananımıza mesajla ulaşıyoruz."
    elif "Hayırlı Sabahlar" in body:
        small, big = "Hayırlı sabahlar, hayırlı işler.", "Güne bir ayetle başlamak için takip edin."
    # 11-22 kullanıcı: tek ayet/hadis/dua kartında üst satır "Bu ... en sevdiklerine gönder." + gönder simgesi,
    # takip kutusunda kişi+ simgesi (paylaşım 1/1000 izlenmeydi; yayılma için gönderme gerekiyor). Simgeler SVG, emoji yok.
    send = SEND_SVG if specific and "Sizin Duanız" not in body else ""
    if send:
        # 12-01 kullanıcı: paylaşım ve takibi teşvik eden sloganlar dönüşümlü (karta göre sabit seçim).
        obj = "duayı" if "Kur'an'daki Dualar" in body or "Kur&#x27;an&#x27;daki Dualar" in body else f"{tur}i"
        small = pick(SHARE_LINES, body).format(obj=obj)
        if "Kandili</div>" in body:  # kandil mesajı kartı (series.KANDIL)
            small = "Bu kandil mesajını sevdiklerine gönder."
        elif "Hayırlı Üç Aylar</div>" in body:
            small = "Bu mesajı sevdiklerine gönder."
        if small.startswith("Kaydet"):
            send = SAVE_SVG
        if big in FOLLOW_LINES_OLD:  # dua (Âmin) ve sabah kutuları olduğu gibi kalır
            big = pick(FOLLOW_LINES, body[::-1]).format(tur=tur)
    # 11-23 test A: hedefli paylaşım duası; kart gövdesindeki <!--send:...--> satırı ("Bu duayı annene, babana gönder.").
    target = re.search(r"<!--send:(.+?)-->", body)
    if target:
        small, big = target.group(1), "Her gün bir dua için takip edin."
        send = SEND_SVG  # 12-30: hedefli satırda her zaman gönder simgesi (hadis kartında Arapça yok; "Kaydet" seçimi yer imi koyuyordu)
    icon = FOLLOW_SVG if "takip" in big.lower() else ""
    small = f'<p>{html.escape(small)}{send}</p>' if small else ""
    follow = f'<div class="follow">{small}<div>{html.escape(big)}{icon}</div></div>'
    css = CSS + (STORY_CSS if story else "")
    return f'<!doctype html><meta charset="utf-8"><style>{css}</style><div class="pattern"></div><div class="frame"></div><div class="wrap"><div class="inner">{body}</div></div>{follow}{foot}{FIT_JS}'


MEAL_SOURCE = "Diyanet İşleri Başkanlığı meali"
ESKI = {}  # yeni açıklama parçası -> aynı ayetin eski (Quran.com 77) açıklama parçası; series.py "eski" anahtarı için


def genislet(key):
    """Diyanet meali bazı ardışık ayetleri tek metinde verir (ör. 114:1-6). İstenen ayet böyle bir grubun içindeyse
    numara grubun tamamına genişler; kartta yazan ayet numarası metinle uyuşsun."""
    sura, rng = key.split(":")
    a, _, b = rng.partition("-")
    a, b = int(a), int(b or a)
    same = lambda x, y: x > 0 and f"{sura}:{x}" in _DIYANET_ALL() and diyanet(f"{sura}:{x}") == diyanet(f"{sura}:{y}")
    while same(a - 1, a):
        a -= 1
    while same(b + 1, b):
        b += 1
    return f"{sura}:{a}" + (f"-{b}" if b != a else "")


def _DIYANET_ALL():
    diyanet("1:1")
    return _DIYANET


def ayet(key, kicker, title=None):
    asil = key
    key = genislet(key)
    vs = verses(key)
    ar = " ".join(v[0] for v in vs)
    meal = " ".join(dict.fromkeys(v[1] for v in vs))  # birleşik mealde (30:17-18) aynı metin bir kez
    sura, nums = key.split(":")
    ref = f"{sura_name(sura)} Suresi {nums.replace('-', '–')}. ayet"
    body = (
        f'<div class="kicker">{html.escape(kicker)}</div>'
        + (f'<div class="title">{html.escape(title)}</div>' if title else "")
        + f'<div class="rule"></div><div class="ar">{ar}</div><div class="rule"></div>'
        f'<div class="meal">{html.escape(tirnak(meal))}</div><div class="ref">{html.escape(ref)}</div>'
    )
    cap = f"{tirnak(meal)}\n({ref}, {MEAL_SOURCE})"
    eski = " ".join(dict.fromkeys(v[1] for v in verses(asil, eski=True)))
    s_, n_ = asil.split(":")
    ESKI[cap] = f"“{eski}”\n({sura_name(s_)} Suresi {n_.replace('-', '–')}. ayet, Diyanet İşleri meali)"
    return body, cap


def vakit(d, n):
    """n. sıradaki büyük ilin kartı: (gövde, etiketli açıklama) ya da None."""
    import places
    return places.card(d, places.il(CITIES[n % len(CITIES)][2]))


def ilce_vakit(d, n):
    """Nüfusça büyük ilçeler sırayla (11-12 toplu paylaşım ilk 69'u kullandı)."""
    import places
    big = sorted(((x, i) for x in places.PLACES for i in x["ilceler"]), key=lambda p: -p[1]["nufus"])
    il, ilce = big[(69 + n) % len(big)]
    return places.card(d, il, ilce)


def count_days(d, weekdays):
    """START'tan d'ye (d hariç) kadar haftanın bu günlerine düşen gün sayısı: listede sıra."""
    return sum(1 for i in range((d - START).days) if (START + timedelta(days=i)).weekday() in weekdays)


def post_for(d):
    """Günün reels'i her zaman ayet (11-13 karar: vakit kartları reels'te değil hikâyede); Cuma'da Cuma mesajı."""
    if d.weekday() == 4:
        key = CUMA_VERSES[count_days(d, {4}) % len(CUMA_VERSES)]
        body, cap = ayet(key, tr_date(d), "Hayırlı Cumalar")
        return body, f"Hayırlı Cumalar.\n\n{cap}\n\n{follow_caption(cap)}\n\n{CTA}\n\n{TAGS['cuma']}"
    n = sum(1 for i in range((d - AYET_START).days) if (AYET_START + timedelta(days=i)).weekday() != 4)
    key = VERSES[(VERSE_OFFSET + n) % len(VERSES)]
    body, cap = ayet(key, "Günün Ayeti")
    return body, f"{cap}\n\n{follow_caption(cap)}\n\n{CTA}\n\n{TAGS['ayet']}"


CAMPAIGN = "18353685235248704"  # 12-01 Üç Aylar Hediyesi
CAMPAIGN_DAYS = (date(2026, 12, 2), date(2026, 12, 17))
DUA_WORDS = re.compile(r"rab|allah|mevla|amin|eyle|nasip|kabul|bagisla|affet|olsun|kil")


def clean_dua(text):
    """Etiket, emoji ve fazla boşluk silinir; dua değilse, soru/link içeriyorsa ya da çok kısa/uzunsa None."""
    import replies
    t = re.sub(r"@[\w.]+|https?://\S+", " ", text)
    t = "".join(c for c in t if c.isalnum() or c.isspace() or c in ".,;:'’!-()")
    t = re.sub(r"\s+", " ", t).strip(" .,;:-")
    if "?" in text or not 4 <= len(t.split()) <= 45 or not DUA_WORDS.search(replies.norm(t)):
        return None
    return t[0].upper() + t[1:] + ("" if t[-1] in ".!" else ".")


def gelen_dualar(d):
    """Kampanya günlerinde akşam hikâyesi: hediye gönderisine yazılan dualardan biri, isimsiz (11-20 kullanıcı onayı).
    Günler sırayla ilerler (en eski yorumdan); dua yoksa None."""
    import publish as P
    rows = P.call("GET", f"{CAMPAIGN}/comments", fields="text,timestamp", limit=50).get("data", [])
    duas = list(dict.fromkeys(x for x in (clean_dua(r.get("text") or "") for r in sorted(rows, key=lambda r: r["timestamp"])) if x))
    if not duas:
        return None
    n = (d - CAMPAIGN_DAYS[0]).days
    # 11-20 kullanıcı: başlık "Sizin Duanız" — kartta tek dua.
    items = f'<div class="meal">“{html.escape(duas[n % len(duas)])}”</div>'
    return (f'<div class="kicker">Hakyol · Hediye</div><div class="title">Sizin Duanız</div>'
            f'<div class="rule"></div>{items}<div class="rule"></div>'
            f'<div class="ref">Takipçimizin duası</div>')


# 12-05 kullanıcı onayı: kampanya günlerinde 2. hikâye "öne çıkan dualar": en çok kalp alan 3 dua, isimsiz, ilk
# kelimeleri ve kalp sayısı. Yalnız LEAD_MIN_WORDS altı (birkaç kelimelik "amin" gibi) listede gösterilmez.
LEAD_MIN_WORDS = 2  # kampanya kuralı: "kısa (tek kelimelik)" yorumlar değerlendirilmez; 12-05 kullanıcı: 9 kelime kısa değil
LEAD_SHOW_WORDS = 12


def one_cikan(d):
    import publish as P
    # 12-17: 100+ yorumda yalnız ilk sayfa okunuyordu, 125 kalplik birinci listede yoktu. Tüm sayfalar.
    rows, after = [], None
    for _ in range(20):
        r = P.call("GET", f"{CAMPAIGN}/comments", fields="text,like_count,username", limit=100,
                   **({"after": after} if after else {}))
        rows += r.get("data", [])
        after = r.get("paging", {}).get("cursors", {}).get("after") if r.get("paging", {}).get("next") else None
        if not after:
            break
    out = []
    for r in sorted(rows, key=lambda r: -(r.get("like_count") or 0)):
        if r.get("username") == "hakyol.app" or "?" in (r.get("text") or ""):
            continue
        t = re.sub(r"@[\w.]+|https?://\S+", " ", r.get("text") or "")
        t = "".join(c for c in t if c.isalnum() or c.isspace() or c in ".,;:'’!-()")
        words = re.sub(r"\s+", " ", t).strip(" .,;:-").split()
        if len(words) < LEAD_MIN_WORDS or not DUA_WORDS.search(__import__("replies").norm(" ".join(words))):
            continue
        short = " ".join(words[:LEAD_SHOW_WORDS]).rstrip(".,;:") + ("…" if len(words) > LEAD_SHOW_WORDS else "")
        out.append((short[0].upper() + short[1:], r.get("like_count") or 0))
        if len(out) == 3:
            break
    if not out:
        return None
    left = (CAMPAIGN_DAYS[1] - d).days
    # .meal değil: FIT_JS yalnız ilk .meal'i küçültüyor, üç dua eşit boyda kalsın.
    lead = "font-family:'Playfair Display',serif;font-style:italic;font-size:37px;line-height:1.32"
    items = "".join(f'<div style="{lead};margin-top:{0 if i == 1 else 30}px">{i}. “{html.escape(t)}”</div>'
                    f'<div class="ref" style="margin-top:6px;font-size:28px">{n} kalp</div>' for i, (t, n) in enumerate(out, 1))
    return (f'<div class="kicker">Hakyol · Hediye</div><div class="title">Öne Çıkan Dualar</div>'
            f'<div class="ref" style="margin:14px 0 0">{"Son gün" if left <= 0 else f"Bitime {left} gün"} · 17 Aralık 23.59</div>'
            f'<div class="rule"></div>{items}')


def story_for(d, slot):
    """Günde 4 hikâye: 0 günün reels'i, 1-3 sıradaki tek ayet/hadis kartları (11-13: vakit kartları ilgi görmedi)."""
    if slot == 0:
        return post_for(d)[0]
    # 12-13: öne çıkan dualar artık bulk.lead_story ile akşam (cron gecikmesi); burada çift olmasın.
    if False and slot == 2 and CAMPAIGN_DAYS[0] <= d <= CAMPAIGN_DAYS[1]:
        body = one_cikan(d)
        if body:
            return body
    if slot == 3 and CAMPAIGN_DAYS[0] <= d <= CAMPAIGN_DAYS[1]:
        body = gelen_dualar(d)
        if body:
            return body
    singles = [q for q in json.loads((HERE / "queue.json").read_text()) if q["kind"] == "single" and not q.get("test")]
    n = (d - START).days
    return singles[(3 * n + slot * 7) % len(singles)]["cards"][0]


def chrome():
    for c in (os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              shutil.which("google-chrome"), shutil.which("chromium")):
        if c and Path(c).exists():
            return c
    sys.exit("Chrome bulunamadı")


def shoot(body, jpg, story=False):
    CACHE.mkdir(exist_ok=True)
    src = CACHE / (jpg.stem + ".html")
    png = CACHE / (jpg.stem + ".png")
    src.write_text(page(body, story))
    subprocess.run([chrome(), "--headless=new", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--window-size=1080,{1920 if story else 1350}", "--virtual-time-budget=5000", f"--screenshot={png}", f"file://{src}"],
                   check=True, capture_output=True)
    # Instagram API yalnız JPEG kabul ediyor.
    try:
        from PIL import Image
        Image.open(png).convert("RGB").save(jpg, quality=92)
    except ImportError:
        subprocess.run(["magick", png, "-quality", "92", jpg], check=True)


def main():
    OUT.mkdir(exist_ok=True)
    if "--all-verses" in sys.argv:
        prev = CACHE / "preview"
        prev.mkdir(parents=True, exist_ok=True)
        for k in VERSES + CUMA_VERSES:
            shoot(ayet(k, "Günün Ayeti")[0], prev / f"{k.replace(':', '_')}.jpg")
        print(prev)
        return
    tr_now = datetime.now(timezone(timedelta(hours=3)))
    args = [a for a in sys.argv[1:] if re.fullmatch(r"\d{4}-\d\d-\d\d", a)]
    d = date.fromisoformat(args[0]) if args else tr_now.date()
    import places

    # Her paylaşım müzikli dikey video: gönderi reels (ızgarada da görünür), hikâye video.
    if "--story" in sys.argv:
        slot = int(sys.argv[sys.argv.index("--story") + 1])
        name, body, secs = f"{d}-s{slot}", story_for(d, slot), 12
    else:
        body, cap = post_for(d)
        name, secs = f"{d}", places.secs_for(body)
        (OUT / f"{name}.txt").write_text(cap + "\n")
    shoot(body, OUT / f"{name}.jpg", story=True)
    # 12-23 kullanıcı: lacivert sabit kart bitti; hikâyeler (ve 10 sn'ye sığan gönderiler) hareketli cami/su/doğa
    # zemininde (sky.py, bulk reels ile aynı katman yöntemi). Uzun gönderi sabit kartta kalır (zemin yeşil).
    # 12-31 kullanıcı: ayetli videoda müzik yok -> Besmele + tilavet (places.ayet_audio); hadis kartında ney kalır.
    key = places.text_key(body)
    audio = places.ayet_audio(key, OUT / f"{name}-ses.mp3", places.MAX_CARD) if key else None
    if "--story" in sys.argv or secs <= 10:
        import sky
        bg = sky.background(name, CACHE / "sky", ("cami", "su-", "doga", "v"))
        sky.compose(bg, sky.card_layers(body, name), OUT / f"{name}.mp4", name, secs=10, audio=audio)
    elif audio:
        places.reel_recited(OUT / f"{name}.jpg", OUT / f"{name}.mp4", audio)
    else:
        places.reel(OUT / f"{name}.jpg", OUT / f"{name}.mp4", secs=secs)
    print(name, OUT / f"{name}.mp4")


if __name__ == "__main__":
    main()
