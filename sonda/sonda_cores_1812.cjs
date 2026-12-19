// Sonda do perfil de cores (18/12): escolher perfis SEM salvar (toda escrita abortada) e ver o quadro de legibilidade e o menu.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_tudo_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
(async () => {
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
  const p = await ctx.newPage(); const erros = []; const escritas = [];
  p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
  await p.route('**/api/**', (r) => { const q = r.request(); const c = new URL(q.url()).pathname;
    if (c === '/api/eu/jornada') return r.abort();
    if (q.method() !== 'GET') { escritas.push(q.method() + ' ' + c); return r.abort(); } return r.continue(); });
  await p.goto(BASE + '/config/minha-conta', { waitUntil: 'load' }); await p.waitForTimeout(4000);
  const menu = () => p.evaluate(() => getComputedStyle(document.querySelector('.menu, nav.menu, aside')).backgroundImage + ' | ' + getComputedStyle(document.querySelector('.menu, nav.menu, aside')).backgroundColor);
  console.log('menu antes:', await menu());
  for (const nome of ['Grafite', 'Amarelo', 'Neon rosa']) {
    const b = p.locator('button', { hasText: new RegExp('^\\s*' + nome + '\\s*$') }).first();
    if (!(await b.count())) { console.log(nome, 'botao nao achado'); continue; }
    await b.scrollIntoViewIfNeeded(); await b.click(); await p.waitForTimeout(700);
    const leg = await p.evaluate(() => { const h = [...document.querySelectorAll('h3')].find((x) => x.innerText.trim() === 'Legibilidade'); if (!h) return null;
      const t = h.parentElement.querySelector('table'); return t ? [...t.querySelectorAll('tbody tr')].map((tr) => tr.innerText.replace(/\s+/g, ' ').trim()) : []; });
    console.log(nome, '| menu:', (await menu()).slice(0, 120));
    console.log('   legibilidade:', leg ? JSON.stringify(leg) : 'NAO APARECEU');
    if (nome === 'Neon rosa') { const ap = p.locator('.conta__aparencia'); await ap.scrollIntoViewIfNeeded(); await p.screenshot({ path: P + '/cores_neon.png' }); }
  }
  console.log('ESCRITAS (abortadas):', JSON.stringify(escritas), '| ERROS:', JSON.stringify(erros));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
