// Sonda 3 do menu (18/12): a pessoa SEM foto sobe uma foto na Minha conta -- o avatar do menu acompanha?
// NADA E GRAVADO: o POST /api/eu/foto e respondido AQUI (fulfill, nao chega ao servidor); depois dele o
// GET /api/eu/perfil e o GET /api/atendentes/<eu>/foto sao respondidos como o servidor responderia.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8008', P = '/dev/shm/sonda_menu_1812';
const tok = fs.readFileSync(P + '/a.token', 'utf8').trim();
(async () => {
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
  const p = await ctx.newPage(); const erros = []; const escritas = [];
  // a "foto": uma captura qualquer, so bytes de PNG
  const pg = await ctx.newPage(); await pg.setContent('<div style="width:120px;height:120px;background:#c0392b"></div>');
  const PNG = await pg.screenshot({ clip: { x: 0, y: 0, width: 120, height: 120 } }); await pg.close();
  let subiu = false; let euId = null;
  p.on('pageerror', (e) => erros.push('PAGEERROR ' + String(e).slice(0, 200)));
  await p.route('**/api/**', async (r) => { const q = r.request(); const c = new URL(q.url()).pathname;
    if (c === '/api/eu/jornada') return r.abort();
    if (q.method() === 'POST' && c === '/api/eu/foto') { escritas.push('POST ' + c + ' (respondido na pagina)'); subiu = true; return r.fulfill({ status: 200, json: { ok: true } }); }
    if (q.method() !== 'GET') { escritas.push(q.method() + ' ' + c + ' (abortado)'); return r.abort(); }
    if (c === '/api/sessao/eu') { const resp = await r.fetch(); const j = await resp.json(); euId = j.atendente_id; return r.fulfill({ response: resp, json: j }); }
    if (subiu && c === '/api/eu/perfil') { const resp = await r.fetch(); const j = await resp.json(); j.tem_foto = true; return r.fulfill({ response: resp, json: j }); }
    if (subiu && euId && c === `/api/atendentes/${euId}/foto`) return r.fulfill({ status: 200, contentType: 'image/png', body: PNG });
    return r.continue(); });
  await p.goto(BASE + '/config/minha-conta', { waitUntil: 'load' }); await p.waitForTimeout(4000);
  const medir = () => p.evaluate(() => {
    const m = document.querySelector('.menu__eu-moldura .menu__eu-foto');
    const imgs = [...document.querySelectorAll('main img, .conta img, img')].filter((i) => !i.closest('aside.menu') && i.src.startsWith('blob:'));
    return { menu: m ? (m.tagName === 'IMG' ? 'FOTO nw=' + m.naturalWidth : 'INICIAIS "' + m.textContent.trim() + '"') : 'nada',
             minhaConta: imgs.map((i) => i.className + ' nw=' + i.naturalWidth) };
  });
  console.log('ANTES de subir:', JSON.stringify(await medir()));
  const input = p.locator('input[type="file"]').first();
  console.log('campo de arquivo:', await input.count());
  await input.setInputFiles({ name: 'eu.png', mimeType: 'image/png', buffer: PNG });
  await p.waitForTimeout(2500);
  console.log('DEPOIS de subir (mesma pagina):', JSON.stringify(await medir()));
  await p.locator('aside.menu').screenshot({ path: P + '/m3_menu_depois.png' });
  await p.screenshot({ path: P + '/m3_tela_depois.png' });
  // navegar dentro do app (sem F5): o menu continua igual?
  await p.locator('aside.menu a[href="/inicio"]').first().click().catch(() => {}); await p.waitForTimeout(2500);
  console.log('DEPOIS de ir ao Inicio (sem F5):', JSON.stringify(await medir()));
  console.log('ESCRITAS:', JSON.stringify(escritas), '| ERROS:', JSON.stringify([...new Set(erros)]));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
