// Sonda de 17/12 (tarde): wink ao ENTRAR na conversa (so o ultimo), wink em GRUPO com o mesmo limite, e o cartao Tema recolhido.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_cel_1712';
const tokA = fs.readFileSync(P + '/a.token', 'utf8').trim(), tokB = fs.readFileSync(P + '/b.token', 'utf8').trim();
const ids = JSON.parse(fs.readFileSync(P + '/ids.json', 'utf8'));
const diz = (r, v) => console.log(r + ':', typeof v === 'string' ? v : JSON.stringify(v));
(async () => {
  const nav = await chromium.launch();
  const novo = async (token) => {
    const ctx = await nav.newContext({ viewport: { width: 1440, height: 900 } });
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
  const cena = (p) => p.evaluate(() => { const c = document.querySelector('.ci__cena'); if (!c) return null; return { pecas: c.querySelectorAll('.ci__peca').length, jeito: (c.querySelector('.ci__peca') || {}).className }; });

  const b = await novo(tokB);
  await b.goto(BASE + '/inicio', { waitUntil: 'load' }); await b.waitForTimeout(1200);
  const sala = (await chamar(b, tokB, 'POST', '/api/chat/abrir', { atendente_id: ids.a })).corpo.sala_id;
  // A esta FORA do chat. B manda dois winks, com 1 minuto entre eles (o limite).
  diz('B manda Neve', (await chamar(b, tokB, 'POST', `/api/chat/salas/${sala}/wink`, { indice: 0 })).status);
  await b.waitForTimeout(61500);
  diz('B manda Sino', (await chamar(b, tokB, 'POST', `/api/chat/salas/${sala}/wink`, { indice: 2 })).status);
  const a = await novo(tokA);
  await a.goto(BASE + '/chat', { waitUntil: 'load' }); await a.waitForTimeout(2500);
  diz('A, lista antes de entrar', await a.evaluate(() => ({ naoLidas: (document.querySelector('.ci__sala .ci__badge') || {}).innerText, previa: (document.querySelector('.ci__sala:not(.ci__sala--notas) .ci__previa') || {}).innerText })));
  await a.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await a.waitForTimeout(700);
  diz('A ENTRA na conversa: toca so o ultimo (Sino = balanco, 1 peca)', await cena(a));
  await a.screenshot({ path: P + '/u1_entrar.png' });
  await a.waitForTimeout(3500);
  // sai e entra de novo: ja foi lido, nao toca
  await a.goto(BASE + '/inicio', { waitUntil: 'load' }); await a.waitForTimeout(1000);
  await a.goto(BASE + '/chat', { waitUntil: 'load' }); await a.waitForTimeout(2000);
  await a.locator('.ci__sala:not(.ci__sala--notas)').first().click(); await a.waitForTimeout(900);
  diz('A entra de novo (ja lido): nao toca', await cena(a));

  // GRUPO: mesmo limite
  const g = await chamar(a, tokA, 'POST', '/api/chat/grupo', { nome: 'Zz sonda grupo 1712', membros: [ids.b] });
  const grupo = g.corpo && (g.corpo.sala_id || g.corpo.id || (g.corpo.sala && g.corpo.sala.id));
  diz('grupo criado', { status: g.status, grupo });
  await b.goto(BASE + '/chat', { waitUntil: 'load' }); await b.waitForTimeout(2000);
  await b.locator('.ci__sala', { hasText: 'Zz sonda grupo 1712' }).first().click(); await b.waitForTimeout(2500);
  await a.reload({ waitUntil: 'load' }); await a.waitForTimeout(2000);
  await a.locator('.ci__sala', { hasText: 'Zz sonda grupo 1712' }).first().click(); await a.waitForTimeout(2000);
  diz('no grupo, o botao de winks aparece', await a.locator('.ci__winks > button').count());
  await a.locator('.ci__winks > button').click(); await a.waitForTimeout(300);
  await a.locator('.ci__wink').nth(1).click(); await a.waitForTimeout(900);
  diz('grupo: cena no remetente', await cena(a));
  let recebeu = false;
  try { await b.waitForSelector('.ci__cena .ci__peca', { timeout: 12000 }); recebeu = true; } catch (e) {}
  diz('grupo: tocou para o outro membro', recebeu);
  diz('grupo: segundo wink em menos de 1 min', (await chamar(b, tokB, 'POST', `/api/chat/salas/${grupo}/wink`, { indice: 0 })).status);
  await a.screenshot({ path: P + '/u2_grupo.png' });

  // Minha conta: cartao Tema recolhido
  await a.goto(BASE + '/config/minha-conta', { waitUntil: 'load' }); await a.waitForTimeout(2500);
  diz('Minha conta, recolhido', await a.evaluate(() => ({ cabeca: (document.querySelector('.conta__tema-cabeca') || {}).innerText.replace(/\s+/g, ' ').trim(), tabela: !!document.querySelector('.conta__tema-tabela'), aviso: !!document.querySelector('.conta__tema-aviso') })));
  await a.locator('.conta__tema-cabeca').scrollIntoViewIfNeeded(); await a.screenshot({ path: P + '/u3_conta_recolhido.png' });
  await a.locator('.conta__tema-cabeca').click(); await a.waitForTimeout(400);
  diz('Minha conta, aberto', await a.evaluate(() => ({ linhas: document.querySelectorAll('.conta__tema-tabela tbody tr').length, modos: document.querySelectorAll('.conta__tema-modo').length })));
  diz('ERROS A', a.erros); diz('ERROS B', b.erros);
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 600)); process.exit(1); });
