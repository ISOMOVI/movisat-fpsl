// Sonda de 18/12 (tarde): as entregas das quatro frentes no painel publicado. NAO GRAVA: toda escrita e abortada e contada.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_tudo_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
const txt = (s) => (s || '').replace(/\s+/g, ' ').trim();
(async () => {
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
  const p = await ctx.newPage(); const erros = []; const escritas = [];
  p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
  p.on('response', (r) => { if (r.status() >= 400 && r.url().includes('/api/') && !r.url().includes('/api/eu/jornada')) erros.push('HTTP ' + r.status() + ' ' + new URL(r.url()).pathname); });
  await p.route('**/api/**', (r) => { const q = r.request(); const c = new URL(q.url()).pathname;
    if (c === '/api/eu/jornada') return r.abort();
    if (q.method() !== 'GET') { escritas.push(q.method() + ' ' + c); return r.abort(); }
    return r.continue(); });
  const ir = async (rota, espera = 3500) => { await p.goto(BASE + rota, { waitUntil: 'load' }); await p.waitForTimeout(espera); };

  // 1) Financeiro: card fechado e aberto
  await ir('/paineis/financeiro');
  const cards = await p.locator('.coluna .card').allInnerTexts();
  console.log('FIN cards:', cards.length);
  cards.slice(0, 3).forEach((c, i) => console.log('  card', i, txt(c).slice(0, 300)));
  await p.screenshot({ path: P + '/fin.png' });
  if (cards.length) { await p.locator('.coluna .card .card__os').first().click(); await p.waitForTimeout(3000);
    const ck = p.locator('[aria-label="Checklist do Financeiro"]');
    console.log('FIN checklist no card aberto:', await ck.count() ? txt(await ck.innerText()).slice(0, 400) : 'NAO APARECEU');
    await p.screenshot({ path: P + '/fin_aberto.png' }); await p.keyboard.press('Escape'); await p.waitForTimeout(500); }

  // 2) Servico dos tecnicos: card aberto da Movimentacao, filtro e fechar
  await ir('/paineis/servico-dos-tecnicos', 4500);
  const abrir = p.locator('.coluna .card button, .coluna article button').first();
  console.log('SERV cards:', await p.locator('.coluna article').count());
  if (await abrir.count()) { await abrir.click(); await p.waitForTimeout(1500);
    const sel = await p.evaluate(() => [...document.querySelectorAll('select')].map((s) => [...s.options].map((o) => o.text.trim()).join(' / ')).filter((x) => /pedido|aprova/i.test(x)));
    console.log('SERV seletor de data:', JSON.stringify(sel));
    const x = await p.evaluate(() => [...document.querySelectorAll('button')].filter((b) => /^(×|✕|x)$/i.test(b.innerText.trim()) || /fechar/i.test(b.getAttribute('aria-label') || '')).length);
    console.log('SERV botoes X/fechar visiveis:', x);
    await p.screenshot({ path: P + '/serv.png' });
    const marca = p.locator('input[type="checkbox"]').first();
    if (await marca.count()) { await marca.check({ force: true }).catch(() => {}); await p.waitForTimeout(300); }
    await p.mouse.click(5, 5); await p.waitForTimeout(600);
    console.log('SERV clique fora depois de marcar:', txt(await p.evaluate(() => document.body.innerText.match(/Manter as alterações\?[^\n]*/)?.[0] || 'sem pergunta')));
    await p.screenshot({ path: P + '/serv_pergunta.png' }); }

  // 3) Minha conta: perfil de cores e tema
  await ir('/config/minha-conta', 4000);
  const corpo = await p.evaluate(() => document.body.innerText);
  for (const k of ['Movisat', 'Grafite', 'Neon', 'Fosco', 'Brilhante', 'Matiz', 'Intensidade', 'Claridade', 'Legibilidade', 'Tema']) console.log('CONTA tem', k, ':', corpo.includes(k));
  console.log('CONTA trava de cor com tema:', await p.locator('.conta__aparencia--travada').count());
  await p.screenshot({ path: P + '/conta.png', fullPage: true });

  // 4) Contratual abre e um card abre sem erro
  await ir('/paineis/contratual');
  if (await p.locator('.coluna .card .card__os').count()) { await p.locator('.coluna .card .card__os').first().click(); await p.waitForTimeout(2500);
    console.log('CONTR rodape:', JSON.stringify(await p.evaluate(() => [...document.querySelectorAll('.modal__agir button, .modal__agir a')].map((b) => b.innerText.trim()).filter(Boolean)))); await p.keyboard.press('Escape'); }

  // 5) Operacao: botoes do topo
  await ir('/paineis/operacao', 6000);
  console.log('OP topo:', JSON.stringify(await p.evaluate(() => [...document.querySelectorAll('button')].map((b) => b.innerText.trim()).filter((t) => /grupo|improdutiva/i.test(t)))));

  // 6) Estoque > Compras: o texto novo
  await ir('/estoque/compras');
  console.log('ESTOQUE link:', JSON.stringify(await p.evaluate(() => [...document.querySelectorAll('a')].map((a) => a.innerText.trim()).filter((t) => /Compras/.test(t)))));
  console.log('ESCRITAS (abortadas):', JSON.stringify(escritas));
  console.log('ERROS:', JSON.stringify(erros));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
