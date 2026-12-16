// Sonda de navegador SO da tela Ordem de servico (OPE_1.1). So le, mede e fotografa.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', SAIDA = '/dev/shm/sonda_ope';
(async () => {
  fs.mkdirSync(SAIDA, { recursive: true });
  const token = fs.readFileSync('/dev/shm/sonda_ope.token', 'utf8').trim();
  const nav = await chromium.launch(); const erros = [];
  for (const [nome, larg, alt] of [['desk', 1440, 900], ['largo', 1920, 1080], ['cel', 390, 844]]) {
    const ctx = await nav.newContext({ viewport: { width: larg, height: alt } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
    const p = await ctx.newPage();
    p.on('console', (m) => { if (m.type() === 'error') erros.push(`[${nome}] ${m.text().slice(0, 200)}`); });
    p.on('pageerror', (e) => erros.push(`[${nome}] PAGEERROR ${String(e).slice(0, 200)}`));
    const medir = async (rot) => {
      const m = await p.evaluate(() => {
        const q = (s) => document.querySelector(s), r = (e) => e ? (({ x, y, width, height }) => ({ x: Math.round(x), y: Math.round(y), w: Math.round(width), h: Math.round(height) }))(e.getBoundingClientRect()) : null;
        const tela = q('.tela'), pai = tela ? tela.parentElement : null, cs = tela ? getComputedStyle(tela) : null;
        const tab = q('table.tabela');
        return { url: location.pathname, janela: innerWidth, docScroll: document.documentElement.scrollWidth, h1: q('h1') ? q('h1').innerText : null,
          tela: r(tela), telaClasses: tela ? tela.className : null, telaMax: cs ? cs.maxWidth : null, telaMargem: cs ? cs.margin : null, pai: r(pai), paiClasse: pai ? pai.className : null,
          duas: r(q('.ope__duas')), duasCols: q('.ope__duas') ? getComputedStyle(q('.ope__duas')).gridTemplateColumns : null,
          blocos: [...document.querySelectorAll('.ope__bloco')].map(r), tabela: r(tab), tabelaRola: tab ? tab.scrollWidth > tab.parentElement.clientWidth : null,
          ths: tab ? [...tab.querySelectorAll('th')].map((t) => t.innerText) : [], abas: [...document.querySelectorAll('.ope__aba')].map((a) => a.innerText),
          campos: [...document.querySelectorAll('.tela label')].map((l) => l.innerText.trim().split('\n')[0]).slice(0, 30),
          botoes: [...document.querySelectorAll('.tela button')].map((b) => b.innerText.trim()).filter(Boolean).slice(0, 40), alerta: q('[role="alert"]') ? q('[role="alert"]').innerText : null };
      });
      console.log(`== ${nome} ${rot}:`, JSON.stringify(m));
    };
    // O painel so abre o Inicio para quem nao iniciou o turno (regra de 09/12). A sonda nao inicia turno de ninguem:
    // deixa a consulta da jornada sem resposta, e o proprio painel nao trava quem ficou sem resposta.
    await p.route('**/api/eu/jornada', (r) => r.abort());
    await p.goto(BASE + '/', { waitUntil: 'load' }); await p.waitForTimeout(1500);
    const item = p.locator('a', { hasText: 'Ordem de serviço' }).first();
    if (!(await item.isVisible().catch(() => false))) {          // grupo fechado (ou menu do celular): abre e tenta de novo
      const grupo = p.locator('button', { hasText: /^\s*operacional\s*$/i }).first();
      if (await grupo.count()) { await grupo.click().catch(() => {}); await p.waitForTimeout(400); }
    }
    console.log(`   [${nome}] item do menu visivel:`, await item.isVisible().catch(() => false), '| href:', await item.getAttribute('href').catch(() => null));
    await item.click({ timeout: 8000 }); await p.waitForTimeout(1200);
    await medir('lista'); await p.screenshot({ path: `${SAIDA}/${nome}_os_lista.png`, fullPage: true });
    const nova = p.locator('.tela button', { hasText: 'Nova OS' }).first();
    if (await nova.count()) { await nova.click(); await p.waitForTimeout(400); await p.screenshot({ path: `${SAIDA}/${nome}_os_nova.png`, fullPage: true }); await nova.click(); }
    const t = p.locator('.ope__aba', { hasText: 'Gerar do termo' }).first();
    await t.click(); await p.waitForTimeout(900); await medir('gerar do termo'); await p.screenshot({ path: `${SAIDA}/${nome}_os_termo.png`, fullPage: true });
    if (nome === 'desk') {   // a tela padrao do painel, para comparar a dimensao
      const tec = p.locator('a', { hasText: /^\s*Técnicos\s*$/ }).first();
      if (!(await tec.isVisible().catch(() => false))) { const g2 = p.locator('button', { hasText: /^\s*cadastro\s*$/i }).first(); if (await g2.count()) { await g2.click().catch(() => {}); await p.waitForTimeout(400); } }
      if (await tec.isVisible().catch(() => false)) { await tec.click(); await p.waitForTimeout(1200); await medir('REFERENCIA Tecnicos'); await p.screenshot({ path: `${SAIDA}/${nome}_ref_tecnicos.png`, fullPage: false }); }
    }
    await ctx.close();
  }
  await nav.close();
  console.log('ERROS DE CONSOLE:', JSON.stringify(erros.slice(0, 12)));
})().catch((e) => { console.error('SONDA FALHOU', e); process.exit(1); });
