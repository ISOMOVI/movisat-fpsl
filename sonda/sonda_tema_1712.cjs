// Sonda dos temas de epoca (17/12) no painel PUBLICADO, com dois usuarios efemeros (nascem no automatico -> Natal).
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_cel_1712';
const tokA = fs.readFileSync(P + '/a.token', 'utf8').trim(), tokB = fs.readFileSync(P + '/b.token', 'utf8').trim();
const ids = JSON.parse(fs.readFileSync(P + '/ids.json', 'utf8'));
const diz = (r, v) => console.log(r + ':', typeof v === 'string' ? v : JSON.stringify(v));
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
  const chamar = (p, t, metodo, caminho, corpo) => p.evaluate(async ({ t, metodo, caminho, corpo }) => {
    const r = await fetch(caminho, { method: metodo, headers: { Authorization: 'Bearer ' + t, 'Content-Type': 'application/json' }, body: corpo ? JSON.stringify(corpo) : undefined });
    let j = null; try { j = await r.json(); } catch (e) {}
    return { status: r.status, corpo: j };
  }, { t, metodo, caminho, corpo });

  // B abre a sala com A, escreve e fica com a conversa aberta
  const b = await novo(tokB, false);
  await b.goto(BASE + '/chat', { waitUntil: 'load' }); await b.waitForTimeout(1500);
  const sala = (await chamar(b, tokB, 'POST', '/api/chat/abrir', { atendente_id: ids.a })).corpo.sala_id;
  await chamar(b, tokB, 'POST', `/api/chat/salas/${sala}/escrever`, { texto: 'Bom dia! Teste da sonda de temas.', mencionados: [] });
  await chamar(b, tokB, 'PUT', '/api/eu/recado', { texto: 'Contando os dias para o recesso', validade: 'sempre' });
  diz('tema do B pela API', (await chamar(b, tokB, 'GET', '/api/eu/tema')).corpo && (await chamar(b, tokB, 'GET', '/api/eu/tema')).corpo.ativo);
  diz('escrever "[wink] ..." a mao e recusado', (await chamar(b, tokB, 'POST', `/api/chat/salas/${sala}/escrever`, { texto: '[wink] Natal · Neve', mencionados: [] })).status);
  await b.reload({ waitUntil: 'load' }); await b.waitForTimeout(2000);
  await b.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await b.waitForTimeout(2500);

  // A no computador
  const a = await novo(tokA, false);
  await a.goto(BASE + '/chat', { waitUntil: 'load' }); await a.waitForTimeout(2500);
  diz('menu: fio de luzes e desenho do pe', await a.evaluate(() => ({ fio: !!document.querySelector('.menu__fio-tema svg'), pe: !!document.querySelector('.menu__pe-tema svg'), barraBranca: false })));
  diz('lista: enfeite em volta da foto do colega', await a.evaluate(() => { const e = document.querySelector('.ci__sala .ci__avatar .tema-desenho--enfeite'); if (!e) return null; const r = e.getBoundingClientRect(), av = e.parentElement.getBoundingClientRect(); return { enfeite: Math.round(r.width), foto: Math.round(av.width) }; }));
  await a.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await a.waitForTimeout(2500);
  diz('barra do chat', await a.evaluate(() => { const c = document.querySelector('.ci__cab'), m = document.querySelector('.menu'); const s = getComputedStyle(c);
    return { fundoDaBarra: s.backgroundColor, fundoDoMenu: getComputedStyle(m).backgroundColor, letra: s.color, fioDoTema: getComputedStyle(c, '::after').backgroundImage.slice(0, 40), status: (document.querySelector('.ci__recado-cab') || {}).innerText }; }));
  diz('quadro', await a.evaluate(() => ({ canto: !!document.querySelector('.ci__canto-tema svg'), borda: getComputedStyle(document.querySelector('.ci__quadro--tema')).boxShadow.slice(0, 60), enviar: getComputedStyle(document.querySelector('.ci__enviar--tema')).backgroundImage.slice(0, 50) })));
  await a.screenshot({ path: P + '/t1_chat.png' });
  await a.locator('.ci__winks > button').click(); await a.waitForTimeout(400);
  diz('bandeja de winks', await a.locator('.ci__wink').allInnerTexts());
  await a.screenshot({ path: P + '/t2_winks.png' });
  await a.locator('.ci__wink').nth(1).click(); await a.waitForTimeout(900);
  diz('cena no remetente', await a.evaluate(() => ({ pecas: document.querySelectorAll('.ci__cena .ci__peca').length })));
  await a.screenshot({ path: P + '/t3_cena.png' });
  let recebeu = false;
  try { await b.waitForSelector('.ci__cena .ci__peca', { timeout: 12000 }); recebeu = true; } catch (e) {}
  diz('cena tocou para quem recebeu (B, conversa aberta)', recebeu);
  await a.waitForTimeout(3000);
  diz('nota do wink na conversa', await a.evaluate(() => [...document.querySelectorAll('.ci__wink-nota')].map((n) => n.innerText.replace(/\s+/g, ' ').trim())));
  diz('segundo wink em menos de 1 min', (await chamar(a, tokA, 'POST', `/api/chat/salas/${sala}/wink`, { indice: 0 })));
  diz('ERROS A computador', a.erros); diz('ERROS B', b.erros);

  // A no celular
  const c = await novo(tokA, true);
  await c.goto(BASE + '/chat', { waitUntil: 'load' }); await c.waitForTimeout(2500);
  diz('celular: previa da lista', await c.evaluate(() => (document.querySelector('.ci__previa') || {}).innerText));
  await c.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await c.waitForTimeout(2500);
  diz('celular: rola de lado', await c.evaluate(() => document.documentElement.scrollWidth > innerWidth));
  await c.screenshot({ path: P + '/t4_celular.png' }); diz('ERROS celular', c.erros);

  // Minha conta: o cartao Tema e a trava das cores
  await a.goto(BASE + '/config/minha-conta', { waitUntil: 'load' }); await a.waitForTimeout(2500);
  diz('Minha conta: tema', await a.evaluate(() => ({ linhas: document.querySelectorAll('.conta__tema-tabela tbody tr').length, noAr: (document.querySelector('.conta__tema-linha--agora') || {}).innerText, aviso: (document.querySelector('.conta__tema-aviso') || {}).innerText,
    coresTravadas: getComputedStyle(document.querySelector('.conta__fundo')).pointerEvents })));
  await a.locator('.conta__tema-tabela').scrollIntoViewIfNeeded(); await a.screenshot({ path: P + '/t5_conta.png' });
  diz('trocar a cor com tema aplicado (API)', await chamar(a, tokA, 'PUT', '/api/eu/aparencia', { fundo: 'preto', letra: 'branco', fonte: 'inter' }));
  diz('trocar SO a fonte com tema aplicado (API)', (await chamar(a, tokA, 'PUT', '/api/eu/aparencia', { fundo: 'navy', letra: 'branco', fonte: 'arial' })).status);
  await a.locator('.conta__tema-modo input').nth(2).check(); await a.waitForTimeout(1200);
  diz('depois de "Sem tema"', await a.evaluate(() => ({ fioNoMenu: !!document.querySelector('.menu__fio-tema svg'), aviso: !!document.querySelector('.conta__tema-aviso') })));
  diz('trocar a cor SEM tema (API)', (await chamar(a, tokA, 'PUT', '/api/eu/aparencia', { fundo: 'preto', letra: 'branco', fonte: 'inter' })).status);
  await a.locator('.conta__tema-modo input').nth(0).check(); await a.waitForTimeout(1200);
  diz('de volta ao automatico', await a.evaluate(() => ({ fioNoMenu: !!document.querySelector('.menu__fio-tema svg') })));

  // Inicio: emoji no status
  await a.goto(BASE + '/', { waitUntil: 'load' }); await a.waitForTimeout(2500);
  const temBotao = await a.locator('button[aria-label="Emoji no status"]').count();
  let abriu = null;
  if (temBotao) { const antes = await a.evaluate(() => document.querySelectorAll('em-emoji-picker, [class*="seletor"]').length); await a.locator('button[aria-label="Emoji no status"]').click(); await a.waitForTimeout(1500);
    abriu = (await a.evaluate(() => document.querySelectorAll('em-emoji-picker, [class*="seletor"]').length)) > antes; await a.screenshot({ path: P + '/t6_inicio.png' }); }
  diz('Inicio: botao de emoji no status', { botao: temBotao, seletorAbriu: abriu, url: await a.evaluate(() => location.pathname) });
  diz('ERROS A fim', a.erros);
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
