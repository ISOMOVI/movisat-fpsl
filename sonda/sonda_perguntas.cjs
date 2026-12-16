// Sonda da aba PERGUNTAS do Checklist interno (so tela: edita na tela, NAO salva). 14/12/2026.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8008', SAIDA = '/dev/shm/sonda_perg';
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
  await p.goto(BASE + '/operacional/checklist', { waitUntil: 'load' }); await p.waitForTimeout(2500);
  console.log('abas do Checklist interno:', JSON.stringify(await p.locator('.ope__aba').allInnerTexts()), '| "Por etapa" sumiu:', (await p.locator('.ope__aba', { hasText: 'Por etapa' }).count()) === 0);
  await p.locator('.ope__aba', { hasText: 'Perguntas' }).click(); await p.waitForTimeout(1800);
  const m = async (rot) => console.log(`== ${rot}:`, JSON.stringify(await p.evaluate(() => ({ rolaLado: document.documentElement.scrollWidth > innerWidth, tela: Math.round(document.querySelector('.tela').getBoundingClientRect().width),
    tipos: [...document.querySelectorAll('select[aria-label="Tipo de OS"] option')].map((o) => o.innerText), escolhido: document.querySelector('select[aria-label="Tipo de OS"]').selectedOptions[0].innerText,
    etapas: [...document.querySelectorAll('.ope__etapa legend')].map((l) => l.innerText), linhas: document.querySelectorAll('.ope__perguntas tbody tr').length,
    doSistema: [...document.querySelectorAll('.ope__perguntas tbody tr')].filter((t) => t.innerText.includes('do sistema')).map((t) => t.querySelector('input').value),
    salvarTravado: [...document.querySelectorAll('button')].find((b) => b.innerText.trim() === 'Salvar perguntas').disabled }))));
  await m('Perguntas (ao abrir)'); await p.screenshot({ path: `${SAIDA}/01_perguntas.png` }); await p.screenshot({ path: `${SAIDA}/02_perguntas_inteira.png`, fullPage: true });
  await p.evaluate(() => document.querySelectorAll('.ope__etapa')[2].scrollIntoView({ block: 'start' })); await p.waitForTimeout(300); await p.screenshot({ path: `${SAIDA}/03_etapa_servico_feito.png` });
  // edita NA TELA (sem salvar): muda um texto, adiciona pergunta com foto, e desfaz
  await p.locator('.ope__etapa').nth(0).locator('button', { hasText: 'Adicionar pergunta' }).click();
  const nova = p.locator('.ope__etapa').nth(0).locator('tbody tr').last();
  await nova.locator('input[type="text"]').first().fill('Foto da fachada do cliente'); await nova.locator('select').selectOption('foto'); await nova.locator('input[type="checkbox"]').first().check();
  await p.evaluate(() => document.querySelectorAll('.ope__etapa')[0].scrollIntoView({ block: 'start' })); await p.waitForTimeout(300);
  await m('Perguntas (com pergunta nova, sem salvar)'); await p.screenshot({ path: `${SAIDA}/04_pergunta_nova_sem_salvar.png` });
  console.log('   troca de tipo travada enquanto não salva:', await p.locator('select[aria-label="Tipo de OS"]').isDisabled());
  await p.locator('button', { hasText: 'Desfazer' }).click(); await p.waitForTimeout(1200);
  console.log('   desfazer voltou ao salvo:', (await p.locator('.ope__etapa').nth(0).locator('tbody tr').count()));
  await p.locator('.ope__aba', { hasText: 'Checklist técnico' }).click(); await p.waitForTimeout(1500);
  console.log('preenchimento do operador: tipos =', JSON.stringify(await p.locator('select[aria-label="Tipo de checklist"] option').allInnerTexts()), '| título =', await p.locator('form h2').innerText());
  await p.screenshot({ path: `${SAIDA}/05_operador_tipo_de_checklist.png` });
  console.log('gravações feitas pela sonda (tem de ser nenhuma):', JSON.stringify(gravou), '| erros:', JSON.stringify(erros));
  await nav.close();
})().catch((e) => { console.error('SONDA FALHOU', String(e).slice(0, 500)); process.exit(1); });
