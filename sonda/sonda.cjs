// Sonda de navegador das telas do Operacional (14/12). So LE e fotografa; nao clica em nada que grave.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', SAIDA = '/dev/shm/sonda_ope';
(async () => {
  fs.mkdirSync(SAIDA, { recursive: true });
  const token = fs.readFileSync('/dev/shm/sonda_ope.token', 'utf8').trim();
  const nav = await chromium.launch();
  const erros = [];
  for (const [nome, larg, alt] of [['desk', 1440, 900], ['cel', 390, 844]]) {
    const ctx = await nav.newContext({ viewport: { width: larg, height: alt } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), token);
    const p = await ctx.newPage();
    p.on('console', (m) => { if (m.type() === 'error') erros.push(`[${nome}] ${m.text().slice(0, 200)}`); });
    p.on('pageerror', (e) => erros.push(`[${nome}] PAGEERROR ${String(e).slice(0, 200)}`));
    const medir = async (rot) => {
      const m = await p.evaluate(() => {
        const q = (s) => document.querySelector(s), r = (e) => e ? (({ x, y, width, height }) => ({ x: Math.round(x), y: Math.round(y), w: Math.round(width), h: Math.round(height) }))(e.getBoundingClientRect()) : null;
        const tela = q('.tela'), pai = tela ? tela.parentElement : null;
        return { janela: innerWidth, docScroll: document.documentElement.scrollWidth, h1: q('h1') ? q('h1').innerText : null, h1px: q('h1') ? getComputedStyle(q('h1')).fontSize : null,
          tela: r(tela), pai: r(pai), paiClasse: pai ? pai.className : null, telaMax: tela ? getComputedStyle(tela).maxWidth : null,
          blocos: [...document.querySelectorAll('.ope__bloco')].map(r), tabela: r(q('table.tabela')), abas: [...document.querySelectorAll('.ope__aba')].map((a) => a.innerText),
          botoes: [...document.querySelectorAll('button')].map((b) => b.innerText.trim()).filter(Boolean).slice(0, 40), alerta: q('[role="alert"]') ? q('[role="alert"]').innerText : null,
          menu: [...document.querySelectorAll('nav a, aside a')].map((a) => a.innerText.trim()).filter((t) => /Ordem de servi|Hub T|Checklist interno|Operacional/.test(t)) };
      });
      console.log(`== ${nome} ${rot}:`, JSON.stringify(m));
    };
    await p.goto(BASE + '/operacional/os', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
    await medir('os/lista'); await p.screenshot({ path: `${SAIDA}/${nome}_os_lista.png`, fullPage: true });
    for (const a of ['Gerar do termo', 'Prioridade', 'Tipo']) {
      const b = p.locator('.ope__aba', { hasText: a }).first();
      if (await b.count()) { await b.click(); await p.waitForTimeout(700); await medir('os/' + a); await p.screenshot({ path: `${SAIDA}/${nome}_os_${a.replace(/ /g, '_')}.png`, fullPage: true }); }
    }
    await p.goto(BASE + '/operacional/tecnicos', { waitUntil: 'networkidle' }); await p.waitForTimeout(500); await medir('tecnicos'); await p.screenshot({ path: `${SAIDA}/${nome}_tecnicos.png`, fullPage: true });
    await p.goto(BASE + '/operacional/checklist', { waitUntil: 'networkidle' }); await p.waitForTimeout(500); await medir('checklist'); await p.screenshot({ path: `${SAIDA}/${nome}_checklist.png`, fullPage: true });
    if (nome === 'desk') {   // referencia: uma tela do padrao, para comparar a dimensao
      await p.goto(BASE + '/tecnicos', { waitUntil: 'networkidle' }); await p.waitForTimeout(500); await medir('REFERENCIA tecnicos'); await p.screenshot({ path: `${SAIDA}/${nome}_ref_tecnicos.png`, fullPage: false });
    }
    await ctx.close();
  }
  await nav.close();
  console.log('ERROS DE CONSOLE:', JSON.stringify(erros.slice(0, 12)));
})().catch((e) => { console.error('SONDA FALHOU', e); process.exit(1); });
