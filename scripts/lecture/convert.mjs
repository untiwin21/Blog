import { readFile, writeFile } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';

const [mode, input, output, ...args] = process.argv.slice(2);
if (!input || !output || !['pdf-to-draft', 'blog-to-outline', 'slides-to-draft'].includes(mode)) {
  throw new Error('Usage: convert.mjs <pdf-to-draft|blog-to-outline|slides-to-draft> input output [series] [title]');
}
const [series, heading] = args;
const source = await readFile(input, mode === 'pdf-to-draft' ? undefined : 'utf8');
const frontmatter = /^---\r?\n([\s\S]*?)\r?\n---\r?\n/;
if (mode === 'blog-to-outline') {
  const meta = source.match(frontmatter)?.[1] ?? '';
  const title = meta.match(/^title:\s*["']?(.+?)["']?$/m)?.[1] ?? heading ?? 'Lecture outline';
  const body = source.replace(frontmatter, '');
  const sections = body.split(/^##\s+/m).slice(1).map(section => {
    const newline = section.indexOf('\n');
    return { title: newline < 0 ? section.trim() : section.slice(0, newline).trim(),
      sourceText: newline < 0 ? '' : section.slice(newline + 1).trim() };
  });
  await writeFile(output, JSON.stringify({ title, requiresEditorReview: true, sections }, null, 2), { flag: 'wx' });
} else {
  if (!/^[a-z-]+\/[a-z0-9-]+$/.test(series ?? '')) throw new Error('Choose an existing blog series id: category/series.');
  const data = mode === 'slides-to-draft' ? JSON.parse(source) : null;
  const title = heading || data?.title;
  if (!title) throw new Error('Choose a blog draft title.');
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' }).format(new Date());
  const initial = `---\ntitle: ${JSON.stringify(title)}\ndate: ${today}\nseries: ${series}\ndraft: true\n---\n\n`;
  let sections;
  if (data) {
    sections = data.slides.map(slide => `## ${slide.title}\n\n${slide.message}\n\n${(slide.body ?? []).join('\n\n')}\n\n${(slide.math ?? []).map(math => '$$\n' + math + '\n$$').join('\n\n')}${slide.source ? '\n\n[' + slide.source.label + '](' + slide.source.url + ')' : ''}`);
  } else {
    const pages = execFileSync('pdftotext', ['-layout', input, '-'], { encoding: 'utf8', timeout: 30_000, maxBuffer: 8 * 1024 * 1024 });
    sections = pages.split('\f').filter(page => page.trim()).map((page, index) =>
      `## PDF ${index + 1}쪽\n\n~~~text\n${page.trim().replace(/^~~~+/gm, ' ~~~')}\n~~~`);
  }
  const note = '> 편집용 초안. 원본과 대조한 후 재구성하고, 수식·그림·출처를 확인한다.';
  await writeFile(output, initial + note + '\n\n' + sections.join('\n\n') + '\n', { flag: 'wx' });
}
