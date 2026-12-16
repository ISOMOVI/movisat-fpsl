// Depois de publicar o bundle publico novo: um formulario que JA existia continua abrindo? E a pagina do checklist com link invalido? So le.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
(async () => {
  const slug = process.argv[2];
  const nav = await chromium.launch(); const p = await (await nav.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  const erros = []; p.on('pageerror', (e) => erros.push(String(e).slice(0, 160)));
  await p.goto('https://forms.movisat.com.br/f/' + slug, { waitUntil: 'load' }); await p.waitForTimeout(2500);
  console.log('formulário', slug, '->', JSON.stringify({ titulo: await p.title(), campos: await p.locator('input, select, textarea').count(), botoes: await p.locator('button').count(), ehChecklist: await p.locator('.ck').count(), texto: (await p.locator('body').innerText()).replace(/\s+/g, ' ').slice(0, 110) }));
  await p.goto('https://forms.movisat.com.br/f/checklist?c=linkquenaoexiste000000000000', { waitUntil: 'load' }); await p.waitForTimeout(2000);
  console.log('checklist com link inválido ->', (await p.locator('body').innerText()).replace(/\s+/g, ' ').slice(0, 110));
  console.log('erros de página:', JSON.stringify(erros)); await nav.close();
})().catch((e) => { console.error('SONDA FALHOU', String(e).slice(0, 300)); process.exit(1); });
