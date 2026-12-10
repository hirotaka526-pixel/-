// 使い方: node build.js <fontsourceのnode_modulesディレクトリ> ch01
// 例: npm i @fontsource/noto-sans-jp を済ませた node_modules を渡す
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

(async () => {
  const fontDir = path.resolve(process.argv[2]);
  const name = process.argv[3] || 'ch01';
  const here = __dirname;
  const links = [400, 500, 700]
    .map(w => `<link rel="stylesheet" href="file://${fontDir}/@fontsource/noto-sans-jp/${w}.css">`)
    .concat([500, 600].map(w => `<link rel="stylesheet" href="file://${fontDir}/@fontsource/noto-serif-jp/${w}.css">`))
    .join('\n');
  const html = fs.readFileSync(path.join(here, `${name}.html`), 'utf8').replace('<!--FONTS-->', links);
  const tmp = path.join(here, `.${name}.build.html`);
  fs.writeFileSync(tmp, html);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + tmp, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  const out = path.join(here, '..', 'pdf', `${name}.pdf`);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await page.pdf({ path: out, preferCSSPageSize: true, printBackground: true });
  await browser.close();
  fs.unlinkSync(tmp);
  console.log('wrote', out);
})();
