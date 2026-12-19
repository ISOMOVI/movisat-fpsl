/**
 * @vitest-environment jsdom
 *
 * O menu deixa de ser retrato do login (18/12).
 * 📏 Caso medido: a Karla entrou às 12:24:55 e a Solicitações (FRM_1.1) foi
 * concedida a ela às 12:45:42. O backend já a aceitava; `sessao.telas` não,
 * porque só era lida no login e no F5. O que se prova aqui:
 *   · concessão nova chega ao menu e à guarda de rota sem recarregar;
 *   · revogação idem (o item sai);
 *   · lista igual não é trocada (o menu não redesenha à toa);
 *   · falha de leitura mantém a lista que havia;
 *   · sem sessão, não pergunta nada;
 *   · o relógio liga no `carregarEu`, pergunta a cada minuto com a aba à
 *     vista e desliga no `sair`.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

const estado = vi.hoisted(() => ({ respostas: {}, chamadas: [], falhar: false }))

vi.mock('./api/cliente.js', () => ({
  api: {
    get: (rota) => {
      estado.chamadas.push(rota)
      if (estado.falhar) return Promise.reject(new Error('rede'))
      return Promise.resolve(JSON.parse(JSON.stringify(estado.respostas[rota])))
    },
    post: () => Promise.resolve({}),
  },
  definirToken: () => {}, temToken: () => true, quandoPerderSessao: () => {},
}))

import {
  sessao, codigosPermitidos, atualizarTelas, carregarEu, sair,
} from './estado/sessao.js'

const tela = (codigo, extra = {}) => ({
  codigo, titulo: codigo, rota: `/${codigo}`, icone: 'bi-x', aba_de: null,
  grupo: 'Atendimento', subgrupo: null, ...extra,
})
const ANTES = [tela('INI_1.1'), tela('ATD_1.1')]
const DEPOIS = [...ANTES, tela('FRM_1.1')]

beforeEach(() => {
  estado.respostas = {}
  estado.chamadas = []
  estado.falhar = false
  sessao.usuario = { login: 'karla', nome: 'Karla', owner: false }
  sessao.telas = JSON.parse(JSON.stringify(ANTES))
})
afterEach(() => {
  sair()
  vi.useRealTimers()
})

describe('atualizarTelas (18/12)', () => {
  it('concessão nova chega ao menu e à guarda de rota sem recarregar', async () => {
    estado.respostas['/api/telas'] = DEPOIS
    expect(codigosPermitidos.value.has('FRM_1.1')).toBe(false)
    expect(await atualizarTelas()).toBe(true)
    expect(codigosPermitidos.value.has('FRM_1.1')).toBe(true)
    expect(sessao.telas.map((t) => t.codigo)).toEqual(['INI_1.1', 'ATD_1.1', 'FRM_1.1'])
  })

  it('revogação também sai do menu', async () => {
    sessao.telas = JSON.parse(JSON.stringify(DEPOIS))
    estado.respostas['/api/telas'] = ANTES
    expect(await atualizarTelas()).toBe(true)
    expect(codigosPermitidos.value.has('FRM_1.1')).toBe(false)
  })

  it('lista igual não é trocada', async () => {
    estado.respostas['/api/telas'] = ANTES
    const antes = sessao.telas
    expect(await atualizarTelas()).toBe(false)
    expect(sessao.telas).toBe(antes)
  })

  it('falha de leitura mantém a lista que havia', async () => {
    estado.falhar = true
    expect(await atualizarTelas()).toBe(false)
    expect(sessao.telas.map((t) => t.codigo)).toEqual(['INI_1.1', 'ATD_1.1'])
  })

  it('resposta que não é lista não apaga o menu', async () => {
    estado.respostas['/api/telas'] = { detail: 'algo' }
    expect(await atualizarTelas()).toBe(false)
    expect(sessao.telas).toHaveLength(2)
  })

  it('sem sessão, não pergunta nada', async () => {
    sessao.usuario = null
    expect(await atualizarTelas()).toBe(false)
    expect(estado.chamadas).toEqual([])
  })
})

describe('o relógio das telas (18/12)', () => {
  it('liga no carregarEu, pergunta a cada minuto e desliga no sair', async () => {
    vi.useFakeTimers()
    estado.respostas['/api/sessao/eu'] = { login: 'karla', nome: 'Karla', owner: false, telas: ANTES }
    estado.respostas['/api/telas'] = DEPOIS
    await carregarEu()
    expect(codigosPermitidos.value.has('FRM_1.1')).toBe(false)

    await vi.advanceTimersByTimeAsync(59000)
    expect(estado.chamadas.filter((r) => r === '/api/telas')).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1000)
    expect(estado.chamadas.filter((r) => r === '/api/telas')).toHaveLength(1)
    expect(codigosPermitidos.value.has('FRM_1.1')).toBe(true)

    // um segundo carregarEu (F5 lógico) não liga um segundo relógio
    await carregarEu()
    estado.chamadas = []
    await vi.advanceTimersByTimeAsync(60000)
    expect(estado.chamadas.filter((r) => r === '/api/telas')).toHaveLength(1)

    sair()
    estado.chamadas = []
    await vi.advanceTimersByTimeAsync(180000)
    expect(estado.chamadas).toEqual([])
  })
})
