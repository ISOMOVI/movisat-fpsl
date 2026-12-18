// Sonda de celular (390 px) das 3 mudancas de 17/12, no painel PUBLICADO. Dados so de usuarios efemeros.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_cel_1712';
const tokA = fs.readFileSync(P + '/a.token', 'utf8').trim(), tokB = fs.readFileSync(P + '/b.token', 'utf8').trim();
const ids = JSON.parse(fs.readFileSync(P + '/ids.json', 'utf8'));
(async () => {
  const nav = await chromium.launch();
  const novo = async (token, celular) => {
    const ctx = await nav.newContext(celular ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } : { viewport: { width: 1440, height: 900 } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
    const p = await ctx.newPage(); p.erros = [];
    p.on('pageerror', (e) => p.erros.push(String(e).slice(0, 200)));
    await p.route('**/api/eu/jornada', (r) => r.abort());
    return p;
  };

  // ---- B abre a sala com A e manda uma figurinha de 400x400 (arquivo figurinha.png), pela API, de dentro da pagina
  const pb = await novo(tokB, false);
  await pb.goto(BASE + '/chat', { waitUntil: 'load' }); await pb.waitForTimeout(1500);
  const sala = await pb.evaluate(async ({ t, a }) => {
    const h = { Authorization: 'Bearer ' + t };
    const r = await (await fetch('/api/chat/abrir', { method: 'POST', headers: { ...h, 'Content-Type': 'application/json' }, body: JSON.stringify({ atendente_id: a }) })).json();
    const id = r.sala_id || r.id || (r.sala && r.sala.id);
    const c = document.createElement('canvas'); c.width = 400; c.height = 400;
    const g = c.getContext('2d'); g.fillStyle = '#2563eb'; g.beginPath(); g.arc(200, 200, 180, 0, 7); g.fill();
    const blob = await new Promise((ok) => c.toBlob(ok, 'image/png'));
    const f = new FormData(); f.append('arquivo', blob, 'figurinha.png'); f.append('legenda', '');
    const e = await fetch(`/api/chat/salas/${id}/arquivo`, { method: 'POST', headers: h, body: f });
    return { id, abrir: Object.keys(r), envio: e.status };
  }, { t: tokB, a: ids.a });
  console.log('sala de teste:', JSON.stringify(sala));
  const rec = await pb.evaluate(async (t) => (await fetch('/api/eu/recado', { method: 'PUT', headers: { Authorization: 'Bearer ' + t, 'Content-Type': 'application/json' },
    body: JSON.stringify({ texto: 'Hoje estou muito bem, obrigado por perguntar, e com bastante coisa para entregar ate o fim do dia de hoje', validade: 'sempre' }) })).status, tokB);
  console.log('recado longo gravado no efemero B:', rec);

  // ---- A, no celular
  const p = await novo(tokA, true);
  await p.goto(BASE + '/chat', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  const naLista = async (pg, rot) => console.log('frase na LISTA (' + rot + '):', JSON.stringify(await pg.evaluate(() => { const c = document.querySelector('.ci__recado'); if (!c) return null; const t = c.firstElementChild;
    return { campo: Math.round(c.getBoundingClientRect().width), texto: t.scrollWidth, corre: c.classList.contains('ci__recado--corre'), animacao: getComputedStyle(t).animationName, x: Math.round(new DOMMatrix(getComputedStyle(t).transform).m41) }; })));
  await naLista(p, 'celular, t=0'); await p.waitForTimeout(4000); await naLista(p, 'celular, t=4s');
  await p.screenshot({ path: P + '/7_lista_celular.png' });
  const d = await novo(tokA, false); await d.goto(BASE + '/chat', { waitUntil: 'load' }); await d.waitForTimeout(2500);
  await naLista(d, 'computador, t=0'); await d.waitForTimeout(4000); await naLista(d, 'computador, t=4s');
  await d.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await d.waitForTimeout(2500);
  console.log('frase no chat aberto (computador):', JSON.stringify(await d.evaluate(() => { const c = document.querySelector('.ci__recado-cab'); if (!c) return null; const t = c.firstElementChild;
    return { campo: Math.round(c.getBoundingClientRect().width), texto: t.scrollWidth, corre: c.classList.contains('ci__recado-cab--corre') }; })));
  await d.screenshot({ path: P + '/8_computador.png' }); console.log('ERROS computador:', JSON.stringify(d.erros));
  await p.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await p.waitForTimeout(2500);
  const visiveis = () => p.evaluate(() => [...document.querySelectorAll('.ci__envio > *')].filter((e) => e.getClientRects().length && getComputedStyle(e).display !== 'none')
    .map((e) => (e.className && String(e.className).split(' ').slice(-1)[0]) + ':' + (e.innerText || '').trim().slice(0, 12)));
  console.log('fileira recolhida:', JSON.stringify(await visiveis()));
  const recado = () => p.evaluate(() => { const c = document.querySelector('.ci__recado-cab'); if (!c) return null; const t = c.firstElementChild, r = c.getBoundingClientRect();
    return { campo: Math.round(r.width), texto: t.scrollWidth, corre: c.classList.contains('ci__recado-cab--corre'), animacao: getComputedStyle(t).animationName, x: Math.round(new DOMMatrix(getComputedStyle(t).transform).m41) }; });
  console.log('recado no chat aberto (celular), t=0:', JSON.stringify(await recado()));
  await p.waitForTimeout(3500);
  console.log('recado no chat aberto (celular), t=3,5s:', JSON.stringify(await recado()));
  const fig = await p.evaluate(() => { const i = document.querySelector('.balao__imagem--figurinha'); if (!i) return null; const r = i.getBoundingClientRect(); return { largura: Math.round(r.width), altura: Math.round(r.height), natural: i.naturalWidth }; });
  console.log('figurinha no balao:', JSON.stringify(fig));
  console.log('rola de lado:', await p.evaluate(() => document.documentElement.scrollWidth > innerWidth));
  await p.screenshot({ path: P + '/1_chat_recolhido.png' });
  await p.locator('.ci__mais').click(); await p.waitForTimeout(400);
  console.log('fileira aberta:', JSON.stringify(await visiveis()));
  await p.screenshot({ path: P + '/2_chat_aberto.png' });
  await p.locator('.ci__mais').click(); await p.waitForTimeout(300);
  await p.locator('.balao__imagem--figurinha').first().click(); await p.waitForTimeout(600);
  console.log('botao salvar na tela cheia:', await p.locator('.cheia__salvar').isVisible());
  await p.screenshot({ path: P + '/3_figurinha_cheia.png' });
  await p.locator('.cheia__salvar').click(); await p.waitForTimeout(1500);
  console.log('tela cheia fechou:', !(await p.locator('.cheia').count()), '| recado:', JSON.stringify(await p.evaluate(() => (document.body.innerText.match(/Figurinha salva[^\n]*/) || [''])[0])));
  console.log('ERROS chat:', JSON.stringify(p.erros));

  // ---- e-mail no celular, com a lista e a mensagem dubladas (o usuario efemero nao tem caixa)
  const e = await novo(tokA, true);
  await e.route('**/api/email/**', (r) => {
    const u = new URL(r.request().url());
    let corpo = {};
    if (u.pathname === '/api/email/caixas') corpo = { caixas: [{ id: 1, email: 'teste@movisat.com.br', nome: 'Teste' }], precisam_reconectar: [] };
    else if (u.pathname === '/api/email/mensagens') corpo = { mensagens: [{ id: 1, assunto: 'Assunto de teste', de: 'fulano@exemplo.com', de_nome: 'Fulano', trecho: 'Primeira linha', data: '2026-12-17T10:00:00-03:00', recebida_em: '2026-12-17T10:00:00-03:00', lida: true }] };
    else if (u.pathname === '/api/email/mensagens/1') corpo = { id: 1, assunto: 'Assunto de teste', de: 'fulano@exemplo.com', de_nome: 'Fulano', para: 'teste@movisat.com.br', texto: 'Corpo da mensagem de teste.\n'.repeat(40), anexos: [], data: '2026-12-17T10:00:00-03:00', recebida_em: '2026-12-17T10:00:00-03:00' };
    r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(corpo) });
  });
  await e.goto(BASE + '/email', { waitUntil: 'load' }); await e.waitForTimeout(2500);
  const leitura = () => e.evaluate(() => { const l = document.querySelector('.email__leitura'); if (!l) return null; const r = l.getBoundingClientRect(), s = getComputedStyle(l);
    return { display: s.display, position: s.position, z: s.zIndex, x: Math.round(r.x), y: Math.round(r.y), largura: Math.round(r.width), altura: Math.round(r.height) }; });
  console.log('leitura sem mensagem:', JSON.stringify(await leitura()), '| itens na lista:', await e.locator('.email__abrir').count());
  await e.screenshot({ path: P + '/4_email_lista.png' });
  if (await e.locator('.email__abrir').count()) {
    await e.locator('.email__abrir').first().click(); await e.waitForTimeout(1200);
    console.log('leitura com mensagem:', JSON.stringify(await leitura()), '| botao fechar visivel:', await e.locator('.email__fechar-leitura').isVisible());
    await e.screenshot({ path: P + '/5_email_leitura.png' });
    await e.locator('.email__fechar-leitura').click(); await e.waitForTimeout(500);
    console.log('depois do fechar:', JSON.stringify(await leitura()));
  }
  console.log('ERROS email:', JSON.stringify(e.erros));
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 500)); process.exit(1); });
