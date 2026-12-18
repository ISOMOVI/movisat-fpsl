// Sonda do titulo das telas (17/12): a letra da marca e o fio do tema em varias telas, computador e celular.
const { chromium } = require('/home/claude/imagohub/concorrentes/node_modules/playwright');
const fs = require('fs');
const BASE = 'http://127.0.0.1:8008', P = '/dev/shm/sonda_cel_1712';
const tokA = fs.readFileSync(P + '/a.token', 'utf8').trim();
(async () => {
  const nav = await chromium.launch();
  for (const celular of [false, true]) {
    const ctx = await nav.newContext(celular ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } : { viewport: { width: 1440, height: 900 } });
    await ctx.addInitScript((t) => localStorage.setItem('movizap.token', t), tokA);
    const p = await ctx.newPage(); const erros = [];
    p.on('pageerror', (e) => erros.push(String(e).slice(0, 160)));
    await p.route('**/api/eu/jornada', (r) => r.abort());
    for (const rota of ['/inicio', '/chat', '/email', '/config/minha-conta']) {
      await p.goto(BASE + rota, { waitUntil: 'load' }); await p.waitForTimeout(2200);
      const m = await p.evaluate(() => { const h = document.querySelector('.tela h1'); const marca = document.querySelector('.menu__nome'); if (!h) return { semTitulo: true, url: location.pathname };
        const s = getComputedStyle(h), a = getComputedStyle(h, '::after'), sm = marca ? getComputedStyle(marca) : null;
        return { titulo: h.innerText, caixa: s.textTransform, espaco: s.letterSpacing, peso: s.fontWeight, tamanho: s.fontSize, fonteIgualMarca: sm ? (sm.fontFamily === s.fontFamily && sm.textTransform === s.textTransform && sm.fontWeight === s.fontWeight) : null,
          fio: a.content !== 'none' ? { largura: a.width, altura: a.height, cor: a.backgroundImage.slice(0, 34) } : null, temaNaRaiz: document.documentElement.dataset.tema, rolaLado: document.documentElement.scrollWidth > innerWidth }; });
      console.log((celular ? 'celular ' : 'computador ') + rota + ':', JSON.stringify(m));
      if (rota === '/chat' || rota === '/inicio') await p.screenshot({ path: `${P}/ti_${celular ? 'cel' : 'pc'}_${rota.replace(/\W/g, '')}.png` });
    }
    console.log('ERROS', celular ? 'celular' : 'computador', JSON.stringify(erros));
    await ctx.close();
  }
  await nav.close();
})().catch((x) => { console.error('SONDA FALHOU', String(x).slice(0, 500)); process.exit(1); });
