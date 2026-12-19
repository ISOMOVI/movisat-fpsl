/* ============================================================================
   🆕 18/12 — AS FOTOS DOS ATENDENTES, num lugar só.
   ----------------------------------------------------------------------------
   Dele: *"corrija as fotos, alterou, muda tudo"* e *"seja no menu lateral, seja
   na Minha conta, seja na foto do chat interno"*. Até aqui cada tela buscava a
   foto por conta própria e guardava a primeira que viu: quem trocava a foto
   continuava com a antiga (ou com as iniciais) nos outros lugares e nas telas
   dos colegas até o F5.

   Como funciona:
     · `GET /api/fotos/atendentes` devolve `{versoes: {id: versão}}` -- a versão
       é o instante em que o arquivo da foto foi gravado; quem não tem foto não
       aparece (= sem foto). Lido ao primeiro uso, a cada 60 s com a aba à
       vista e na volta para a aba (`util/visivel.js`).
     · `fotoDe(id, dica)` devolve o endereço local (blob) da foto, ou '' (a
       tela mostra as iniciais). É REATIVO: quando a versão muda, a tela que o
       chamou se redesenha com a foto nova; versão sumiu = iniciais na hora.
       `dica` é o `tem_foto` que a tela já tem, usado só se a lista de versões
       não pôde ser lida.
     · 🚨 A foto vem COM o token (`pedirBlob`): `<img src="/api/...">` volta 401.
     · Falha ao buscar (rede, foto sendo trocada naquele segundo) tenta de novo
       depois de 30 s, em vez de prender as iniciais até o F5.
     · `abrirFoto(id, nome)` abre o visualizador (`componentes/VerFoto.vue`,
       montado uma vez na casca, `App.vue`) -- só se a pessoa TEM foto.
   ⚠️ `api` e `pedirBlob` entram por import DINÂMICO: vários testes duplicam o
   cliente da API sem `pedirBlob`, e o import estático estouraria neles.
   ============================================================================ */
import { reactive } from 'vue'
import { repetirVisivel } from './visivel.js'

export const INTERVALO_VERSOES_MS = 60000
export const ESPERA_FALHA_MS = 30000

/* `versoes`: null = ainda não lidas (ou a leitura falhou: vale a dica da tela).
   `urls[id]` = { v, url } -- a foto local já buscada, e de qual versão. */
export const fotos = reactive({ versoes: null, urls: {}, aberta: null })

const emVoo = new Map()      // id -> versão sendo buscada
const falhouEm = new Map()   // `${id}:${v}` -> quando falhou
let primeira = null          // a primeira leitura das versões (as buscas esperam por ela)
let desligar = null

async function cliente() {
  return import('../api/cliente.js')
}

/** Relê as versões. Devolve true se alguma mudou. Falha mantém o que havia. */
export async function lerVersoesFoto() {
  try {
    const { api } = await cliente()
    const r = await api.get('/api/fotos/atendentes')
    if (!r || typeof r.versoes !== 'object' || r.versoes === null || Array.isArray(r.versoes)) return false
    const novas = {}
    for (const [id, v] of Object.entries(r.versoes)) if (Number(v) > 0) novas[id] = Number(v)
    const antes = fotos.versoes
    const igual = antes && Object.keys(antes).length === Object.keys(novas).length
      && Object.entries(novas).every(([id, v]) => antes[id] === v)
    if (igual) return false
    fotos.versoes = novas
    return true
  } catch {
    return false
  }
}

/** Liga a releitura (uma vez por página). Chamado sozinho no primeiro `fotoDe`. */
export function iniciarFotos() {
  if (!primeira) primeira = lerVersoesFoto()
  if (!desligar && typeof document !== 'undefined') {
    desligar = repetirVisivel(() => lerVersoesFoto(), INTERVALO_VERSOES_MS)
  }
  return primeira
}

/** Para os testes: volta ao estado de página nova. */
export function zerarFotos() {
  if (desligar) desligar()
  desligar = null
  primeira = null
  emVoo.clear()
  falhouEm.clear()
  for (const { url } of Object.values(fotos.urls)) { try { URL.revokeObjectURL(url) } catch { /* jsdom */ } }
  fotos.versoes = null
  fotos.urls = {}
  fotos.aberta = null
}

function versaoDe(id, dica) {
  if (fotos.versoes) return fotos.versoes[id] || 0
  return dica ? 'sem-versao' : 0
}

/** O endereço da rota da foto (com a versão, para o cache do navegador não devolver a anterior). */
export function urlFoto(id) {
  const v = fotos.versoes ? fotos.versoes[id] : null
  return `/api/atendentes/${id}/foto${v ? `?v=${v}` : ''}`
}

async function buscar(id, v) {
  emVoo.set(id, v)
  try {
    await primeira
    const atual = versaoDe(id, true)
    // as versões chegaram e dizem outra coisa: quem decide é a próxima pintura
    if (fotos.versoes && atual !== v) return
    const { pedirBlob } = await cliente()
    const blob = await pedirBlob(urlFoto(id))
    const anterior = fotos.urls[id]
    fotos.urls = { ...fotos.urls, [id]: { v, url: URL.createObjectURL(blob) } }
    if (anterior) { try { URL.revokeObjectURL(anterior.url) } catch { /* jsdom */ } }
    falhouEm.delete(`${id}:${v}`)
  } catch {
    falhouEm.set(`${id}:${v}`, Date.now())
  } finally {
    if (emVoo.get(id) === v) emVoo.delete(id)
  }
}

/** A foto local de `id` ('' = iniciais). `dica` = o `tem_foto` que a tela já tem. Reativo. */
export function fotoDe(id, dica = false) {
  if (!id) return ''
  iniciarFotos()
  const v = versaoDe(id, dica)
  if (!v) return ''
  const tem = fotos.urls[id]
  if (tem && tem.v === v) return tem.url
  const falhou = falhouEm.get(`${id}:${v}`)
  if (emVoo.get(id) !== v && !(falhou && Date.now() - falhou < ESPERA_FALHA_MS)) buscar(id, v)
  // ⚠️ enquanto a nova não chega, a anterior continua (sem piscar as iniciais)
  return tem ? tem.url : ''
}

/** Depois de EU subir ou tirar a minha foto: relê na hora, para todo lugar desta página mudar junto. */
export async function minhaFotoMudou(id, temFoto) {
  const mudou = await lerVersoesFoto()
  if (!mudou && id) {
    // a leitura falhou ou não viu ainda: aplica aqui mesmo
    const novas = { ...(fotos.versoes || {}) }
    if (temFoto) novas[id] = Date.now(); else delete novas[id]
    fotos.versoes = novas
  }
}

/** O visualizador ("igual do WhatsApp, um quadrado com a foto"). Sem foto, não abre. */
export function abrirFoto(id, nome = '', dica = false) {
  if (!id) return false
  fotoDe(id, dica)                    // garante a busca (o visualizador aparece quando a foto chega)
  if (!versaoDe(id, dica)) return false
  fotos.aberta = { id, nome }
  return true
}
export function fecharFoto() { fotos.aberta = null }
