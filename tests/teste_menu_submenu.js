/* O menu e o submenu, exercitados no jsdom. 2026-12-03.
 *
 * 🔵 DELE, 03/12: *"as telas que pedi devem funcionar como Menu e sub menu, por
 * isso dei paragrafo nelas e movi com o tab -- ajuste"*.
 *
 * 🚨 EXERCITAR, NAO LER. `grep` achou `sidebar-submenu` no arquivo e isso nao
 * prova nada: o que importa e se o modulo RECOLHE as telas dentro dele, se o
 * grupo da tela atual abre, e se o clique guarda o estado. A licao do `M17`.
 *
 * ⚠️ O jsdom NAO FAZ LAYOUT: isto prova estrutura, nunca recuo nem fio. O recuo
 * e CSS, e o CSS viaja dentro do proprio `sidebar.js` de propósito -- deixa-lo
 * nas paginas faria a proxima pagina nova nascer com o menu sem recuo, e
 * nenhuma trava pegaria.
 */
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const ARQUIVO = path.join(__dirname, '..', 'frontend', 'sidebar.js');

const dom = new JSDOM('<body><nav class="sidebar-nav" id="sidebarNav"></nav></body>',
                      { url: 'http://x/painel/cadastros/empresas' });
global.window = dom.window;
global.document = dom.window.document;
global.localStorage = dom.window.localStorage;

eval(fs.readFileSync(ARQUIVO, 'utf8'));

const abas = [
  { id:'cadastros', nome:'Resumo', rota:'/painel/cadastros', icone:'bi-a', modulo:'Cadastros' },
  { id:'cadastros', nome:'Empresas e Pessoas', rota:'/painel/cadastros/empresas', icone:'bi-b', modulo:'Cadastros' },
  { id:'cadastros', nome:'Parceiros', rota:'/painel/cadastros/parceiros', icone:'bi-c', modulo:'Cadastros' },
  { id:'contratos', nome:'Resumo de Contratos', rota:'/painel/contratos/resumo', icone:'bi-d', modulo:'Contratos' },
  { id:'contratos', nome:'Gestao', rota:'/painel/contratos', icone:'bi-e', modulo:'Contratos' },
  { id:'financeiro', nome:'Financeiro', rota:'/painel/financeiro', icone:'bi-f', modulo:'Financeiro' },
];

let ok = 0; const falhas = [];
function checar(rot, esp, obt) {
  const a = JSON.stringify(esp), b = JSON.stringify(obt);
  if (a === b) { ok++; console.log('  OK   ' + rot); }
  else { falhas.push(rot); console.log('  FALHA ' + rot + ': esperado ' + a + ', obtido ' + b); }
}
function nav() { return document.getElementById('sidebarNav'); }

const r = desenharAbas(abas);

console.log('[1] o modulo e um MENU clicavel, nao um rotulo pálido');
const grupos = nav().querySelectorAll('button.sidebar-grupo');
checar('tres modulos', 3, grupos.length);
// ⚠️ BUTTON, nao DIV: `div` com `onclick` nao recebe foco nem responde ao
// Enter, e o menu inteiro ficaria fora do alcance do teclado.
checar('e sao BUTTON', ['BUTTON','BUTTON','BUTTON'],
       Array.from(grupos).map(g => g.tagName));
checar('os nomes, na ordem do servidor', ['Cadastros','Contratos','Financeiro'],
       Array.from(grupos).map(g => g.textContent.replace(/[▾\s]+/g, '')));
// 🚨 O titulo NAO NAVEGA: nao existe pagina de modulo, e link que nao leva a
// lugar nenhum e a porta trancada de 14/08 em miniatura.
checar('nenhum modulo e link', 0, nav().querySelectorAll('a.sidebar-grupo').length);

console.log('\n[2] as telas ficam DENTRO do modulo, nao soltas');
const subs = nav().querySelectorAll('.sidebar-submenu');
checar('tres submenus', 3, subs.length);
checar('cada um com as telas do seu modulo', [3,2,1],
       Array.from(subs).map(s => s.querySelectorAll('a').length));
// ⚠️ Se um link escapasse do submenu, apareceria na margem do modulo e a
// hierarquia que ele pediu simplesmente nao existiria.
checar('nenhum link fora de submenu', 0,
       Array.from(nav().children).filter(c => c.tagName === 'A').length);

console.log('\n[3] 🚨 O GRUPO DA TELA ATUAL ABRE SEMPRE');
checar('o ativo e Empresas e Pessoas', 1, r.ativo);
checar('Cadastros aberto', false, subs[0].hasAttribute('hidden'));
checar('e o botao diz que esta aberto', 'true', grupos[0].getAttribute('aria-expanded'));

console.log('\n[4] o clique fecha, e o estado fica guardado');
/* ⚠️ O jsdom nao COMPILA o `onclick=""` inline (sem `runScripts`), entao
   `botao.onclick` e nulo e `click()` nao faz nada. Isto nao e defeito do menu:
   no navegador o `sidebar.js` e script classico, e `function alternarGrupo`
   no topo vira propriedade de `window`, que e o que o atributo chama.
   Aqui prende-se as duas metades em separado: o ATRIBUTO existe e nomeia a
   funcao certa (abaixo), e a FUNCAO faz o que deve (chamada direto). */
checar('o modulo chama alternarGrupo ao clicar', true,
       /alternarGrupo\(this,'sbm1','Contratos'\)/.test(
         grupos[1].getAttribute('onclick') || ''));
checar('e a funcao existe', 'function', typeof alternarGrupo);
function clicar(i) { alternarGrupo(grupos[i], 'sbm' + i,
                                   grupos[i].textContent.replace(/[▾\s]+/g, '')); }
clicar(1);
checar('Contratos fechou', true, subs[1].hasAttribute('hidden'));
// ⚠️ `hidden` E `aria-expanded`, os dois: a seta e o leitor de tela leem o
// atributo, e so o `hidden` esconderia sem dizer que escondeu.
checar('e o botao diz', 'false', grupos[1].getAttribute('aria-expanded'));
checar('guardou o FECHADO', ['Contratos'],
       JSON.parse(localStorage.getItem('fpsl_painel_menu_fechado')));
clicar(1);
checar('o clique de volta abre', false, subs[1].hasAttribute('hidden'));
checar('e limpa o guardado', [], JSON.parse(localStorage.getItem('fpsl_painel_menu_fechado')));

console.log('\n[5] 🚨 O ESTADO GUARDADO NAO FECHA O GRUPO DA TELA ATUAL');
// Quem fechasse Cadastros e depois voltasse a uma tela de Cadastros se
// trancaria para fora com o proprio clique.
localStorage.setItem('fpsl_painel_menu_fechado', JSON.stringify(['Cadastros','Contratos']));
desenharAbas(abas);
let s = nav().querySelectorAll('.sidebar-submenu');
checar('Cadastros, a tela atual, continua ABERTO', false, s[0].hasAttribute('hidden'));
checar('e Contratos, esse sim, fechado', true, s[1].hasAttribute('hidden'));

console.log('\n[6] modulo NOVO nasce aberto');
// 🚨 Guarda-se o FECHADO, nao o aberto. Guardar o aberto faria a tela nova --
// e o `telas.py` ganha modulo sem passar por aqui -- estrear escondida dentro
// de um grupo colapsado, e ninguem saberia que ela subiu.
localStorage.setItem('fpsl_painel_menu_fechado', JSON.stringify(['Contratos']));
desenharAbas(abas.concat([{ id:'novo', nome:'Tela Nova', rota:'/painel/novo',
                            icone:'bi-z', modulo:'Modulo Que Nunca Existiu' }]));
s = nav().querySelectorAll('.sidebar-submenu');
checar('o modulo desconhecido nasce aberto', false, s[3].hasAttribute('hidden'));

console.log('\n[7] aba sem `modulo` nao desaparece');
// 🚨 Cache de uma versao antiga do /me nao tem `modulo`. Sumir com o item
// seria esconder tela que a pessoa TEM -- e foi assim que o painel entrou em
// loop em 17/08, por um campo que deixou de vir.
desenharAbas([{ id:'x', nome:'Sem Modulo', rota:'/painel/x', icone:'bi-y' }]);
checar('o item aparece', 1, nav().querySelectorAll('a').length);
checar('e sem cabeca de grupo', 0, nav().querySelectorAll('.sidebar-grupo').length);

console.log('\n[8] o CSS do menu viaja com este arquivo');
// 🚨 `.sidebar-submenu` e marcacao que SO o sidebar.js cria. Se o estilo
// morasse nas paginas, a proxima pagina nova nasceria com o menu sem recuo e
// sem seta -- e o jsdom nao faz layout, entao nenhuma trava pegaria.
const estilo = document.getElementById('estiloSidebarGrupo');
checar('o <style> foi injetado', true, !!estilo);
['.sidebar-submenu', '.sidebar-seta', '.sidebar-grupo', 'border-left',
 'margin:0 0 2px 20px'].forEach(function (p) {
  checar('o estilo traz ' + p, true, (estilo.textContent || '').indexOf(p) >= 0);
});
// ⚠️ Injetado UMA vez, mesmo com `desenharAbas` chamado varias (cache + /me).
checar('e so um <style>', 1,
       document.querySelectorAll('#estiloSidebarGrupo').length);

console.log('\n' + '='.repeat(52));
console.log(ok + ' verificacoes OK, ' + falhas.length + ' falha(s)');
falhas.forEach(f => console.log('  - ' + f));
process.exit(falhas.length ? 1 : 0);
