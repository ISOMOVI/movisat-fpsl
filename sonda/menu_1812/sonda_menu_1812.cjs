// Sonda do menu lateral (18/12): icones e fotos, com o perfil padrao e com perfis de cor. NAO GRAVA: toda escrita e abortada.
// O perfil de cores entra trocando SO a resposta do GET /api/sessao/eu na pagina (nada e gravado no banco).
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_menu_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
const PERFIS = [
  ['padrao', null, 'inter'],
  ['areia_arial', { menu: '#E7DCC8', destaque: '#8A5A2B', acabamento: 'fosco' }, 'arial'],
  ['neon_rosa', { menu: '#FF2D95', destaque: '#FF2D95', acabamento: 'neon' }, 'inter'],
  ['grafite_brilho', { menu: '#1B1E24', destaque: '#3FA6DE', acabamento: 'brilhante' }, 'roboto'],
];
const ROTAS = (process.env.ROTAS || '/inicio,/chat,/cadastro/atendentes').split(',');
(async () => {
  const nav = await chromium.launch();
  for (const [nome, cores, fonte] of PERFIS) {
    const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
    const p = await ctx.newPage(); const erros = []; const escritas = []; const console_ = [];
    p.on('pageerror', (e) => erros.push('PAGEERROR ' + String(e).slice(0, 200)));
    p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') console_.push(m.type() + ': ' + m.text().slice(0, 200)); });
    p.on('requestfailed', (r) => { const u = new URL(r.url()); if (!u.pathname.startsWith('/api/eu/jornada') && !escritas.some((e) => e.endsWith(u.pathname))) erros.push('FALHOU ' + u.pathname + ' ' + (r.failure() || {}).errorText); });
    p.on('response', (r) => { if (r.status() >= 400 && !r.url().includes('/api/eu/jornada')) erros.push('HTTP ' + r.status() + ' ' + new URL(r.url()).pathname); });
    await p.route('**/api/**', async (r) => { const q = r.request(); const c = new URL(q.url()).pathname;
      if (c === '/api/eu/jornada') return r.abort();
      if (q.method() !== 'GET') { escritas.push(q.method() + ' ' + c); return r.abort(); }
      if (c === '/api/sessao/eu') { const resp = await r.fetch(); const j = await resp.json();
        j.aparencia = { ...(j.aparencia || {}), cores, fonte }; return r.fulfill({ response: resp, json: j }); }
      return r.continue(); });
    for (const rota of ROTAS) {
      await p.goto(BASE + rota, { waitUntil: 'load' }); await p.waitForTimeout(3500);
      const m = await p.evaluate(() => {
        const raiz = document.documentElement;
        const aside = document.querySelector('aside.menu');
        if (!aside) return { semMenu: true, url: location.pathname };
        const icones = [...aside.querySelectorAll('i.bi')];
        const amostra = icones.slice(0, 4).map((i) => { const a = getComputedStyle(i, '::before'); const s = getComputedStyle(i);
          const r = i.getBoundingClientRect();
          return { cls: i.className, conteudo: a.content, familia: a.fontFamily, cor: s.color, opac: s.opacity, vis: s.visibility, disp: s.display, w: Math.round(r.width), h: Math.round(r.height), filtro: s.filter, mask: s.maskImage || s.webkitMaskImage }; });
        const imgs = [...document.querySelectorAll('img')].map((im) => ({ cls: im.className, src: im.getAttribute('src').slice(0, 60), completa: im.complete, nw: im.naturalWidth, w: Math.round(im.getBoundingClientRect().width), vis: getComputedStyle(im).visibility, opac: getComputedStyle(im).opacity, filtro: getComputedStyle(im).filter }));
        const iniciais = [...document.querySelectorAll('.menu__eu-foto--iniciais, [class*="iniciais"]')].length;
        return { url: location.pathname, acabamento: raiz.dataset.acabamento || '-', fonteFam: raiz.dataset.fonteFamilia, estiloRaiz: raiz.getAttribute('style') ? raiz.getAttribute('style').slice(0, 200) : '',
          fonteIcone: document.fonts.check('16px bootstrap-icons'), fontesCarregadas: [...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family).join(','),
          nIcones: icones.length, amostra, imgs, iniciais, menuFundo: getComputedStyle(aside).backgroundImage + ' / ' + getComputedStyle(aside).backgroundColor };
      });
      console.log('=== perfil', nome, '| rota', rota);
      console.log(JSON.stringify(m, null, 1));
      const aside = p.locator('aside.menu');
      if (await aside.count()) await aside.screenshot({ path: P + '/menu_' + nome + '_' + rota.replace(/\W+/g, '_') + '.png' });
      if (rota !== '/inicio') await p.screenshot({ path: P + '/tela_' + nome + '_' + rota.replace(/\W+/g, '_') + '.png' });
    }
    console.log('perfil', nome, 'ESCRITAS (abortadas):', JSON.stringify(escritas), '| ERROS:', JSON.stringify([...new Set(erros)]), '| CONSOLE:', JSON.stringify([...new Set(console_)].slice(0, 10)));
    await ctx.close();
  }
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
