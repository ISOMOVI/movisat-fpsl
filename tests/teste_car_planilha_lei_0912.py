"""A PLANILHA É A LEI na pré-fatura (09/12/2026, noite). Pergunta 1 de 09/12.

🚨 O código contrariava a D24/D25 dele ("reservado não impede cobrar"): a
pré-fatura só percorria as placas ATIVAS do contrato, e a linha da planilha
cuja placa o contrato não sustenta ficava fora da cobrança (📏 535 linhas,
R$ 47.008,39/mês, 128 clientes em 09/12). Agora entra, marcada `so_na_planilha`
com o motivo, e o resumo vai para o bloco de conferência da tela.

🚨 Escrito ANTES do código (M17.1). Base sqlite TEMPORÁRIA, nada de produção.
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.painel import car_prefatura as pref     # noqa: E402
from fpsl_weso.painel import contratos_tabelas as ct   # noqa: E402

CNPJ = "11111111111111"
SEM_TERMO = "22222222222222"
NUM = "2058"
COMP = "2026-11"
PLACA = "ABC1D23"


def _base():
    db = pathlib.Path(tempfile.mkdtemp()) / "lei.db"
    conn = sqlite3.connect(db)
    ct.criar(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS carteira_placa (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT, numero TEXT,
        placa_chave TEXT, placa_texto TEXT, placa_tipo TEXT, item TEXT,
        valor_vigente TEXT, valor_motivo TEXT, vigente_desde TEXT,
        parcela_fim TEXT, reservado INTEGER, reservado_motivo TEXT,
        situacao TEXT, fonte TEXT, por TEXT, criado_em TEXT, encerra_em TEXT,
        pareada_placa TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS car_faturado (
        id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, estado TEXT,
        competencia TEXT, vencimento TEXT, pagamento TEXT, valor TEXT,
        valor_final TEXT, contato_id TEXT, contato TEXT, cnpj TEXT,
        termo_numero TEXT, termo_id INTEGER, numero_os TEXT, numero_venda TEXT,
        parcela TEXT, centro_custo TEXT, categoria TEXT, conta_corrente TEXT,
        nosso_numero TEXT, descricao TEXT, lido_em TEXT, venc_ano_mes TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS car_evento (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT, termo_id INTEGER,
        placa_chave TEXT, acao TEXT, valor_mensal TEXT, competencia TEXT,
        motivo TEXT, documento TEXT, fonte TEXT, por TEXT, criado_em TEXT,
        corrige_evento_id INTEGER)""")
    for doc, nome in ((CNPJ, "CLIENTE COM CONTRATO"), (SEM_TERMO, "SO NA PLANILHA")):
        conn.execute("INSERT INTO contrato_cliente (cnpj, nome, nome_fonte, atualizado_em) "
                     "VALUES (?,?,'teste','2026-12-09')", (doc, nome))
    conn.execute("""INSERT INTO contrato_termo (id, cnpj, numero, empresa, tipo, assinado,
                    assinado_em, origem, enviado_em)
                    VALUES (1,?,?,'MOVISAT','CONTRATO',1,'2026-01-01','teste','2026-12-09')""",
                 (CNPJ, NUM))
    conn.execute("""INSERT INTO contrato_evento (termo_id, placa_chave, placa_texto, acao,
                    fonte, criado_em) VALUES (1,?,?,'ENTRA','assinado','2026-12-09')""",
                 (PLACA, PLACA))
    conn.execute("""INSERT INTO contrato_placa (cnpj, placa_chave, placa_texto, situacao,
                    base, termo_vigente, desde, calculado_em)
                    VALUES (?,?,?,'ATIVA','teste',?,'2026-01-01','2026-12-09')""",
                 (CNPJ, PLACA, PLACA, NUM))

    def cart(doc, chave, texto, valor, reservado=0, motivo=None, situacao="COBRAVEL",
             numero=NUM, encerra=None):
        conn.execute("""INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto,
                        item, valor_vigente, reservado, reservado_motivo, situacao, fonte,
                        criado_em, encerra_em)
                        VALUES (?,?,?,?,'1',?,?,?,?,'planilha','2026-12-09',?)""",
                     (doc, numero, chave, texto, valor, reservado, motivo, situacao, encerra))
    cart(CNPJ, PLACA, PLACA, "100,00")                                  # pela placa do contrato
    cart(CNPJ, "", "(em branco)", "50,00", 1, "sem_placa")              # sem placa
    cart(CNPJ, "XYZ9K87", "XYZ9K87", "30,50", 1, "nao_existe_na_ctr")   # placa fora do contrato
    cart(CNPJ, "QQQ1A11", "QQQ1A11", "999,00", situacao="ENCERRADA")    # encerrada: nunca
    cart(CNPJ, "OLD1A11", "OLD1A11", "77,00", 1, "rescindida", encerra="2026-10-31")  # já acabou
    cart(SEM_TERMO, "", "Cod: 12-34", "20,00", 1, "chassi", numero="900")
    conn.commit()
    return conn


def _linhas(p):
    return [l for c in p["clientes"] for ct_ in c["contratos"] for l in ct_["linhas"]]


def test_toda_linha_cobravel_da_planilha_entra_uma_vez():
    p = pref.montar(_base(), COMP)
    valores = sorted(l["valor"] for l in _linhas(p) if l["valor"])
    assert valores == sorted(["100,00", "50,00", "30,50", "20,00"])
    assert p["totais"]["total"] == "200,50"
    # a placa do contrato não é cobrada duas vezes
    assert sum(1 for l in _linhas(p) if l["placa_chave"] == PLACA) == 1


def test_o_bloco_de_conferencia_e_o_motivo():
    p = pref.montar(_base(), COMP)
    so = [l for l in _linhas(p) if l.get("so_na_planilha")]
    assert len(so) == 3
    assert all("conferir" in l["motivo"] for l in so)
    assert p["so_na_planilha"]["linhas"] == 3
    assert p["so_na_planilha"]["clientes"] == 2
    assert p["so_na_planilha"]["valor"] == "100,50"
    assert sum(p["so_na_planilha"]["por_motivo"].values()) == 3


def test_cliente_sem_termo_aparece_pela_planilha():
    p = pref.montar(_base(), COMP)
    cli = next(c for c in p["clientes"] if c["cnpj"] == SEM_TERMO)
    assert cli["contratos"][0]["so_na_planilha"] is True
    assert cli["contratos"][0]["numero"] == "900"
    assert cli["contratos"][0]["linhas"][0]["placa"] == "Cod: 12-34"


def test_csv_traz_as_linhas_da_planilha():
    csv = pref.para_csv(pref.montar(_base(), COMP))
    assert "SO_NA_PLANILHA" in csv
    assert "(em branco)" in csv
