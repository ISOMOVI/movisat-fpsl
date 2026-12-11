"""O termo na mesma linha do Histórico de operação (C4, mockup 5 aprovado).
10/12/2026. Banco TEMPORÁRIO (nada toca o fpsl.db de produção).

🔵 Dele, 10/12: *"o caminho para pegar os dados de termo é pela OS e o
histórico delas que contém o termo detalhado na descrição, mas já é possível
propor na aba de histórico de operação o registro dos dados do termo na mesma
linha"*. Mockups aprovados no mesmo dia.

De onde vem cada coluna (medido em produção, 10/12):
- placas que ENTRAM / SAEM: as OS operacionais que a própria rodada criou
  (`operacoes_passo`, etapa 4), pelo rótulo gravado ("Instalação", "Retirada",
  "Rescisão", "Transfere para o contrato N") e pelo perfil;
- valor por placa e adicionais: os itens da OS FINANCEIRA do termo -- a mesma
  lista que a descrição dela traz ("FINANCEIRO — TERMO X | placas | itens: …")
  -- lidos do `os_historico.materiais_json` (87 de 88 financeiras estão lá).

OS CASOS (escritos ANTES do código):
1. contrato novo: as placas ENTRAM; "Adicional Mensal: Sinal 4G" vira adicional
   "Sinal 4G" com o valor unitário; adesão/instalação NÃO são adicionais (vão
   para "cobranças únicas"); "ENTREGA OS" e item de valor zero somem.
2. rescisão: as placas SAEM e o adicional é marcado como saindo.
3. substituição: a placa da "Instalação" entra e a da "Retirada" sai.
4. transferência com termo novo: a placa sai e entra, com o contrato de destino.
5. manutenção sem termo: nem entra nem sai; sem financeira -> valores None.
6. só "Mensalidade" sozinha é o valor por placa; "Mensalidade + Sinal 4G"
   (R$ 5,00 em produção: é o 4G, não o plano) e "Mensalidade Leitor RFID" são
   adicionais. Rodada com DUAS financeiras (2 em produção) soma as duas.
7. o cliente sai do CNPJ do lote (`contrato_cliente`); a operação, do rótulo
   do perfil; financeira que não está no `os_historico` -> valores None, nunca 0.
8. a rota responde sob a permissão `operacoes` (403 sem ela).

Roda na VPS:  venv/bin/python tests/teste_c4_operacoes_termo_1012.py
"""
import json
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="c4_operacoes_termo_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage                                        # noqa: E402

storage.DB_PATH = pathlib.Path(DB)

from fpsl_weso.painel import operacoes_registro                      # noqa: E402

ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


def item(descricao, qtd, valor, cobrar):
    return {"descricao": descricao, "quantidade": qtd, "valor": valor,
            "valorTotal": qtd * valor, "cobrar": cobrar, "comodato": False}


def semear():
    storage.init_db()
    operacoes_registro._criar()
    with sqlite3.connect(DB) as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(os_historico)")}
        for col, tipo in (("materiais_json", "TEXT"), ("os_id", "INTEGER"), ("termo", "TEXT")):
            if col not in cols:
                c.execute(f"ALTER TABLE os_historico ADD COLUMN {col} {tipo}")
        c.execute("CREATE TABLE IF NOT EXISTS contrato_cliente (cnpj TEXT PRIMARY KEY, nome TEXT NOT NULL,"
                  " nome_fonte TEXT NOT NULL, atualizado_em TEXT NOT NULL, atualizado_por TEXT)")
        c.execute("INSERT INTO contrato_cliente VALUES ('11222333000144','MOTO HELP LTDA','carga','x',NULL)")

        def lote(lote, quando, perfil, termo, doc=None):
            c.execute("INSERT INTO operacoes_lote (lote, criado_em, usuario, perfil, termo, documento, etapa)"
                      " VALUES (?,?,?,?,?,?,4)", (lote, quando, "Claudia", perfil, termo, doc))

        def os_(lote, placa, rotulo, id_ext):
            c.execute("INSERT INTO operacoes_passo (lote, criado_em, etapa, sistema, acao, placa_gravada,"
                      " descricao, id_externo) VALUES (?,?,4,'harmonit','criado',?,?,?)",
                      (lote, "2026-12-10T10:00:00Z", placa, rotulo, id_ext))

        def fin(lote, id_ext, numero, itens):
            os_(lote, "(financeira)", "Financeira", id_ext)
            if itens is not None:
                c.execute("INSERT INTO os_historico (numero_os, visto_em, atualizado_em, os_id, materiais_json)"
                          " VALUES (?,?,?,?,?)", (numero, "x", "x", id_ext, json.dumps(itens)))

        # 1. contrato novo
        lote("L1", "2026-12-10T10:00:00+00:00", "contrato_novo", "9001", "11222333000144")
        os_("L1", "AAA1A11", "Contrato novo ou teste de tecnologia", 101)
        os_("L1", "BBB2B22", "Contrato novo ou teste de tecnologia", 102)
        fin("L1", 103, 17001, [item("ADESÃO", 2, 100.0, True), item("INSTALAÇÃO", 2, 200.0, True),
                               item("Adicional Mensal: Sinal 4G", 2, 25.0, False),
                               item("CENTRAL 24 HORAS", 2, 0.0, False), item("ENTREGA OS", 1, 0.0, False)])
        # 2. rescisão
        lote("L2", "2026-12-10T11:00:00+00:00", "rescisao", "9002")
        os_("L2", "CCC3C33", "Rescisão", 201)
        fin("L2", 202, 17002, [item("CENTRAL 24 HORAS", 1, 10.0, False), item("AVISO PRÉVIO", 1, 79.9, True)])
        # 3. substituição
        lote("L3", "2026-12-10T12:00:00+00:00", "substituicao", "9003")
        os_("L3", "DDD4D44", "Retirada", 301)
        os_("L3", "EEE5E55", "Instalação", 302)
        # 4. transferência com termo novo
        lote("L4", "2026-12-10T13:00:00+00:00", "transferencia_termo_novo", "9004")
        os_("L4", "FFF6F66", "Transfere para o contrato 8973", 401)
        # 5. manutenção sem termo
        lote("L5", "2026-12-10T14:00:00+00:00", "manutencao_local", None)
        os_("L5", "GGG7G77", "Manutenção no local", 501)
        # 6. mensalidade
        lote("L6", "2026-12-10T15:00:00+00:00", "aditivo", "9006")
        os_("L6", "HHH8H88", "Aditivo ou teste upgrade", 601)
        fin("L6", 602, 17006, [item("Mensalidade", 1, 89.9, False),
                               item("Mensalidade + Sinal 4G ", 1, 5.0, False),
                               item("Mensalidade Leitor RFID", 1, 15.0, False)])
        # 6b. duas financeiras na mesma rodada (2 casos em produção): soma as duas
        fin("L6", 603, 17007, [item("Adicional Mensal: Bloqueio Veicular", 1, 20.0, False)])
        # 7. financeira que não está no os_historico
        lote("L7", "2026-12-10T16:00:00+00:00", "aditivo", "9007")
        os_("L7", "III9I99", "Aditivo ou teste upgrade", 701)
        fin("L7", 702, None, None)


semear()

print("\n[0] o módulo existe")
try:
    from fpsl_weso.painel import c4_operacoes_termo_1012 as c4       # noqa: E402
except ImportError as e:
    print(f"  FALHA o módulo não existe: {e}")
    sys.exit(1)

with sqlite3.connect(DB) as conn:
    linhas = {x["lote"]: x for x in c4.linhas(conn, 100)}

print("\n[1] contrato novo")
l1 = linhas["L1"]
checar("placas entram", ["AAA1A11", "BBB2B22"], [p["placa"] for p in l1["entram"]])
checar("nenhuma sai", [], l1["saem"])
checar("adicional Sinal 4G com valor unitário", [{"descricao": "Sinal 4G", "valor": 25.0, "quantidade": 2}],
       l1["adicionais"])
checar("adesão e instalação são cobranças únicas", ["ADESÃO", "INSTALAÇÃO"],
       [i["descricao"] for i in l1["cobrancas_unicas"]])
checar("sem item de mensalidade -> valor por placa None", None, l1["valor_por_placa"])
checar("operação pelo rótulo do perfil", "Contrato novo ou teste de tecnologia", l1["operacao"])
checar("cliente pelo CNPJ do lote", "MOTO HELP LTDA", l1["cliente"])
checar("número da OS financeira", 17001, l1["financeira_os"])
checar("sentido entra", "entra", l1["sentido"])

print("\n[2] rescisão")
l2 = linhas["L2"]
checar("placa sai", ["CCC3C33"], [p["placa"] for p in l2["saem"]])
checar("nenhuma entra", [], l2["entram"])
checar("Central 24h é adicional que sai", [{"descricao": "Central 24 horas", "valor": 10.0, "quantidade": 1}],
       l2["adicionais"])
checar("sentido sai", "sai", l2["sentido"])

print("\n[3] substituição")
l3 = linhas["L3"]
checar("instalação entra", ["EEE5E55"], [p["placa"] for p in l3["entram"]])
checar("retirada sai", ["DDD4D44"], [p["placa"] for p in l3["saem"]])
checar("sem financeira -> adicionais None", None, l3["adicionais"])

print("\n[4] transferência com termo novo")
l4 = linhas["L4"]
checar("entra no contrato de destino", [{"placa": "FFF6F66", "contrato": "8973"}], l4["entram"])
checar("sai do titular anterior", ["FFF6F66"], [p["placa"] for p in l4["saem"]])

print("\n[5] manutenção sem termo")
l5 = linhas["L5"]
checar("nem entra", [], l5["entram"])
checar("nem sai", [], l5["saem"])
checar("sem termo", None, l5["termo"])
checar("valor por placa None", None, l5["valor_por_placa"])

print("\n[6] mensalidade")
l6 = linhas["L6"]
checar("só 'Mensalidade' sozinha é o valor por placa", 89.9, l6["valor_por_placa"])
checar("'Mensalidade + X' e 'Mensalidade X' são adicionais, e a 2ª financeira soma",
       ["Sinal 4G", "Leitor RFID", "Bloqueio Veicular"], [i["descricao"] for i in l6["adicionais"]])

print("\n[7] financeira fora do os_historico")
l7 = linhas["L7"]
checar("adicionais None, não lista vazia", None, l7["adicionais"])
checar("valor None, não zero", None, l7["valor_por_placa"])
checar("cliente sem CNPJ -> None", None, l7["cliente"])
checar("ordem: o mais recente primeiro", "L7", c4.linhas(sqlite3.connect(DB), 1)[0]["lote"])

print("\n[8] a rota por HTTP, sob a permissão `operacoes`")
from fastapi.testclient import TestClient                            # noqa: E402
import main as app_main                                              # noqa: E402
from fpsl_weso.painel import auth as _auth                           # noqa: E402

cliente = TestClient(app_main.app)


def como(abas):
    app_main.app.dependency_overrides[_auth.get_usuario_painel] = lambda: {
        "id": 1, "email": "zz-teste@exemplo.invalid", "owner": False, "abas": list(abas)}


URL = "/painel/api/contratos/operacoes-termo-1012"
como(["operacoes"])
r = cliente.get(URL)
checar("operacoes: 200", 200, r.status_code)
checar("operacoes: traz as linhas", 7, len(r.json().get("linhas", [])) if r.status_code == 200 else None)
como(["financeiro"])
checar("sem operacoes: 403", 403, cliente.get(URL).status_code)
app_main.app.dependency_overrides.clear()

print(f"\n{ok} ok, {len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
