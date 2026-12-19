// @vitest-environment jsdom
/* ============================================================================
   🆕 18/12, dele: *"no menu lateral, a forma do ícone não está aparecendo a
   foto dos colaboradores também"*. Medido em tela (sonda de 18/12): quem sobe
   a foto na Minha conta vê a foto ali e as INICIAIS no menu e no Início até
   dar F5 -- o `temFoto` da sessão só era lido no login. E no chat interno uma
   falha ao buscar a foto do colega prendia as iniciais até o F5.
   ============================================================================ */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const estado = vi.hoisted(() => ({ temFoto: false, blobs: [], falharFoto: new Set() }))

vi.mock('./api/cliente.js', () => ({
  api: {
    get: (rota) => {
      if (rota.startsWith('/api/eu/perfil')) return Promise.resolve({
        id: 9, nome: 'Iago', login: 't', email: null, perfil: 'atendimento', estado: 'disponivel',
        tem_foto: estado.temFoto, ativo: true, estado_automatico: false, sempre_online: false,
        tem_jornada: false, regra_de_tempo: false, enviar_com_enter: true,
        estados_possiveis: ['disponivel', 'ausente', 'offline'], em_jornada: false,
        escala_fonte: 0, tom: 'classico', volume: 3,
      })
      if (rota === '/api/chat/salas') return Promise.resolve({
        salas: [{ id: 1, tipo: 'direta', com: 'Erika', com_id: 5, com_tem_foto: true, com_estado: 'disponivel', nao_lidas: 0 }],
        contatos: [],
      })
      if (rota.startsWith('/api/chat/salas/')) return Promise.resolve({ mensagens: [], membros: [] })
      if (rota.startsWith('/api/eu/atalhos')) return Promise.resolve({ ligados: false, teclas: {}, catalogo: [], enviar_com_enter: true })
      return Promise.resolve({ nao_lidas: 0 })
    },
    put: () => Promise.resolve({ ok: true }), post: () => Promise.resolve({}),
    del: (rota) => { if (rota === '/api/eu/foto') estado.temFoto = false; return Promise.resolve({ ok: true }) },
  },
  pedirBlob: (rota) => {
    estado.blobs.push(rota)
    const id = Number((/\/api\/atendentes\/(\d+)\/foto/.exec(rota) || [])[1])
    if (estado.falharFoto.has(id)) return Promise.reject(new Error('404'))
    return Promise.resolve(new Blob(['x'], { type: 'image/png' }))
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
  useRoute: () => ({ meta: {}, path: '/config/minha-conta', query: {}, params: {} }),
  useRouter: () => ({ push: () => {}, replace: () => {} }),
  RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
}))

import { sessao } from './estado/sessao.js'
import MenuLateral from './componentes/MenuLateral.vue'
import MinhaConta from './telas/MinhaConta.vue'
import ChatInterno from './telas/ChatInterno.vue'

let n = 0
URL.createObjectURL = () => `blob:teste/${++n}`
URL.revokeObjectURL = () => {}
const STUB = { props: ['to'], template: '<a :data-to="to"><slot /></a>' }

beforeEach(() => {
  estado.temFoto = false; estado.blobs = []; estado.falharFoto = new Set()
  sessao.usuario.temFoto = false; delete sessao.usuario.fotoVersao
  globalThis.fetch = vi.fn((rota, op) => {
    if (rota === '/api/eu/foto' && op?.method === 'POST') { estado.temFoto = true; return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) }) }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
  })
})
afterEach(() => vi.restoreAllMocks())

async function subir(conta) {
  const campo = conta.find('input[type="file"]')
  Object.defineProperty(campo.element, 'files', { value: [new File(['x'], 'eu.png', { type: 'image/png' })], configurable: true })
  await campo.trigger('change')
  await flushPromises(); await flushPromises()
}

describe('a foto do menu lateral acompanha a Minha conta, sem F5', () => {
  it('subir a foto troca as iniciais do menu pela foto; remover volta às iniciais', async () => {
    const menu = mount(MenuLateral, { global: { stubs: { RouterLink: STUB } } })
    const conta = mount(MinhaConta, { global: { stubs: { RouterLink: STUB } } })
    await flushPromises()
    expect(menu.find('.menu__eu-foto--iniciais').exists()).toBe(true)
    expect(menu.find('img.menu__eu-foto').exists()).toBe(false)

    await subir(conta)
    expect(sessao.usuario.temFoto).toBe(true)
    expect(sessao.usuario.fotoVersao).toBeGreaterThan(0)
    expect(menu.find('img.menu__eu-foto').exists()).toBe(true)
    expect(menu.find('.menu__eu-foto--iniciais').exists()).toBe(false)
    // 🚨 a versão vai na URL: a mesma URL devolveria a foto ANTERIOR do cache do navegador
    expect(estado.blobs.some((r) => r.startsWith('/api/atendentes/9/foto?v='))).toBe(true)

    const remover = conta.findAll('button').find((b) => b.text().includes('Remover'))
    expect(remover, 'botão Remover').toBeTruthy()
    await remover.trigger('click')
    await flushPromises(); await flushPromises()
    expect(sessao.usuario.temFoto).toBe(false)
    expect(menu.find('img.menu__eu-foto').exists()).toBe(false)
    expect(menu.find('.menu__eu-foto--iniciais').exists()).toBe(true)
    menu.unmount(); conta.unmount()
  })

  it('o Início segue a mesma regra (o watch lê a versão da foto)', () => {
    const fonte = readFileSync(resolve(__dirname, 'telas/Inicio.vue'), 'utf8')
    expect(fonte).toMatch(/watch\(\(\) => \[sessao\.usuario\?\.atendenteId, sessao\.usuario\?\.temFoto, sessao\.usuario\?\.fotoVersao\]/)
    expect(fonte).toContain('/foto${versao ? `?v=${versao}` : \'\'}')
  })
})

describe('chat interno: a foto do colega que falhou é pedida de novo', () => {
  it('falha, espera 30 s e na próxima pintura busca outra vez', async () => {
    estado.falharFoto.add(5)
    let agora = 1_000_000
    vi.spyOn(Date, 'now').mockImplementation(() => agora)
    const t = mount(ChatInterno)
    await flushPromises()
    const erika = () => t.findAll('.ci__sala').find((b) => b.text().includes('Erika'))
    expect(erika().find('img.ci__avatar-foto').exists()).toBe(false)
    const pedidos = () => estado.blobs.filter((r) => r.startsWith('/api/atendentes/5/foto')).length
    expect(pedidos()).toBe(1)

    // antes dos 30 s, outra pintura NÃO martela o servidor
    agora += 5000; t.vm.$forceUpdate(); await flushPromises()
    expect(pedidos()).toBe(1)

    // a foto voltou a existir; passados os 30 s, a próxima pintura busca e mostra
    estado.falharFoto.delete(5)
    agora += 30000; t.vm.$forceUpdate(); await flushPromises(); await flushPromises()
    expect(pedidos()).toBe(2)
    expect(erika().find('img.ci__avatar-foto').exists()).toBe(true)
    t.unmount()
  })
})
