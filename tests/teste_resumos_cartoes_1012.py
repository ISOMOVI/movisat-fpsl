"""Os cartões dos Resumos (Financeiro e Contratual) e o "novos" do Cadastro.
10/12/2026. Banco TEMPORÁRIO (nada toca o fpsl.db de produção).

🔵 Dele, 10/12: *"Do financeiro deve ter o faturado mês anterior | Entradas (as
OS dos termos que geraram acréscimos fixos ou variáveis) e saídas (mesmo
conceito - somente OS de termos) | Expectativa do próximo mês | // Contratual
mesmos dados mas ao invés de valores, quantidades totais nos cards por item de
OS // Cadastro deve medir novos cadastros inseridos"*.

OS CASOS (escritos ANTES do código):
1. faturado = a planilha EXECUTADA da competência anterior, sem as CANCELADAS.
2. entradas e saídas = operações de TERMO da competência anterior, por tipo, com
   as placas; manutenção e ressarcimento SEM termo ficam fora; o VALOR é None
   (a operação não grava valor -- não se inventa).
3. expectativa = fixo das placas COBRÁVEIS + variável da fila; competência = a
   corrente.
4. as duas rotas respondem por HTTP sob a permissão de cada módulo (403 sem).
5. Cadastro: "novos" conta só o que entrou depois da carga (`NOVOS_DESDE`).

Roda na VPS:  venv/bin/python tests/teste_resumos_cartoes_1012.py
"""
import pathlib
import sqlite3
import sys
import tempfile
from datetime import date

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="resumos_cartoes_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage                                        # noqa: E402

storage.DB_PATH = pathlib.Path(DB)

from fpsl_weso.painel import carteira_tabelas as ct                  # noqa: E402
from fpsl_weso.painel import contratos_tabelas, car_tabelas          # noqa: E402
from fpsl_weso.painel import cadastro_tabelas                        # noqa: E402
from fpsl_weso.painel import operacoes_registro, operacoes_espera    # noqa: E402

ok, falhas = 0, []
AGORA = "2026-12-10T10:00:00Z"
CNPJ = "12345678000199"


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


def semear():
    operacoes_registro._criar()
    operacoes_espera._criar()
    with sqlite3.connect(DB) as conn:
        for m in (contratos_tabelas, car_tabelas, ct, cadastro_tabelas):
            m.criar(conn)
            m.migrar(conn)
        conn.execute("CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT)")
        # carteira: 2 placas cobráveis (100 + 50), 1 calada
        for placa, valor, sit in (("AAA1A11", "100,00", "COBRAVEL"),
                                  ("BBB2B22", "50,00", "COBRAVEL"),
                                  ("CCC3C33", "70,00", "CALADA")):
            conn.execute("""INSERT INTO carteira_placa
                (cnpj, numero, placa_chave, placa_texto, placa_tipo, item, valor_vigente,
                 vigente_desde, parcela_fim, reservado, reservado_motivo, situacao,
                 fonte, por, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (CNPJ, "ZZ-1", placa, placa, ct.PLACA_BR, "1", valor, "2026-01", 12, 0,
                 None, sit, ct.PLANILHA, "teste", AGORA))
        # planilha: 11/2026 executado (2 linhas + 1 CANCELADA), 12/2026 futura
        for placa, comp, futura, valor, sit in (
                ("AAA1A11", "2026-11", 0, "100,00", None),
                ("BBB2B22", "2026-11", 0, "50,00", None),
                ("CCC3C33", "2026-11", 0, "0", "CANCELADA em 27/10"),
                ("AAA1A11", "2026-12", 1, "150,00", None)):
            conn.execute("""INSERT INTO carteira_executado
                (cnpj, numero, placa_chave, placa_texto, item, competencia, parcela,
                 vencimento, valor, situacao_planilha, futura, importado_em, por)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (CNPJ, "ZZ-1", placa, placa, "1", comp, "9", None, valor, sit,
                 futura, AGORA, "teste"))
        # operações de 11/2026: 2 aditivos (3 placas), 1 rescisão (2 placas),
        # 1 manutenção (fora), 1 ressarcimento SEM termo (fora); e 1 aditivo de 12
        for lote, perfil, criado, placas in (("L1", "aditivo", "2026-11-05T10:00", 2),
                                             ("L2", "aditivo", "2026-11-20T10:00", 1),
                                             ("L3", "rescisao", "2026-11-21T10:00", 2),
                                             ("L4", "manutencao_local", "2026-11-22T10:00", 1),
                                             ("L5", "ressarcimento_sem_termo", "2026-11-23T10:00", 1),
                                             ("L6", "aditivo", "2026-12-02T10:00", 4)):
            conn.execute("INSERT INTO operacoes_lote (lote, criado_em, usuario, perfil) "
                         "VALUES (?,?,?,?)", (lote, criado, "teste", perfil))
            # cada placa passa em DOIS sistemas (Harmonit e WESO): conta UMA vez
            for i in range(placas):
                for sistema in ("harmonit", "weso"):
                    conn.execute("INSERT INTO operacoes_passo (lote, criado_em, etapa, sistema, "
                                 "acao, placa_digitada, placa_gravada) VALUES (?,?,?,?,?,?,?)",
                                 (lote, criado, 1, sistema, "criar", f"P{lote}{i}", f"P{lote}{i}"))
            # a fila de espera NÃO é a fonte das placas: uma linha aqui não soma
            conn.execute("INSERT INTO operacoes_espera (lote, perfil, caso, placa, estado, "
                         "criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?)",
                         (lote, perfil, "x", "ESPERA1", "pendente", criado, criado))
        # cadastro: 2 da carga (09/12) e 1 que entrou depois (10/12)
        for cnpj, criado, fonte in (("11111111000111", "2026-12-09T05:20:00", "harmonit"),
                                    ("22222222000122", "2026-12-09T17:20:00", "contrato"),
                                    ("33333333000133", "2026-12-10T09:00:00", "manual")):
            conn.execute("INSERT INTO cadastro_empresa (cnpj, razao, fonte, ativo, criado_em, atualizado_em) "
                         "VALUES (?,?,?,1,?,?)", (cnpj, "zz " + cnpj, fonte, criado, criado))


semear()

from fpsl_weso.painel import receita_leitura, cadastro_leitura       # noqa: E402

print("\n[1-3] receita_leitura.cartoes, com hoje = 10/12/2026")
with sqlite3.connect(DB) as conn:
    c = receita_leitura.cartoes(conn, hoje=date(2026, 12, 10))
checar("anterior = 11/2026", "2026-11", c["anterior"])
checar("faturado: soma da planilha executada, sem CANCELADA", "150,00", c["faturado"]["total"])
checar("faturado: 2 linhas", 2, c["faturado"]["linhas"])
checar("entradas: 2 termos (os 2 aditivos de 11)", 2, c["entradas"]["termos"])
checar("entradas: 3 placas", 3, c["entradas"]["placas"])
checar("entradas: valor None (a operação não grava valor)", None, c["entradas"]["valor"])
checar("saídas: 1 termo (rescisão)", 1, c["saidas"]["termos"])
checar("saídas: 2 placas", 2, c["saidas"]["placas"])
checar("manutenção e ressarcimento sem termo ficam FORA",
       [], [t for t in c["entradas"]["por_tipo"] + c["saidas"]["por_tipo"]
            if t["tipo"] in ("manutencao_local", "ressarcimento_sem_termo")])
checar("cada tipo leva o nome do contrato", "Rescisão", c["saidas"]["por_tipo"][0]["rotulo"])
checar("expectativa na competência corrente", "2026-12", c["expectativa"]["competencia"])
checar("expectativa: fixo = as 2 cobráveis (100 + 50)", "150,00", c["expectativa"]["fixo"])
checar("expectativa: 2 placas cobráveis", 2, c["expectativa"]["placas"])

print("\n[5] cadastro: novos só depois da carga")
with sqlite3.connect(DB) as conn:
    r = cadastro_leitura.resumo(conn)
checar("novos conta só a ficha de 10/12", 1, r["novos"]["quantos"])
checar("e diz desde quando", cadastro_leitura.NOVOS_DESDE, r["novos"]["desde"] if r["novos"]["desde"] >= cadastro_leitura.NOVOS_DESDE else None)

print("\n[4] as rotas por HTTP, cada uma sob a permissão do seu módulo")
from fastapi.testclient import TestClient                            # noqa: E402
import main as app_main                                              # noqa: E402
from fpsl_weso.painel import auth as _auth                           # noqa: E402

cliente = TestClient(app_main.app)


def como(abas):
    app_main.app.dependency_overrides[_auth.get_usuario_painel] = lambda: {
        "id": 1, "email": "zz-teste@exemplo.invalid", "owner": False, "abas": list(abas)}


como(["financeiro"])
r = cliente.get("/painel/api/receita/cartoes")
checar("financeiro: /receita/cartoes 200", 200, r.status_code)
checar("financeiro: traz o faturado", True, "faturado" in r.json())
checar("financeiro NÃO abre o do Contratual", 403, cliente.get("/painel/api/contratos/visao/cartoes").status_code)
como(["contratos"])
r = cliente.get("/painel/api/contratos/visao/cartoes")
checar("contratos: /contratos/visao/cartoes 200", 200, r.status_code)
checar("contratos: traz as entradas", True, "entradas" in r.json())
checar("contratos NÃO abre o do Financeiro", 403, cliente.get("/painel/api/receita/cartoes").status_code)
app_main.app.dependency_overrides.clear()

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
