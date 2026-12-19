// @vitest-environment jsdom
/* ============================================================================
   🆕 18/12 — AS FOTOS, "alterou, muda tudo" (dele). Medido em tela antes: quem
   subia a foto na Minha conta continuava com as iniciais no menu e no Início
   até o F5, e o colega com o chat aberto via a foto velha (ou nenhuma).
   Prova aqui:
     · `util/fotos.js`: versão nova -> foto nova; versão some -> iniciais na
       hora; falha tenta de novo em 30 s; relê a cada 60 s só com a aba à vista;
     · subir/tirar a foto na Minha conta muda o menu na hora;
     · chat interno: lista, "Começar conversa" e o TOPO da conversa direta
       (foto ao lado do nome) mudam sem F5; o clique na foto do topo abre o
       visualizador; o clique na lista continua abrindo a conversa;
     · o visualizador ("igual do WhatsApp, um quadrado com a foto"): nome em
       cima, fecha no X, no Esc e no clique fora; sem foto não abre;
     · nenhuma tela usa `<img src="/api/atendentes/...">` direto (volta 401).
   ============================================================================ */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { resolve, join } from 'node:path'

const estado = vi.hoisted(() => ({ versoes: {}, blobs: [], falhar: new Set(), temFoto: false, lerVersoes: 0 }))

vi.mock('./api/cliente.js', () => ({
  api: {
    get: (rota) => {
      if (rota === '/api/fotos/atendentes') { estado.lerVersoes += 1; return Promise.resolve({ versoes: { ...estado.versoes } }) }
      if (rota.startsWith('/api/eu/perfil')) return Promise.resolve({
        id: 9, nome: 'Iago', login: 't', email: null, perfil: 'atendimento', estado: 'disponivel',
        tem_foto: estado.temFoto, ativo: true, estado_automatico: false, sempre_online: false,
        tem_jornada: false, regra_de_tempo: false, enviar_com_enter: true,
        estados_possiveis: ['disponivel', 'ausente', 'offline'], em_jornada: false,
        escala_fonte: 0, tom: 'classico', volume: 3,
      })
      if (rota === '/api/chat/salas') return Promise.resolve({
        salas: [
          { id: 1, tipo: 'direta', com: 'Erika Souza', com_id: 5, com_tem_foto: true, com_estado: 'disponivel', nao_lidas: 0 },
          { id: 2, tipo: 'grupo', nome: 'Equipe', com: null, com_id: null, nao_lidas: 0 },
        ],
        contatos: [{ id: 6, nome: 'Rodrigo Lima', estado: 'disponivel' }],
      })
      if (rota.startsWith('/api/chat/salas/')) return Promise.resolve({ mensagens: [], membros: [] })
      if (rota.startsWith('/api/eu/atalhos')) return Promise.resolve({ ligados: false, teclas: {}, catalogo: [], enviar_com_enter: true })
      return Promise.resolve({ nao_lidas: 0 })
    },
    put: () => Promise.resolve({ ok: true }), post: () => Promise.resolve({}),
    del: (rota) => { if (rota === '/api/eu/foto') { estado.temFoto = false; delete estado.versoes[9] } return Promise.resolve({ ok: true }) },
  },
  pedirBlob: (rota) => {
    estado.blobs.push(rota)
    const id = Number((/\/api\/atendentes\/(\d+)\/foto/.exec(rota) || [])[1])
    if (estado.falhar.has(id)) return Promise.reject(new Error('404'))
    return Promise.resolve(new Blob([rota], { type: 'image/png' }))
  },
  definirToken: () => {}, temToken: () => true, quandoPerderSessao: () => {},
  ErroDeApi: class ErroDeApi extends Error {},
}))
vi.mock('./estado/sessao.js', async () => {
  const { reactive } = await import('vue')
  return {
    sessao: reactive({ usuario: { nome: 'Iago', atendenteId: 9, temFoto: false }, nome: 'Iago', telas: [], owner: false,
                       aparencia: { fundo: 'navy', letra: 'branco', fonte: 'inter' } }),
    sair: () => {},
  }
})
vi.mock('vue-router', () => ({
  useRoute: () => ({ meta: {}, path: '/chat', query: {}, params: {} }),
  useRouter: () => ({ push: () => {}, replace: () => {} }),
  RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
}))

import { sessao } from './estado/sessao.js'
import { fotos, fotoDe, urlFoto, lerVersoesFoto, abrirFoto, zerarFotos, ESPERA_FALHA_MS } from './util/fotos.js'
import MenuLateral from './componentes/MenuLateral.vue'
import MinhaConta from './telas/MinhaConta.vue'
import ChatInterno from './telas/ChatInterno.vue'
import VerFoto from './componentes/VerFoto.vue'

let n = 0
URL.createObjectURL = () => `blob:teste/${++n}`
URL.revokeObjectURL = () => {}
const STUB = { props: ['to'], template: '<a :data-to="to"><slot /></a>' }
// ⚠️ o util importa o cliente da API por import DINÂMICO: só microtarefa não basta na primeira vez
const assentar = async () => { for (let i = 0; i < 4; i++) { await flushPromises(); await new Promise((r) => setTimeout(r, 0)) } }

beforeEach(() => {
  zerarFotos()
  estado.versoes = {}; estado.blobs = []; estado.falhar = new Set(); estado.temFoto = false; estado.lerVersoes = 0
  sessao.usuario.temFoto = false
  Object.defineProperty(document, 'hidden', { value: false, configurable: true })
  globalThis.fetch = vi.fn((rota, op) => {
    if (rota === '/api/eu/foto' && op?.method === 'POST') { estado.temFoto = true; estado.versoes[9] = 5000; return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) }) }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
  })
})
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); zerarFotos() })

describe('util/fotos.js', () => {
  it('a foto vem com a versão; versão nova troca a foto; versão some = iniciais na hora', async () => {
    estado.versoes = { 5: 100 }
    // 1ª pintura: as versões ainda não chegaram (sem dica = iniciais); a seguinte busca a foto
    expect(fotoDe(5)).toBe(''); await assentar()
    fotoDe(5); await assentar()
    const primeira = fotoDe(5)
    expect(primeira).toMatch(/^blob:/)
    expect(estado.blobs).toEqual(['/api/atendentes/5/foto?v=100'])
    expect(urlFoto(5)).toBe('/api/atendentes/5/foto?v=100')

    estado.versoes = { 5: 200 }
    expect(await lerVersoesFoto()).toBe(true)
    fotoDe(5); await assentar()
    expect(estado.blobs.at(-1)).toBe('/api/atendentes/5/foto?v=200')
    expect(fotoDe(5)).not.toBe(primeira)

    estado.versoes = {}
    await lerVersoesFoto()
    expect(fotoDe(5)).toBe('')
  })

  it('a leitura igual não troca nada; quem não está na lista não é buscado (mesmo com a dica velha)', async () => {
    estado.versoes = { 5: 100 }
    fotoDe(5); await assentar()
    expect(await lerVersoesFoto()).toBe(false)
    expect(fotoDe(7, true)).toBe('')
    await assentar()
    expect(estado.blobs.filter((r) => r.includes('/7/'))).toEqual([])
  })

  it('sem a lista de versões (servidor antigo), vale a dica da tela e a URL sem versão', async () => {
    const { api } = await import('./api/cliente.js')
    vi.spyOn(api, 'get').mockImplementation(() => Promise.resolve({ detail: 'Not Found' }))
    fotoDe(5, true); await assentar()
    expect(estado.blobs).toEqual(['/api/atendentes/5/foto'])
    expect(fotoDe(5, true)).toMatch(/^blob:/)
    expect(fotoDe(6, false)).toBe('')
  })

  it('falha: não martela, e tenta de novo depois de 30 s', async () => {
    estado.versoes = { 5: 100 }
    estado.falhar.add(5)
    let agora = 1_000_000
    vi.spyOn(Date, 'now').mockImplementation(() => agora)
    fotoDe(5); await assentar()
    fotoDe(5); await assentar()
    expect(estado.blobs).toHaveLength(1)
    estado.falhar.delete(5)
    agora += ESPERA_FALHA_MS + 1
    fotoDe(5); await assentar()
    expect(estado.blobs).toHaveLength(2)
    expect(fotoDe(5)).toMatch(/^blob:/)
  })

  it('relê as versões a cada 60 s com a aba à vista, nada com ela oculta, e na volta lê na hora', async () => {
    vi.useFakeTimers()
    fotoDe(5); await vi.advanceTimersByTimeAsync(0)
    expect(estado.lerVersoes).toBe(1)
    await vi.advanceTimersByTimeAsync(60000)
    expect(estado.lerVersoes).toBe(2)
    Object.defineProperty(document, 'hidden', { value: true, configurable: true })
    await vi.advanceTimersByTimeAsync(180000)
    expect(estado.lerVersoes).toBe(2)
    Object.defineProperty(document, 'hidden', { value: false, configurable: true })
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(estado.lerVersoes).toBe(3)
  })
})

async function subir(conta) {
  const campo = conta.find('input[type="file"]')
  Object.defineProperty(campo.element, 'files', { value: [new File(['x'], 'eu.png', { type: 'image/png' })], configurable: true })
  await campo.trigger('change')
  await assentar()
}

describe('a minha foto: Minha conta -> menu lateral, sem F5', () => {
  it('subir troca as iniciais do menu pela foto; remover volta às iniciais', async () => {
    const menu = mount(MenuLateral, { global: { stubs: { RouterLink: STUB } } })
    const conta = mount(MinhaConta, { global: { stubs: { RouterLink: STUB } } })
    await assentar()
    expect(menu.find('.menu__eu-foto--iniciais').exists()).toBe(true)

    await subir(conta)
    expect(sessao.usuario.temFoto).toBe(true)
    expect(menu.find('img.menu__eu-foto').exists()).toBe(true)
    expect(estado.blobs).toContain('/api/atendentes/9/foto?v=5000')

    // ⚠️ o clique no avatar do menu continua sendo o atalho da Minha conta (não abre o visualizador)
    expect(menu.find('.menu__eu').attributes('data-to')).toBe('/config/minha-conta')

    // a foto da própria Minha conta abre o visualizador
    await conta.find('img.conta__foto').trigger('click')
    expect(fotos.aberta).toEqual({ id: 9, nome: 'Iago' })

    const remover = conta.findAll('button').find((b) => b.text().includes('Remover'))
    await remover.trigger('click')
    await assentar()
    expect(sessao.usuario.temFoto).toBe(false)
    expect(menu.find('img.menu__eu-foto').exists()).toBe(false)
    expect(menu.find('.menu__eu-foto--iniciais').exists()).toBe(true)
    menu.unmount(); conta.unmount()
  })
})

describe('chat interno: a foto do colega muda sem F5, inclusive no topo da conversa', () => {
  it('lista, "Começar conversa" e topo; troca, some e o clique no topo abre a foto', async () => {
    estado.versoes = { 5: 100, 6: 300 }
    const t = mount(ChatInterno)
    await assentar()
    const erika = () => t.findAll('.ci__sala').find((b) => b.text().includes('Erika'))
    const rodrigo = () => t.findAll('.ci__sala').find((b) => b.text().includes('Rodrigo'))
    expect(erika().find('img.ci__avatar-foto').exists()).toBe(true)
    // "Começar conversa" (aparece ao buscar quem ainda não tem conversa): até 18/12 eram só iniciais
    const busca = t.findAll('input').find((i) => (i.attributes('placeholder') || '').startsWith('Buscar pessoa'))
    await busca.setValue('Rodrigo'); await assentar()
    expect(rodrigo(), 'Rodrigo no "Começar conversa"').toBeTruthy()
    expect(rodrigo().find('img.ci__avatar-foto').exists()).toBe(true)
    await busca.setValue(''); await assentar()

    // o clique na LISTA continua abrindo a conversa
    await erika().trigger('click'); await assentar()
    const topo = () => t.find('.ci__cab-avatar')
    expect(topo().exists()).toBe(true)
    const fotoTopo1 = topo().find('.ci__cab-foto img').attributes('src')
    expect(fotoTopo1).toMatch(/^blob:/)
    expect(fotos.aberta).toBe(null)

    // a Erika troca a foto: na próxima leitura (60 s), lista e topo mudam
    estado.versoes = { 5: 101, 6: 300 }
    await lerVersoesFoto(); await assentar()
    expect(estado.blobs).toContain('/api/atendentes/5/foto?v=101')
    expect(topo().find('.ci__cab-foto img').attributes('src')).not.toBe(fotoTopo1)
    expect(erika().find('img.ci__avatar-foto').attributes('src')).toBe(topo().find('.ci__cab-foto img').attributes('src'))

    // clicar na foto do TOPO abre o visualizador
    await topo().find('.ci__cab-foto').trigger('click')
    expect(fotos.aberta).toEqual({ id: 5, nome: 'Erika Souza' })

    // a Erika tira a foto: iniciais na hora, no topo e na lista; o topo sem foto não é botão
    estado.versoes = { 6: 300 }
    await lerVersoesFoto(); await assentar()
    expect(erika().find('img.ci__avatar-foto').exists()).toBe(false)
    expect(topo().find('.ci__cab-foto').exists()).toBe(false)
    expect(topo().text()).toBe('ES')
    t.unmount()
  })

  it('grupo não ganha avatar de pessoa no topo', async () => {
    const t = mount(ChatInterno)
    await assentar()
    const grupo = t.findAll('.ci__sala').find((b) => b.text().includes('Equipe'))
    await grupo.trigger('click'); await assentar()
    expect(t.find('.ci__cab-avatar').exists()).toBe(false)
    t.unmount()
  })
})

describe('o visualizador: "igual do WhatsApp, um quadrado com a foto"', () => {
  it('abre com o nome em cima e fecha no X, no Esc e no clique fora; sem foto não abre', async () => {
    estado.versoes = { 5: 100 }
    const v = mount(VerFoto, { attachTo: document.body })
    fotoDe(5); await assentar()

    expect(abrirFoto(7, 'Sem Foto')).toBe(false)
    expect(fotos.aberta).toBe(null)

    expect(abrirFoto(5, 'Erika Souza')).toBe(true)
    await assentar()
    expect(v.find('.verfoto__fundo').exists()).toBe(true)
    expect(v.find('.verfoto__nome').text()).toBe('Erika Souza')
    expect(v.find('img.verfoto__img').attributes('src')).toMatch(/^blob:/)
    // o quadrado: 1:1 e `cover` (sem recorte em círculo)
    const fonte = readFileSync(resolve(__dirname, 'componentes/VerFoto.vue'), 'utf8')
    expect(fonte).toMatch(/\.verfoto__img \{[^}]*aspect-ratio: 1 \/ 1;[^}]*object-fit: cover;/)
    expect(fonte).not.toMatch(/\.verfoto__img \{[^}]*border-radius: (50%|var\(--r-full\))/)

    await v.find('.verfoto__fechar').trigger('click')
    expect(v.find('.verfoto__fundo').exists()).toBe(false)

    abrirFoto(5, 'Erika Souza'); await assentar()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await assentar()
    expect(v.find('.verfoto__fundo').exists()).toBe(false)

    abrirFoto(5, 'Erika Souza'); await assentar()
    await v.find('.verfoto__caixa').trigger('click')       // clique DENTRO não fecha
    expect(v.find('.verfoto__fundo').exists()).toBe(true)
    await v.find('.verfoto__fundo').trigger('click')       // clique fora fecha
    expect(v.find('.verfoto__fundo').exists()).toBe(false)
    v.unmount()
  })
})

describe('trava: foto de atendente só pelo util (com o token e a versão)', () => {
  it('nenhuma tela usa <img src="/api/atendentes/..."> direto nem busca a foto por conta própria', () => {
    const arquivos = []
    const varrer = (d) => { for (const nome of readdirSync(d)) { const p = join(d, nome)
      if (statSync(p).isDirectory()) varrer(p)
      else if (/\.(vue|js)$/.test(nome) && !nome.includes('.teste.') && !nome.includes('.bak')) arquivos.push(p) } }
    varrer(__dirname)
    const fora = arquivos.filter((p) => !p.endsWith(join('util', 'fotos.js')) && !p.endsWith('MinhaConta.vue'))
      .filter((p) => /\/api\/atendentes\/\$\{[^}]+\}\/foto/.test(readFileSync(p, 'utf8')))
    expect(fora.map((p) => p.slice(__dirname.length + 1))).toEqual([])
  })
})
