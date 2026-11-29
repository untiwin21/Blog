import { readFile, mkdir, writeFile, rm, mkdtemp } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { resolve, dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';
import katex from 'katex';
import { chromium } from 'playwright-core';

const [input, dest] = process.argv.slice(2);
if (!input || !dest?.endsWith('.pdf')) {
  throw new Error('Usage: node scripts/lecture/print.mjs slides.json output.pdf');
}
const theme = JSON.parse(await readFile(new URL('DESIGN_SYSTEM.json', import.meta.url), 'utf8'));
const data = JSON.parse(await readFile(input, 'utf8'));
const text = (value, max) => typeof value === 'string' && value.trim() && value.length <= max;
const isDiagram = value => Array.isArray(value) && value.length >= 2 && value.length <= 4 && value.every(node => text(node, 36));
const isWebSource = value => {
  try { return new URL(value.url).protocol === 'https:' && text(value.label, 100); }
  catch { return false; }
};
if (data.profile !== theme.profile || !text(data.title, 90) ||
    !Array.isArray(data.slides) || !data.slides.length || data.slides.length > 100 ||
    !data.slides.every(slide => text(slide.title, 90) && text(slide.message, 115) &&
      (!slide.body || (Array.isArray(slide.body) && slide.body.length <= 3 && slide.body.every(row => text(row, 190)))) &&
      (!slide.math || (Array.isArray(slide.math) && slide.math.length <= 2 && slide.math.every(row => text(row, 400)))) &&
      (!slide.diagram || isDiagram(slide.diagram)) &&
      (!slide.source || isWebSource(slide.source)))) {
  throw new Error('Check the personal-lecture profile, slide fields, sources, and text lengths.');
}
const escape = value => value.replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[character]));
const css = new URL('../../node_modules/katex/dist/katex.min.css', import.meta.url);
const output = resolve(dest);
await mkdir(dirname(output), { recursive: true });
const htmlPath = output.replace(/\.pdf$/, '.html');
const slides = data.slides.map((slide, index) => {
  const cover = index === 0;
  const formulas = (slide.math ?? []).map(formula =>
    '<div class="formula">' + katex.renderToString(formula, { displayMode: true, throwOnError: true }) + '</div>').join('');
  const diagram = slide.diagram?.length
    ? '<ol class="diagram" aria-label="Concept sequence">' + slide.diagram.map(node => '<li>' + escape(node) + '</li>').join('') + '</ol>'
    : '';
  const body = (slide.body ?? []).map(row => '<p>' + escape(row) + '</p>').join('');
  return `<section class="${cover ? 'cover' : 'slide'}" data-page="${index + 1}">
    <header>${escape(slide.title)}</header>
    <main><div><h1>${escape(cover ? data.title : slide.message)}</h1>${cover ? '<p>' + escape(slide.message) + '</p>' : ''}${body}</div>${formulas}${diagram}</main>
    <footer><span>${index + 1}</span><span>${slide.source ? `<a href="${escape(slide.source.url)}">${escape(slide.source.label)}</a>` : escape(data.title)}</span></footer>
  </section>`;
}).join('\n');
const html = `<!doctype html><html lang="en"><meta charset="utf-8"><link rel="stylesheet" href="${css.href}">
<title>${escape(data.title)}</title><style>
@page {size:${theme.widthPt}pt ${theme.heightPt}pt;margin:0}
*{box-sizing:border-box}body{margin:0;font-family:${theme.font};color:${theme.ink};print-color-adjust:exact}
section{width:${theme.widthPt}pt;height:${theme.heightPt}pt;padding:36pt 56pt 29pt;display:grid;grid-template-rows:auto minmax(0,1fr) auto;break-after:page;background:${theme.paper}}
section:last-child{break-after:auto}
header,footer{display:flex;justify-content:space-between;border-bottom:1px solid currentColor;color:${theme.accent};padding-bottom:10pt;font-weight:700;font-size:18pt}
footer{border-bottom:0;border-top:1px solid currentColor;padding:10pt 0 0;font-size:12pt;color:${theme.muted}}a{color:inherit}
main{padding:32pt 0;align-self:stretch;display:flex;flex-direction:column;justify-content:center;gap:16pt;overflow-wrap:break-word}
h1{font-size:31pt;line-height:1.1;margin:0 0 16pt}p{font-size:19pt;line-height:1.36;margin:8pt 0}
.formula{background:#e4f2ed;border-left:3pt solid ${theme.accent};padding:9pt 16pt;font-size:21pt}
.katex-display{margin:.35em 0}
.diagram{margin:4pt 0 0;padding:0;display:flex;justify-content:space-between;gap:20pt;list-style:none}
.diagram li{flex:1;position:relative;padding:9pt;text-align:center;border:1pt solid currentColor;border-radius:4pt;font-size:15pt;color:inherit}
.diagram li:not(:last-child)::after{content:"→";position:absolute;left:100%;width:20pt;text-align:center}
.cover .diagram{grid-column:1/-1}
.cover{background:${theme.cover};color:${theme.paper}}.cover header,.cover footer{color:${theme.mint}}
.cover main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:center;gap:28pt}
.cover h1{font-size:44pt}.cover .formula{color:${theme.ink};font-size:17pt}
</style><body>${slides}<script>
document.fonts.ready.then(() => {
  const broken = [...document.querySelectorAll('section')].filter(section => {
    const main = section.querySelector('main');
    return main.scrollHeight > main.clientHeight + 2 || main.scrollWidth > main.clientWidth + 2;
  }).map(section => section.dataset.page);
  document.body.dataset.qa = broken.length ? 'overflow-' + broken.join(',') : 'fit';
});
</script></body></html>`;
await writeFile(htmlPath, html, 'utf8');
const temp = await mkdtemp(join(tmpdir(), 'tw-lecture-'));
try {
  const executablePath = process.env.LECTURE_CHROMIUM;
  const browser = await chromium.launch({
    ...(executablePath ? { executablePath } : {}),
    args: ['--disable-gpu', '--disable-background-networking', ...(process.env.LECTURE_CHROMIUM_SINGLE_PROCESS === '1' ? ['--no-zygote', '--single-process', '--disable-software-rasterizer'] : [])],
  });
  const pdf = join(temp, 'checked.pdf');
  try {
    const page = await browser.newPage();
    await page.route(/^https?:/, route => route.abort());
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'load', timeout: 30000 });
    await page.waitForFunction(() => document.body.dataset.qa, { timeout: 30000 });
    if (await page.locator('body').getAttribute('data-qa') !== 'fit') {
      throw new Error('HTML page layout did not pass overflow checks. Inspect the generated HTML.');
    }
    await page.pdf({ path: pdf, preferCSSPageSize: true, printBackground: true, timeout: 30000 });
  } finally {
    await browser.close();
  }
  const report = execFileSync('pdfinfo', [pdf], { encoding: 'utf8', timeout: 10000 });
  if (Number(report.match(/^Pages:\s+(\d+)/m)?.[1]) !== data.slides.length ||
      !report.includes(`Page size:       ${theme.widthPt} x ${theme.heightPt} pts`)) {
    throw new Error('Printed PDF failed page count or 16:9 size checks.');
  }
  await writeFile(output, await readFile(pdf));
  console.log(`Rendered and checked ${data.slides.length} slides.`);
} finally {
  await rm(temp, { recursive: true, force: true });
}
