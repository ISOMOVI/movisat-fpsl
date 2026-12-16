// Sonda de navegador da tela Ordem de servico (OPE_1.1), versao do mockup aprovado. 14/12/2026.
// Abre no Chromium, EXERCITA os gestos (em OS da faixa de teste, 900.001+), mede e fotografa.
// BASE vem do ambiente: a previa local do build (antes de publicar) ou o painel publicado.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8008', SAIDA = '/dev/shm/sonda_os2';
const PDF = '/home/claude/fpsl_interno/tests/fixtures/pdf/Contrato_8966.pdf';
(async () => {
  fs.rmSync(SAIDA, { recursive: true, force: true }); fs.mkdirSync(SAIDA, { recursive: true });
  const token = fs.readFileSync('/dev/shm/sonda_ope.token', 'utf8').trim();
  const nav = await chromium.launch(); const erros = []; const falhas = [];
  const abrir = async (larg, alt, nome) => {
    const ctx = await nav.newContext({ viewport: { width: larg, height: alt } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
    const p = await ctx.newPage();
    p.on('console', (m) => { if (m.type() === 'error') erros.push(`[${nome}] ${m.text().slice(0, 220)}`); });
    p.on('pageerror', (e) => erros.push(`[${nome}] PAGEERROR ${String(e).slice(0, 220)}`));
    p.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400 && !r.url().includes('/eu/jornada')) falhas.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '').slice(0, 110)}`); });
    await p.route('**/api/eu/jornada', (r) => r.abort());       // a sonda nao inicia turno de ninguem
    await p.goto(BASE + '/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    return { ctx, p };
  };
  const entrar = async (p) => {
    const item = p.locator('a', { hasText: 'Ordem de serviço' }).first();
    if (!(await item.isVisible().catch(() => false))) {
      const menu = p.locator('button[aria-label*="enu"]').first(); if (await menu.count()) { await menu.click().catch(() => {}); await p.waitForTimeout(300); }
      const grupo = p.locator('button', { hasText: /^\s*operacional\s*$/i }).first(); if (await grupo.count()) { await grupo.click().catch(() => {}); await p.waitForTimeout(400); }
    }
    await item.click({ timeout: 8000 }); await p.waitForTimeout(1500);
  };
  const medir = async (p, rot) => {
    const m = await p.evaluate(() => {
      const r = (e) => e ? (({ x, width }) => ({ x: Math.round(x), w: Math.round(width) }))(e.getBoundingClientRect()) : null;
      const t = document.querySelector('.tela');
      return { janela: innerWidth, rolaLado: document.documentElement.scrollWidth > innerWidth, tela: r(t), h1: (document.querySelector('h1') || {}).innerText,
        cabecalho: r(document.querySelector('.tela__cabecalho')), alerta: (document.querySelector('[role="alert"]') || {}).innerText || null };
    });
    console.log(`== ${rot}: ${JSON.stringify(m)}`);
  };
  const foto = (p, nome, cheia = true) => p.screenshot({ path: `${SAIDA}/${nome}.png`, fullPage: cheia });
  const campo = (p, rotulo, raiz = '.tela') => p.locator(`${raiz} label.os__campo`).filter({ hasText: new RegExp('^\\s*' + rotulo) }).first();
  const aba = async (p, nome) => { await p.locator('.ope__aba', { hasText: new RegExp('^' + nome + '$') }).click(); await p.waitForTimeout(900); };
  const dizer = (rot, v) => console.log(`   ${rot}:`, typeof v === 'string' ? v : JSON.stringify(v));

  // ============================ 1440: tudo ============================
  { const { ctx, p } = await abrir(1440, 900, 'desk');
    await entrar(p);
    await medir(p, 'Lista'); await foto(p, '01_lista');
    dizer('abas', await p.locator('.ope__aba').allInnerTexts());
    dizer('colunas da grade', await p.locator('table.tabela thead th').allInnerTexts());
    await p.locator('button', { hasText: 'Filtros avançados' }).click(); await p.waitForTimeout(300); await foto(p, '02_lista_filtros_avancados'); await medir(p, 'Lista + filtros avançados');
    dizer('filtros', await p.locator('.tela label.os__campo').evaluateAll((ls) => ls.map((l) => l.innerText.trim().split('\n')[0])));

    // ---- Nova OS ----
    await p.locator('.tela__cabecalho button', { hasText: 'Nova OS' }).click(); await p.waitForTimeout(900);
    await foto(p, '03_nova_os_em_branco');
    await campo(p, 'Tipo').locator('select').selectOption({ index: 1 });
    await campo(p, 'Problema').locator('select').selectOption({ index: 1 });
    await campo(p, 'Produto / Serviço').locator('input').fill('INSTALA'); await p.waitForTimeout(900);
    dizer('produtos achados', await p.locator('.os__achados button').allInnerTexts().then((x) => x.slice(0, 3)));
    await p.locator('.os__achados button').first().click();
    await campo(p, 'Descrição').locator('textarea').fill('TESTE DA SONDA: instalação de rastreador (OS da faixa de teste)');
    await campo(p, 'Cliente').locator('input').fill('PASTELARIA VELASCO'); await p.waitForTimeout(900);
    const achados = await p.locator('.os__achados button').allInnerTexts(); dizer('clientes achados', achados.slice(0, 3));
    if (achados.length) await p.locator('.os__achados button').first().click();
    await campo(p, 'Contato').locator('input').fill('Sonda');
    await campo(p, 'Placa').locator('input').fill('TST9T99'); await p.waitForTimeout(700);
    await campo(p, 'Veículo').locator('input').fill('VEICULO DE TESTE');
    await p.keyboard.press('Escape');
    await p.locator('.os__acoes button', { hasText: 'Salvar' }).click(); await p.waitForTimeout(1500);
    const titulo = await p.locator('.os__numero').innerText(); dizer('OS criada', titulo);
    await medir(p, 'A OS (recém-criada)');

    // ---- itens: incluir, flag ----
    await p.locator('summary button', { hasText: 'Incluir item' }).click();
    await p.locator('.os__sec--itens form.os__novo input[type="text"]').first().fill('CHIP'); await p.waitForTimeout(900);
    await p.locator('.os__sec--itens form.os__novo .os__achados button').first().click();
    await p.locator('.os__sec--itens form.os__novo label.os__marca', { hasText: 'Comodato' }).locator('input').check();
    await p.locator('.os__sec--itens form.os__novo button[type="submit"]').click(); await p.waitForTimeout(1200);
    dizer('itens', await p.locator('.os__sec--itens tbody tr').allInnerTexts());
    const caixas = p.locator('.os__sec--itens tbody input.os__caixa');
    dizer('flags antes (comodato, cobrar)', [await caixas.nth(0).isChecked(), await caixas.nth(1).isChecked()]);
    await caixas.nth(1).check(); await p.waitForTimeout(1000);
    dizer('flags depois de marcar Cobrar', [await p.locator('.os__sec--itens tbody input.os__caixa').nth(0).isChecked(), await p.locator('.os__sec--itens tbody input.os__caixa').nth(1).isChecked()]);
    dizer('total', await p.locator('.os__total').innerText());

    // ---- técnico e equipamento ----
    await p.locator('summary button', { hasText: 'Agendar técnico' }).click();
    await p.locator('.os__sec--tecnicos form.os__novo select').selectOption({ index: 1 });
    await p.locator('.os__sec--tecnicos form.os__novo input[type="datetime-local"]').fill('2026-12-20T09:00');
    await p.locator('.os__sec--tecnicos form.os__novo button[type="submit"]').click(); await p.waitForTimeout(1200);
    dizer('técnicos', await p.locator('.os__sec--tecnicos tbody tr').first().innerText());
    dizer('status da OS depois de agendar', await p.locator('.os__topo .os__selo').first().innerText());
    await p.locator('summary button', { hasText: 'Adicionar' }).click();
    await p.locator('.os__sec--equip form.os__novo input[type="text"]').fill('000000000000001');
    await p.locator('.os__sec--equip form.os__novo button[type="submit"]').click(); await p.waitForTimeout(1200);
    dizer('equipamento', await p.locator('.os__sec--equip tbody tr').first().innerText());

    // ---- anexo ----
    await p.locator('.os__sec--anexos summary').click(); await p.waitForTimeout(200);
    await p.locator('.os__sec--anexos input[type="file"]').setInputFiles({ name: 'foto_teste.png', mimeType: 'image/png', buffer: Buffer.from('89504e470d0a1a0a', 'hex') });
    await p.locator('.os__sec--anexos form button[type="submit"]').click(); await p.waitForTimeout(1200);
    dizer('anexos', await p.locator('.os__sec--anexos tbody tr').allInnerTexts());
    await p.locator('.os__sec--historico summary').click(); await p.waitForTimeout(200);
    await foto(p, '04_os_completa'); await medir(p, 'A OS (completa)');
    dizer('seções', await p.locator('.os__sec-nome').allInnerTexts());
    dizer('cores das seções', await p.locator('.os__sec').evaluateAll((s) => s.map((x) => getComputedStyle(x).borderLeftColor)));
    await p.locator('button', { hasText: 'Recolher tudo' }).click(); await p.waitForTimeout(300); await foto(p, '05_os_recolhida', false);
    dizer('resumos', await p.locator('.os__sec-valor').allInnerTexts());
    await p.locator('button', { hasText: 'Expandir tudo' }).click(); await p.waitForTimeout(300);

    // ---- imprimir ----
    await p.locator('.os__acoes button', { hasText: 'Imprimir' }).click(); await p.waitForTimeout(900);
    dizer('logo carregou (largura natural)', await p.evaluate(() => { const i = document.querySelector('.os__papel img'); return i && i.complete ? i.naturalWidth : 0; }));
    dizer('OS impressa', (await p.locator('.os__papel').innerText()).replace(/\n+/g, ' | ').slice(0, 600));
    await foto(p, '06_os_impressa', false); await p.locator('.os__papel').screenshot({ path: `${SAIDA}/06b_papel.png` });
    await p.locator('.os__dialogo button', { hasText: 'Fechar' }).click();

    // ---- finalizar (ciência + flag), reabrir, excluir ----
    await p.locator('.os__acoes button', { hasText: /^Finalizar$/ }).click(); await p.waitForTimeout(300);
    await p.locator('[role="dialog"] button', { hasText: 'Ok' }).click(); await p.waitForTimeout(1300);
    dizer('finalizar SEM solução técnica (recusa)', await p.locator('[role="alert"]').innerText().catch(() => '(sem alerta)'));
    await p.locator('textarea[aria-label="Solução técnica"]').fill('Teste da sonda: instalado e testado.');
    await p.locator('.os__acoes button', { hasText: /^Finalizar$/ }).click(); await p.waitForTimeout(300);
    await foto(p, '07_dialogo_finalizar', false);
    dizer('diálogo do Finalizar', (await p.locator('[role="dialog"]').innerText()).replace(/\n+/g, ' | '));
    await p.locator('[role="dialog"] input[type="checkbox"]').uncheck();      // a sonda NÃO envia nada ao cliente
    await p.locator('[role="dialog"] button', { hasText: 'Ok' }).click(); await p.waitForTimeout(1800);
    dizer('depois do Ok', { status: await p.locator('.os__topo .os__selo').first().innerText(), aviso: await p.locator('.os__ok').innerText().catch(() => null),
      botoes: await p.locator('.os__acoes button').allInnerTexts(), camposTravados: await p.locator('.os__sec fieldset[disabled]').count() });
    await foto(p, '08_os_finalizada', false);
    await p.locator('.os__acoes button', { hasText: 'Reabrir' }).click(); await p.waitForTimeout(300);
    const conf = p.locator('[role="dialog"] button', { hasText: 'Confirmar' });
    await p.locator('[role="dialog"] input[type="text"]').nth(0).fill('reabrir'); await p.locator('[role="dialog"] input[type="text"]').nth(1).fill('teste da sonda');
    dizer('Confirmar com "reabrir" minúsculo está travado', await conf.isDisabled());
    await p.locator('[role="dialog"] input[type="text"]').nth(0).fill('REABRIR'); await foto(p, '09_dialogo_reabrir', false);
    dizer('Confirmar com REABRIR liberado', !(await conf.isDisabled()));
    await conf.click(); await p.waitForTimeout(1500);
    dizer('depois de reabrir', await p.locator('.os__topo .os__selo').first().innerText());
    await p.locator('.os__acoes button', { hasText: 'Excluir' }).click(); await p.waitForTimeout(300);
    await p.locator('[role="dialog"] input[type="text"]').nth(0).fill('EXCLUIR'); await p.locator('[role="dialog"] input[type="text"]').nth(1).fill('OS de teste da sonda');
    await p.locator('[role="dialog"] button', { hasText: 'Confirmar' }).click(); await p.waitForTimeout(1500);
    dizer('depois de excluir', { status: await p.locator('.os__topo .os__selo').first().innerText(), botoes: await p.locator('.os__acoes button').allInnerTexts() });
    dizer('histórico', (await p.locator('.os__historico > div').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ').slice(0, 90)));

    // ---- segunda OS, que fica aberta, para a Lista, as visões e o Relatório terem o que mostrar ----
    await p.locator('.tela__cabecalho button', { hasText: 'Nova OS' }).click(); await p.waitForTimeout(700);
    await campo(p, 'Tipo').locator('select').selectOption({ index: 1 }); await campo(p, 'Problema').locator('select').selectOption({ index: 1 });
    await campo(p, 'Produto / Serviço').locator('input').fill('INSTALA'); await p.waitForTimeout(900); await p.locator('.os__achados button').first().click();
    await campo(p, 'Cliente').locator('input').fill('PASTELARIA VELASCO'); await p.waitForTimeout(900);
    if (await p.locator('.os__achados button').count()) await p.locator('.os__achados button').first().click();
    await campo(p, 'Placa').locator('input').fill('TST9T98'); await p.keyboard.press('Escape');
    await campo(p, 'Descrição').locator('textarea').fill('TESTE DA SONDA: segunda OS, fica aberta até a limpeza');
    await p.locator('.os__acoes button', { hasText: 'Salvar' }).click(); await p.waitForTimeout(1500);
    await p.locator('summary button', { hasText: 'Incluir item' }).click();
    await p.locator('.os__sec--itens form.os__novo input[type="text"]').first().fill('CHIP'); await p.waitForTimeout(900); await p.locator('.os__sec--itens form.os__novo .os__achados button').first().click();
    await p.locator('.os__sec--itens form.os__novo button[type="submit"]').click(); await p.waitForTimeout(1000);
    await p.locator('summary button', { hasText: 'Agendar técnico' }).click(); await p.locator('.os__sec--tecnicos form.os__novo select').selectOption({ index: 1 });
    await p.locator('.os__sec--tecnicos form.os__novo input[type="datetime-local"]').fill('2026-12-21T14:00'); await p.locator('.os__sec--tecnicos form.os__novo button[type="submit"]').click(); await p.waitForTimeout(1000);

    await aba(p, 'Lista'); await foto(p, '10_lista_com_os'); await medir(p, 'Lista com OS');
    dizer('linhas', (await p.locator('table.tabela tbody tr').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ').slice(0, 150)));
    dizer('seletor de prazo', await p.locator('.os__barra .os__seg button').allInnerTexts());
    await p.locator('.os__filtros input[type="date"]').nth(0).fill('2020-01-01'); await p.locator('.os__filtros input[type="date"]').nth(1).fill('2020-01-31');
    await p.locator('button[type="submit"]', { hasText: 'Buscar' }).click(); await p.waitForTimeout(900);
    dizer('filtro de DATA de abertura em jan/2020', await p.locator('table.tabela tbody tr').first().innerText());
    await p.locator('button', { hasText: 'Limpar' }).click(); await p.waitForTimeout(900);
    for (const v of ['Por produto/serviço', 'Por material/serviço', 'Por técnico', 'Por hora']) {
      await p.locator('.os__visoes button', { hasText: v }).click(); await p.waitForTimeout(800);
      dizer('visão ' + v, { colunas: await p.locator('table.tabela thead th').allInnerTexts(), linha1: (await p.locator('table.tabela tbody tr').first().innerText()).replace(/\s+/g, ' ') });
    }
    await foto(p, '11_lista_por_hora', false);
    await aba(p, 'Relatório'); await foto(p, '12_relatorio'); await medir(p, 'Relatório');
    dizer('relatório', (await p.locator('table.tabela tbody tr').allInnerTexts()).slice(0, 3).map((x) => x.replace(/\s+/g, ' ').slice(0, 160)));
    await aba(p, 'Cadastros'); await foto(p, '13_cadastros'); await medir(p, 'Cadastros');
    dizer('cadastros', await p.locator('.ope__seg button').allInnerTexts());
    await p.locator('.ope__seg button', { hasText: 'Status' }).click(); await p.waitForTimeout(700);
    dizer('status (lista fixa)', await p.locator('table.tabela tbody tr').count());

    // ---- Gerar do termo ----
    await aba(p, 'Gerar do termo'); await foto(p, '14_termo_etapa1_vazia', false); await medir(p, 'Gerar do termo');
    dizer('etapas', await p.locator('.op__nome').allInnerTexts());
    dizer('estado inicial', { marcas: await p.locator('.op__marca').allInnerTexts(), trancadas: await p.locator('.op__secao--trancada').count(), dica: await p.locator('.op__dica').innerText(), avancarTravado: await p.locator('.op__rodape button', { hasText: 'Avançar' }).isDisabled() });
    dizer('tipos de operação', await p.locator('#opPerfil option').allInnerTexts());
    await p.locator('#opPerfil').selectOption('contrato_novo');
    await p.locator('.op__drop input[type="file"]').setInputFiles(PDF); await p.waitForTimeout(4000);
    dizer('leitura', await p.locator('.op__info').first().innerText().catch(() => p.locator('.op__msg-erro').innerText()));
    await foto(p, '15_termo_etapa1_lida', false);
    const avancar = async () => { await p.locator('.op__rodape button', { hasText: 'Avançar' }).click(); await p.waitForTimeout(1800); };
    await avancar(); await foto(p, '16_termo_etapa2_cliente', false);
    dizer('etapa 2', { contador: await p.locator('.op__contador').innerText(), tabela: (await p.locator('.op__painel .op__tabela tbody tr').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')), valor1: await p.locator('.op__valor').first().innerText() });
    await avancar();
    dizer('etapa 3 antes', { dica: await p.locator('.op__dica').innerText(), botao: await p.locator('.op__acoes button').first().innerText() });
    await p.locator('.op__acoes button', { hasText: /Cadastrar|Conferir/ }).click(); await p.waitForTimeout(2500);
    await foto(p, '17_termo_etapa3_placas', false);
    dizer('etapa 3 depois', { linhas: (await p.locator('.op__painel .op__tabela tbody tr').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')), rodape: await p.locator('.op__dim').first().innerText() });
    await avancar(); await foto(p, '18_termo_etapa4_itens_por_placa', false);
    dizer('etapa 4', { colunas: (await p.locator('.op__conta').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')), marcadas: await p.locator('.op__marcar input').evaluateAll((c) => c.map((x) => x.checked ? 1 : 0).join('')),
      fora: (await p.locator('.op__painel .op__tabela').last().locator('tbody tr').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')) });
    const col = await p.locator('.op__conta').evaluateAll((ths) => ths.findIndex((t) => /1 de 1|de 1$/.test(t.innerText.replace(/\s+/g, ' ')) && !/todas/.test(t.innerText)));
    if (col >= 0) {
      const n = await p.locator('.op__conta').count();
      await p.locator('.op__marcar input').nth(col).uncheck(); await p.waitForTimeout(300);
      dizer('tirei o item da 1ª placa', { dica: await p.locator('.op__dica').innerText(), avancarTravado: await p.locator('.op__rodape button', { hasText: 'Avançar' }).isDisabled() });
      await foto(p, '19_termo_etapa4_conta_nao_bate', false);
      await p.locator('.op__marcar input').nth(n + col).check(); await p.waitForTimeout(300);
      dizer('pus na 2ª placa', { dica: await p.locator('.op__dica').innerText(), avancarTravado: await p.locator('.op__rodape button', { hasText: 'Avançar' }).isDisabled() });
    }
    await avancar(); await p.waitForTimeout(1500); await foto(p, '20_termo_etapa5_previa');
    dizer('etapa 5', { titulo: await p.locator('.op__previa-titulo').innerText().catch(() => null), trava: await p.locator('.op__msg-erro').allInnerTexts(),
      os: (await p.locator('.op__cartao-previa .op__entre').allInnerTexts()).map((x) => x.replace(/\s+/g, ' ')), gerarTravado: await p.locator('button', { hasText: 'Gerar as OS' }).isDisabled(),
      resumos: await p.locator('.op__valor').allInnerTexts() });
    await p.locator('.op__cab').nth(0).click(); await p.waitForTimeout(400); await foto(p, '21_termo_voltou_para_etapa1', false);

    // ---- tela padrão do painel, para comparar ----
    const tec = p.locator('a', { hasText: /^\s*Técnicos\s*$/ }).first();
    if (!(await tec.isVisible().catch(() => false))) { const g2 = p.locator('button', { hasText: /^\s*cadastro\s*$/i }).first(); if (await g2.count()) { await g2.click().catch(() => {}); await p.waitForTimeout(400); } }
    if (await tec.isVisible().catch(() => false)) { await tec.click(); await p.waitForTimeout(1500); await medir(p, 'REFERÊNCIA: Técnicos'); await foto(p, '22_referencia_tecnicos', false); }
    await ctx.close(); }

  // ============================ 1920 e celular ============================
  for (const [nome, larg, alt] of [['largo', 1920, 1080], ['cel', 390, 844]]) {
    const { ctx, p } = await abrir(larg, alt, nome);
    try {
      await entrar(p); await medir(p, `Lista ${larg}`); await foto(p, `30_${nome}_lista`);
      await p.locator('table.tabela tbody button', { hasText: 'Abrir' }).first().click(); await p.waitForTimeout(1500);
      await medir(p, `A OS ${larg}`); await foto(p, `31_${nome}_os`);
      await aba(p, 'Gerar do termo'); await medir(p, `Gerar do termo ${larg}`); await foto(p, `32_${nome}_termo`, false);
    } catch (e) { console.log(`   [${nome}] NÃO VALIDADO: ${String(e).split('\n')[0].slice(0, 160)}`); await foto(p, `39_${nome}_onde_parou`, false).catch(() => {}); }
    await ctx.close();
  }
  await nav.close();
  console.log('RESPOSTAS DE ERRO DA API:', JSON.stringify(falhas));
  console.log('ERROS DE CONSOLE:', JSON.stringify(erros.slice(0, 15)));
})().catch((e) => { console.error('SONDA FALHOU', String(e).slice(0, 600)); process.exit(1); });
