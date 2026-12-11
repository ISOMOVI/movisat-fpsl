"""Contrato de acesso dos roteadores do painel — os 8 que faltavam.

🚨 POR QUE ESTE ARQUIVO EXISTE. Até 2026-08-14 os roteadores web do painel
tinham ZERO teste. A trava de acesso é declarativa (`requer_aba(...)` no
decorador), e trava declarativa é fácil de esquecer numa rota nova: ninguém
percebe, porque a rota simplesmente funciona — para todo mundo.

O que este teste garante, rota por rota:
  1. sem token          -> 401
  2. token sem a aba    -> 403
  3. token do owner     -> nem 401 nem 403

⚠️ NÃO EXERCITA ROTA DE ESCRITA. `clientes/criar` grava na WESO; `os-scan/varrer`
varre o Harmonit inteiro. Dessas só se testa a tranca — abrir a porta para ver
se abre estragaria dado real. As de leitura são chamadas de verdade e têm o
formato conferido.

(`placas/criar` saiu em 14/08 com a tela de placas; `oficina/resync` em 17/08
com o fluxo de oficina.)

Roda na VPS: venv/bin/python tests/teste_roteadores_painel.py
Cria um usuário de teste com abas restritas e o apaga no fim.
"""
import asyncio
import pathlib
import sqlite3
import sys

import httpx

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fpsl_weso import storage  # noqa: E402
from fpsl_weso.painel.abas import ABAS  # noqa: E402
from fpsl_weso.painel.auth import criar_token  # noqa: E402

BASE = "http://127.0.0.1:8004"
LOGIN_TESTE = "zz_teste_roteadores"
SENHA = "senha-de-teste-123"
ok, falhas = 0, []


def limpar_usuario():
    with sqlite3.connect(storage.DB_PATH, timeout=10) as conn:
        conn.execute("DELETE FROM painel_usuarios WHERE login = ?", (LOGIN_TESTE,))


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}\n       esperado: {esperado!r}\n       obtido:   {obtido!r}")


# (método, rota, aba exigida, corpo, escreve?)
# 🚨 `escreve=True` significa: NUNCA chamar autorizado. Só a tranca.
ROTAS = [
    # Expurgo F7 (02/10): saíram as linhas de `gerar_os` (prioridades,
    # problemas, clientes/*) e `cadastro_placas` (placas/*) -- as telas Gerar OS
    # e Cadastro de Placas foram aposentadas, `clientes_router` e `placas_router`
    # apagados. `/perfis` e `/servicos/buscar` ficam (são do Vínculos) e passaram
    # a exigir só `vinculos`.
    ("GET",  "/painel/api/perfis",              "vinculos",           None, False),
    ("GET",  "/painel/api/vinculos",            "vinculos",           None, False),
    ("GET",  "/painel/api/produtos/buscar?q=ST310", "vinculos",       None, False),
    ("GET",  "/painel/api/servicos/buscar?q=MANUT",  "vinculos",      None, False),
    ("GET",  "/painel/api/harmonit/resumo",     "harmonit_historico", None, False),
    ("GET",  "/painel/api/harmonit/chamadas",   "harmonit_historico", None, False),
    # Aba Operacoes (OPR_1.1, 19/08) -- router proprio, prefixo proprio. Ela
    # esta FORA DO MENU e com permissao que ninguem tem; a rota existe e exige
    # `operacoes`, que e o que este contrato mede.
    ("GET",  "/painel/api/operacoes/perfis", "operacoes",         None, False),
    # O toggle `placas/config/ativo` saiu em 19/08 junto com o interruptor do
    # Cadastro de Placas: subir o termo passou a gravar, como rotina nativa.
    # As 4 rotas de `/painel/api/oficina/*` sairam em 17/08, junto com o fluxo
    # de sincronizacao de oficina: tabela `oficinas_processadas` com ZERO linhas
    # em toda a vida, ZERO chamadas no journal e o interruptor
    # `oficina_registro_ativo` em `false` desde 16/07. O Historico de OS
    # (`/painel/api/os-scan/*`, logo abaixo) NAO tem relacao e fica.
    ("GET",  "/painel/api/os-scan/historico",   "os_historico",       None, False),
    ("GET",  "/painel/api/os-scan/checkpoint",  "os_historico",       None, False),
    ("POST", "/painel/api/os-scan/varrer",      "os_historico",       None, True),
    ("POST", "/painel/api/os-scan/resync",      "os_historico",       None, True),
    ("PUT",  "/painel/api/os-scan/checkpoint",  "os_historico",       {"numero": 16000}, True),
    # Sub-aba "ID x modelo" (01/10): só leitura, sem API externa.
    ("GET",  "/painel/api/os-scan/conferencia-oficina", "os_historico", None, False),
    ("GET",  "/painel/api/usuarios",            "usuarios",           None, False),
    ("GET",  "/painel/api/usuarios/abas",       "usuarios",           None, False),

    ("GET",  "/painel/api/conferencia-fechamento",             "financeiro", None, False),
    ("POST", "/painel/api/conferencia-fechamento/rodar-agora", "financeiro", None, True),
    # Interruptor da rotina (01/10). Ler é de quem tem a aba; MUDAR é só do
    # dono, e a tranca disso é a permissão `config` -- que é `somente_owner`,
    # logo não entra no conjunto `concediveis` do laço [7].
    ("GET",  "/painel/api/conferencia-fechamento/interruptor", "financeiro", None, False),
    # 🆕 09/12 (E1): retirada finalizada -> estoque na WESO. Só LEITURA aqui:
    # o PUT do interruptor e o rodar-agora escrevem e não entram na matriz.
    ("GET",  "/painel/api/retirada-weso", "operacoes", None, False),
    ("PUT",  "/painel/api/conferencia-fechamento/interruptor", "config",
     {"ativa": False}, True),

    # ⛔ 09/12: as rotas de /painel/api/fechamento saíram com a FIN_2.1 (extinta).

    # Gestao de Contratos (CTR_1.1, 13/10) -- as 18 rotas ficam atras de
    # `requer_aba("contratos")` declarado no proprio APIRouter
    # (contratos_router.py:36).
    #
    # 🚨 ESTA AUSENCIA DEIXOU O LACO [7] VERMELHO DE 23/10 A 28/10. Quando
    # `contratos` virou concedivel (5 -> 7 abas), a aba passou a ser acusada de
    # "permissao que nao protege nada" -- e protegia: o `teste_contratos_router`
    # prova as 18 rotas herdando a tranca, uma por uma. O vermelho era da
    # LISTA, nao do codigo. Licao: quem muda `PERMISSOES_SO_OWNER` vem aqui no
    # mesmo dia, porque `exigidas` sai desta lista escrita a mao, e nao do app.
    ("GET",  "/painel/api/contratos/perfis",            "contratos", None, False),
    ("GET",  "/painel/api/contratos/auditoria/achados", "contratos", None, False),
    # ⚠️ A rota de escrita aqui e `/termo/{id}/revisado` (corpo JSON), e nao a
    # `/gravar`: aquela recebe multipart com o PDF, e um 422 de corpo invalido
    # mascararia o 401/403 que este laco existe para medir.
    ("POST", "/painel/api/contratos/termo/0/revisado",  "contratos", {}, True),
    # Mudar o interruptor da auditoria e `config`, igual a FIN_1.1 -- e `config`
    # nao entra no conjunto `concediveis` do laco [7] por ser somente_owner.
    ("PUT",  "/painel/api/contratos/auditoria/interruptor", "config",
     {"ativa": False}, True),

    # Contas a Receber (CAR_1.1, 28/10; 21 rotas desde 30/10, 27 desde 03/11)
    # -- todas atras de `requer_aba("financeiro")` declarado no proprio
    # APIRouter. 🆕 Era `contas_receber` ate 03/12, quando a E3 consolidou as 3
    # permissoes de dinheiro numa so.
    #
    # 🚨 ESTA LINHA ENTRA NO MESMO DIA QUE A PERMISSAO NOVA, e nao no dia
    # seguinte: e exatamente o erro que deixou o laco [7] vermelho de 23/10 a
    # 28/10 quando `contratos` virou concedivel. O laco monta `exigidas` DESTA
    # LISTA escrita a mao, nao do app -- permissao concedivel sem linha aqui e
    # acusada de "nao protege nada", e protegia.
    #
    # 🚨 E ACONTECEU DE NOVO, DE 02/12 A 03/12. A `receita` e a `cobranca`
    # nasceram concediveis em 02/12 e NINGUEM as acrescentou aqui: o laco [7]
    # ficou vermelho um dia inteiro, e o que o deixou verde em 03/12 foi
    # ACIDENTE -- a E3 matou as duas permissoes. 📏 Medido no dia, com o
    # `telas.py` do backup: concediveis 10, faltando na tabela
    # ['cobranca', 'receita']; depois da E3, 7 e nenhuma faltando.
    # ⚠️ A trava funcionou as duas vezes; quem falhou foi a leitura dela, como
    # em 06/10. As rotas de REC_1.1 e COB_1.1 entram agora, no fim desta lista.
    ("GET",  "/painel/api/car/clientes",        "financeiro", None, False),
    ("GET",  "/painel/api/car/fila-sem-valor",  "financeiro", None, False),
    # ⚠️ A rota de escrita tem CORPO JSON, nunca multipart: um 422 de corpo
    # invalido mascararia o 401/403 que este laco existe para medir. E o
    # `termo 0` nao existe, de proposito -- a tranca responde antes de o
    # registro chegar a gravar coisa nenhuma.
    ("POST", "/painel/api/car/termo/0/preco",   "financeiro",
     {"valor": "1,00", "motivo": "zz tranca"}, True),

    # Espelho do faturado e semeadura de preco (blocos F1 e F4, 30/10).
    ("GET",  "/painel/api/car/faturado/interruptor", "financeiro", None, False),
    # 08/12: GET e POST /car/semear SAIRAM (pedido dele: eliminar o "Semear preço do faturado").
    # Mudar o interruptor exige `config`, como na FIN_1.1 e na auditoria da CTR
    # -- e `config` NAO entra em `concediveis` do laco [7] por ser somente_owner.
    # ⚠️ A rota exige as DUAS coisas (a aba do router mais `config`), e e por
    # isso que o usuario magro leva 403 aqui: e o mesmo desenho do PUT da
    # auditoria logo acima.
    ("PUT",  "/painel/api/car/faturado/interruptor", "config",
     {"ativa": False}, True),
    # 🚨 ESCREVE=True porque fala com o HARMONIT: chamar autorizado gastaria 12
    # GET na API de outra empresa dentro de um teste. Aqui so a tranca.
    ("POST", "/painel/api/car/faturado/atualizar",   "financeiro", None, True),

    # A tela OPERACIONAL do contas a receber (blocos G1-G5, 03/11). 🚨 Mesma
    # permissao da CAR_1.1 (`financeiro` desde 03/12): e a SEGUNDA PAGINA dela,
    # nao aba nova,
    # e por isso nao ha permissao nova para entrar no laco [7].
    ("GET",  "/painel/api/car/variavel",             "financeiro", None, False),
    # A OS 0 nao existe, de proposito: a tranca responde antes de a rota ler
    # coisa nenhuma -- mesmo desenho do `termo 0` acima.
    ("GET",  "/painel/api/car/os/0",                 "financeiro", None, False),
    ("GET",  "/painel/api/car/gerar",                "financeiro", None, False),
    ("GET",  "/painel/api/car/gerar/fechamentos",    "financeiro", None, False),
    # 🆕 08/12: o "Recebido" dentro do fechamento gerado. Ler o fechamento 0
    # dá 404 autorizado (não 401/403); marcar ESCREVE -> só a tranca.
    ("GET",  "/painel/api/car/gerar/fechamento/0",   "financeiro", None, False),
    ("GET",  "/painel/api/car/gerar/em-aberto",      "financeiro", None, False),
    # 09/12: inventário de cobrança e pareamento (pend. 5 e 14 dele).
    ("GET",  "/painel/api/car/inventario/00000000000000", "financeiro", None, False),
    ("GET",  "/painel/api/car/pareamento",           "financeiro", None, False),
    ("POST", "/painel/api/car/pareamento",           "financeiro",
     {"cnpj": "0", "placa_contrato": "X", "carteira_placa_id": 0}, True),
    ("POST", "/painel/api/car/pareamento/desfazer",  "financeiro",
     {"cnpj": "0", "placa_contrato": "X"}, True),
    ("POST", "/painel/api/car/gerar/fechamento/0/recebido", "financeiro",
     {"cnpj": "00000000000000", "recebido": True}, True),
    # 🚨 ESCREVE=True: este fecha a competencia e grava em `car_leitura` com
    # autor. Chamar autorizado deixaria um fechamento de teste na producao, com
    # assinatura -- e fechamento e exatamente o registro que ninguem quer ver
    # com `zz` no autor. Aqui so a tranca.
    ("POST", "/painel/api/car/gerar/fechar",         "financeiro",
     {"vencimento": "2026-11-10", "cnpjs": []}, True),

    # 🆕 03/12 -- AS QUE FALTAVAM. Financeiro/receita (REC_1.1) e Cobranca
    # (COB_1.1) subiram em 02/12 e nao entraram aqui; ver o bloco 🚨 acima.
    # As tres sao SO LEITURA, logo `escreve=False` -- chamar autorizado nao
    # grava nada e nao fala com o Harmonit.
    ("GET",  "/painel/api/receita/topo",             "financeiro", None, False),
    ("GET",  "/painel/api/receita/serie",            "financeiro", None, False),
    # ⚠️ A `competencia` VAI NA URL, e nao e zelo: ela e obrigatoria, e sem ela
    # a rota responderia 422 -- que mascararia o 401/403 que este laco existe
    # para medir. E o mesmo cuidado do corpo JSON do `termo/0/preco` acima.
    ("GET",  "/painel/api/cobranca/macros?competencia=2026-12",
     "financeiro", None, False),

    # 🆕 09/12 (E6/E7) -- Regras de Cobranca (COB_2.1) e Gastos (FIN_3.1), telas
    # do MoviZap pela ponte. Aqui so as LEITURAS (`escreve=False`): as escritas
    # ficam provadas no `teste_cobranca_regras_gastos_0912.py`, em banco
    # temporario. 🚨 So passam aqui depois do restart do `fpsl-weso`.
    ("GET",  "/painel/api/cobranca/regras",          "financeiro", None, False),
    ("GET",  "/painel/api/gastos",                   "financeiro", None, False),
    ("GET",  "/painel/api/gastos/categorias",        "financeiro", None, False),

    # 🆕 09/12 -- Estoque (EST_1.x, telas no MoviZap). `estoque` NAO esta no
    # registro do FPSL (nao e concedivel aqui), logo nao entra no laco [7].
    # Leituras so; as escritas ficam no `teste_estoque_0912.py`. 🚨 So
    # passam aqui depois do restart do `fpsl-weso`.
    ("GET",  "/painel/api/estoque/resumo",           "estoque", None, False),
    ("GET",  "/painel/api/estoque/compras",          "estoque", None, False),

    # 🆕 03/12 -- O MODULO CADASTROS (CAD_2.1 a CAD_2.4). A permissao
    # `cadastros` nasce com estas telas, logo ela entra no laco [7] HOJE, e
    # nao amanha: foi a falta disto que deixou o laco vermelho de 23/10 a
    # 28/10 (`contratos`) e de 02/12 a 03/12 (`receita`/`cobranca`).
    ("GET",  "/painel/api/cadastros/resumo",    "cadastros", None, False),
    ("GET",  "/painel/api/cadastros/empresas",  "cadastros", None, False),
    ("GET",  "/painel/api/cadastros/parceiros", "cadastros", None, False),
    ("GET",  "/painel/api/cadastros/interno",   "cadastros", None, False),
    # ⚠️ `GET /empresas/{cnpj}` FICA DE FORA e o motivo se escreve: ela
    # responde 404 para documento que nao existe, e 404 autorizado nao prova
    # tranca nenhuma -- mascararia o 401/403 que este laco mede. A tranca dela
    # e a mesma do router, herdada; quem a prende e `teste_cadastros`.
    # 🚨 ESCREVE=True nas quatro abaixo: as duas primeiras gravam ficha, a
    # terceira varre o banco inteiro e a quarta FALA COM O HARMONIT (leitura,
    # mas 9 paginas de GET na API de outra empresa dentro de um teste). Aqui
    # so a tranca.
    ("POST", "/painel/api/cadastros/empresas",  "cadastros",
     {"cnpj": "00000000000000", "razao": "zz tranca"}, True),
    ("POST", "/painel/api/cadastros/parceiros", "cadastros",
     {"razao": "zz tranca"}, True),
    ("POST", "/painel/api/cadastros/empresas/semear",   "cadastros", None, True),
    ("POST", "/painel/api/cadastros/espelho/atualizar", "cadastros", None, True),
    # 🆕 A escrita de volta no Harmonit (E1, 03/12). 🚨 LER O INTERRUPTOR E DE
    # QUEM TEM `cadastros`; MUDA-LO EXIGE `config` -- a mesma regua do
    # interruptor do espelho do faturado e da auditoria da CTR, e por isso a
    # linha do PUT declara `config` e nao `cadastros`.
    ("GET",  "/painel/api/cadastros/interruptor", "cadastros", None, False),
    ("GET",  "/painel/api/cadastros/empresas/00000000000000/envios",
     "cadastros", None, False),
    ("PUT",  "/painel/api/cadastros/interruptor", "config", {"ligada": False}, True),
    # 🚨 ESCREVE=True, e e a escrita mais seria do painel: ela fala com o ERP
    # de outra empresa. Chamar autorizado aqui mandaria um cliente de teste
    # para a base deles. Aqui so a tranca; o resto e `teste_cadastros`.
    ("POST", "/painel/api/cadastros/empresas/00000000000000/enviar",
     "cadastros", None, True),
    # 🆕 08/12. 🚨 A `conferir` SUBIU DE MANHÃ SEM LINHA AQUI -- a armadilha da
    # tabela escrita à mão. Ela LÊ, mas fala com o Harmonit ao vivo: por isso
    # `True` (só a tranca), como o espelho acima. A dos acessos fala com o
    # MoviZap pelo mesmo motivo. A ficha interna lê e grava só no FPSL.
    ("GET",  "/painel/api/cadastros/empresas/conferir/11444777000161",
     "cadastros", None, True),
    ("GET",  "/painel/api/cadastros/interno/ficha?email=zz.tranca@x.test",
     "cadastros", None, False),
    ("POST", "/painel/api/cadastros/interno/ficha", "cadastros",
     {"email": "zz.tranca@x.test"}, True),
    ("GET",  "/painel/api/cadastros/interno/acessos/1", "cadastros", None, True),
    # 🆕 As 3 telas de leitura do modulo Contratos (CTR_2.x, 03/12). Todas
    # pedem `contratos`, que ja estava na dependencia do router -- por isso
    # nenhuma permissao nasceu nem morreu com elas.
    ("GET", "/painel/api/contratos/visao/resumo", "contratos", None, False),
    ("GET", "/painel/api/contratos/visao/movimentacao", "contratos", None, False),
    ("GET", "/painel/api/contratos/visao/auditoria-por-cliente",
     "contratos", None, False),
    # 🆕 08/12 -- o EXTRATO da aba Operacoes (Movimentacao do padrao novo), so
    # leitura. Herda `contratos` do router: nenhuma permissao nasceu ou morreu.
    ("GET", "/painel/api/contratos/visao/extrato-operacoes", "contratos", None, False),
    # 🆕 P8, a conferencia CAR x planilha (03/12). Permissao `financeiro`, que
    # ja estava na dependencia do `car_router` -- nenhuma permissao nasceu nem
    # morreu com estas duas.
    ("GET", "/painel/api/car/conferencia/competencias", "financeiro", None, False),
    ("GET", "/painel/api/car/conferencia/2026-11", "financeiro", None, False),
    # 🆕 10/12 (entrega de C, mockups aprovados): as rotas novas do Financeiro
    # herdam `financeiro` do router de cada módulo; a do histórico de operação
    # pede `operacoes`; os cartões dos resumos, `financeiro` e `contratos`.
    # Nenhuma permissão nasceu nem morreu. Escritas: SÓ a tranca.
    ("GET",  "/painel/api/car/cliente-1012/0", "financeiro", None, False),
    ("POST", "/painel/api/car/cliente-1012/0/cobrar", "financeiro", None, True),
    ("GET",  "/painel/api/car/cliente-1012/0/cobrar/historico", "financeiro", None, False),
    ("GET",  "/painel/api/car/cliente-1012/0/termos", "financeiro", None, False),
    ("GET",  "/painel/api/car/cliente-1012/0/termos/0", "financeiro", None, False),
    ("GET",  "/painel/api/car/gerar-1012/cliente", "financeiro", None, False),
    ("POST", "/painel/api/car/gerar-1012/selecao", "financeiro", None, True),
    ("POST", "/painel/api/car/gerar-1012/lancamento", "financeiro", None, True),
    ("POST", "/painel/api/car/gerar-1012/lancamento/0/anular", "financeiro", None, True),
    ("GET",  "/painel/api/car/entrar-cobranca-1012/lista", "financeiro", None, False),
    ("POST", "/painel/api/car/entrar-cobranca-1012/conferir", "financeiro", None, True),
    ("POST", "/painel/api/car/entrar-cobranca-1012/entrar", "financeiro", None, True),
    ("POST", "/painel/api/car/entrar-cobranca-1012/desfazer", "financeiro", None, True),
    ("GET",  "/painel/api/contratos/operacoes-termo-1012", "operacoes", None, False),
    ("GET",  "/painel/api/contratos/visao/cartoes", "contratos", None, False),
    ("GET",  "/painel/api/receita/cartoes", "financeiro", None, False),
]


async def chamar(c, metodo, rota, corpo, headers):
    if metodo == "GET":
        return await c.get(rota, headers=headers)
    if metodo == "PUT":
        return await c.put(rota, json=corpo or {}, headers=headers)
    return await c.post(rota, json=corpo or {}, headers=headers)


async def main():
    admin = await storage.buscar_usuario_painel("admin")
    h_owner = {"Authorization": "Bearer " + criar_token(admin["login"])}

    # Usuário de teste SEM aba nenhuma: é o que prova o 403. Um usuário com
    # todas as abas provaria só que o token funciona.
    # ⚠️ Criado pela ROTA, não por SQL: assim a criação de usuário também fica
    # exercitada, e a senha passa pelo mesmo hash da produção.
    limpar_usuario()
    async with httpx.AsyncClient(base_url=BASE, timeout=20) as c0:
        r = await c0.post("/painel/api/usuarios", headers=h_owner,
                          json={"login": LOGIN_TESTE, "senha": SENHA, "abas": []})
        if r.status_code != 200:
            print(f"  nao consegui criar o usuario de teste: {r.status_code} {r.text[:120]}")
            sys.exit(1)
    magro = await storage.buscar_usuario_painel(LOGIN_TESTE)
    h_magro = {"Authorization": "Bearer " + criar_token(magro["login"])}

    try:
        async with httpx.AsyncClient(base_url=BASE, timeout=60) as c:
            print("\n[1] sem token nenhum -> 401 em TODA rota protegida")
            for metodo, rota, _aba, corpo, _esc in ROTAS:
                r = await chamar(c, metodo, rota, corpo, {})
                checar(f"401 {metodo} {rota.split('?')[0]}", 401, r.status_code)

            print("\n[2] token sem a aba -> 403")
            for metodo, rota, _aba, corpo, _esc in ROTAS:
                r = await chamar(c, metodo, rota, corpo, h_magro)
                checar(f"403 {metodo} {rota.split('?')[0]}", 403, r.status_code)

            print("\n[3] token do owner passa da tranca (só rotas de leitura)")
            for metodo, rota, _aba, corpo, escreve in ROTAS:
                if escreve:
                    continue
                r = await chamar(c, metodo, rota, corpo, h_owner)
                checar(f"owner entra em {metodo} {rota.split('?')[0]}", True,
                       r.status_code not in (401, 403))

            print("\n[4] formato do que as rotas de leitura devolvem")
            r = await c.get("/painel/api/perfis", headers=h_owner)
            perfis = r.json()
            checar("perfis: 9 no total", 9, len(perfis))
            checar("perfis: manutenção marcada como sem termo", True,
                   perfis["manutencao_troca"]["sem_termo"])
            r = await c.get("/painel/api/problemas", headers=h_owner)
            checar("problemas: MANUTENÇÃO está na lista", True,
                   any(p["descricao"] == "MANUTENÇÃO"
                       for p in r.json().get("problemas", [])))
            r = await c.get("/painel/api/os-scan/checkpoint", headers=h_owner)
            checar("checkpoint devolve dict", True, isinstance(r.json(), dict))
            # o toggle `oficina/config/ativo` saiu em 17/08 com o fluxo de oficina

            print("\n[5] login")
            r = await c.post("/painel/api/login",
                             json={"login": LOGIN_TESTE, "senha": "senha_errada"})
            checar("senha errada não entra", True, r.status_code >= 400)
            checar("e não diz se o login existe", False,
                   "existe" in r.text.lower() or "não encontrado" in r.text.lower())
            r = await c.post("/painel/api/login",
                             json={"login": LOGIN_TESTE, "senha": SENHA})
            checar("senha certa entra", 200, r.status_code)
            # ⚠️ O campo chama `access_token`, não `token` -- quem escrever
            # cliente novo contra esta rota precisa saber disso.
            checar("e devolve access_token", True, bool(r.json().get("access_token")))
            # 🚨 CAIXA NÃO IMPORTA. Em 07/08 o dono ficou de fora com a senha
            # certa porque a busca era `WHERE login = ?`, sensível a maiúscula.
            r = await c.post("/painel/api/login",
                             json={"login": LOGIN_TESTE.upper(),
                                   "senha": SENHA})
            checar("login em CAIXA ALTA entra igual", 200, r.status_code)

            print("\n[6] /me reflete as abas do usuário")
            r = await c.get("/painel/api/me", headers=h_magro)
            checar("me responde 200 para usuário magro", 200, r.status_code)
            checar("usuário sem aba enxerga zero abas", 0, len(r.json().get("abas") or []))
            checar("e não é owner", False, r.json().get("owner") is True)
            r = await c.get("/painel/api/me", headers=h_owner)
            # ⚠️ NÃO SE COMPARA MAIS COM `len(ABAS)`. Desde 17/08 o menu devolve
            # TELAS (códigos) e `ABAS` são PERMISSÕES -- são unidades diferentes,
            # e uma permissão pode ter mais de uma tela. Comparar as duas passou
            # a ser comparar laranja com maçã.
            from fpsl_weso.painel import telas as _telas
            _no_menu = [t for t in _telas.ativas()
                        if not t.get("no_menu") and t["permissao"] is not None]
            checar("owner enxerga todas as telas do menu", len(_no_menu),
                   len(r.json().get("abas") or []))

            print("\n[7] toda aba concedível é exigida por alguma rota")
            # 🚨 ABA QUE NINGUÉM EXIGE É PERMISSÃO QUE NÃO PROTEGE NADA.
            #
            # ⚠️ HOUVE UMA ÓRFÃ ATÉ 14/08: a aba "placas", que aparecia no
            # catálogo e na barra lateral mas que rota nenhuma exigia -- o
            # placas_router sempre pediu "gerar_os". Quem recebia só "Placas"
            # via a aba e não conseguia usar; quem tinha "Gerar OS" criava
            # placa na WESO sem ter recebido "Placas". Foi REMOVIDA a pedido do
            # usuário: "não tem motivo para existir, nunca pedi ela". Em 14/08, com nova
            # autorização, a TELA e o `placas_router` também foram apagados --
            # por isso não há mais rota de `placas` nesta lista.
            #
            # O conjunto abaixo ficou vazio de propósito: se voltar a ter
            # alguma coisa, é porque nasceu permissão que não protege nada.
            exigidas = {aba for _m, _r, aba, _c, _e in ROTAS}
            concediveis = {a["id"] for a in ABAS if not a.get("somente_owner")}
            checar("nenhuma aba concedível ficou sem rota que a exija",
                   set(), concediveis - exigidas)
    finally:
        limpar_usuario()
        # 🚨 A prova de que apagou é RELER, não o retorno do DELETE.
        sobrou = await storage.buscar_usuario_painel(LOGIN_TESTE)
        checar("usuário de teste foi removido", None, sobrou)


asyncio.run(main())

print()
print("=" * 52)
print(f"{ok} verificações OK, {len(falhas)} falha(s)")
if falhas:
    for f in falhas:
        print("  FALHOU:", f)
    sys.exit(1)
