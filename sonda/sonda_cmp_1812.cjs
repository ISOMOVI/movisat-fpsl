// Sonda de Compras como aba do Financeiro (18/12). NAO GRAVA: toda escrita e abortada e contada.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_cmp_1812';
(async () => {
  const nav = await chromium.launch();
  for (const quem of ['a', 'b']) {
    const tok = fs.readFileSync(`${P}/${quem}.token`, 'utf8').trim();
    const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
    const p = await ctx.newPage(); const erros = []; const escritas = [];
    p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
    await p.route('**/api/**', (r) => {
      const q = r.request(); const caminho = new URL(q.url()).pathname;
      if (caminho === '/api/eu/jornada') return r.abort();
      if (q.method() !== 'GET') { escritas.push(q.method() + ' ' + caminho); return r.abort(); }
      return r.continue();
    });
    await p.goto(BASE + '/inicio', { waitUntil: 'load' }); await p.waitForTimeout(3000);
    const menu = await p.evaluate(() => [...document.querySelectorAll('nav a, aside a')].map((a) => (a.innerText || '').trim() + ' -> ' + a.getAttribute('href')).filter((t) => /paineis/.test(t)));
    console.log(quem.toUpperCase(), 'MENU (paineis):', JSON.stringify(menu));
    if (quem === 'a') {
      await p.locator('a[href="/paineis/financeiro"]').first().click(); await p.waitForTimeout(3500);
      const tira = await p.evaluate(() => [...document.querySelectorAll('nav.abas .abas__item')].map((a) => a.innerText.trim() + (a.getAttribute('aria-current') ? '*' : '')));
      console.log('A TIRA no Financeiro:', JSON.stringify(tira));
      await p.locator('nav.abas a', { hasText: 'Compras' }).click(); await p.waitForTimeout(3500);
    } else {
      await p.locator('a[href="/paineis/compras"]').first().click(); await p.waitForTimeout(3500);
    }
    const tela = await p.evaluate(() => ({ url: location.pathname, h1: (document.querySelector('.tela h1, h1')?.innerText || '').trim(),
      tira: [...document.querySelectorAll('nav.abas .abas__item')].map((a) => a.innerText.trim() + (a.getAttribute('aria-current') ? '*' : '')),
      colunas: [...document.querySelectorAll('.coluna')].map((c) => c.getAttribute('aria-label')),
      ajuda: (document.body.innerText.match(/sugestões de compra[^.]*\./) || [''])[0] }));
    console.log(quem.toUpperCase(), 'COMPRAS:', JSON.stringify(tela));
    await p.screenshot({ path: `${P}/${quem}_compras.png` });
    console.log(quem.toUpperCase(), 'ESCRITAS', JSON.stringify(escritas), 'ERROS', JSON.stringify(erros));
    await ctx.close();
  }
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
