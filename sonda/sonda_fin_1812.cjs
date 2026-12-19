// Sonda do Financeiro (18/12): colunas novas, "Concluir" e "Finalizar" que confirma. NAO GRAVA: todo POST e abortado e contado.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_fin_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
(async () => {
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
  const p = await ctx.newPage(); const erros = []; const posts = [];
  p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
  await p.route('**/api/eu/jornada', (r) => r.abort());
  p.on('response', (r) => { if (r.status() >= 400) console.log('HTTP', r.status(), new URL(r.url()).pathname); });
  p.on('framenavigated', (f) => { if (f === p.mainFrame()) console.log('NAV', new URL(f.url()).pathname); });
  let fingir = null;   // titulo da etapa que a ficha do card deve dizer
  await p.route('**/api/**', async (r) => {
    const q = r.request();
    if (new URL(q.url()).pathname === '/api/eu/jornada') return r.abort();
    if (q.method() !== 'GET') { posts.push(q.method() + ' ' + new URL(q.url()).pathname); return r.abort(); }
    if (fingir && /\/api\/paineis\/operacao\/chamado\/\d+$/.test(new URL(q.url()).pathname)) {
      const resp = await r.fetch(); const j = await resp.json();
      const alvo = (j.etapas || []).find((e) => e.titulo === fingir);
      if (alvo && j.card) j.card.etapa_id = alvo.id;
      return r.fulfill({ response: resp, json: j });
    }
    return r.continue();
  });
  await p.goto(BASE + '/paineis/financeiro', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  if (!/financeiro/.test(p.url())) { console.log('primeira carga caiu em', new URL(p.url()).pathname, '- entrando pelo menu'); await p.locator('a[href="/paineis/financeiro"]').first().click(); await p.waitForTimeout(3500); }
  const colunas = await p.evaluate(() => [...document.querySelectorAll('.coluna')].map((c) => c.getAttribute('aria-label') + ' [' + (c.querySelector('.coluna__conta')?.innerText || '').trim() + ']'));
  console.log('COLUNAS', JSON.stringify(colunas));
  if (!colunas.length) { console.log('ONDE', await p.evaluate(() => location.pathname + ' | ' + document.body.innerText.replace(/\s+/g, ' ').slice(0, 400))); console.log('ESCRITAS', JSON.stringify(posts), 'ERROS', JSON.stringify(erros)); }
  await p.screenshot({ path: P + '/quadro.png' });
  const abrir = async () => { await p.locator('.coluna[aria-label="Aguardando Datascope + Oficina"] .card__os').first().click(); await p.waitForTimeout(2500); };
  const rodape = () => p.evaluate(() => [...document.querySelectorAll('.modal__agir button, .modal__agir a')].map((b) => b.innerText.trim()).filter(Boolean));
  const fechar = async () => { await p.keyboard.press('Escape'); await p.waitForTimeout(500); };

  // 1) o card como ele esta de verdade: sem Concluir, Finalizar com a pergunta de sempre
  await abrir();
  console.log('REAL rodape', JSON.stringify(await rodape()));
  await p.locator('.modal__agir button', { hasText: /^\s*Finalizar\s*$/ }).click(); await p.waitForTimeout(400);
  console.log('REAL pergunta', JSON.stringify(await rodape()), '| confirma?', await p.locator('[data-e="confirmar-dados-corretos"]').count());
  await fechar();

  // 2) a ficha dizendo "Nova solicitacao": o Concluir aparece e pede o mover certo
  fingir = 'Nova solicitação'; await abrir();
  const c = p.locator('[data-e="concluir"]');
  console.log('NOVA rodape', JSON.stringify(await rodape()), '| concluir visivel:', await c.count() ? await c.isVisible() : false);
  if (await c.count()) { const cx = await c.boundingBox(); console.log('NOVA concluir caixa', JSON.stringify(cx)); await p.screenshot({ path: P + '/concluir.png' }); await c.click(); await p.waitForTimeout(800); }
  await fechar();

  // 3) a ficha dizendo "Dados corretos": o Finalizar so confirma
  fingir = 'Dados corretos'; await abrir();
  await p.locator('.modal__agir button', { hasText: /^\s*Finalizar\s*$/ }).click(); await p.waitForTimeout(400);
  const conf = p.locator('[data-e="confirmar-dados-corretos"]');
  console.log('DADOS pergunta:', await conf.count() ? (await conf.innerText()).replace(/\s+/g, ' ') : 'NAO APARECEU', '| rodape', JSON.stringify(await rodape()));
  await p.screenshot({ path: P + '/dados_corretos.png' });
  await p.locator('[data-e="confirmar-dados-corretos"] button', { hasText: 'Confirmar' }).click(); await p.waitForTimeout(800);
  console.log('PEDIDOS DE ESCRITA (todos abortados)', JSON.stringify(posts));
  console.log('ERROS DE SCRIPT', JSON.stringify(erros));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
