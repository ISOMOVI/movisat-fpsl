/* Sidebar do painel, montada a partir do PERFIL do usuário.
 *
 * Antes de 2026-07-27 cada página trazia o <nav> escrito à mão e escondia
 * Usuários/Configurações lendo `fpsl_painel_admin` do localStorage -- ou seja,
 * a permissão vivia no navegador e o link sumia, mas a tela continuava
 * acessível pela URL. Agora quem manda é o backend: /painel/api/me devolve as
 * abas já resolvidas, esta função desenha só o que veio, e quem cair numa
 * página fora do perfil é redirecionado.
 *
 * Uso: <nav class="sidebar-nav" id="sidebarNav"></nav> + montarSidebar('id_da_aba').
 *
 * 🚨 O `id` DE CADA ABA É A PERMISSÃO, NÃO O CÓDIGO DA TELA. As 9 páginas
 * passam permissão (`'cadastro_placas'`, `'config'`), e é o que `/painel/api/me`
 * tem de devolver em `id`. Em 17/08 `do_usuario` passou a devolver só
 * `codigo`/`titulo`: `a.id` virou `undefined`, `temAba` virou `false` em TODA
 * página e o painel entrou em loop de redirecionamento -- piscando na tela do
 * usuário, sem erro nenhum no servidor (786 chamadas, todas 200). O teste
 * `teste_contrato_sidebar.py` agora lê ESTE arquivo e prende os campos.
 */
const CHAVE_ABAS = 'fpsl_painel_abas';

/* 🆕 08/12/2026 — A PÁGINA VELHA NO CACHE DO NAVEGADOR SE TROCA SOZINHA.
   🚨 Até 08/12 as telas saíam sem `Cache-Control`, e o navegador guardou cópias
   por conta própria (cache heurístico): ele publicou 12 telas e continuou vendo
   as antigas -- *"as telas antigas permanecem onde estavam"*. O servidor agora
   manda `no-cache`, mas a cópia ANTIGA não sabe disso e nem chega a pedir a
   página. Este arquivo, sim, é pedido em toda tela: então ele busca a versão
   atual da própria página e, se a lista de scripts e estilos for outra,
   recarrega UMA vez (a marca na sessão impede laço). */
(function trocarPaginaVelha() {
  try {
    const chave = 'fpsl_conferiu_' + location.pathname;
    if (sessionStorage.getItem(chave)) return;
    sessionStorage.setItem(chave, '1');
    const assinatura = (doc) => [...doc.querySelectorAll('script[src], link[rel="stylesheet"]')]
      .map((e) => e.getAttribute('src') || e.getAttribute('href')).sort().join('|');
    fetch(location.pathname + location.search, { cache: 'reload' })
      .then((r) => (r.ok ? r.text() : null))
      .then((html) => {
        if (!html) return;
        const nova = new DOMParser().parseFromString(html, 'text/html');
        if (assinatura(nova) !== assinatura(document)) location.reload();
      })
      .catch(() => {});
  } catch (e) { /* sessionStorage bloqueado: fica como está */ }
})();

/* 🚨 O ESTILO DO TÍTULO DE GRUPO VIAJA COM ESTE ARQUIVO, e é deliberado. As 19
   páginas do painel escrevem o CSS da sidebar cada uma no seu `<style>`, e
   `.sidebar-grupo` é marcação que SÓ este arquivo cria: deixá-la para as
   páginas garantiria que a próxima página nova nascesse com o título sem
   estilo -- texto cru, pálido, no meio do menu --, e nenhuma trava pegaria,
   porque o jsdom não faz layout. Quem cria a marcação entrega o estilo.

   ⚠️ Usa as variáveis que as páginas já declaram (`--sidebar-tx`), então ele
   acompanha o tema de cada uma em vez de fixar uma cor. Injetado UMA vez. */
(function estiloDoGrupo() {
  /* 🔴 O GUARDA E SOBRE O METODO, NAO SOBRE O OBJETO. A primeira versao
     testava `typeof document === 'undefined'` -- e o exercitador do
     `teste_sidebar_cache` monta um DOM de mentira que TEM `getElementById` e
     NAO tem `createElement`, porque ele existe para exercitar o cache. Deu
     `TypeError: document.createElement is not a function`, e esta IIFE roda no
     carregamento: qualquer ambiente com DOM parcial derrubava a sidebar
     inteira na primeira linha. */
  if (typeof document === 'undefined') return;
  if (typeof document.createElement !== 'function') return;
  if (typeof document.getElementById === 'function'
      && document.getElementById('estiloSidebarGrupo')) return;
  const el = document.createElement('style');
  el.id = 'estiloSidebarGrupo';
  /* 🚨 O estilo do MENU e do SUBMENU viaja junto com a marcacao que este
     arquivo cria -- `.sidebar-grupo`, `.sidebar-submenu` e `.sidebar-seta` nao
     existem em nenhum `<style>` das paginas. Deixa-los para as paginas
     garantiria que a proxima pagina nova nascesse com o menu sem recuo e sem
     seta, e nenhuma trava pegaria: o jsdom nao faz layout. */
  el.textContent =
    /* o MENU: linha clicavel, com seta. Botao de verdade, para o teclado
       alcancar -- `div` com `onclick` nao recebe foco nem responde ao Enter. */
    '.sidebar-grupo{display:flex;align-items:center;gap:7px;width:100%;' +
    'padding:13px 12px 6px;font-size:.66rem;font-weight:700;' +
    'letter-spacing:.09em;text-transform:uppercase;font-family:inherit;' +
    'background:none;border:0;cursor:pointer;text-align:left;' +
    'color:var(--sidebar-tx,#94A3B8);opacity:.62;}' +
    '.sidebar-grupo:hover{opacity:1;}' +
    '.sidebar-nav > .sidebar-grupo:first-child{padding-top:2px;}' +
    /* a seta gira em vez de trocar de caractere: sem salto de largura */
    '.sidebar-seta{display:inline-block;transition:transform .15s;' +
    'font-size:.82rem;line-height:1;opacity:.8;}' +
    '.sidebar-grupo[aria-expanded="false"] .sidebar-seta{transform:rotate(-90deg);}' +
    /* o SUBMENU: recuado, com o fio que mostra de quem ele e filho */
    '.sidebar-submenu{display:flex;flex-direction:column;gap:2px;' +
    'margin:0 0 2px 20px;padding-left:9px;' +
    'border-left:1px solid rgba(255,255,255,.11);}' +
    '.sidebar-submenu[hidden]{display:none;}';
  const onde = document.head || document.documentElement;
  // ⚠️ Mesma regra: confere o metodo que vai ser chamado.
  if (onde && typeof onde.appendChild === 'function') onde.appendChild(el);
})();

/* Desenha o <nav> e devolve o índice do item ativo. Separado de
   `montarSidebar` porque roda DUAS vezes: uma com o que estava no cache e
   outra com o que o /me acabou de responder. */
function desenharAbas(abasDoPerfil) {
  /* Quem fica em negrito é a ROTA, não a permissão. `config` cobre duas telas
     (Configurações e Registro de Telas) e comparar por permissão acenderia as
     duas ao mesmo tempo. Exato ganha de prefixo, para o Registro de Telas não
     acender junto com Configurações; o prefixo existe para a página filha sem
     link próprio (o Histórico de Cadastros) acender a mãe dela. */
  const caminho = window.location.pathname.replace(/\/+$/, '') || '/';
  let ativo = abasDoPerfil.findIndex((a) => a.rota === caminho);
  if (ativo < 0) {
    let melhor = 0;
    abasDoPerfil.forEach((a, i) => {
      if (caminho.startsWith(a.rota + '/') && a.rota.length > melhor) {
        melhor = a.rota.length; ativo = i;
      }
    });
  }
  const nav = document.getElementById('sidebarNav');
  if (nav) {
    /* 🆕 03/12, dele: *"as telas que pedi devem funcionar como Menu e sub
       menu, por isso dei paragrafo nelas e movi com o tab"*. O modulo e o
       MENU: linha clicavel que abre e fecha. As telas sao o SUBMENU, recuadas
       dentro dele.

       🚨 AGRUPAR POR MUDANCA, NAO POR `filter` POR GRUPO. Varrer uma lista de
       grupos conhecidos faria DESAPARECER, em silencio, todo item de um grupo
       que esta funcao nao conhecesse -- e quem acrescenta tela no `telas.py`
       nao vem aqui. Assim, grupo novo nasce desenhado sozinho.

       ⚠️ O TITULO NAO NAVEGA: nao existe pagina de modulo, e link que nao leva
       a lugar nenhum e a porta trancada de 14/08 em miniatura. */
    const grupos = [];
    abasDoPerfil.forEach((a, i) => {
      const nome = a.modulo || '';
      if (!grupos.length || grupos[grupos.length - 1].nome !== nome) {
        grupos.push({ nome: nome, itens: [] });
      }
      grupos[grupos.length - 1].itens.push({ a: a, i: i });
    });

    nav.innerHTML = grupos.map((g, gi) => {
      const temAtivo = g.itens.some((x) => x.i === ativo);
      /* 🚨 O GRUPO DA TELA ATUAL ABRE SEMPRE. O estado guardado NAO vence
         isto: fechar o grupo onde a pessoa esta esconderia o link da propria
         tela aberta -- ela se trancaria para fora com o proprio clique. */
      const aberto = temAtivo || grupoAberto(g.nome);
      const ids = 'sbm' + gi;
      const filhos = g.itens.map((x) =>
        `<a href="${x.a.rota}"${x.i === ativo ? ' class="active"' : ''}>` +
        `<i class="bi ${x.a.icone}"></i> ${x.a.nome}</a>`).join('');
      /* Grupo sem nome (perfil antigo em cache, sem `modulo`) nao ganha
         cabeca: o item aparece solto em vez de sumir sob um titulo vazio. */
      if (!g.nome) return filhos;
      return `<button type="button" class="sidebar-grupo" aria-expanded="${aberto}"` +
        ` aria-controls="${ids}" onclick="alternarGrupo(this,'${ids}','${g.nome.replace(/'/g, "\\'")}')">` +
        `<span class="sidebar-seta">\u25BE</span>${g.nome}</button>` +
        `<div class="sidebar-submenu" id="${ids}"${aberto ? '' : ' hidden'}>${filhos}</div>`;
    }).join('');
  }
  return { caminho, ativo };
}

/* O que esta fechado fica guardado por navegador. ⚠️ Guarda-se o FECHADO, nao
   o aberto: assim modulo novo -- e o `telas.py` ganha modulo sem passar por
   aqui -- nasce ABERTO, visivel. Guardar o aberto faria a tela nova estrear
   escondida dentro de um grupo colapsado. */
const CHAVE_FECHADOS = 'fpsl_painel_menu_fechado';

function gruposFechados() {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE_FECHADOS) || '[]');
    return Array.isArray(v) ? v : [];
  } catch (e) { return []; }
}

function grupoAberto(nome) {
  return gruposFechados().indexOf(nome) < 0;
}

/* Abre ou fecha um modulo. ⚠️ Mexe no `hidden` do submenu e no
   `aria-expanded` do botao -- os dois, porque a seta e o leitor de tela leem
   o atributo, e so o `hidden` esconderia sem dizer que escondeu. */
function alternarGrupo(botao, id, nome) {
  const caixa = document.getElementById(id);
  if (!caixa) return;
  const abrir = caixa.hasAttribute('hidden');
  if (abrir) caixa.removeAttribute('hidden'); else caixa.setAttribute('hidden', '');
  botao.setAttribute('aria-expanded', abrir ? 'true' : 'false');
  try {
    const f = gruposFechados().filter((x) => x !== nome);
    if (!abrir) f.push(nome);
    localStorage.setItem(CHAVE_FECHADOS, JSON.stringify(f));
  } catch (e) { /* localStorage bloqueado: so perde a memoria do estado */ }
}

/* 🚨 O CACHE PINTA, O /me MANDA. A sidebar nascia vazia e só aparecia quando o
   /me respondia -- resquício de 27/07, quando a permissão passou a ser
   resolvida no backend. Os links surgiam um instante depois da página, e
   quanto mais lento o /me, mais visível.
 *
 * ⚠️ NÃO DÁ PARA O SERVIDOR ENTREGAR A SIDEBAR PRONTA NO HTML. O token vive no
 * localStorage e vai como header `Bearer`; a requisição da PÁGINA não carrega
 * credencial nenhuma, então o servidor não sabe quem está pedindo. Fazer
 * aquilo exigiria trocar o modelo de autenticação para cookie.
 *
 * 🚨 O CACHE NÃO DECIDE PERMISSÃO -- ele só PINTA. A trava de "esta aba é
 * minha?" continua rodando apenas sobre a resposta do /me, mais abaixo. Se
 * alguém mexer no perfil de um usuário, ele vê o menu antigo pelo tempo do
 * /me e depois ele se corrige; e mesmo enquanto o link está na tela, a rota
 * continua barrando no backend. É cosmético, não é furo.
 *
 * ⚠️ O CACHE É POR USUÁRIO. Guardar o menu de quem saiu e pintá-lo para quem
 * entrou seria mostrar a estrutura do painel de outra pessoa -- por isso o
 * `logout` apaga a chave, junto com o token. */
function abasDoCache() {
  try {
    const cru = localStorage.getItem(CHAVE_ABAS);
    if (!cru) return null;
    const abas = JSON.parse(cru);
    /* Só aceita o formato que `desenharAbas` sabe ler. Cache de uma versão
       antiga do contrato desenharia `undefined` em cada link -- que é
       exatamente a cara do defeito de 17/08. */
    if (!Array.isArray(abas) || !abas.length) return null;
    /* ⚠️ `modulo` ENTROU NA LISTA EM 03/12, e isso INVALIDA o cache antigo de
       propósito: um cache sem `modulo` pintaria o menu plano e, um instante
       depois, o /me o repintaria agrupado. Recusar é preferir a sidebar vazia
       por meio segundo a mostrar uma estrutura que já não é a do sistema. */
    if (!abas.every((a) => a && a.id && a.nome && a.rota && a.icone && a.modulo)) return null;
    return abas;
  } catch (e) {
    return null;
  }
}

async function montarSidebar(abaAtual) {
  const token = localStorage.getItem('fpsl_painel_token');
  if (!token) { window.location.href = '/painel'; return null; }

  // pinta na hora com o que já se sabia; o /me confirma logo abaixo
  const doCache = abasDoCache();
  if (doCache) desenharAbas(doCache);

  let perfil;
  try {
    const res = await fetch('/painel/api/me', { headers: { Authorization: 'Bearer ' + token } });
    if (res.status === 401) { logout(); return null; }
    perfil = await res.json();
  } catch (e) {
    // rede fora do ar: não desloga (perderia a sessão por um soluço de conexão),
    // só deixa a sidebar vazia e a própria página trata o erro dela.
    return null;
  }

  /* A barra de status desenha usuario, owner e o codigo da tela. Ela NAO
     chama /me por conta propria: o perfil ja esta aqui, e duas chamadas para
     o mesmo dado e a semente de duas verdades. */
  if (window.barraStatusRecebePerfil) window.barraStatusRecebePerfil(perfil);

  const abasDoPerfil = perfil.abas || [];

  // repinta com a verdade do servidor (se o cache já acertou, não muda nada)
  const { caminho } = desenharAbas(abasDoPerfil);

  /* Guarda para a próxima página. Só o que `desenharAbas` consome -- nada de
     jogar o perfil inteiro no localStorage. */
  try {
    localStorage.setItem(CHAVE_ABAS, JSON.stringify(abasDoPerfil.map((a) => ({
      id: a.id, nome: a.nome, rota: a.rota, icone: a.icone, modulo: a.modulo,
    }))));
  } catch (e) { /* localStorage cheio ou bloqueado: só perde o atalho */ }

  /* 🚨 A TRAVA LÊ `permissoes`, NÃO `abas`. `abas` é o que vai para o menu e
     exclui as telas `no_menu`; usar essa lista aqui faz uma página fora do
     menu se julgar fora do perfil e redirecionar -- o loop de 17/08. Enquanto
     toda tela fora do menu dividia permissão com uma do menu, os dois
     caminhos davam o mesmo resultado por acaso.
     ⚠️ O `||` mantém compatível com um /me antigo em cache do navegador: sem
     o campo novo, cai no comportamento anterior em vez de trancar todo mundo
     para fora. */
  const permitidas = perfil.permissoes || abasDoPerfil.map((a) => a.id);
  const temAba = permitidas.includes(abaAtual);
  if (!temAba) {
    // sem acesso a esta aba: manda pra primeira que ele tem, ou pro login se
    // o perfil estiver vazio (usuário criado sem nenhuma aba marcada).
    const destino = abasDoPerfil[0];
    /* 🚨 NUNCA REDIRECIONAR PARA A PÁGINA EM QUE JÁ SE ESTÁ. Era o que fechava
       o loop de 17/08: o destino era a própria URL, o navegador recarregava do
       cache e nada aparecia no log do servidor. Se o destino é aqui, o dado
       está errado -- para, e deixa a página aberta em vez de piscar. */
    if (destino && destino.rota.replace(/\/+$/, '') !== caminho) {
      window.location.href = destino.rota;
      return null;
    }
    if (!destino) { window.location.href = '/painel?sem_acesso=1'; return null; }
    console.error('sidebar: aba "' + abaAtual + '" nao veio em /painel/api/me', abasDoPerfil);
    return perfil;
  }
  return perfil;
}

function logout() {
  localStorage.removeItem('fpsl_painel_token');
  localStorage.removeItem('fpsl_painel_admin');
  // 🚨 o menu sai junto: pintar o menu de quem saiu para quem entra depois
  // mostraria a estrutura do painel de outra pessoa
  localStorage.removeItem(CHAVE_ABAS);
  // ⚠️ o que estava fechado sai junto: e preferencia de navegacao de uma
  // pessoa, e a proxima que entrar nao herda o menu dobrado da anterior
  localStorage.removeItem(CHAVE_FECHADOS);
  window.location.href = '/painel';
}
