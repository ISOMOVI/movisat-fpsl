// Sonda 2 do menu (18/12): (a) pessoa SEM foto (como o dono), rodape do menu; (b) menu compacto; (c) chat com salas
// diretas de colegas COM foto (lista montada so na pagina, nada no banco). NAO GRAVA: toda escrita e abortada.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_menu_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
const COLEGAS = JSON.parse(fs.readFileSync(P + '/colegas.json', 'utf8'));
const W = Number(process.env.LARGURA || 1600);
(async () => {
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: W, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
  const p = await ctx.newPage(); const erros = []; const escritas = [];
  p.on('pageerror', (e) => erros.push('PAGEERROR ' + String(e).slice(0, 200)));
  p.on('response', (r) => { if (r.status() >= 400 && !r.url().includes('/api/eu/jornada')) erros.push('HTTP ' + r.status() + ' ' + new URL(r.url()).pathname); });
  await p.route('**/api/**', async (r) => { const q = r.request(); const c = new URL(q.url()).pathname;
    if (c === '/api/eu/jornada') return r.abort();
    if (q.method() !== 'GET') { escritas.push(q.method() + ' ' + c); return r.abort(); }
    if (c === '/api/sessao/eu') { const resp = await r.fetch(); const j = await resp.json(); j.tem_foto = false; return r.fulfill({ response: resp, json: j }); }
    if (c === '/api/chat/salas') { const resp = await r.fetch(); const j = await resp.json();
      j.salas = COLEGAS.map((g, i) => ({ id: 900000 + i, tipo: 'direta', nome: null, com: g.nome, com_id: g.id, com_tem_foto: g.tem_foto, com_tema: 'natal', com_estado: 'disponivel', ultima_em: null, nao_lidas: 0 }));
      return r.fulfill({ response: resp, json: j }); }
    return r.continue(); });
  await p.goto(BASE + '/chat', { waitUntil: 'load' }); await p.waitForTimeout(5000);
  const med = await p.evaluate(() => {
    const out = {};
    const eu = document.querySelector('.menu__eu-moldura');
    out.rodape = eu ? { html: eu.innerHTML.replace(/<svg[\s\S]*?<\/svg>/g, '<svg/>').slice(0, 400), caixa: (() => { const f = eu.querySelector('.menu__eu-foto'); if (!f) return null; const s = getComputedStyle(f); const r = f.getBoundingClientRect(); return { w: r.width, h: r.height, fundo: s.backgroundColor, cor: s.color, raio: s.borderRadius, texto: f.textContent.trim() }; })() } : null;
    out.salas = [...document.querySelectorAll('.ci__sala')].slice(0, 12).map((b) => { const im = b.querySelector('img.ci__avatar-foto'); const av = b.querySelector('.ci__avatar');
      return { nome: (b.querySelector('.ci__nome') || {}).textContent, img: im ? { nw: im.naturalWidth, completa: im.complete, w: Math.round(im.getBoundingClientRect().width) } : null, texto: av ? av.textContent.trim().slice(0, 4) : null, enfeite: !!(av && av.querySelector('.tema-desenho--enfeite')) }; });
    return out;
  });
  console.log(JSON.stringify(med, null, 1));
  await p.screenshot({ path: P + '/m2_chat_' + W + '.png' });
  await p.locator('.menu__eu').screenshot({ path: P + '/m2_rodape_' + W + '.png' });
  // compacto
  await p.locator('.menu__colapsar').click(); await p.mouse.move(W - 50, 450); await p.waitForTimeout(1200);
  const comp = await p.evaluate(() => { const a = document.querySelector('aside.menu'); return { classe: a.className, w: a.getBoundingClientRect().width,
    icones: [...a.querySelectorAll('.menu__link i.bi')].slice(0, 6).map((i) => { const r = i.getBoundingClientRect(); return { cls: i.className, w: r.width, h: r.height, vis: getComputedStyle(i).display + '/' + getComputedStyle(i).visibility, cont: getComputedStyle(i, '::before').content.length }; }) }; });
  console.log('COMPACTO', JSON.stringify(comp, null, 1));
  await p.locator('aside.menu').screenshot({ path: P + '/m2_compacto_' + W + '.png' });
  await p.locator('.menu__colapsar').click(); await p.waitForTimeout(500);
  console.log('ESCRITAS (abortadas):', JSON.stringify(escritas), '| ERROS:', JSON.stringify([...new Set(erros)]));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
