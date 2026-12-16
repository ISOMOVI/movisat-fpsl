// Sonda da tela Ordem de servico no CELULAR (390 px). O menu do celular nao lista o grupo Operacional: entra pelo endereco.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8008', SAIDA = '/dev/shm/sonda_os2';
(async () => {
  const token = fs.readFileSync('/dev/shm/sonda_ope.token', 'utf8').trim();
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: Number(process.env.LARG || 390), height: Number(process.env.ALT || 844) }, isMobile: !process.env.LARG, hasTouch: !process.env.LARG });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
  const p = await ctx.newPage(); const erros = [];
  p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
  await p.route('**/api/eu/jornada', (r) => r.abort());
  await p.goto(BASE + '/operacional/os', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  const medir = async (rot) => console.log(`== ${rot}:`, JSON.stringify(await p.evaluate(() => ({ url: location.pathname, janela: innerWidth, rolaLado: document.documentElement.scrollWidth > innerWidth,
    larguraDoc: document.documentElement.scrollWidth, h1: (document.querySelector('h1') || {}).innerText, tela: (() => { const t = document.querySelector('.tela'); return t ? Math.round(t.getBoundingClientRect().width) : null })(),
    estouram: [...document.querySelectorAll('.tela *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && !e.closest('.os__rolavel, .ope__abas, table')).slice(0, 5).map((e) => e.className || e.tagName) }))));
  await medir('Lista'); await p.screenshot({ path: `${SAIDA}/${process.env.PRE || '40_cel'}_lista.png`, fullPage: true });
  if ((await p.evaluate(() => location.pathname)) === '/operacional/os') {
    const abrir = p.locator('table.tabela tbody button', { hasText: 'Abrir' }).first();
    if (await abrir.count()) { await abrir.scrollIntoViewIfNeeded(); await abrir.click(); await p.waitForTimeout(1500); await medir('A OS'); await p.screenshot({ path: `${SAIDA}/${process.env.PRE || '41_cel'}_os.png`, fullPage: true }); }
    await p.locator('.ope__aba', { hasText: 'Gerar do termo' }).click(); await p.waitForTimeout(900); await medir('Gerar do termo'); await p.screenshot({ path: `${SAIDA}/${process.env.PRE || '42_cel'}_termo.png`, fullPage: true });
  }
  console.log('ERROS:', JSON.stringify(erros)); await nav.close();
})().catch((e) => { console.error('SONDA FALHOU', String(e).slice(0, 400)); process.exit(1); });
