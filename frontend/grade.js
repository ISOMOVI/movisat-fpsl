/* ============================================================================
   GRADE — o padrão de tela de Cadastros, Contratos e Financeiro (08/12/2026)
   ----------------------------------------------------------------------------
   🔵 O mockup que ele aprovou (proposta 3): busca + "Filtros" que abre o painel
   de campos + "Ordenar"; abaixo, o total e as etiquetas do que está aplicado;
   grid com "Abrir"; paginação 10, 25, 50, 100, todos, NASCENDO EM 10.

   A tela só DECLARA colunas, filtros e ordens; quem desenha e conta é isto.
   Busca, filtro, ordem e página rodam NO NAVEGADOR sobre a lista inteira (as
   rotas devolvem tudo com `todos=1`): 961 linhas não pedem paginação no servidor.

   🚨 NADA DE COMENTÁRIO NA TELA (dele: "são inúteis e sujam tela"). O que
   aparece é dado: o total, o que está filtrado e as etiquetas.
   🚨 Todo texto que vem do banco passa por `grdEsc` antes de virar HTML.
   ============================================================================ */
(function () {
  'use strict';

  function grdEsc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  /* sem acento e em minúscula: "São Paulo" acha "sao paulo" */
  function normal(s) {
    return String(s == null ? '' : s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  var LUPA = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path></svg>';
  var FUNIL = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4"></path></svg>';
  var POR_PAGINA = [10, 25, 50, 100, 0];   // 0 = todos

  /* cfg: { alvo, placeholder, rotuloTotal, colunas:[{rotulo, largura, valor(l), html?(l), classe?}],
            filtros:[{chave, rotulo, tipo:'select'|'texto'|'data', opcoes?(linhas)->[[v,r]], testar(l, v)}],
            ordens:[{rotulo, comparar(a,b)}], texto(l)->string pesquisável, aoAbrir(l) } */
  function criarGrade(cfg) {
    var raiz = document.getElementById(cfg.alvo);
    var filtros = cfg.filtros || [];
    var st = { linhas: [], busca: '', aplicados: {}, ordem: 0, porPagina: 10, pagina: 1, visiveis: [] };

    function campoFiltro(f) {
      var id = cfg.alvo + '_f_' + f.chave;
      if (f.tipo === 'select') {
        return '<label class="grd-rotulo" for="' + id + '">' + grdEsc(f.rotulo) +
          '<select class="grd-campo-f" id="' + id + '" data-f="' + f.chave + '"><option value="">Todos</option></select></label>';
      }
      return '<label class="grd-rotulo" for="' + id + '">' + grdEsc(f.rotulo) +
        '<input class="grd-campo-f" id="' + id + '" data-f="' + f.chave + '" type="' +
        (f.tipo === 'data' ? 'date' : 'text') + '"' + (f.placeholder ? ' placeholder="' + grdEsc(f.placeholder) + '"' : '') + '></label>';
    }

    raiz.innerHTML =
      '<section class="grd-cab" aria-label="Busca e filtros">' +
        '<div class="grd-linha">' +
          '<label class="grd-busca">' + LUPA + '<span class="grd-sr">Buscar</span>' +
            '<input type="search" data-grd="busca" placeholder="' + grdEsc(cfg.placeholder || 'Buscar') + '"></label>' +
          (filtros.length ? '<button type="button" class="grd-btn" data-grd="botao" aria-expanded="false">' + FUNIL +
            'Filtros<span class="grd-conta" data-grd="conta" hidden>0</span></button>' : '') +
          '<label class="grd-ordem">Ordenar<select class="grd-campo-f" style="width:auto" data-grd="ordem">' +
            (cfg.ordens || []).map(function (o, i) { return '<option value="' + i + '">' + grdEsc(o.rotulo) + '</option>'; }).join('') +
          '</select></label>' +
        '</div>' +
        (filtros.length ? '<div class="grd-painel" data-grd="painel" hidden>' + filtros.map(campoFiltro).join('') +
          '<div class="grd-painel-acoes"><button type="button" class="grd-btn grd-btn-texto" data-grd="limpar">Limpar</button>' +
          '<button type="button" class="grd-btn grd-btn-primario" data-grd="aplicar">Aplicar</button></div></div>' : '') +
        '<div class="grd-resumo" data-grd="resumo"></div>' +
      '</section>' +
      '<div class="grd-caixa"><div class="grd-rolagem"><table class="grd-t"><thead><tr>' +
        cfg.colunas.map(function (c) {
          return '<th scope="col"' + (c.largura ? ' style="width:' + c.largura + '"' : '') + '>' + grdEsc(c.rotulo) + '</th>';
        }).join('') +
        '<th scope="col" class="grd-acao"><span class="grd-sr">Ação</span></th></tr></thead>' +
        '<tbody data-grd="corpo"><tr><td colspan="' + (cfg.colunas.length + 1) + '" class="grd-vazio">Carregando…</td></tr></tbody></table></div>' +
        '<div class="grd-rodape"><label>Exibir <select data-grd="porPagina">' +
          POR_PAGINA.map(function (n) { return '<option value="' + n + '">' + (n ? n : 'Todos') + '</option>'; }).join('') +
        '</select></label><span class="grd-faixa" data-grd="faixa"></span>' +
        '<button type="button" class="grd-pag" data-grd="ant" aria-label="Página anterior">‹</button>' +
        '<button type="button" class="grd-pag" data-grd="prox" aria-label="Próxima página">›</button></div></div>';

    function el(nome) { return raiz.querySelector('[data-grd="' + nome + '"]'); }
    function campo(chave) { return raiz.querySelector('[data-f="' + chave + '"]'); }

    function opcoesDosSelects() {
      filtros.forEach(function (f) {
        if (f.tipo !== 'select') return;
        var sel = campo(f.chave), atual = sel.value;
        var ops = typeof f.opcoes === 'function' ? f.opcoes(st.linhas) : (f.opcoes || []);
        sel.innerHTML = '<option value="">Todos</option>' + ops.map(function (o) {
          return '<option value="' + grdEsc(o[0]) + '">' + grdEsc(o[1]) + '</option>';
        }).join('');
        sel.value = atual;
      });
    }

    function rotuloDoValor(f, v) {
      if (f.tipo !== 'select') return f.tipo === 'data' ? v.split('-').reverse().join('/') : v;
      var sel = campo(f.chave);
      for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === v) return sel.options[i].text;
      return v;
    }

    function filtrar() {
      var termos = normal(st.busca).split(/\s+/).filter(Boolean);
      var digitos = st.busca.replace(/\D/g, '');
      var lista = st.linhas.filter(function (l) {
        if (termos.length) {
          var alvo = normal(cfg.texto(l));
          var ok = termos.every(function (t) { return alvo.indexOf(t) >= 0; });
          if (!ok && digitos.length >= 3) ok = alvo.replace(/\D/g, '').indexOf(digitos) >= 0;
          if (!ok) return false;
        }
        return filtros.every(function (f) {
          var v = st.aplicados[f.chave];
          return v == null || v === '' || f.testar(l, v);
        });
      });
      var o = (cfg.ordens || [])[st.ordem];
      if (o) lista.sort(o.comparar);
      st.visiveis = lista;
      return lista;
    }

    function desenhar() {
      var lista = filtrar(), total = st.linhas.length, n = lista.length;
      var qtd = Object.keys(st.aplicados).length;
      var conta = el('conta');
      if (conta) { conta.textContent = qtd; conta.hidden = !qtd; }
      var filtrando = qtd || st.busca.trim();
      el('resumo').innerHTML =
        '<span class="grd-total">' + (filtrando ? n + ' de ' + total : total) + ' ' + grdEsc(cfg.rotuloTotal || '') + '</span>' +
        filtros.filter(function (f) { return st.aplicados[f.chave] != null; }).map(function (f) {
          return '<span class="grd-etiqueta">' + grdEsc(f.rotulo) + ': ' + grdEsc(rotuloDoValor(f, st.aplicados[f.chave])) +
            ' <button type="button" data-tira="' + f.chave + '" aria-label="Remover filtro ' + grdEsc(f.rotulo) + '">×</button></span>';
        }).join('');

      var por = st.porPagina || n || 1;
      var paginas = Math.max(1, Math.ceil(n / por));
      if (st.pagina > paginas) st.pagina = paginas;
      var ini = (st.pagina - 1) * por, fim = Math.min(n, ini + por);
      var pagina = st.porPagina ? lista.slice(ini, fim) : lista;
      el('corpo').innerHTML = pagina.length ? pagina.map(function (l, i) {
        return '<tr>' + cfg.colunas.map(function (c) {
          var dentro = c.html ? c.html(l) : grdEsc(c.valor(l));
          return '<td' + (c.classe ? ' class="' + c.classe + '"' : '') + '>' +
            (dentro === '' || dentro == null ? '<span class="grd-mudo">—</span>' : dentro) + '</td>';
        }).join('') + '<td class="grd-acao"><button type="button" class="grd-btn grd-btn-mini" data-abre="' + (ini + i) + '">Abrir</button></td></tr>';
      }).join('') : '<tr><td colspan="' + (cfg.colunas.length + 1) + '" class="grd-vazio">Nenhum resultado.</td></tr>';
      el('faixa').textContent = n ? (ini + 1) + '–' + (st.porPagina ? fim : n) + ' de ' + n : '0 de 0';
      el('ant').disabled = st.pagina <= 1 || !st.porPagina;
      /* 🆕 08/12: busca sem achado na lista pode ser coisa que só o servidor
         sabe achar (a placa, na Gestão de Contratos). A tela decide o que fazer. */
      if (!n && cfg.semResultado && st.busca.trim().length >= 3) cfg.semResultado(st.busca.trim());
      el('prox').disabled = st.pagina >= paginas || !st.porPagina;
    }

    function aplicar() {
      st.aplicados = {};
      filtros.forEach(function (f) { var v = campo(f.chave).value.trim(); if (v) st.aplicados[f.chave] = v; });
      st.pagina = 1; desenhar();
    }

    var espera = null;
    el('busca').addEventListener('input', function (e) {
      clearTimeout(espera);
      espera = setTimeout(function () { st.busca = e.target.value; st.pagina = 1; desenhar(); }, 150);
    });
    el('ordem').addEventListener('change', function (e) { st.ordem = +e.target.value; desenhar(); });
    el('porPagina').addEventListener('change', function (e) { st.porPagina = +e.target.value; st.pagina = 1; desenhar(); });
    el('ant').addEventListener('click', function () { st.pagina--; desenhar(); });
    el('prox').addEventListener('click', function () { st.pagina++; desenhar(); });
    if (filtros.length) {
      el('botao').addEventListener('click', function () {
        var p = el('painel'); p.hidden = !p.hidden;
        el('botao').setAttribute('aria-expanded', String(!p.hidden));
        el('botao').classList.toggle('grd-on', !p.hidden);
      });
      el('aplicar').addEventListener('click', aplicar);
      el('limpar').addEventListener('click', function () {
        filtros.forEach(function (f) { campo(f.chave).value = ''; });
        aplicar();
      });
      el('painel').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); aplicar(); } });
    }
    el('resumo').addEventListener('click', function (e) {
      var b = e.target.closest('[data-tira]');
      if (!b) return;
      campo(b.dataset.tira).value = '';
      delete st.aplicados[b.dataset.tira];
      st.pagina = 1; desenhar();
    });
    el('corpo').addEventListener('click', function (e) {
      var b = e.target.closest('[data-abre]');
      if (b && cfg.aoAbrir) cfg.aoAbrir(st.visiveis[+b.dataset.abre]);
    });

    return {
      dados: function (linhas) { st.linhas = linhas || []; opcoesDosSelects(); desenhar(); },
      erro: function (texto) {
        el('corpo').innerHTML = '<tr><td colspan="' + (cfg.colunas.length + 1) + '" class="grd-vazio">' + grdEsc(texto) + '</td></tr>';
      },
      /* o CSV sai da lista FILTRADA E ORDENADA inteira, não só da página à vista */
      exportar: function (nome) {
        var linhas = [cfg.colunas.map(function (c) { return c.rotulo; })].concat(st.visiveis.map(function (l) {
          return cfg.colunas.map(function (c) { return c.valor(l); });
        }));
        var csv = '﻿' + linhas.map(function (r) {
          return r.map(function (v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; }).join(';');
        }).join('\r\n');
        var a = document.createElement('a');
        a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
        a.download = (nome || 'lista') + '.csv';
        document.body.appendChild(a); a.click(); a.remove();
      },
      linhasVisiveis: function () { return st.visiveis.slice(); },
      /* 🆕 08/12: o que está aplicado, para a tela pedir ao servidor o mesmo recorte */
      filtrosAplicados: function () { return Object.assign({}, st.aplicados); },
      busca: function () { return st.busca.trim(); }
    };
  }

  /* As abas da ficha. abas: [{id, rotulo, render()->html, aoMostrar?()}] */
  function criarAbas(container, abas, inicial) {
    container.innerHTML = '<div class="grd-abas" role="tablist">' + abas.map(function (a) {
      return '<button type="button" class="grd-aba" role="tab" data-aba="' + a.id + '" aria-selected="false">' + grdEsc(a.rotulo) + '</button>';
    }).join('') + '</div><div data-aba-corpo role="tabpanel"></div>';
    function mostrar(id) {
      container.querySelectorAll('.grd-aba').forEach(function (b) { b.setAttribute('aria-selected', String(b.dataset.aba === id)); });
      var a = abas.filter(function (x) { return x.id === id; })[0] || abas[0];
      container.querySelector('[data-aba-corpo]').innerHTML = a.render();
      if (a.aoMostrar) a.aoMostrar();
    }
    container.querySelector('.grd-abas').addEventListener('click', function (e) {
      var b = e.target.closest('[data-aba]'); if (b) mostrar(b.dataset.aba);
    });
    mostrar(inicial || abas[0].id);
    return { mostrar: mostrar };
  }

  /* A gaveta da ficha: criada uma vez por tela, fecha no fundo, no × e no Esc. */
  function criarGaveta() {
    var fundo = document.createElement('div'); fundo.className = 'grd-fundo';
    var g = document.createElement('aside'); g.className = 'grd-gaveta';
    g.setAttribute('aria-label', 'Ficha');
    g.innerHTML = '<div class="grd-gaveta-topo"><div><div class="grd-gaveta-titulo"></div><div class="grd-gaveta-sub"></div></div>' +
      '<button type="button" class="grd-gaveta-fechar" aria-label="Fechar">×</button></div><div class="grd-gaveta-corpo"></div>';
    document.body.appendChild(fundo); document.body.appendChild(g);
    function fechar() { g.classList.remove('grd-on'); fundo.classList.remove('grd-on'); }
    fundo.addEventListener('click', fechar);
    g.querySelector('.grd-gaveta-fechar').addEventListener('click', fechar);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && g.classList.contains('grd-on')) fechar(); });
    return {
      corpo: g.querySelector('.grd-gaveta-corpo'),
      titulo: function (t, sub) {
        g.querySelector('.grd-gaveta-titulo').textContent = t || '';
        g.querySelector('.grd-gaveta-sub').textContent = sub || '';
      },
      abrir: function (t, sub) { this.titulo(t, sub); g.classList.add('grd-on'); fundo.classList.add('grd-on'); },
      fechar: fechar,
    };
  }

  window.criarGaveta = criarGaveta;
  window.criarGrade = criarGrade;
  window.criarAbas = criarAbas;
  window.grdEsc = grdEsc;
})();
