// Sonda das fotos (18/12), na COPIA corrigida servida por `vite preview` (o /api vai ao 8008).
// A e B sao usuarios efemeros. NADA E GRAVADO: o POST da foto de A e respondido na pagina; a rota nova
// `/api/fotos/atendentes` (ainda nao existe no 8008) e respondida aqui com as versoes que a sonda controla;
// a foto NOVA de A (v=2000) e uma imagem vermelha 120x120 servida aqui; a antiga vem do servidor (554 px).
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:4199', P = '/dev/shm/sonda_fotos_1812';
const tokA = fs.readFileSync(P + '/a.token', 'utf8').trim();
const tokB = fs.readFileSync(P + '/b.token', 'utf8').trim();
const ids = JSON.parse(fs.readFileSync(P + '/ids.json', 'utf8'));
const A = ids.a;
const versoes = { [A]: 1000 };
const SALA = 990001;
(async () => {
  const nav = await chromium.launch();
  const pg0 = await nav.newPage(); await pg0.setContent('<div style="width:120px;height:120px;background:#c0392b"></div>');
  const VERMELHA = await pg0.screenshot({ clip: { x: 0, y: 0, width: 120, height: 120 } }); await pg0.close();
  const erros = []; const escritas = []; const navegacoes = {};
  async function abrir(nome, tok, rota) {
    const ctx = await nav.newContext({ viewport: { width: 1600, height: 900 } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tok);
    const p = await ctx.newPage();
    navegacoes[nome] = 0;
    p.on('framenavigated', (f) => { if (f === p.mainFrame()) navegacoes[nome] += 1 });
    p.on('pageerror', (e) => erros.push(nome + ' PAGEERROR ' + String(e).slice(0, 200)));
    p.on('response', (r) => { const c = new URL(r.url()).pathname; if (r.status() >= 400 && c !== '/api/eu/jornada') erros.push(nome + ' HTTP ' + r.status() + ' ' + c) });
    await p.route('**/api/**', async (r) => { const q = r.request(); const u = new URL(q.url()); const c = u.pathname;
      if (c === '/api/eu/jornada') return r.abort();
      if (q.method() === 'POST' && c === '/api/eu/foto') { escritas.push(nome + ' POST ' + c + ' (respondido na pagina)'); versoes[A] = 2000; return r.fulfill({ status: 200, json: { ok: true } }); }
      if (q.method() !== 'GET') { escritas.push(nome + ' ' + q.method() + ' ' + c + ' (abortado)'); return r.abort(); }
      if (c === '/api/fotos/atendentes') return r.fulfill({ status: 200, json: { versoes: { ...versoes } } });
      if (c === `/api/atendentes/${A}/foto`) {
        if (!versoes[A]) return r.fulfill({ status: 404, json: { detail: 'Sem foto.' } });
        if (u.searchParams.get('v') === '2000') return r.fulfill({ status: 200, contentType: 'image/png', body: VERMELHA });
        return r.continue();
      }
      if (nome.startsWith('B') && c === '/api/chat/salas') { const resp = await r.fetch(); const j = await resp.json();
        j.salas = [{ id: SALA, tipo: 'direta', nome: null, com: 'Zz Sonda A', com_id: A, com_tem_foto: true, com_tema: null, com_estado: 'disponivel', ultima_em: null, nao_lidas: 0 }];
        return r.fulfill({ response: resp, json: j }); }
      if (c === `/api/chat/salas/${SALA}`) return r.fulfill({ status: 200, json: { mensagens: [] } });
      if (c.startsWith(`/api/chat/salas/${SALA}/`)) return r.fulfill({ status: 200, json: { membros: [], mensagens: [] } });
      return r.continue(); });
    await p.goto(BASE + rota, { waitUntil: 'load' }); await p.waitForTimeout(4500);
    // marca na página: some se houver recarga (F5); navegação interna do app não a apaga
    await p.evaluate(() => { window.__semF5 = 'mesma-pagina' });
    return p;
  }
  const pA = await abrir('A', tokA, '/config/minha-conta');
  const pB = await abrir('B chat', tokB, '/chat');
  const pB2 = await abrir('B atendentes', tokB, '/cadastro/atendentes');
  await pB.locator('.ci__sala', { hasText: 'Zz Sonda A' }).first().click(); await pB.waitForTimeout(2500);

  const medirB = () => pB.evaluate(() => {
    const nw = (sel) => { const i = document.querySelector(sel); return i ? (i.complete ? i.naturalWidth : 'carregando') : 'sem img' };
    const cab = document.querySelector('.ci__cab-avatar');
    return { lista: nw('.ci__sala--aberta img.ci__avatar-foto'), topo: nw('.ci__cab-avatar img'), topoTexto: cab ? cab.textContent.trim() : 'sem avatar no topo' };
  });
  const medirB2 = () => pB2.evaluate((nome) => { const tr = [...document.querySelectorAll('tr')].find((t) => t.textContent.includes(nome));
    if (!tr) return 'linha nao achada'; const i = tr.querySelector('.avatar img'); return i ? (i.complete ? i.naturalWidth : 'carregando') : 'iniciais: ' + tr.querySelector('.avatar').textContent.trim(); }, 'Zz Sonda A');
  const medirA = () => pA.evaluate(() => { const m = document.querySelector('.menu__eu-moldura .menu__eu-foto');
    return m && m.tagName === 'IMG' ? 'menu FOTO nw=' + m.naturalWidth : 'menu INICIAIS'; });

  console.log('ANTES   | A:', await medirA(), '| B chat:', JSON.stringify(await medirB()), '| B atendentes:', await medirB2());
  await pB.screenshot({ path: P + '/b_chat_antes.png' });

  // A troca a foto (Minha conta)
  const t0 = Date.now();
  await pA.locator('input[type="file"]').first().setInputFiles({ name: 'nova.png', mimeType: 'image/png', buffer: VERMELHA });
  await pA.waitForTimeout(2500);
  console.log('A trocou | A (mesma pagina):', await medirA());
  let quandoB = null; let quandoB2 = null;
  for (let s = 0; s < 70 && (quandoB === null || quandoB2 === null); s += 5) {
    await pB.waitForTimeout(5000);
    const b = await medirB(); const b2 = await medirB2();
    if (quandoB === null && b.topo === 120 && b.lista === 120) quandoB = Math.round((Date.now() - t0) / 1000);
    if (quandoB2 === null && b2 === 120) quandoB2 = Math.round((Date.now() - t0) / 1000);
  }
  console.log('DEPOIS  | B chat:', JSON.stringify(await medirB()), 'em', quandoB, 's | B atendentes:', await medirB2(), 'em', quandoB2, 's');
  await pB.screenshot({ path: P + '/b_chat_depois.png' });
  await pB.locator('.ci__cab').screenshot({ path: P + '/b_topo_da_conversa.png' });

  // o visualizador: clique na foto do topo
  await pB.locator('.ci__cab-foto').click(); await pB.waitForTimeout(800);
  const vis = await pB.evaluate(() => { const f = document.querySelector('.verfoto__fundo'); if (!f) return 'NAO ABRIU';
    const i = f.querySelector('.verfoto__img'); const r = i.getBoundingClientRect(); const s = getComputedStyle(i);
    return { nome: f.querySelector('.verfoto__nome').textContent.trim(), w: Math.round(r.width), h: Math.round(r.height), raio: s.borderRadius, ajuste: s.objectFit, nw: i.naturalWidth, fundo: getComputedStyle(f).backgroundColor }; });
  console.log('VISUALIZADOR:', JSON.stringify(vis));
  await pB.screenshot({ path: P + '/b_visualizador.png' });
  await pB.keyboard.press('Escape'); await pB.waitForTimeout(300);
  const fechouEsc = await pB.evaluate(() => !document.querySelector('.verfoto__fundo'));
  await pB.locator('.ci__cab-foto').click(); await pB.waitForTimeout(500);
  await pB.mouse.click(20, 450); await pB.waitForTimeout(300);
  const fechouFora = await pB.evaluate(() => !document.querySelector('.verfoto__fundo'));
  await pB.locator('.ci__cab-foto').click(); await pB.waitForTimeout(500);
  await pB.locator('.verfoto__fechar').click(); await pB.waitForTimeout(300);
  const fechouX = await pB.evaluate(() => !document.querySelector('.verfoto__fundo'));
  console.log('FECHA   | Esc:', fechouEsc, '| fora:', fechouFora, '| X:', fechouX);

  // A tira a foto: B volta as iniciais (aqui pela volta para a aba, que rele na hora)
  delete versoes[A];
  await pB.evaluate(() => document.dispatchEvent(new Event('visibilitychange'))); await pB.waitForTimeout(1500);
  console.log('A TIROU | B chat:', JSON.stringify(await medirB()));
  await pB.locator('.ci__cab').screenshot({ path: P + '/b_topo_sem_foto.png' });

  console.log('SEM F5 (marca da abertura ainda na pagina):', JSON.stringify({ A: await pA.evaluate(() => window.__semF5),
    'B chat': await pB.evaluate(() => window.__semF5), 'B atendentes': await pB2.evaluate(() => window.__semF5) }));
  console.log('ESCRITAS:', JSON.stringify(escritas), '| ERROS:', JSON.stringify([...new Set(erros)]));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 800)); process.exit(1); });
