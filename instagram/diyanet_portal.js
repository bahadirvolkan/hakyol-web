// Diyanet Kur'an portalı (kuran.diyanet.gov.tr), meal kaynağı "Diyanet İşleri Başkanlığı": sayfa sayfa ekranda görünen meal metni.
// Kullanım: CH=<chrome> node diyanet_portal.js <çıktı.json> [ilk=1] [son=604]  (bkz. diyanet_meal.py)
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const OUT = process.argv[2], FROM = process.argv[3] !== undefined ? +process.argv[3] : 1, TO = +process.argv[4] || 604;
(async () => {
  const b = await puppeteer.launch({ executablePath: process.env.CH, headless: 'new', args: ['--no-sandbox'] });
  const p = await b.newPage();
  await p.setViewport({ width: 1280, height: 1800 });
  const click = l => p.evaluate(l => { const el = [...document.querySelectorAll('button,[role=button],label,li,div,span')].find(e => (e.getAttribute('aria-label') || e.innerText || '').trim() === l); if (el) { el.click(); return true } return false }, l);
  await p.goto('https://kuran.diyanet.gov.tr/kuran?page=1&mode=kuran-meal', { waitUntil: 'networkidle2', timeout: 60000 });
  await sleep(2500); await click('Görünüm ayarları'); await sleep(1500); await click('Diyanet İşleri Başkanlığı'); await sleep(2000);
  await p.keyboard.press('Escape');
  const data = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT)) : {};
  for (let n = FROM; n <= TO; n++) {
    if (data['p' + n]) continue;
    let rows = [], src = [];
    for (let t = 0; t < 3 && !rows.length; t++) {
      try {
        await p.goto(`https://kuran.diyanet.gov.tr/kuran?page=${n}&mode=kuran-meal`, { waitUntil: 'networkidle2', timeout: 60000 });
        await sleep(1200);
        ({ rows, src } = await p.evaluate(() => ({
          rows: [...document.querySelectorAll('[data-meal-ayet-ids][title]')].map(e => {
            const c = e.cloneNode(true); c.querySelectorAll('[class*=verseNum]').forEach(x => x.remove());
            c.querySelectorAll('sup').forEach(x => x.remove());
            return { t: e.getAttribute('title'), ids: e.getAttribute('data-meal-ayet-ids'), x: c.innerText.trim() };
          }),
          src: [...document.querySelectorAll('*')].filter(e => e.children.length === 0).map(e => (e.innerText || '').trim()).filter(t => /^(DİYANET|KURAN YOLU|ELMALILI)/.test(t)),
        })));
      } catch (e) { await sleep(3000); }
    }
    data['p' + n] = { src, rows };
    fs.writeFileSync(OUT, JSON.stringify(data));
    if (n % 25 === 0) console.log('sayfa', n, rows.length, src[0]);
    await sleep(500);
  }
  await b.close();
})();
