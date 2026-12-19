/* ============================================================================
   Estado da sessão.
   ----------------------------------------------------------------------------
   Um objeto `reactive` exportado, sem biblioteca de store. É proposital: o
   projeto é lido e mantido por quem escreve Python, e `defineStore` +
   `storeToRefs` é um vocabulário a mais para resolver o que 40 linhas
   resolvem. Quando o estado da caixa de entrada chegar (conversas ao vivo,
   websocket), a decisão se reavalia.

   ⚠️ NENHUMA REGRA DE PERMISSÃO MORA AQUI. `telas` é o que o backend
   devolveu em /api/telas — o frontend desenha, não decide. Guardar aqui a
   lista serve para desenhar menu e negar navegação cedo; a barreira de
   verdade é a rota do backend, que checa de novo em toda requisição.
   ============================================================================ */
import { reactive, computed, ref, watch } from 'vue'
import { aplicarTema } from '../util/tema.js'
import { api, definirToken, temToken, quandoPerderSessao } from '../api/cliente.js'
import { aplicarEscala, aplicarAparencia, APARENCIA_PADRAO } from '../util/fonte.js'
import { repetirVisivel } from '../util/visivel.js'

const CHAVE_INICIO = 'movizap.sessao_iniciada_em'

export const sessao = reactive({
  /** null enquanto não sabemos; objeto depois de /api/sessao/eu */
  usuario: null,
  /** [{codigo, titulo, rota, icone}] — exatamente como veio do backend */
  telas: [],
  /** epoch ms do início da sessão, para a duração na barra de status */
  iniciadaEm: Number(localStorage.getItem(CHAVE_INICIO)) || 0,
  /* 🔵 15/10 — A SESSÃO É DO DIA. ISO da hora em que este token morre, dito
     pelo backend (que é quem decide), nunca calculado aqui: duas contas da
     mesma regra divergem no primeiro feriado de fuso. */
  expiraEm: '',
  /** true enquanto a restauração de sessão do arranque não terminou */
  carregando: false,
})

/* 🆕 17/12: toda mudança do tema (login, sair, Minha conta) vai para a raiz da página. */
watch(() => sessao.tema, (id) => aplicarTema(id), { immediate: true })

export const autenticado = computed(() => Boolean(sessao.usuario))

/* 🚨 POR QUE A PESSOA FOI PARAR NO LOGIN. Até hoje o 401 limpava a sessão e
   NÃO navegava: quem ficasse com a tela aberta na virada do dia continuava
   olhando uma Caixa de entrada sem casca, que não respondia mais nada, até
   tentar navegar. Era defeito já existente, e com um login por dia ele
   passaria a aparecer TODA madrugada. */
export const motivoDaSaida = ref('')

/** O conjunto de códigos que este usuário enxerga. */
export const codigosPermitidos = computed(
  () => new Set(sessao.telas.map((t) => t.codigo)),
)

function limpar() {
  desligarAtualizacaoDasTelas()
  sessao.usuario = null
  aplicarEscala(0)   // a tela de login volta ao tamanho normal
  sessao.telas = []
  sessao.iniciadaEm = 0
  sessao.expiraEm = ''
  localStorage.removeItem(CHAVE_INICIO)
  apagarRascunhos()
  definirToken('')
  aplicarAparencia(APARENCIA_PADRAO)   // e à aparência padrão (09/12)
  sessao.aparencia = { ...APARENCIA_PADRAO }
  sessao.tema = null
}

/* 🔵 15/10, decisão dele: *"o login vale até a virada do dia; o rascunho
   morre com ele"*. É aqui que isso acontece de fato -- este `limpar()` roda
   no logout E na queda de sessão, então dentro do dia o rascunho fica e na
   virada ele vai embora junto.

   ⚠️ Em try/catch e varrendo as chaves ao contrário: remover dentro de um
   laço crescente pula item, porque o índice do `localStorage` reindexa. */
const PREFIXO_RASCUNHO = 'movizap.rascunho.'

function apagarRascunhos() {
  try {
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const chave = localStorage.key(i)
      if (chave && chave.startsWith(PREFIXO_RASCUNHO)) localStorage.removeItem(chave)
    }
  } catch { /* sem storage: não havia rascunho para apagar */ }
}

export async function entrar(login, senha) {
  const r = await api.post('/api/sessao/login', { login, senha })
  definirToken(r.token)
  motivoDaSaida.value = ''
  sessao.expiraEm = r.expira_em || ''
  sessao.iniciadaEm = Date.now()
  localStorage.setItem(CHAVE_INICIO, String(sessao.iniciadaEm))
  await carregarEu()
  return r
}

export function sair() {
  // Sair por vontade própria não precisa de explicação na tela de login.
  motivoDaSaida.value = ''
  limpar()
}

/** Busca quem sou e o que enxergo. Fonte única do menu. */
export async function carregarEu() {
  const eu = await api.get('/api/sessao/eu')
  /* 🚨 ENTRAR NO PAINEL E PODER ATENDER SÃO COISAS DIFERENTES. `vinculo_atendimento`
     é false quando a conta não tem linha em `atendente` com e-mail — e sem
     vínculo tudo que a pessoa escrever é gravado com autor NULL. Até 12/08
     isso acontecia calado; agora a INI_1.1 diz o que houve. */
  sessao.usuario = {
    login: eu.login,
    nome: eu.nome,
    owner: eu.owner,
    email: eu.email || null,
    vinculoAtendimento: eu.vinculo_atendimento !== false,
    /* 🆕 09/12: para o avatar (foto por `pedirBlob`) e a escala da fonte. */
    atendenteId: eu.atendente_id || null,
    temFoto: !!eu.tem_foto,
  }
  /* 🆕 09/12: a fonte que a pessoa escolheu vale no login e em qualquer
     máquina -- o servidor guarda, a sessão aplica. */
  aplicarEscala(eu.escala_fonte)
  /* 🆕 09/12 (noite): fundo e letra do menu e a fonte -- idem. */
  sessao.aparencia = aplicarAparencia(eu.aparencia)
  /* 🆕 17/12: o tema de época que vale para mim hoje (o servidor decide). */
  sessao.tema = eu.tema || null
  sessao.telas = eu.telas || []
  /* Vem daqui também, e não só da resposta do login: um F5 não refaz o
     login, e quem entra pelo Google nem passa pela rota de senha. */
  sessao.expiraEm = eu.sessao_expira_em || ''
  ligarAtualizacaoDasTelas()
  return eu
}

/* 🆕 18/12 — O MENU DEIXA DE SER RETRATO DO LOGIN.
   📏 Caso medido: a Karla entrou às 12:24:55; a Solicitações (FRM_1.1) foi
   concedida a ela na CFG_15.1 às 12:45:42. O backend já a aceitava (as
   concessões são lidas a cada requisição, `auth._concessoes`), mas `sessao.telas`
   só era preenchida aqui, no login e no F5 -- o menu e a guarda de rota
   continuaram com a lista das 12:24, e a tela "não existia" para ela até
   recarregar a página. Valia igual para revogar: o item ficava no menu e dava
   403 ao clicar.
   ⚠️ Lê `/api/telas` (a mesma `do_usuario` que o `/api/sessao/eu` devolve) a cada
   minuto com a aba À VISTA e uma vez ao VOLTAR para a aba; oculta, não pergunta.
   Só troca a lista quando ela mudou, para o menu não redesenhar à toa. Falha de
   leitura mantém a lista que havia: perder o menu por um soluço de rede seria
   pior do que esperar o próximo minuto. */
const ATUALIZAR_TELAS_MS = 60000
let desligarTelas = null

export async function atualizarTelas() {
  if (!sessao.usuario) return false
  let telas
  try {
    telas = await api.get('/api/telas')
  } catch {
    return false
  }
  // a sessão pode ter caído enquanto a resposta vinha
  if (!sessao.usuario || !Array.isArray(telas)) return false
  if (JSON.stringify(telas) === JSON.stringify(sessao.telas)) return false
  sessao.telas = telas
  return true
}

function ligarAtualizacaoDasTelas() {
  if (desligarTelas || typeof document === 'undefined') return
  desligarTelas = repetirVisivel(atualizarTelas, ATUALIZAR_TELAS_MS)
}

function desligarAtualizacaoDasTelas() {
  if (desligarTelas) desligarTelas()
  desligarTelas = null
}

/**
 * Chamado uma vez no arranque. Se há token guardado, tenta usá-lo.
 * Token vencido cai em 401 -> `quandoPerderSessao` já limpou tudo.
 */
export async function restaurar() {
  if (!temToken()) return false
  sessao.carregando = true
  try {
    await carregarEu()
    // Token válido mas sem marca de início (localStorage limpo pela metade):
    // conta a partir de agora em vez de mostrar duração absurda.
    if (!sessao.iniciadaEm) {
      sessao.iniciadaEm = Date.now()
      localStorage.setItem(CHAVE_INICIO, String(sessao.iniciadaEm))
    }
    return true
  } catch {
    limpar()
    return false
  } finally {
    sessao.carregando = false
  }
}

// 401 em qualquer requisição derruba a sessão aqui, num lugar só.
quandoPerderSessao(() => {
  // A frase é do fim do DIA porque é esse o fim normal agora. Um 401 por
  // outro motivo (chave rotacionada, conta desativada) cai na mesma tela, e
  // "entre de novo" continua sendo a ação certa.
  motivoDaSaida.value = 'Sua sessão do dia terminou. Entre de novo.'
  limpar()
})
