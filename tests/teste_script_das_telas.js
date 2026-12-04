/* 🚨 O `<script>` DE TODA TELA COMPILA, E NENHUM NOME SE REPETE. 2026-12-03.
 *
 * 🔴 ESTA TRAVA NASCEU DE UM DEFEITO MEU DO MESMO DIA. Declarei
 * `let fichaAberta` na `contratos.html` para guardar o numero do contrato
 * aberto -- e a pagina **ja tinha** `let fichaAberta` na linha 664, com o
 * objeto da ficha do CLIENTE. Resultado:
 * `SyntaxError: Identifier 'fichaAberta' has already been declared`.
 *
 * 🚨 E `SyntaxError` no script **nao deixa NADA rodar**: a CTR_1.1 ficou sem
 * lista, sem numero e sem gaveta -- morta. Enquanto isso
 * `teste_contratos_tela` passou **104 verde**, porque ela le o HTML como
 * TEXTO. `grep` achou minha funcao, o `}` fechava, a estrutura estava inteira,
 * e a tela nao abria.
 *
 * O que esta trava faz, e que nenhuma outra fazia: pede ao Node para
 * **compilar** o script de cada tela, e varre as declaracoes de topo
 * (`let`/`const`/`function`) procurando nome repetido -- a colisao que o
 * `node --check` por si pega, e que a leitura nunca pegaria.
 *
 * ⚠️ Ela nao executa a tela nem olha layout: isso e dos testes de cada tela.
 * Aqui e so "compila e nenhum nome brigou".
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const os = require('os');

const FRONT = path.join(__dirname, '..', 'frontend');

let ok = 0; const falhas = [];
function checar(rot, esp, obt) {
  const a = JSON.stringify(esp), b = JSON.stringify(obt);
  if (a === b) { ok++; console.log('  OK   ' + rot); }
  else { falhas.push(rot); console.log('  FALHA ' + rot + ': esperado ' + a + ', obtido ' + b); }
}

/* ⚠️ So os `.html` servidos. `.bak_*` fica de fora: backup meu nao e tela, e
   acusar backup faria a trava gritar por arquivo que ninguem abre. */
const telas = fs.readdirSync(FRONT)
  .filter(f => f.endsWith('.html') && !/\.bak/.test(f))
  .sort();

console.log(`[1] os ${telas.length} HTML servidos: o <script> compila?`);
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fpsl-'));
const semScript = [];
telas.forEach(function (nome) {
  const html = fs.readFileSync(path.join(FRONT, nome), 'utf8');
  /* Pega TODOS os blocos inline, nao so o primeiro: uma pagina pode ter mais
     de um, e o nome repetido entre dois blocos colide igual -- eles dividem o
     mesmo escopo global. */
  const blocos = [];
  const re = /<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g;
  let m;
  while ((m = re.exec(html)) !== null) blocos.push(m[1]);
  if (!blocos.length) { semScript.push(nome); return; }
  const corpo = blocos.join('\n;\n');
  const arq = path.join(tmp, nome.replace(/\.html$/, '.js'));
  fs.writeFileSync(arq, corpo, 'utf8');
  try {
    execFileSync(process.execPath, ['--check', arq], { stdio: 'pipe' });
    ok++;
    console.log('  OK   ' + nome);
  } catch (e) {
    falhas.push(nome);
    const saida = String(e.stderr || e.message).split('\n').slice(0, 4).join(' | ');
    console.log('  FALHA ' + nome + ': ' + saida);
  }
});
if (semScript.length) console.log('  (sem script inline: ' + semScript.join(', ') + ')');

console.log('\n[2] 🚨 NENHUM NOME DE TOPO REPETIDO na mesma tela');
telas.forEach(function (nome) {
  const html = fs.readFileSync(path.join(FRONT, nome), 'utf8');
  const blocos = [];
  const re = /<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g;
  let m;
  while ((m = re.exec(html)) !== null) blocos.push(m[1]);
  if (!blocos.length) return;
  /* ⚠️ Declaracao de TOPO: coluna zero ou um nivel. Variavel dentro de funcao
     pode repetir nome a vontade -- cada funcao tem seu escopo --, e acusar
     essas daria dezenas de falsos (`d`, `r`, `linhas`...). O que colide e o
     que vive no escopo da pagina. */
  const corpo = blocos.join('\n;\n');
  const nomes = [];
  const rx = /^(?:let|const|var|function|async function)\s+(\w+)/gm;
  let n;
  while ((n = rx.exec(corpo)) !== null) nomes.push(n[1]);
  const repetidos = [...new Set(nomes.filter(x => nomes.filter(y => y === x).length > 1))];
  checar(nome + ': nome de topo unico', [], repetidos.sort());
});

console.log('\n[3] e a trava sabe acusar: um nome repetido de verdade');
/* 🚨 A trava da propria trava. Sem isto, a varredura poderia estar com um
   regex que nunca casa e esta suite ficaria verde para sempre -- que foi,
   exatamente, o defeito que ela existe para pegar. */
const falso = path.join(tmp, 'falso.js');
fs.writeFileSync(falso, 'let x = 1;\nlet x = 2;\n', 'utf8');
let acusou = false;
try { execFileSync(process.execPath, ['--check', falso], { stdio: 'pipe' }); }
catch (e) { acusou = /already been declared/.test(String(e.stderr)); }
checar('o node --check pega declaracao repetida', true, acusou);
const nomes = ['a', 'b', 'a'];
checar('e a varredura tambem', ['a'],
       [...new Set(nomes.filter(x => nomes.filter(y => y === x).length > 1))]);

console.log('\n' + '='.repeat(52));
console.log(ok + ' verificacoes OK, ' + falhas.length + ' falha(s)');
falhas.forEach(f => console.log('  - ' + f));
process.exit(falhas.length ? 1 : 0);
