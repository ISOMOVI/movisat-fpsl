/* `baixarTabela(id, nome)` — a saida que faltava em 4 telas. 2026-12-03.
 *
 * 🔵 Dele, 03/12: *"as telas tem grid de exibicao e satisfazem o plano?"* e
 * *"nao vejo acao"*. A medicao de hoje achou **quatro telas com grid que nao
 * filtram nem exportam**: `CAD_2.1`, `CAD_2.2`, `CTR_2.1` e `REC_1.1`.
 *
 * 🚨 BAIXA O QUE ESTA NA TELA, lendo o DOM -- nao refaz a consulta. Se a tela
 * esta filtrada, o arquivo sai filtrado: baixar a base inteira quando o filtro
 * mostra 6 linhas seria entregar outra coisa, calado. E e tambem o unico jeito
 * de a saida nao precisar de uma rota nova por tela.
 *
 * ⚠️ `;` e BOM: e o que o Excel brasileiro abre sem perguntar nada. Virgula
 * faz ele jogar a linha toda numa celula, e sem BOM os acentos viram lixo.
 *
 * ⚠️ Vive em arquivo proprio e nao copiado em cada tela: a licao do CSS
 * compartilhado de 25/11 -- uma copia por tela garante que a quinta nasca sem.
 */
function _celulasDoTexto(tr) {
  /* Le a celula pelo TEXTO visivel, nao pelo `innerHTML`: a tabela tem selo,
     link e `<div>` de nota dentro das celulas, e `innerHTML` levaria marcacao
     para dentro do arquivo. ⚠️ `\s+` colapsado porque o HTML indentado deixa
     quebra de linha dentro do texto. */
  return Array.from(tr.children).map(function (td) {
    return (td.textContent || '').replace(/\s+/g, ' ').trim();
  });
}

function baixarTabela(id, nome) {
  const raiz = document.getElementById(id);
  const tabela = raiz && (raiz.tagName === 'TABLE' ? raiz : raiz.querySelector('table'));
  if (!tabela) {
    /* 🚨 Avisa em vez de baixar arquivo vazio. Arquivo com so o cabecalho
       pareceria "nao ha nada", e nao ha diferenca visivel entre isso e um
       defeito. */
    alert('Não há tabela nesta área para baixar.');
    return;
  }
  const linhas = [];
  const cab = tabela.querySelectorAll('thead tr, tr:first-child');
  if (cab.length) linhas.push(_celulasDoTexto(cab[0]));
  const corpo = tabela.querySelectorAll('tbody tr');
  (corpo.length ? corpo : Array.from(tabela.querySelectorAll('tr')).slice(1))
    .forEach(function (tr) {
      /* Linha escondida por filtro NAO entra: ela nao esta na tela. */
      if (tr.offsetParent === null && tr.style.display === 'none') return;
      linhas.push(_celulasDoTexto(tr));
    });
  if (linhas.length <= 1) { alert('Não há linhas para baixar.'); return; }

  const txt = '﻿' + linhas.map(function (r) {
    return r.map(function (c) { return '"' + String(c).replace(/"/g, '""') + '"'; }).join(';');
  }).join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([txt], { type: 'text/csv;charset=utf-8' }));
  a.download = (nome || 'lista') + '_' + new Date().toISOString().slice(0, 10) + '.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}

/* `filtrarTabela(idBusca, idTabela, idConta)` — a busca que faltava.
 *
 * 🚨 ESCONDE A LINHA, NAO REFAZ A CONSULTA: a busca e sobre o que ja esta na
 * tela, e isso importa porque tres destas telas mostram um RECORTE com teto
 * declarado. Refazer a consulta aqui faria a busca varrer a base e contradizer
 * o "mostrando N de M" que a tela escreve ao lado.
 *
 * ⚠️ E DIZ QUANTAS SOBRARAM. Busca que esconde linha sem dizer quantas restam
 * deixa quem olha sem saber se achou pouco ou se o filtro comeu demais. */
function filtrarTabela(idBusca, idTabela, idConta) {
  const q = (document.getElementById(idBusca).value || '')
    .replace(/\s+/g, ' ').trim().toLowerCase();
  const raiz = document.getElementById(idTabela);
  const tabela = raiz && (raiz.tagName === 'TABLE' ? raiz : raiz.querySelector('table'));
  if (!tabela) return;
  const trs = tabela.querySelectorAll('tbody tr');
  const alvo = trs.length ? trs : Array.from(tabela.querySelectorAll('tr')).slice(1);
  let vistas = 0;
  alvo.forEach(function (tr) {
    /* Compara sem acento e sem caixa: `grep -i` e a licao de 27/11, e aqui o
       mesmo vale para acento -- quem busca "cobranca" tem de achar
       "Cobrança". */
    const texto = (tr.textContent || '').toLowerCase()
      .normalize('NFD').replace(/[̀-ͯ]/g, '');
    const alvoQ = q.normalize('NFD').replace(/[̀-ͯ]/g, '');
    const passa = !alvoQ || texto.indexOf(alvoQ) >= 0;
    tr.style.display = passa ? '' : 'none';
    if (passa) vistas++;
  });
  const conta = idConta && document.getElementById(idConta);
  if (conta) {
    conta.textContent = q
      ? vistas + ' de ' + alvo.length + ' linha' + (alvo.length > 1 ? 's' : '')
      : '';
  }
}
