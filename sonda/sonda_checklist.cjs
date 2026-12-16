// Sonda de ponta a ponta do CHECKLIST POR LINK e das correcoes da OS. 14/12/2026. OS da faixa de teste (900.001+).
// Painel (previa 5199): Nova OS ja com tecnico -> Salvar -> Gerar link -> Enviar ao tecnico (so confere o texto pronto; NAO envia).
// Tecnico (previa publica 5198, celular): abre o link, preenche fora de ordem, fotos da galeria, duas assinaturas, envia.
// Painel de novo: os dados do checklist dentro da OS, aprovar.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const PAINEL = 'http://127.0.0.1:5199', PUBLICO = 'http://127.0.0.1:5198/pub', SAIDA = '/dev/shm/sonda_ck';
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAEAAAAAwCAIAAAAuKetIAAAAQElEQVR42u3PMQ0AAAgDMOZf9DDBwdEqaNqZzwQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBATuWl0gYAGlQXmFAAAAAElFTkSuQmCC', 'base64');
(async () => {
  fs.rmSync(SAIDA, { recursive: true, force: true }); fs.mkdirSync(SAIDA, { recursive: true });
  const token = fs.readFileSync('/dev/shm/sonda_ope.token', 'utf8').trim();
  const nav = await chromium.launch(); const erros = []; const falhas = [];
  const dizer = (r, v) => console.log(`   ${r}:`, typeof v === 'string' ? v : JSON.stringify(v));
  const ouvir = (p, nome) => { p.on('pageerror', (e) => erros.push(`[${nome}] ${String(e).slice(0, 200)}`));
    p.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400 && !r.url().includes('/eu/jornada')) falhas.push(`[${nome}] ${r.status()} ${r.request().method()} ${r.url().replace(/^https?:\/\/[^/]+/, '').slice(0, 90)}`) }) };

  // ============================ o operador, no painel ============================
  const ctx = await nav.newContext({ viewport: { width: 1440, height: 900 }, permissions: ['clipboard-read', 'clipboard-write'] });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
  const p = await ctx.newPage(); ouvir(p, 'painel');
  await p.route('**/api/eu/jornada', (r) => r.abort());
  const campo = (rot) => p.locator('.tela label.os__campo').filter({ hasText: new RegExp('^\\s*' + rot) }).first();
  await p.goto(PAINEL + '/operacional/os', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  await p.locator('.tela__cabecalho button', { hasText: 'Nova OS' }).click(); await p.waitForTimeout(1000);
  await campo('Tipo').locator('select').selectOption({ index: 1 }); await campo('Problema').locator('select').selectOption({ index: 1 });
  await campo('Produto / Serviço').locator('input').fill('INSTALA'); await p.waitForTimeout(900); await p.locator('.os__achados button').first().click();
  await campo('Descrição').locator('textarea').fill('TESTE DA SONDA: checklist por link (OS da faixa de teste)');
  await campo('Cliente').locator('input').fill('PASTELARIA VELASCO'); await p.waitForTimeout(900);
  if (await p.locator('.os__achados button').count()) await p.locator('.os__achados button').first().click();
  await campo('Placa').locator('input').fill('TST9T99'); await p.keyboard.press('Escape'); await campo('Veículo').locator('input').fill('VEICULO DE TESTE');
  const ft = p.locator('.os__sec--tecnicos form.os__novo');
  await ft.locator('select').selectOption({ index: 1 }); await ft.locator('input[type="datetime-local"]').fill('2026-12-20T09:00'); await ft.locator('button[type="submit"]').click();
  await p.locator('.os__sec--itens summary button', { hasText: 'Incluir item' }).click();
  await p.locator('.os__sec--itens form.os__novo input[type="text"]').first().fill('CHIP'); await p.waitForTimeout(900);
  await p.locator('.os__sec--itens form.os__novo .os__achados button').first().click(); await p.locator('.os__sec--itens form.os__novo button[type="submit"]').click();
  dizer('antes de salvar (nada gravado ainda)', { tecnico: (await p.locator('.os__sec--tecnicos tbody tr').first().innerText()).replace(/\s+/g, ' '), itens: await p.locator('.os__sec--itens tbody tr').count() });
  await p.locator('.os__acoes button', { hasText: 'Salvar' }).click(); await p.waitForTimeout(2500);
  const titulo = await p.locator('.os__numero').innerText(); const numero = titulo.replace(/\D/g, '');
  dizer('OS criada com técnico e item no MESMO Salvar', { titulo, topo: (await p.locator('.os__topo').innerText()).replace(/\s+/g, ' ').slice(0, 120),
    tecnico: (await p.locator('.os__sec--tecnicos tbody tr').first().locator('td').first().innerText()), itens: await p.locator('.os__sec--itens tbody tr').count(), alerta: await p.locator('[role="alert"]').innerText().catch(() => null) });
  await p.screenshot({ path: `${SAIDA}/01_os_criada_com_tecnico.png` });

  const sec = p.locator('.os__sec--checklist');
  await sec.locator('summary .os__sec-nome').click(); await p.waitForTimeout(800);
  dizer('checklist sem link', (await sec.innerText()).replace(/\s+/g, ' ').slice(0, 160));
  await sec.locator('button', { hasText: 'Gerar link' }).click(); await p.waitForTimeout(2000);
  const link = await sec.locator('.os__link').innerText();
  dizer('link gerado', { link: link.replace(/c=.{6}.*/, 'c=<token>'), texto: (await sec.innerText()).replace(/\s+/g, ' ').replace(/c=\S+/, 'c=<token>').slice(0, 260) });
  await sec.scrollIntoViewIfNeeded(); await p.screenshot({ path: `${SAIDA}/02_os_link_gerado.png` });
  await sec.locator('button', { hasText: 'Copiar link' }).click(); await p.waitForTimeout(300);
  dizer('copiar link', { aviso: await p.locator('.os__ok').innerText().catch(() => null), igual: (await p.evaluate(() => navigator.clipboard.readText()).catch(() => '')) === link });
  const tk = new URL(link).searchParams.get('c');

  // "Enviar ao técnico": abre a Caixa de entrada com o número e o TEXTO pronto. A sonda só confere o campo; não envia.
  // 🚨 A sonda não pode tocar conversa de verdade: na Caixa de entrada, nenhuma conversa é lida e NADA é gravado (só se confere o campo).
  const trava = (r) => ((r.request().url().includes('/api/conversas') || r.request().method() !== 'GET') ? r.abort() : r.continue());
  await p.route('**/api/**', trava);
  await sec.locator('button', { hasText: 'Enviar ao técnico' }).click(); await p.waitForTimeout(4000);
  const destino = new URL(p.url());
  const noCampo = await p.evaluate(() => [...document.querySelectorAll('textarea')].map((t) => t.value).find((v) => v.includes('checklist da OS')) || '');
  dizer('enviar ao técnico', { caminho: destino.pathname, temNumero: !!destino.searchParams.get('numero'), textoNaUrl: (destino.searchParams.get('texto') || '').replace(/c=\S+/, 'c=<token>').slice(0, 130),
    textoNoCampoDaConversa: noCampo.replace(/c=\S+/, 'c=<token>').slice(0, 130), alerta: await p.locator('[role="alert"]').first().innerText().catch(() => null) });
  await p.screenshot({ path: `${SAIDA}/03_caixa_com_texto_pronto.png` });
  await p.unroute('**/api/**', trava);

  // ============================ o técnico, no celular ============================
  const cel = await nav.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const t = await cel.newPage(); ouvir(t, 'tecnico');
  await t.goto(`${PUBLICO}/f/checklist?c=${tk}`, { waitUntil: 'load' }); await t.waitForTimeout(2000);
  dizer('página do técnico', { validade: await t.locator('.ck__validade').innerText(), os: (await t.locator('.ck__os').innerText()).replace(/\n/g, ' | '),
    etapas: (await t.locator('.ck__cab').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')), abertas: await t.locator('.ck__etapa--aberta').count(),
    camposQueAOSJaSabe: await t.evaluate(() => [...document.querySelectorAll('.ck__campo, .ck__foto strong')].map((e) => e.textContent).filter((x) => /Tipo de serviço|Nº da OS|Placa|Cliente|^Técnico$/.test(x.trim())).length),
    rolaLado: await t.evaluate(() => document.documentElement.scrollWidth > innerWidth) });
  await t.screenshot({ path: `${SAIDA}/04_tecnico_abre_fechado.png` });
  await t.locator('.ck__enviar').click(); await t.waitForTimeout(500);
  dizer('enviar em branco', { erro: await t.locator('.ck__erro').innerText(), abriu: await t.locator('.ck__etapa--aberta .ck__nome').innerText() });

  const abrir = async (nome) => { const e = t.locator('.ck__etapa', { has: t.locator('.ck__nome', { hasText: new RegExp('^' + nome + '$') }) }); if (!(await e.evaluate((x) => x.classList.contains('ck__etapa--aberta')))) await e.locator('.ck__cab').click(); await t.waitForTimeout(400); return e; };
  const assinar = async (e) => { const c = e.locator('canvas'); await c.scrollIntoViewIfNeeded(); const b = await c.boundingBox(); await t.mouse.move(b.x + 30, b.y + 60); await t.mouse.down(); await t.mouse.move(b.x + 120, b.y + 30, { steps: 6 }); await t.mouse.move(b.x + 220, b.y + 90, { steps: 6 }); await t.mouse.up(); };
  // fora de ordem, de propósito: começa pela ÚLTIMA etapa
  let e = await abrir('Técnico'); await assinar(e);
  dizer('começou pela última etapa (sem tranca)', (await t.locator('.ck__cab').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')));
  e = await abrir('Quem acompanhou');
  await e.locator('label', { hasText: 'Nome completo' }).locator('input').fill('Fulano de Teste'); await e.locator('label', { hasText: 'CPF ou RG' }).locator('input').fill('000.000.000-00'); await assinar(e);
  e = await abrir('O serviço'); for (const s of await e.locator('select').all()) await s.selectOption({ index: 1 });
  e = await abrir('O veículo antes');
  for (const [rot, v] of [['Odômetro', '48210'], ['desligada', '12,4'], ['Tensão da bateria ligada', '14,1']]) await e.locator('label', { hasText: rot }).locator('input').fill(v);
  for (const s of await e.locator('select').all()) await s.selectOption({ index: 1 });
  const fotos = async (et) => { for (const f of await et.locator('.ck__foto').all()) { if ((await f.locator('.ck__obrigatoria').count()) === 0) continue; await f.locator('label', { hasText: 'Escolher da galeria' }).locator('input').setInputFiles({ name: 'foto.png', mimeType: 'image/png', buffer: PNG }); await t.waitForTimeout(350); } };
  dizer('cada foto tem os dois botões', await e.locator('.ck__foto').first().locator('.ck__botoes label').allInnerTexts());
  dizer('"Tirar foto" pede a câmera; "Escolher da galeria" não', await e.locator('.ck__foto').first().locator('input[type="file"]').evaluateAll((i) => i.map((x) => x.getAttribute('capture'))));
  await fotos(e); await t.screenshot({ path: `${SAIDA}/05_tecnico_veiculo_antes.png`, fullPage: true });
  e = await abrir('O serviço feito'); await e.locator('label', { hasText: 'Local de ocultação' }).locator('input').fill('atrás do painel'); await fotos(e);
  dizer('antes de enviar', { etapas: (await t.locator('.ck__cab').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')), rodape: (await t.locator('.ck__rodape').innerText()).replace(/\s+/g, ' ') });
  // fecha e reabre a etapa da assinatura: a assinatura não pode se perder
  await (await abrir('Técnico')).locator('.ck__cab').click(); await t.waitForTimeout(300);
  dizer('assinatura continua valendo depois de fechar a etapa', (await t.locator('.ck__rodape').innerText()).replace(/\s+/g, ' '));
  await t.screenshot({ path: `${SAIDA}/06_tecnico_tudo_preenchido.png` });
  await t.locator('.ck__enviar').click(); await t.waitForTimeout(9000);
  dizer('depois de enviar', (await t.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 200));
  await t.screenshot({ path: `${SAIDA}/07_tecnico_enviado.png` });
  await t.goto(`${PUBLICO}/f/checklist?c=${tk}`, { waitUntil: 'load' }); await t.waitForTimeout(1500);
  dizer('o mesmo link, aberto de novo', (await t.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 120));
  await t.screenshot({ path: `${SAIDA}/08_link_nao_vale_mais.png` });
  await t.goto(`${PUBLICO}/f/checklist?c=tokenquenaoexiste0000000000`, { waitUntil: 'load' }); await t.waitForTimeout(1200);
  dizer('link inventado', (await t.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 80));

  // ============================ o operador vê os dados na OS ============================
  await p.goto(PAINEL + '/operacional/os', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  await p.locator('table.tabela tbody tr', { hasText: numero }).locator('button', { hasText: 'Abrir' }).click(); await p.waitForTimeout(1500);
  await p.locator('.os__sec--checklist summary .os__sec-nome').click(); await p.waitForTimeout(4000);
  const s2 = p.locator('.os__sec--checklist');
  dizer('checklist dentro da OS', { resumo: await s2.locator('.os__sec-valor').innerText(), cabecalho: (await s2.locator('.os__ck-topo').innerText()).replace(/\s+/g, ' '),
    etapas: await s2.locator('.os__grupo-linha').allInnerTexts(), linhasDeValor: await s2.locator('.os__ck-rotulo').count(), miniaturas: await s2.locator('.os__foto img').count(), arquivos: await s2.locator('.os__foto').count(),
    linkAindaAparece: await s2.locator('.os__link').count() });
  await s2.scrollIntoViewIfNeeded(); await p.screenshot({ path: `${SAIDA}/09_os_dados_do_checklist.png` });
  await p.evaluate(() => document.querySelector('.os__sec--checklist .os__fotos').scrollIntoView({ block: 'center' })); await p.waitForTimeout(300); await p.screenshot({ path: `${SAIDA}/10_os_fotos_do_checklist.png` });
  dizer('histórico da OS', (await p.evaluate(() => { const d = document.querySelector('.os__sec--historico'); d.open = true; return [...d.querySelectorAll('.os__historico > div')].map((x) => x.innerText.replace(/\s+/g, ' ').slice(17, 80)) })));
  await s2.locator('button', { hasText: 'Aprovar' }).click(); await p.waitForTimeout(1800);
  dizer('aprovar', { aviso: await p.locator('.os__ok').innerText().catch(() => null), estado: await s2.locator('.os__ck-topo .os__selo').innerText() });
  await ctx.close(); await cel.close(); await nav.close();
  fs.writeFileSync('/dev/shm/sonda_ck/numero.txt', numero);
  console.log('RESPOSTAS DE ERRO DA API:', JSON.stringify(falhas)); console.log('ERROS DE PÁGINA:', JSON.stringify(erros.slice(0, 10)));
})().catch((e) => { console.error('SONDA FALHOU', String(e).slice(0, 700)); process.exit(1); });
