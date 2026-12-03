#!/usr/bin/env node
// SEO budama (12-03). Tüm sayfa üreticilerinden SONRA çalışır (pages.yml).
//
// Neden: 11-27'de Google gösterimleri ~4k/gün'den ~5'e düştü (ceza yok, algoritmik).
// 4.103 şablon sayfanın yalnız 404'ü 11-01..11-26 arasında >=10 gösterim almıştı;
// her şehir için neredeyse aynı 3-4 sayfa (vakit/imsakiye/kıble/cuma) "seri üretim" sinyali.
//
// Kural — indekste kalır:
//   1. data/seo-keep.json'daki yollar (>=10 gösterim)
//   2. hub sayfaları: altında başka sayfa olan her yol (bölüm kökleri, il/ülke sayfaları)
//   3. tek sayfalık bölümler (dil öneki hariç tek parça yol: /hicri-takvim/, /id/widget-jadwal-sholat/)
//   4. imsakiye sayfası, ilgili şehrin vakit sayfası kaldıysa (Ramazan 2027 için)
// Diğerleri: <meta name="robots" content="noindex,follow"> + site haritasından çıkar.
// Sayfalar silinmez, açılmaya ve iç bağlantı taşımaya devam eder.
//
// Kullanım: node scripts/seo-prune.js [--dry]
"use strict";
const fs = require("fs");
const path = require("path");

const ROOT = path.join(__dirname, "..");
const SITE = "https://hakyol.app";
const SITEMAPS = ["sitemap-namaz.xml", "sitemap-world.xml"];
const LANG = new Set(["id", "ur", "bn", "fa", "ar", "de", "en"]);
// imsakiye kökü -> aynı dildeki vakit kökü
const IMSAKIYE = {
  "/imsakiye/": "/namaz-vakitleri/",
  "/id/jadwal-imsakiyah/": "/id/jadwal-sholat/",
  "/ur/ramzan-timings/": "/ur/namaz-ke-auqat/",
  "/bn/ramadan-calendar/": "/bn/namaz-er-somoy/",
  "/fa/ramazan/": "/fa/owghat-sharei/",
  "/ar/imsakiya/": "/ar/mawaqit-al-salat/",
};
const NOINDEX = '<meta name="robots" content="noindex,follow">';
const dry = process.argv.includes("--dry");

const keepList = new Set(JSON.parse(fs.readFileSync(path.join(ROOT, "data/seo-keep.json"), "utf8")).paths);
const fileOf = (u) => path.join(ROOT, u, "index.html");

const MARK = "<!-- seo-prune -->";
const maps = SITEMAPS.map((name) => {
  const xml = fs.readFileSync(path.join(ROOT, name), "utf8");
  // Hub tespiti budanmamış haritaya dayanır; ikinci çalıştırma fazladan sayfa budardı.
  if (xml.includes(MARK)) { console.log(`seo-prune: ${name} zaten budanmış, atlandı`); process.exit(0); }
  const urls = [...xml.matchAll(/<loc>https:\/\/hakyol\.app(.*?)<\/loc>/g)].map((m) => m[1]);
  return { name, xml, urls };
});
const all = maps.flatMap((m) => m.urls);
const allSet = new Set(all);

const isHub = (u) => all.some((o) => o !== u && o.startsWith(u));
const isSingle = (u) => {
  const seg = u.split("/").filter(Boolean);
  if (LANG.has(seg[0])) seg.shift();
  return seg.length <= 1;
};
const baseKeep = (u) => keepList.has(u) || isHub(u) || isSingle(u);

// imsakiye sayfasının bağlı olduğu vakit sayfası: önce aynı slug, yoksa sayfadaki ilk vakit bağlantısı
function prayerOf(u) {
  const root = Object.keys(IMSAKIYE).find((r) => u.startsWith(r));
  if (!root) return null;
  const guess = IMSAKIYE[root] + u.slice(root.length);
  if (allSet.has(guess)) return guess;
  const f = fileOf(u);
  if (!fs.existsSync(f)) return null;
  const re = new RegExp(`href="(${IMSAKIYE[root].replace(/\//g, "\\/")}[^"#?]+)"`);
  const m = fs.readFileSync(f, "utf8").match(re);
  return m ? m[1] : null;
}

const keep = new Set();
for (const u of all) {
  if (baseKeep(u)) { keep.add(u); continue; }
  const p = prayerOf(u);
  if (p && baseKeep(p)) keep.add(u);
}

let noindexed = 0, missing = 0;
for (const u of all) {
  if (keep.has(u)) continue;
  const f = fileOf(u);
  if (!fs.existsSync(f)) { missing++; continue; }
  const html = fs.readFileSync(f, "utf8");
  if (html.includes('name="robots"')) { noindexed++; continue; }
  const out = html.replace(/<head>/i, `<head>${NOINDEX}`);
  if (out === html) throw new Error(`<head> bulunamadı: ${u}`);
  if (!dry) fs.writeFileSync(f, out);
  noindexed++;
}

for (const m of maps) {
  let xml = m.xml.replace(/\s*<url>(?:(?!<\/url>)[\s\S])*?<loc>https:\/\/hakyol\.app(.*?)<\/loc>[\s\S]*?<\/url>/g,
    (block, u) => (keep.has(u) ? block : ""));
  const left = (xml.match(/<loc>/g) || []).length;
  xml = xml.replace("</urlset>", `${MARK}\n</urlset>`);
  if (!dry) fs.writeFileSync(path.join(ROOT, m.name), xml);
  console.log(`${m.name}: ${m.urls.length} -> ${left}`);
}

const bySection = {};
for (const u of all) {
  const seg = u.split("/").filter(Boolean);
  const k = LANG.has(seg[0]) ? `${seg[0]}/${seg[1] || ""}` : seg[0];
  const s = (bySection[k] ||= [0, 0]);
  s[0]++; if (keep.has(u)) s[1]++;
}
for (const [k, [t, kept]] of Object.entries(bySection).sort((a, b) => b[1][0] - a[1][0])) console.log(`  ${k.padEnd(28)} ${String(t).padStart(5)} kalan ${kept}`);
console.log(`seo-prune: ${all.length} sayfa, indekste ${keep.size}, noindex ${noindexed}${missing ? `, dosyası yok ${missing}` : ""}${dry ? " (dry)" : ""}`);
