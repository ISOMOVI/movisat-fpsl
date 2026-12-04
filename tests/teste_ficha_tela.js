/* A FICHA CONTRATUAL na CTR_1.1, exercitada. 2026-12-03.
 *
 * 🚨 EXERCITAR, NAO LER. `grep` ja confirmou que `abrirFicha` esta no arquivo,
 * e isso nao prova que o campo aparece, que o medido fica a vista, nem que o
 * selo "nao usado" nasce nos tres campos que ninguem le. A licao do `M17`.
 *
 * ⚠️ O jsdom nao faz layout: isto prova estrutura e texto, nunca os 16px do
 * input -- esses sao CSS, e o bloco [5] confere que a regra existe na folha.
 */
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const HTML = fs.readFileSync(
  path.join(__dirname, '..', 'frontend', 'contratos.html'), 'utf8');

let ok = 0; const falhas = [];
function checar(rot, esp, obt) {
  const a = JSON.stringify(esp), b = JSON.stringify(obt);
  if (a === b) { ok++; console.log('  OK   ' + rot); }
  else { falhas.push(rot); console.log('  FALHA ' + rot + ': esperado ' + a + ', obtido ' + b); }
}

/* Roda so o <script> da pagina, num DOM minimo. ⚠️ `montarSidebar` e `auth`
   nao existem aqui: substituidos, porque o alvo e a ficha, nao o menu. */
const dom = new JSDOM('<body><div id="painelFicha"></div></body>',
                      { url: 'http://x/painel/contratos' });
global.window = dom.window;
global.document = dom.window.document;
global.localStorage = dom.window.localStorage;
localStorage.setItem('fpsl_painel_token', 't');
global.montarSidebar = () => {};
global.fetch = () => Promise.resolve({ ok: true, json: () => ({}) });

const corpo = HTML.replace(/[\s\S]*?<script>\n/, '').replace(/<\/script>[\s\S]*/, '');
eval(corpo);

/* A resposta como a rota devolve: ficha nunca preenchida, e o retrato medido
   com o caso que importa -- 📏 726 dos 800 contratos tem 3 dias distintos. */
const RESP = {
  cnpj: '11111111111111', numero: '2058',
  ficha: { pro_rata: false, pro_rata_base: 'dias_do_mes', aviso_previo_dias: null,
           forma_pagamento: null, dia_pagamento: null, observacao: null,
           gravada: false, atualizado_em: null, atualizado_por: null },
  medido: { dia_vencimento: 10, dias_distintos: 3, dia_vencimento_confiavel: false,
            placas_cobraveis: 2, placas_com_data_de_inicio: 1,
            placas_sem_data_de_inicio: 1, na_carteira: true,
            aviso_previo_padrao: 90 },
  bases: { dias_do_mes: 'dias corridos do mes real' },
  em_uso: { pro_rata: true, pro_rata_base: true, aviso_previo_dias: false,
            forma_pagamento: false, dia_pagamento: false, observacao: false },
  nao_em_uso_explica: 'o aviso previo continua usando o padrao de 90 dias',
};

desenharFichaContrato(RESP);
const p = document.getElementById('painelFicha');
const txt = p.textContent;

console.log('[1] os seis campos dele estao na tela');
['fiProRata', 'fiBase', 'fiAviso', 'fiForma', 'fiDia', 'fiObs'].forEach(function (id) {
  checar('existe ' + id, true, !!document.getElementById(id));
});
checar('e o botao de salvar', 1, p.querySelectorAll('button[type="submit"]').length);

console.log('\n[2] 🔵 O MEDIDO FICA A VISTA, ao lado do campo dele');
// Decisao 4 dele. O `dia_pagamento` esta vazio e a planilha diz 10: a tela
// mostra os dois, e nao usa o 10 como valor do campo.
checar('o campo de dia nasce VAZIO', '', document.getElementById('fiDia').value);
checar('e a planilha aparece ao lado', true, /na planilha: dia 10/.test(txt));
// 🚨 E o aviso de que o dia nao e unico. 📏 726 dos 800 contratos tem 3.
checar('com o aviso dos dias distintos', true,
       /3 dias distintos neste contrato/.test(txt));
checar('o padrao de aviso previo aparece', true, /vazio = 90/.test(txt));
checar('e e o placeholder, nao o valor',
       ['', '90'],
       [document.getElementById('fiAviso').value,
        document.getElementById('fiAviso').getAttribute('placeholder')]);
// 📏 534 das 2.815 cobraveis da base nao tem data de inicio: sem data nao ha
// rateio, e a ficha diz quantas sao deste contrato.
checar('diz quantas placas nao tem data', true,
       /1 sem data de início/.test(txt));

console.log('\n[3] 🚨 A TELA DIZ O QUE AINDA NAO ESTA LIGADO');
// Omitir seria a tela prometendo efeito que nao tem.
const selos = Array.from(p.querySelectorAll('.tag')).map(t => t.textContent.trim());
// ⚠️ QUATRO, nao tres: eu contei `aviso_previo_dias`, `forma_pagamento` e
// `dia_pagamento` e esqueci a `observacao`, que tambem grava e ninguem le. A
// tela estava certa e a minha conta errada -- e o numero sai do `em_uso` que o
// servidor manda, nao de uma lista que eu escrevo aqui.
const naoUsados = Object.keys(RESP.em_uso).filter(k => !RESP.em_uso[k]);
checar('um selo por campo nao usado', naoUsados.length,
       selos.filter(s => s === 'não usado').length);
checar('e sao estes quatro',
       ['aviso_previo_dias', 'dia_pagamento', 'forma_pagamento', 'observacao'],
       naoUsados.sort());
// E eles estao nos campos certos: os tres que gravam e ninguem le.
const rot = (id) => document.getElementById(id).closest('label').textContent;
checar('aviso previo marcado', true, /não usado/.test(rot('fiAviso')));
checar('forma marcada', true, /não usado/.test(rot('fiForma')));
checar('dia marcado', true, /não usado/.test(rot('fiDia')));
// 🚨 E o pro rata NAO e marcado: esse e lido pela geracao de verdade.
checar('pro rata NAO marcado', false, /não usado/.test(rot('fiProRata')));

console.log('\n[4] a base e so a que ele escolheu');
// 🚨 `30_comercial` era a outra opcao do quadro e ele nao a escolheu: ela nao
// existe no codigo, entao nao pode aparecer na tela.
const bases = Array.from(document.getElementById('fiBase').options).map(o => o.value);
checar('uma opcao de base', ['dias_do_mes'], bases);
checar('e nenhuma comercial', false, /comercial/i.test(txt));

console.log('\n[5] o estado da ficha se diz');
checar('nunca preenchida', true, /nunca preenchida/.test(txt));
const cheia = JSON.parse(JSON.stringify(RESP));
cheia.ficha.gravada = true;
cheia.ficha.pro_rata = true;
cheia.ficha.atualizado_em = '2026-12-03T18:00:00';
cheia.ficha.atualizado_por = 'iago';
cheia.ficha.dia_pagamento = 5;
desenharFichaContrato(cheia);
const t2 = document.getElementById('painelFicha').textContent;
checar('quem alterou aparece', true, /por iago/.test(t2));
checar('o pro rata ligado vem selecionado', '1',
       document.getElementById('fiProRata').value);
checar('e o dia dele, nao o da planilha', '5',
       document.getElementById('fiDia').value);
// ⚠️ E o da planilha continua a vista, lado a lado.
checar('com o da planilha ainda visivel', true, /na planilha: dia 10/.test(t2));

console.log('\n[6] o CSS dos campos existe na folha desta tela');
// 🚨 `.campo-ficha` e marcacao que so esta tela cria. Se o estilo nao estivesse
// aqui, os campos nasceriam crus -- e o jsdom nao faz layout, entao nenhuma
// trava de estrutura pegaria.
['.campo-ficha', '.btn-fichinha', '.btn-sec'].forEach(function (c) {
  checar('a folha traz ' + c, true, HTML.indexOf(c + ' ') >= 0 || HTML.indexOf(c + ',') >= 0 || HTML.indexOf(c + '{') >= 0);
});
// ⚠️ 16px no input: campo menor faz o iPhone dar zoom ao focar.
checar('o input e 16px', true, /\.campo-ficha input[^}]*font-size:16px/s.test(HTML));

console.log('\n[7] salvar manda PUT e repinta com o que o servidor RELEU');
let enviado = null;
global.fetch = function (url, opc) {
  enviado = { url: url, metodo: opc.metodo || opc.method, corpo: JSON.parse(opc.body) };
  // O servidor devolve a ficha RELIDA, com o dia normalizado.
  const volta = JSON.parse(JSON.stringify(RESP));
  volta.ficha.gravada = true; volta.ficha.pro_rata = true;
  volta.ficha.dia_pagamento = 7;
  return Promise.resolve({ ok: true, json: () => Promise.resolve(volta) });
};
global.auth = () => ({ Authorization: 'Bearer t' });
document.getElementById('fiProRata').value = '1';
document.getElementById('fiDia').value = '31';
return (async function () {
  await salvarFicha({ preventDefault: () => {} }, '11111111111111', '2058');
  checar('o metodo e PUT', 'PUT', enviado.metodo);
  checar('a rota leva cnpj e numero', true,
         /\/ficha\/11111111111111\/2058$/.test(enviado.url));
  checar('o pro rata vai como booleano', true, enviado.corpo.pro_rata);
  // 🚨 A tela repinta com a RELEITURA: o servidor devolveu 7 e e o 7 que
  // aparece, nao o 31 que eu digitei. Pintar o enviado esconderia qualquer
  // normalizacao ou recusa parcial do servidor.
  checar('e repinta com o 7 do servidor, nao o 31 digitado', '7',
         document.getElementById('fiDia').value);

  console.log('\n[8] 🚨 A RECUSA E RESPOSTA, com o motivo do servidor');
  global.fetch = () => Promise.resolve({
    ok: false, status: 400,
    json: () => Promise.resolve({ detail: "base de rateio desconhecida: '30_comercial'" }) });
  await salvarFicha({ preventDefault: () => {} }, '11111111111111', '2058');
  checar('o motivo do servidor aparece', true,
         /30_comercial/.test(document.getElementById('fiMsg').textContent));

  console.log('\n' + '='.repeat(52));
  console.log(ok + ' verificacoes OK, ' + falhas.length + ' falha(s)');
  falhas.forEach(f => console.log('  - ' + f));
  process.exit(falhas.length ? 1 : 0);
})();
