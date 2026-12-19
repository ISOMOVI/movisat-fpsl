// Sonda da Visita improdutiva (18/12): botao e modal no Painel operacional, e o card na coluna do Financeiro. NAO GRAVA: o POST e respondido aqui.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_vis_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
(async () => {
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
  const p = await ctx.newPage(); const erros = []; const posts = [];
  p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
  await p.route('**/api/**', async (r) => {
    const q = r.request(); const caminho = new URL(q.url()).pathname;
    if (caminho === '/api/eu/jornada') return r.abort();
    if (q.method() !== 'GET') {
      posts.push(q.method() + ' ' + caminho + ' ' + (q.postData() || '').slice(0, 300));
      if (caminho === '/api/paineis/operacao/visita-improdutiva') { const c = JSON.parse(q.postData()); return r.fulfill({ status: 201, json: { ok: true, card_id: 0, numeros: c.numeros, etapa: 'Nova solicitação', painel: 'financeiro' } }); }
      return r.abort();
    }
    return r.continue();
  });
  await p.goto(BASE + '/paineis/operacao', { waitUntil: 'load' }); await p.waitForTimeout(6000);
  const topo = await p.evaluate(() => [...document.querySelectorAll('button')].filter((b) => /Mover em grupo|Visita improdutiva/.test(b.innerText)).map((b) => { const c = b.getBoundingClientRect(); return b.innerText.trim() + ' @' + Math.round(c.x) + ',' + Math.round(c.y) + ' ' + Math.round(c.width) + 'x' + Math.round(c.height); }));
  console.log('BOTOES DO TOPO', JSON.stringify(topo));
  const os = await p.evaluate(() => [...document.querySelectorAll('.card__os')].map((b) => (b.innerText.match(/OS (\d+)/) || [])[1]).filter(Boolean).slice(0, 2));
  console.log('OS DO QUADRO USADAS', JSON.stringify(os));
  await p.locator('[data-e="visita-improdutiva"]').click(); await p.waitForTimeout(600);
  const botao = p.locator('[data-e="vim-abrir"]');
  console.log('MODAL abriu:', await p.locator('#vim-titulo').innerText(), '| botao travado no inicio:', await botao.isDisabled());
  await p.locator('input[name="vim-os"]').fill(os.join(', ') + ', 99918103, abc'); await p.waitForTimeout(300);
  console.log('COM LIXO:', (await p.locator('.modal__caixa .aviso--erro').first().innerText()).trim(), '| travado:', await botao.isDisabled());
  await p.locator('input[name="vim-os"]').fill(os.join(', ') + ', 99918103'); await p.waitForTimeout(300);
  console.log('LISTA', JSON.stringify(await p.locator('.vim__item').allInnerTexts()));
  await p.locator('textarea[name="vim-observacao"]').fill('teste da sonda');
  const cx = await p.locator('.vim__caixa').boundingBox(); console.log('CAIXA', JSON.stringify(cx), '| cabe na tela:', cx.y >= 0 && cx.y + cx.height <= 900);
  await p.screenshot({ path: P + '/modal.png' });
  await botao.click(); await p.waitForTimeout(600);
  console.log('DEPOIS DE ABRIR:', (await p.locator('.vim__feito').innerText()).replace(/\s+/g, ' '));
  console.log('PEDIDOS DE ESCRITA', JSON.stringify(posts));
  await p.keyboard.press('Escape'); await p.waitForTimeout(300);
  console.log('ESC fecha:', (await p.locator('#vim-titulo').count()) === 0);

  // o card de verdade (criado pelo script de teste) na coluna do Financeiro
  await p.locator('a[href="/paineis/financeiro"]').first().click(); await p.waitForTimeout(4000);
  const col = p.locator('.coluna[aria-label="Nova solicitação"]');
  console.log('FINANCEIRO Nova solicitacao:', JSON.stringify((await col.locator('.card').allInnerTexts()).map((t) => t.replace(/\s+/g, ' ').slice(0, 260))));
  await p.screenshot({ path: P + '/financeiro.png' });
  if (await col.locator('.card').count()) { await col.locator('.card__os').first().click(); await p.waitForTimeout(2500);
    console.log('CARD ABERTO:', (await p.locator('.modal__caixa').first().innerText()).replace(/\s+/g, ' ').slice(0, 520));
    console.log('RODAPE', JSON.stringify(await p.evaluate(() => [...document.querySelectorAll('.modal__agir button, .modal__agir a')].map((b) => b.innerText.trim()).filter(Boolean))));
    await p.screenshot({ path: P + '/card_aberto.png' }); }
  console.log('ERROS DE SCRIPT', JSON.stringify(erros));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
