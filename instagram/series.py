"""Toplu reels sırası (instagram/queue.json): tema paketleri, Kur'an duaları, tek ayetler, Kırk Hadis.

    python3 instagram/series.py      # ağ gerekir (Quran.com, hadith-api); sonucu commit'le

Ayetler elle yazılmaz: anahtar listesi buradadır, metin Quran.com'dan (Diyanet meali) gelir ve
her ayet temasının anahtar kelimesini içermiyorsa ELENİR (yanlış ayet numarası sızmasın).
Hadisler hadith-api tur-nawawi'den; kartta yalnız Peygamberimizin sözü ve "(Hadis-i Şerif)"
(derleyen adı yazılmaz). Sırayı bulk.py saat başı birer birer yayınlar.
"""
import json
import random
import re
import urllib.request
from pathlib import Path

import render as R

HERE = Path(__file__).resolve().parent
MAX_MEAL = 420

# (başlık, alt başlık (kullanılmıyor), doğrulama deseni, ayetler)
# 11-19 analiz: zikir/tesbih, dua/rahmet, sabır, tevekkül ayetleri en çok beğeni ve kayıt aldı; hukuk ve kıssa
# ayetleri (65:4 iddet, 11:61 Semud, 31:12 Lokman, 2:83, 2:185 gibi) en zayıftı: çıkarıldı. Paket üretilmez.
THEMES = [
    ("Sabredenlere Müjde", "", r"sab[ıi]r|sabr", ["30:60", "10:109", "3:120", "7:128", "11:11", "2:153", "2:155", "2:156", "3:200", "39:10", "16:127", "11:115", "8:46", "3:146", "103:3", "40:55", "16:96", "42:43", "31:17", "70:5", "46:35", "76:12", "13:24", "28:54", "23:111", "25:75", "90:17", "41:35", "20:132", "52:48", "74:7", "73:10", "18:28"]),
    ("Allah'ın Rahmetinden Ümit Kesmeyin", "", r"rahmet|ümit|bağışla", ["2:157", "30:21", "27:77", "10:57", "16:89", "45:20", "3:74", "33:43", "57:28", "3:107", "7:57", "39:53", "7:156", "12:87", "15:56", "6:54", "4:110", "15:49", "7:56", "6:12", "21:107", "24:22", "42:25", "73:20", "4:110", "17:82", "10:58", "30:50", "35:2", "39:9", "12:64"]),
    ("Tövbe Kapısı Açık", "", r"tövbe|tevbe|bağışla|mağfiret", ["9:112", "2:37", "4:26", "25:71", "57:21", "3:136", "66:8", "3:135", "25:70", "11:3", "71:10", "3:133", "4:17", "24:31", "20:82", "9:104", "40:3", "5:39", "11:52", "4:106", "39:54", "5:74", "16:119", "11:90"]),
    ("Namazı Dosdoğru Kılın", "", r"namaz", ["35:29", "2:3", "31:4", "2:45", "2:238", "20:14", "29:45", "23:2", "14:31", "4:103", "2:43", "2:110", "22:41", "24:56", "70:23", "62:9", "30:31", "98:5", "108:2", "2:239", "19:31", "5:55", "9:71"]),
    ("Şükrederseniz Artırırım", "", r"ş[uü]k", ["27:73", "14:7", "2:152", "16:114", "2:172", "39:66", "27:40", "14:34", "16:18", "76:3", "7:10", "16:78", "23:78", "67:23", "4:147", "30:46", "45:12", "35:12", "16:14", "3:145"]),
    ("Allah'a Tevekkül Edin", "", r"tevekkül|güven|yeter", ["10:84", "16:99", "42:10", "4:45", "4:70", "25:31", "48:28", "4:132", "33:39", "3:159", "65:3", "3:173", "8:2", "9:51", "33:3", "14:12", "25:58", "11:123", "26:217", "42:36", "29:59", "16:42", "64:13", "67:29", "14:11", "39:38", "27:79", "39:36", "3:160", "9:129", "73:9"]),
    ("Anne Babaya İyilik", "", r"anne|baba|ana ", ["17:23", "17:24", "31:14", "29:8", "4:36", "46:15", "31:15", "19:14", "19:32"]),
    ("Kalpler Huzur Bulur", "", r"kalb|kalp|gönül|huzur|sükûnet|yatış|güven", ["50:37", "22:32", "8:24", "13:28", "48:4", "89:27", "89:28", "57:16", "26:89", "50:33", "39:23", "22:46", "64:11", "3:126", "22:54", "39:22"]),
    ("Dünya Hayatı Geçicidir", "", r"dünya|ahiret", ["30:7", "75:20", "76:27", "7:32", "4:134", "3:148", "42:20", "17:19", "20:131", "16:30", "57:20", "3:185", "29:64", "87:16", "87:17", "6:32", "18:46", "40:39", "4:77", "10:24", "28:60", "93:4", "3:14", "18:45", "47:36", "13:26", "35:5", "31:33", "102:1-2"]),
    ("Allah Size Yakındır", "", r"yakın|dua|beraber|icabet|cevap|karşılık veren", ["29:69", "16:128", "26:62", "2:214", "2:186", "50:16", "40:60", "57:4", "27:62", "2:115", "58:7", "56:85", "42:19", "7:55", "17:110", "42:26"]),
    ("Zorlukla Beraber Kolaylık", "", r"kolay|güç|zorluk|gücünün", ["94:5", "94:6", "65:7", "2:286", "93:3", "4:28", "5:6", "87:8", "92:7", "54:17", "20:2", "7:42", "23:62"]),
    # 11-22: havuz tükendi; okunup elenenler: hukuk (2:222, 6:151, 2:200), kıssa (12:67, 34:13, 28:21, 29:30),
    # bağlamsız (4:81, 34:50, 23:98, 17:21, 3:186), uygunsuz ifade (22:78, 3:192).
    # 11-22: havuz tükendi (tüm ayetler paylaşılmıştı); her temaya yeni ayetler + iki yeni tema. Doğrulama deseni yine eler.
    # 11-26: yeni ayetler eklendi; okunup elenenler: cihad/savaş bağlamı (47:31, 3:142, 3:122, 8:10, 8:26, 9:118, 3:195),
    # kıssa/bağlamsız (38:44, 16:126, 43:32, 56:70, 36:35, 8:49, 58:10, 48:26, 21:90, 33:38, 28:72, 11:41, 2:129), azap sonu (6:147, 25:77, 13:14, 2:126).
    ("İyilik Edin, İnfak Edin", "", r"infak|harca|sadaka|iyilik|ihsan|sarf|hayırlı işler|hakkını ver", ["2:215", "2:254", "2:267", "2:273", "3:115", "9:121", "2:263", "2:265", "2:272", "34:39", "41:34", "2:148", "17:26", "30:38", "2:261", "2:274", "3:92", "64:16", "57:7", "2:195", "16:90", "55:60", "2:262", "57:18", "3:134", "4:114", "16:97", "28:77", "63:10", "76:8", "2:271"]),
    ("Müminler Kardeştir", "", r"kardeş|alay|zan|tanış|ayrıl", ["49:10", "49:11", "49:12", "49:13", "3:103", "8:46", "4:86", "59:9", "60:8", "3:105", "6:159"]),
    ("Allah'ı Çokça Anın", "", r"an[ıi]n|anma|anar|zikr|tesbih", ["24:36", "76:26", "52:49", "56:96", "56:74", "69:52", "33:41", "33:42", "3:191", "7:205", "63:9", "20:130", "50:39", "33:35", "17:44", "59:24", "87:1", "24:37", "7:180", "73:8", "57:1", "64:1", "62:1", "25:58", "15:98"]),
    # 12-05: kuyruk günde ~20 reels'le bitiyordu; her temaya ayet + 5 yeni tema. Okunup elenenler: kıssa/bağlam
    # (12:18, 21:85, 16:121, 34:15, 10:71, 12:67, 9:40, 3:41), inkar/azap ağırlıklı (39:7, 10:60, 6:133, 18:58, 33:48, 8:49,
    # 7:96, 51:22, 2:165, 5:54), hukuk (16:126, 2:280, 65:4, 2:222), "müstesna" ile başlayan (3:89, 4:162), 4:27.
    # 12-08: gönder serisi durdu, ayet tüketimi arttı; her temaya ayet. Okunup elenenler: kıssa/diyalog (68:48, 12:90, 11:49,
    # 32:24, 7:144, 2:243, 5:23, 2:38, 37:84, 17:7), savaş/cihad bağlamı (2:218, 9:38, 5:11, 8:61, 3:144, 57:10), inkarcı/azap
    # (76:24, 40:77, 14:3), bağlam gerektiren (9:99, 9:108, 11:15, 5:93, 39:52 tekrar), "ancak/fakat/yalnız ... dışında" başı
    # (4:146, 28:67, 95:6, 84:25, 98:7); birleşik meal ve desen dışı olanları checked() zaten eler.
    ("Korku Yoktur, Üzülmeyin", "", r"korku yok|üzülme|hoşnut", ["6:48", "7:35", "9:100", "9:72", "93:5", "3:139", "10:62", "2:112", "46:13", "2:277", "43:68"]),
    ("Rızkı Veren Allah'tır", "", r"rız[ıi]?k", ["3:27", "17:30", "24:38", "29:62", "30:37", "35:3", "22:58", "67:21", "2:212", "11:6", "29:60", "51:58", "42:12", "17:70"]),
    ("Allah Sever", "", r"sever|sevgi|sevsin", ["3:31", "19:96", "3:76", "60:7"]),
    ("Allah'ı Tanımak", "", r"ilah|bilir|bilen|görür|Latif|müstağni|isimler|Nur", ["6:59", "31:16", "34:2", "40:65", "67:14", "64:18", "3:2", "6:102", "22:63", "57:6", "3:6", "2:255", "59:22", "59:23", "57:3", "112:1-4", "6:103", "64:4", "20:8", "35:15", "24:35"]),
    ("İman Edip Yararlı İş İşleyenler", "", r"yararlı|iyi iş", ["2:25", "2:82", "4:124", "10:9", "18:107", "18:110", "20:112", "22:50", "29:7", "29:9", "41:8", "45:30", "85:11", "47:2", "64:9", "5:9", "13:29", "18:7"]),
]

# Sabah paylaşımları (11-19, kullanıcı isteği: "hayırlı sabahlar, hayırlı işler"): sabah, gündüz, çalışma, rızık ayetleri.
# bulk.py her sabah önce bir dua, ardından bunlardan 3'ünü atar.
# Diyanet meali bazı ardışık ayetleri tek metinde verir (30:17-18 aynı metin, Felak 1 bütün sure): aralık ya da elenir.
SABAH = ["30:17-18", "6:96", "93:1-3", "78:11", "25:47", "28:73", "62:10", "67:15", "9:105", "53:39", "94:7-8",
         "11:6", "51:58", "29:60", "17:78", "11:114", "76:25", "7:205",
         "10:67", "27:86", "40:61", "17:12", "25:62", "73:7", "36:37-38"]
SABAH_PAT = r"bir işi|işleyin|sabah|gündüz|fecr|kuşluk|çalış|rız[ıi]?k|lütf|dağıl|yeryüzü|aydın|ağar|seher|tan yeri|karanlı"
MORNING = "Hayırlı sabahlar, hayırlı işler."
AMIN = "Duaya katılmak için yoruma Âmin yazın."

DUAS = ["2:127", "2:128", "2:201", "2:250", "3:8", "3:16", "3:53", "3:147", "3:193", "3:194", "7:23", "7:47",
        "7:126", "10:85", "14:40", "14:41", "18:10", "20:114", "21:89", "23:109", "23:118", "25:65", "25:74",
        "27:19", "28:24", "40:7", "46:15", "59:10", "60:4", "66:8", "71:28", "17:24", "17:80", "26:83",
        "20:25", "20:26", "20:27", "21:83", "23:29", "23:97", "26:169", "28:16", "28:24", "37:100",
        "3:38", "3:191", "14:35", "60:5", "66:11", "7:89", "7:151", "10:86", "11:47", "12:101", "26:84", "26:85", "26:87", "2:286",
        "14:37", "3:9", "35:34", "40:8", "40:9", "23:94", "26:84", "21:87", "43:13", "5:83",
        # 11-28: günde 4 reels testi için dua yuvası (7 gün): yeni dua ayetleri
        "2:126", "2:285", "3:35", "19:4", "23:98", "28:21", "38:35", "54:10"]
        # elenen (dua kartına uymuyor): 44:12 azaptakilerin yakarışı, 4:75 sitem, 3:192 ateş/rezil, 28:17 yemin

# 11-23 test (kullanıcı onayı, günde 2; bulk.py sırayla A/B): tavan ~2.000 izlenme, paylaşım 1-3/1000.
# A: hedefli paylaşım duası (aile grubuna gönderilecek), 6 sn kart. (anahtar, üst başlık, açıklama başlığı, kart satırı)
TEST_A = [
    ("17:24", "Anne ve Baba İçin Dua", "Anne ve babanız için Kur'an'dan bir dua", "Bu duayı annene, babana gönder."),
    ("21:83", "Hasta İçin Dua", "Hasta yakınlarınız için Kur'an'dan bir dua", "Bu duayı hasta bir yakınına gönder."),
    ("25:74", "Aile İçin Dua", "Eşiniz ve çocuklarınız için Kur'an'dan bir dua", "Bu duayı eşine gönder."),
    ("59:10", "Vefat Edenlerimiz İçin Dua", "Bizden önce göçüp gidenler için Kur'an'dan bir dua", "Bu duayı ailene gönder."),
    ("21:87", "Sıkıntıdan Kurtuluş Duası", "Sıkıntıda olanlar için Kur'an'dan bir dua", "Sıkıntıdaki bir dostuna gönder."),
    ("14:40", "Evlat İçin Dua", "Çocuklarınız için Kur'an'dan bir dua", "Bu duayı çocuğu olan bir dostuna gönder."),
    ("2:201", "Sevdiklerin İçin Dua", "Tüm sevdikleriniz için Kur'an'dan bir dua", "Bu duayı en sevdiklerine gönder."),
    ("28:24", "Hayırlı Kapı İçin Dua", "İş ve hayırlı kapı arayanlar için Kur'an'dan bir dua", "İş arayan bir dostuna gönder."),
    ("37:100", "Evlat Bekleyenler İçin Dua", "Evlat bekleyenler için Kur'an'dan bir dua", "Evlat bekleyen birine gönder."),
    ("14:41", "Anne ve Baba İçin Dua", "Anne, baba ve tüm müminler için Kur'an'dan bir dua", "Bu duayı annene, babana gönder."),
    ("23:29", "Yeni Yer İçin Dua", "Yeni bir eve, yeni bir yere geçenler için Kur'an'dan bir dua", "Taşınan bir dostuna gönder."),
    ("3:38", "Evlat Bekleyenler İçin Dua", "Hayırlı evlat isteyenler için Kur'an'dan bir dua", "Evlat bekleyen birine gönder."),
]
# B: uzun pasaj, meal kelime kelime akar (sky.flow_reel, 15-27 sn). (anahtar, başlık)
TEST_B = [
    ("2:255", "Âyetü'l-Kürsî"), ("94:1-8", "İnşirah Suresi"), ("17:23-24", "Anne Babaya İyilik"), ("1:1-7", "Fâtiha Suresi"),
    ("94:1-8", "İnşirah Suresi", "tekrar"),
    ("112:1-4", "İhlâs Suresi"), ("93:1-11", "Duhâ Suresi"), ("13:28-29", "Kalplerin Huzuru"), ("2:255", "Âyetü'l-Kürsî", "tekrar"), ("59:22-24", "Haşr Suresi Son Ayetleri"),
    ("2:286", "Bakara Suresi Son Ayeti"), ("17:23-24", "Anne Babaya İyilik", "tekrar"), ("103:1-3", "Asr Suresi"), ("24:35", "Nur Ayeti"), ("3:190-191", "Düşünenler İçin"),
    ("113:1-5", "Felak Suresi"), ("114:1-6", "Nâs Suresi"), ("55:1-13", "Rahmân Suresi"), ("67:1-2", "Mülk Suresi"),
    ("3:26-27", "Mülkün Sahibi"), ("36:82-83", "Yâsîn Suresi Son Ayetleri"), ("2:186", "Dua ve Kabul"),
]
FLOW_MAX_WORDS = 72  # ~27 sn

# 11-30 kullanıcı: 14 reels'in en az 4'ü "Bu duayı annene/babana/oğluna gönder" gibi göndermeye teşvik eden dua reels'i
# (harf harf, doğa/su/cami arka planı). (anahtar, hedef). Hedef duanın anlamına uygun; meal Diyanet (Quran.com 77), elle yazılmaz.
GONDER = [
    ("17:24", "annene"), ("25:74", "eşine"), ("14:40", "oğluna"), ("21:83", "hasta bir yakınına"),
    ("2:201", "en sevdiğine"), ("14:41", "babana"), ("59:10", "kardeşine"), ("28:24", "iş arayan bir dostuna"),
    ("27:19", "annene"), ("18:10", "oğluna"), ("21:87", "sıkıntıdaki bir dostuna"), ("3:8", "en sevdiğine"),
    ("71:28", "babana"), ("37:100", "evlat bekleyen birine"), ("20:114", "okuyan bir gence"), ("40:8", "ailene"),
    ("46:15", "annene"), ("3:38", "evlat bekleyen birine"), ("17:80", "yeni işe başlayan birine"), ("7:23", "en sevdiğine"),
    ("14:35", "oğluna"), ("23:29", "yeni evine taşınan birine"), ("3:35", "anne olacak birine"), ("17:24", "babana"),
    ("2:286", "en sevdiğine"), ("7:126", "zor günler geçiren birine"), ("12:101", "en sevdiğine"), ("66:8", "en sevdiğine"),
    # 12-05: havuz bitiyordu; güçlü dualar yeni kişilere (açıklamanın ilk paragrafı farklı, tekrar denetimine takılmaz).
    ("14:41", "annene"), ("25:74", "oğluna"), ("2:201", "ailene"), ("2:201", "babana"), ("3:8", "kızına"),
    ("14:40", "kızına"), ("20:114", "kızına"), ("17:24", "büyüklerine"), ("21:83", "annene"), ("2:286", "kardeşine"),
    ("7:23", "kardeşine"), ("18:10", "yeni işe başlayan birine"), ("28:24", "zor günler geçiren birine"), ("23:118", "babana"),
    ("3:147", "en sevdiğine"), ("40:8", "eşine"), ("66:8", "annene"), ("12:101", "babana"), ("27:19", "eşine"),
    ("46:15", "eşine"), ("20:25-28", "sınava hazırlanan birine"), ("3:193", "annene"), ("2:250", "sıkıntıdaki bir dostuna"),
    ("25:74", "kızına"), ("14:40", "eşine"), ("2:201", "kardeşine"),
]


def test_items():
    a, b = [], []
    for k, kicker, label, send in TEST_A:
        last = f"{k.split(':')[0]}:{k.split('-')[-1].split(':')[-1]}"
        if merged(k) or merged(last):
            print(f"ELENDİ test {k}: birleşik meal")
            continue
        body, c = R.ayet(k, kicker)
        a.append({"kind": "single", "slot": "test", "test": "A", "cards": [body + f"<!--send:{send}-->"],
                  "caption": cap(f"{label} ({ref(k)}).\n\n{c}\n\n{send}\n\n{AMIN}",
                                 "#dua #kurandakidualar #rabbena #amin #ayet #kuran #islam #müslüman #hakyol")})
    # 11-26 kullanıcı: kelime kelime biçimle paylaşılan 3 pasaj harf harf biçimle bir kez daha ("tekrar");
    # açıklamanın ilk paragrafı farklı (tekrar denetimi o paragrafa bakar).
    for k, title, *again in TEST_B:
        m = " ".join(dict.fromkeys(v[1] for v in R.verses(k)))
        if len(m.split()) > FLOW_MAX_WORDS:
            print(f"ELENDİ test {k}: uzun ({len(m.split())} kelime)")
            continue
        send = "Bu ayeti en sevdiklerine gönder." if "-" not in k else "Bu ayetleri en sevdiklerine gönder."
        c = f"{R.tirnak(m)}\n({ref(k)}, {R.MEAL_SOURCE})"
        b.append({"kind": "flow", "slot": "test", "test": "B", "title": title, "ref": ref(k), "meal": m, "send": send,
                  "caption": cap(f"{title} ({ref(k).split(' Suresi ')[-1] if 'Suresi' in title else ref(k)}).\n\n{c}\n\n{send}" if again else f"{title}.\n\n{c}\n\n{send}", R.TAGS["ayet"])})
    return a, b


def gonder_items():
    out = []
    for k, who in GONDER:
        last = f"{k.split(':')[0]}:{k.split('-')[-1].split(':')[-1]}"
        if merged(k) or merged(last):
            print(f"ELENDİ gönder {k}: birleşik meal")
            continue
        m = " ".join(dict.fromkeys(v[1] for v in R.verses(k)))
        if len(m.split()) > FLOW_MAX_WORDS:
            print(f"ELENDİ gönder {k}: uzun")
            continue
        send = f"Bu duayı {who} gönder"
        c = f"{R.tirnak(m)}\n({ref(k)}, {R.MEAL_SOURCE})"
        out.append({"kind": "flow", "slot": "gonder", "title": send, "kicker": "Kur'an'dan bir dua", "ref": ref(k), "meal": m,
                    "send": AMIN, "caption": cap(f"{send} ({ref(k)}).\n\n{c}\n\n{AMIN}",
                                                 "#dua #kurandakidualar #rabbena #amin #ayet #kuran #islam #müslüman #hakyol")})
    return out


# 12-08 kullanıcı: en çok izlenen reels'ler bir kez daha (yeni arka plan/müzik: tohum yeni id). Seçim: tüm reels'ler
# izlenmeye göre sıralandı, >=2.400 izlenme ve son paylaşımı 12-04 ve öncesi (23 ayet). Eski paylaşım önce gelsin diye
# ilk paylaşım tarihine göre sıralı. Daha önce tekrar paylaşılan ayet de iyi gitmişti (2:186: 2.507 -> 3.231).
# Açıklamanın ilk paragrafı ayet künyesi: tekrar denetimi (bulk.key) eskisinden ayırır, ikinci kez tekrarı da engeller.
# (anahtar, dua mı)
TEKRAR = [("15:56", 0), ("3:159", 0), ("31:14", 0), ("66:11", 1), ("29:8", 0), ("49:12", 0), ("9:105", 0), ("24:22", 0),
          ("16:90", 0), ("11:6", 0), ("45:12", 0), ("14:11", 0), ("38:35", 1), ("27:86", 0), ("39:9", 0),
          ("31:15", 0), ("7:42", 0), ("13:26", 0), ("2:186", 0), ("2:271", 0),
          # 12-09: ilk tekrarlar 3:159 2.411 -> 4.127 (rekor), 15:56 ve 31:14 aynı düzeyde. Kullanıcı: tekrardan devam, günde 6.
          # Eşik 2.300'e indi; son 5 günde paylaşılanlar (60:7 ... 2:3) en sona.
          ("6:12", 0), ("4:36", 0), ("57:16", 0), ("46:35", 0), ("25:58", 0), ("57:20", 0), ("22:46", 0), ("3:35", 1),
          ("17:12", 0), ("35:34", 1), ("36:37-38", 0), ("57:7", 0), ("60:7", 0), ("2:274", 0), ("11:123", 0), ("2:3", 0),
          # 12-15: havuz bitti, kullanıcı onayı. Tek kez paylaşılmış (ya da tekrarı olmamış) >=2.100 izlenme, son paylaşımı
          # 12-11 ve öncesi; ilk paylaşım tarihine göre. En sonda 12-12..14 rekorları (en az 5 gün ara olsun diye).
          ("14:31", 0), ("2:155", 0), ("25:74", 0), ("11:114", 0), ("33:56", 0), ("59:10", 1), ("58:7", 0), ("9:104", 0),
          ("2:255", 0), ("3:103", 0), ("59:24", 0), ("31:17", 0), ("22:41", 0), ("17:44", 0), ("16:78", 0), ("3:38", 1),
          ("21:87", 1), ("28:60", 0), ("57:18", 0), ("6:159", 0), ("10:67", 0), ("39:22", 0), ("33:21", 0), ("4:147", 0),
          ("3:160", 0), ("24:35", 0), ("16:119", 0), ("3:107", 0), ("3:134", 0), ("2:263", 0), ("59:23", 0), ("35:15", 0),
          ("17:26", 0), ("2:148", 0), ("5:74", 0), ("30:38", 0), ("57:21", 0),
          ("57:3", 0), ("18:45", 0), ("2:273", 0), ("64:9", 0), ("2:265", 0)]
# 12-15: ikinci tekrarı 3.000'i geçenler üçüncü kez. İlk paragraf farklı olmalı (bulk.key ikinciyi engeller).
TEKRAR3 = [("3:159", 0), ("35:34", 1), ("17:12", 0)]


def tekrar_items():
    out = []
    for n, (k, dua) in enumerate(TEKRAR + TEKRAR3):
        body, c = R.ayet(k, "Kur'an'daki Dualar" if dua else "Kur'an-ı Kerim")
        head = f"{ref(k)}." if n < len(TEKRAR) else f"Bir kez daha: {ref(k)}."
        text = f"{head}\n\n{c}" + (f"\n\n{AMIN}" if dua else "")
        tags = "#dua #kurandakidualar #rabbena #amin #ayet #kuran #islam #müslüman #hakyol" if dua else R.TAGS["ayet"]
        out.append({"kind": "single", "slot": "tekrar", "cards": [body], "caption": cap(text, tags)})
    return out


# 12-26: kuyruk 12-25 13:33'te tükendi (tüm ayet/dua/sabah/tekrar paylaşılmıştı, zincir "sıra bitti" ile boş döndü).
# Geçici dolum: tek kez paylaşılmış, >=1.500 izlenmiş, son paylaşımı 12-19 ve öncesi ayetler (ig-report media.csv,
# izlenmeye göre sıralı). Normal akışa (slot yok) karışık girer; ilk paragraf "<Sure> Suresi N. ayet." olduğundan
# bulk.key ilk paylaşımla çakışmaz.
TEKRAR2 = [
    "64:16", "2:267", "3:14", "2:212", "35:2", "4:17", "20:131", "67:21", "39:53", "10:9",
    "16:14", "49:11", "31:33", "42:43", "16:96", "7:10", "62:1", "48:4", "6:59", "49:10",
    "2:110", "64:4", "41:35", "33:43", "3:27", "12:87", "16:114", "2:215", "11:115", "25:75",
    "3:200", "35:29", "10:24", "40:39", "9:121", "29:9", "2:112", "94:5", "3:2", "3:146",
    "7:56", "4:110", "9:51", "64:1", "76:12", "57:4", "7:128", "3:133", "40:55", "2:262",
    "67:23", "20:130", "103:3", "26:62", "35:3", "8:46", "3:191", "3:76", "27:40", "20:8",
    "31:4", "30:50", "6:102", "40:60", "27:62", "50:37", "5:9", "9:72", "76:3", "40:65",
    "22:50", "30:7", "30:60", "9:100", "85:11", "3:136", "46:13", "25:70", "18:7", "14:12",
    "22:32", "24:56", "22:54", "29:64", "3:135", "50:39", "39:10", "22:63", "16:30", "52:49",
    "19:96", "17:19", "16:128", "2:37", "66:8", "64:18", "3:139", "6:54", "65:7", "11:90",
    "4:26", "48:28", "2:172", "25:31", "20:14", "14:7", "76:26", "41:8", "3:8",
]


# 12-29 kullanıcı (Meryem 96 yorumu): "Güncel Diyanet mealleriyle birebir aynı olsun ... Bu kartı da düzelt."
# Eski mealle paylaşılmış kart güncel Diyanet mealiyle bir kez daha; eski anahtar denetimi bunlarda atlanır.
DUZELT = ["19:96"]


def duzelt_items():
    out = []
    for k in DUZELT:
        body, c = R.ayet(k, "Kur'an-ı Kerim")
        out.append({"kind": "single", "cards": [body], "caption": cap(c, R.TAGS["ayet"]), "duzelt": True})
    return out

def tekrar2_items():
    out = []
    for k in TEKRAR2:
        dua = k in DUAS
        body, c = R.ayet(k, "Kur'an'daki Dualar" if dua else "Kur'an-ı Kerim")
        text = f"{ref(k)}.\n\n{c}" + (f"\n\n{AMIN}" if dua else "")
        tags = "#dua #kurandakidualar #rabbena #amin #ayet #kuran #islam #müslüman #hakyol" if dua else R.TAGS["ayet"]
        out.append({"kind": "single", "cards": [body], "caption": cap(text, tags)})
    random.Random(1226).shuffle(out)
    return out


# Kırk Hadis: Peygamberimizin sözü kısa ve tek başına anlaşılır olanlar. Kısas/had içerenler ve
# uzun soru-cevaplı rivayetler (2, 4, 8, 14, 16, 17, 21, 22, 24, 25, 28, 29, 31) dışarıda.
# En uzun tırnak her zaman Peygamberimizin sözü değil: 40'ta en uzunu İbn Ömer'in sözü, 7'de cevabın
# yarısı. Bu ikisi kaynaktaki asıl söz (tur-nawawi metninden aynen).
OVERRIDE = {7: "Din nasihattir (samimiyettir).", 40: "Dünyada tıpkı bir yabancı veya bir yolcu gibi ol."}
HADIS = [1, 3, 5, 7, 9, 11, 12, 13, 15, 18, 20, 23, 26, 27, 30, 32, 34, 39, 40, 41]
# 11-19 analiz: hadis reels'lerinin %40'ı dağıtım almadı (ayet %7, dua %0). Yalnız kısa hadisler, seyrek.
HADIS_MAX = 90


def meal(key):
    v = R.verses(key)
    return " ".join(x[1] for x in v)


# 12-01 kullanıcı onayı: kandil günü 6 reels (bulk.KANDIL_HOURS), "Hayırlı Kandiller" + ayet, cami arka planı.
# Tarihler Diyanet dini günler takvimi (basın: Regaip 10.12.2026, Miraç 4.1.2027, Berat 22.1.2027). Metin Diyanet meali.
# 12-09 kullanıcı: Üç Aylar'ın ilk gecesi (1 Recep 10.12, gece 9'u 10'una bağlayan) ve kandil gecesi yoğunlaştırılsın;
# hedef 10.000 izlenme. Ayetler en çok izlenen/paylaşılanlardan (35:2 2.601, 4:17 2.581, 14:37 2.911, 2:186 3.231) ve
# gönderilmeye uygun aile/dua ayetlerinden. Saatler bulk.KANDIL_HOURS_BY_DAY; en güçlüler 19-21 arasına.
KANDIL = {
    "2026-12-09": ("Üç Aylar", "Üç Aylarınız mübarek olsun.", "#üçaylar #hayırlıüçaylar #recep", ["4:17", "25:74", "35:2", "94:5-6", "50:16"]),
    "2026-12-10": ("Regaip Kandili", "Regaip Kandiliniz mübarek olsun.", "#regaipkandili", ["2:152", "40:60", "13:28", "33:56", "39:53", "2:186", "14:37", "2:201"]),
    "2027-01-04": ("Miraç Kandili", "Miraç Kandiliniz mübarek olsun.", "#miraçkandili", ["17:1", "2:186", "17:80", "33:56", "39:53", "2:201"]),
    "2027-01-22": ("Berat Kandili", "Berat Kandiliniz mübarek olsun.", "#beratkandili", ["2:152", "25:74", "39:53", "33:56", "3:8", "2:201"]),
}
KANDIL_MAX_WORDS = 45  # kart reels'i 6 sn; uzun meal küçülüp okunmaz


def kandil_items():
    out = []
    for day, (kicker, greet, tag, keys) in KANDIL.items():
        for k in keys:
            if merged(k):
                print(f"ELENDİ kandil {k}: birleşik meal")
                continue
            uc = kicker == "Üç Aylar"
            body, c = R.ayet(k, kicker, "Hayırlı Üç Aylar" if uc else "Hayırlı Kandiller")
            if len(c.split("\n")[0].split()) > KANDIL_MAX_WORDS:
                print(f"ELENDİ kandil {k}: uzun")
                continue
            out.append({"kind": "single", "slot": "kandil", "date": day, "bg": "cami", "cards": [body],
                        "caption": cap(f"{greet}\n\n{c}\n\nBu {'' if uc else 'kandil '}mesajı{'' if uc else 'nı'} sevdiklerinize gönderin.",
                                       f"{tag} #ayet #dua #kuran #islam #hakyol" if uc else
                                       f"{tag} #kandil #hayırlıkandiller #kandilmesajları #üçaylar #ayet #dua #hakyol")})
    return out


# 12-13 kullanıcı: hediye kampanyasının son günü (17 Aralık) bir hatırlatma reels'i; metin yayınlanan kurallarla aynı.
def son_gun():
    body = ('<div class="kicker">Hakyol · Hediye</div><div class="title">Son Gün</div><div class="rule"></div>'
            '<div class="meal">Duanızı bugün saat 23.59&#x27;a kadar hediye gönderimize yazın.</div><div class="rule"></div>'
            '<div class="ref">Hediye: 1 gram altın · Kazanan 18 Aralık&#x27;ta açıklanır</div>')
    caption = ("Hediyemizde son gün: bugün saat 23.59'a kadar.\n\n"
               "Üç Aylar hediyemiz 1 gram altın. Profilimizdeki hediye gönderisine yorum olarak bir dua yazın, duanıza 3 "
               "sevdiğinizi etiketleyin. Bu bir çekiliş değildir, kura yoktur: 17 Aralık 2026 saat 23.59'da en çok kalp alan "
               "dua yorumu kazanır. Tek kelimelik ya da başka yerden kopyalanmış yorumlar değerlendirilmez. Katılım ücretsizdir.\n\n"
               "Kazanan 18 Aralık'ta hikâyemizde açıklanır.\n\n#hakyol #hediye #dua #üçaylar #altın #amin")
    return [{"kind": "single", "slot": "kandil", "date": "2026-12-17", "bg": "cami", "cards": [body], "caption": caption}]


def merged(key):
    """Tek ayetin meali komşusuyla aynıysa (Diyanet birleşik meal) True: kart yanlış ayet numarası gösterir."""
    if "-" in key:
        return False
    sura, n = key.split(":")
    m = meal(key)
    for nb in (int(n) - 1, int(n) + 1):
        try:
            if nb > 0 and meal(f"{sura}:{nb}") == m:
                return True
        except Exception:
            pass
    return False


def checked(keys, pattern):
    out = []
    for k in keys:
        m = meal(k)
        if merged(k):
            print(f"ELENDİ {k}: meal komşu ayetle birleşik")
        elif not re.search(pattern, m, re.I):
            print(f"ELENDİ {k}: tema deseni yok — {m[:80]}")
        elif len(m) > MAX_MEAL:
            print(f"ELENDİ {k}: uzun ({len(m)})")
        else:
            out.append(k)
    return out


def ref(key):
    sura, nums = key.split(":")
    return f"{R.sura_name(sura)} Suresi {nums.replace('-', '–')}. ayet"


def cap(text, tags):
    return f"{text}\n\n{R.follow_caption(text)}\n\n{R.CTA}\n\n{tags}"


def title_card(kicker, title, sub):
    return (f'<div class="kicker">{kicker}</div><div class="title">{title}</div>'
            f'<div class="rule"></div><div class="ref" style="font-size:30px">{sub}</div>')


def end_card():
    return ('<div class="kicker">Hakyol</div><div class="rule"></div>'
            '<div class="meal" style="font-size:48px">Bu hatırlatmayı sevdiklerinize gönderin.</div>'
            '<div class="ref" style="font-size:30px;margin-top:40px">“Hayra vesile olan, onu yapan gibidir.” (Hadis-i&nbsp;Şerif)</div>')


def hadis_items():
    url = "https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions/tur-nawawi.min.json"
    data = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hakyol.app"}), timeout=120))
    by_no = {h["hadithnumber"]: h["text"] for h in data["hadiths"]}
    items = []
    for no in HADIS:
        quotes = re.findall(r"[“\"]([^”\"]{25,})[”\"]", by_no[no])
        text = OVERRIDE.get(no) or re.sub(r"\s+", " ", max(quotes, key=len)).strip()
        if len(text) > HADIS_MAX:
            continue
        body = (f'<div class="kicker">Kırk Hadis · {no}</div><div class="rule"></div>'
                f'<div class="meal">“{text}”</div><div class="ref">(Hadis-i Şerif)</div>')
        items.append({"kind": "single", "cards": [body],
                      "caption": cap(f"“{text}” (Hadis-i Şerif)\n\nKırk Hadis serisi, {no}. hadis.",
                                     "#hadis #hadisişerif #kırkhadis #sünnet #peygamberimiz #islam #müslüman #dua #hakyol")})
    return items


def main():
    # 11-23 kullanıcı: temalar art arda gelmesin (11-22'de 9 reels'in 8'i sabır ayetiydi); temalar sırayla dönüşümlü.
    by_theme = []
    for title, sub, pat, keys in THEMES:
        items = []
        for k in checked(keys, pat):
            body, c = R.ayet(k, "Kur'an-ı Kerim")
            items.append({"kind": "single", "cards": [body], "caption": cap(c, R.TAGS["ayet"])})
        by_theme.append(items)
    # Sırayla dönüşüm yetmedi: eski temalar paylaşıldıkça kalanlar son temalarda kümeleniyor. Sabit tohumla karıştır.
    singles = [x for items in by_theme for x in items]
    random.Random(1123).shuffle(singles)
    duas = []
    for k in checked(DUAS, r"rabb"):
        body, c = R.ayet(k, "Kur'an'daki Dualar")
        duas.append({"kind": "single", "slot": "dua", "cards": [body],
                     "caption": cap(f"Kur'an'daki dualar.\n\n{c}\n\n{AMIN}", "#dua #kurandakidualar #rabbena #amin #ayet #kuran #islam #müslüman #hakyol")})
    random.Random(1124).shuffle(duas)  # yeni dualar sona birikmesin
    sabah = []
    for k in checked(SABAH, SABAH_PAT):
        body, c = R.ayet(k, "Hayırlı Sabahlar")
        sabah.append({"kind": "single", "slot": "sabah", "cards": [body],
                      "caption": cap(f"{MORNING}\n\n{c}", "#hayırlısabahlar #günaydın #hayırlıişler #ayet #kuran #dua #islam #hakyol")})
    hadis = hadis_items()
    seen, uniq = set(), []
    for s in singles:
        if s["caption"] not in seen:
            seen.add(s["caption"])
            uniq.append(s)
    # Akış: 2 ayet, 1 dua; her 12 öğede bir kısa hadis. Sabah öğeleri sona eklenir (bulk.py yalnız sabah seçer).
    queue, i = [], 0
    while uniq or duas or hadis:
        for pool in (uniq, uniq, duas):
            if pool:
                queue.append(pool.pop(0))
        i += 1
        if i % 4 == 0 and hadis:
            queue.append(hadis.pop(0))
    queue = tekrar2_items() + queue  # 12-26: önce ikinci tur (ilk tur tamamen paylaşıldı)
    queue = duzelt_items() + queue  # 12-29: eski mealle paylaşılıp düzeltilen kartlar en önde
    queue += sabah
    test_a, test_b = test_items()
    queue += test_a + test_b + gonder_items() + kandil_items() + tekrar_items() + son_gun()  # 11-30: A kullanılmıyor; B harf harf pasaj, gonder: bulk.PLAN
    for n, q in enumerate(queue):
        q["id"] = f"q{n:03d}"
    # 12-29: meal güncel Diyanet mealine geçti; açıklamaların ilk paragrafı değişti. Daha önce eski metinle paylaşılan
    # ayet yeniden "taze" sayılmasın diye eski metinli açıklamanın anahtarı da tutulur (bulk.choose ikisine bakar).
    import bulk
    for q in queue:
        if q.get("duzelt"):
            continue
        for new, old in R.ESKI.items():
            if new in q["caption"]:
                q["eski"] = bulk.key(q["caption"].replace(new, old, 1))
                break
    (HERE / "queue.json").write_text(json.dumps(queue, ensure_ascii=False, indent=0))
    kinds = lambda f: sum(1 for q in queue if f(q))
    print(f"{len(queue)} reels: {kinds(lambda q: q.get('slot') == 'dua')} dua, {kinds(lambda q: q.get('slot') == 'sabah')} sabah, "
          f"{kinds(lambda q: 'Kırk Hadis' in q['caption'])} hadis, {len(queue) - kinds(lambda q: q.get('slot') or 'Kırk Hadis' in q['caption'])} ayet")


if __name__ == "__main__":
    main()
