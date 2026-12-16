// Sonda da aba PERGUNTAS (2o desenho: grade -> novo tipo -> editar). 14/12/2026.
// Grava SO num tipo de teste ("Zz teste sonda"), criado e excluido pela propria sonda. Nao toca nos tipos reais.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8008', SAIDA = '/dev/shm/sonda_perg2', NOME = 'Zz teste sonda';
(async () => {
  fs.rmSync(SAIDA, { recursive: true, force: true }); fs.mkdirSync(SAIDA, { recursive: true });
  const token = fs.readFileSync('/dev/shm/sonda_ope.token', 'utf8').trim();
  const nav = await chromium.launch();
  const ctx = await nav.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
  const p = await ctx.newPage(); const erros = []; const gravou = [];
  p.on('pageerror', (e) => erros.push(String(e).slice(0, 200)));
  p.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/fpsl-interno/')) gravou.push(r.method() + ' ' + r.url().split('/api/fpsl-interno/')[1]); });
  await p.route('**/api/eu/jornada', (r) => r.abort());
  const lado = () => p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  const foto = async (n) => { await p.waitForTimeout(350); await p.screenshot({ path: `${SAIDA}/${n}.png` }); };
  await p.goto(BASE + '/operacional/checklist', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  await p.locator('.ope__aba', { hasText: 'Perguntas' }).click(); await p.waitForTimeout(1500);
  const grade = () => p.locator('.ope__ck-grade tbody tr').evaluateAll((ts) => ts.map((t) => [...t.querySelectorAll('td')].slice(0, 6).map((d) => d.innerText.trim()).join(' | ')));
  const antes = await grade();
  console.log('GRADE:', JSON.stringify(antes), '| rola de lado:', await lado()); await foto('1_grade');
  // novo tipo, duplicando de Retirada
  await p.locator('button', { hasText: 'Novo tipo' }).click(); await p.locator('input[placeholder="ex.: Vistoria"]').fill(NOME); await p.locator('select[aria-label="Duplicar de"]').selectOption({ label: 'Retirada' });
  await foto('2_novo_tipo');
  await p.locator('button', { hasText: 'Criar e editar' }).click(); await p.waitForTimeout(1500);
  console.log('EDITAR (recém-criado):', await p.locator('input[aria-label="Nome do tipo"]').inputValue(), '|', await p.locator('.ope__ck-conta').innerText(), '| perguntas na lista:', await p.locator('.ope__ck-q').count(), '| rola de lado:', await lado());
  await foto('3_editar_vazio');
  // edita uma pergunta de escolha
  await p.locator('.ope__ck-q', { hasText: 'Lataria' }).click();
  await p.locator('input[aria-label="Nova opção"]').fill('Amassado'); await p.locator('.ope__ck-add button').click(); await p.locator('input[aria-label="Obrigatória"]').uncheck();
  await foto('4_editando_escolha');
  // pergunta nova com foto
  await p.locator('button[aria-label="Adicionar pergunta em O serviço"]').click();
  await p.locator('textarea[aria-label="Texto da pergunta"]').fill('Foto da fachada do cliente'); await p.locator('select[aria-label="Tipo de resposta"]').selectOption('foto'); await p.locator('input[aria-label="Obrigatória"]').check();
  await p.evaluate(() => scrollTo(0, 0)); await foto('5_pergunta_nova_foto');
  // pergunta do sistema
  await p.locator('.ope__ck-q', { hasText: 'Assinatura do técnico' }).click(); await p.waitForTimeout(200);
  console.log('pergunta do sistema: tipo travado', await p.locator('select[aria-label="Tipo de resposta"]').isDisabled(), '| tem Remover:', await p.locator('.ope__ck-painel button', { hasText: 'Remover' }).count());
  console.log('antes de salvar:', await p.locator('.ope__ck-conta').innerText());
  await p.locator('.ope__ck-cab button', { hasText: 'Salvar' }).click(); await p.waitForTimeout(1500);
  console.log('depois de salvar:', await p.locator('[role="status"]').innerText().catch(() => 'SEM AVISO'), '|', await p.locator('.ope__ck-conta').innerText());
  console.log('   releitura: fachada =', await p.locator('.ope__ck-q', { hasText: 'Foto da fachada do cliente' }).innerText().then((t) => t.replace(/\s+/g, ' ')), '| lataria =', await p.locator('.ope__ck-q', { hasText: 'Lataria' }).innerText().then((t) => t.replace(/\s+/g, ' ')));
  await p.evaluate(() => scrollTo(0, 0)); await foto('6_salvo');
  // volta para a grade e exclui o tipo de teste
  await p.locator('.ope__volta').click(); await p.waitForTimeout(1200);
  console.log('GRADE com o tipo de teste:', JSON.stringify((await grade()).filter((l) => l.startsWith(NOME))));
  await foto('7_grade_com_teste');
  await p.locator(`button[aria-label="Excluir ${NOME}"]`).click(); await foto('8_confirmar_exclusao');
  await p.locator('button', { hasText: 'Sim, excluir' }).click(); await p.waitForTimeout(1200);
  const depois = await grade();
  console.log('GRADE depois de excluir: igual à do começo =', JSON.stringify(depois.map((l) => l.replace(/ \| [^|]*$/, ''))) === JSON.stringify(antes.map((l) => l.replace(/ \| [^|]*$/, ''))), '| linhas:', depois.length);
  // 390 px
  await p.setViewportSize({ width: 390, height: 800 }); await p.locator('button[aria-label="Editar Instalação"]').click(); await p.waitForTimeout(1200);
  console.log('390 px, editar: rola de lado:', await lado()); await foto('9_editar_390');
  console.log('gravações da sonda:', JSON.stringify(gravou), '| erros:', JSON.stringify(erros));
  await nav.close();
})().catch((e) => { console.error('SONDA FALHOU', String(e).slice(0, 600)); process.exit(1); });
