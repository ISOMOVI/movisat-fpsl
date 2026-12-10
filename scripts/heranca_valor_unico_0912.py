"""Herança do VALOR ÚNICO do cliente na planilha (09/12, pendência 14).

🔵 Dele, 09/12: *"Herdar"* -- placa ATIVA no contrato, sem NENHUMA linha na
planilha, de cliente cujas linhas COBRÁVEIS da planilha têm UM só valor, entra
no inventário com esse valor.

🚨 Regras medidas antes:
- só `COBRAVEL` define o valor do cliente (o CAR só cobra essas; D30);
- placa que já aparece na planilha em QUALQUER situação (CALADA, ENCERRADA)
  NÃO herda: religaria cobrança que a planilha encerrou;
- `numero` e `item`: os do cliente quando únicos; senão o número do termo
  vigente da placa e item vazio;
- grava `carteira_placa` (COBRAVEL, fonte `planilha_valor_unico`) + ficha ENTRA.

Uso:  --listar  |  --gravar-um  |  --gravar
"""
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone

sys.path.insert(0, "/home/claude/fpsl_weso")
from fpsl_weso import storage  # noqa: E402

FONTE = "planilha_valor_unico"
POR = "claude:heranca_0912"
MOTIVO = "valor único do cliente na planilha (herança aprovada por ele em 09/12)"
COMP = "2026-12"


def plano(c):
    cobr = defaultdict(set)
    nums = defaultdict(set)
    itens = defaultdict(set)
    na_planilha = defaultdict(set)
    for cnpj, numero, pk, item, v, sit in c.execute(
            "SELECT cnpj, numero, placa_chave, item, valor_vigente, situacao FROM carteira_placa"):
        na_planilha[cnpj].add(pk)
        if sit == "COBRAVEL" and v is not None and v.strip():
            cobr[cnpj].add(v.strip())
            nums[cnpj].add(numero)
            itens[cnpj].add(item)
    termo_num = dict(c.execute("SELECT id, numero FROM contrato_termo"))
    acoes = []
    for cnpj, pk, texto, termo in c.execute(
            "SELECT cnpj, placa_chave, placa_texto, termo_vigente FROM contrato_placa "
            "WHERE situacao IN ('ATIVA','EM_AVISO_PREVIO') ORDER BY cnpj, placa_chave"):
        if cnpj not in cobr or len(cobr[cnpj]) != 1 or pk in na_planilha[cnpj] or not pk:
            continue
        numero = next(iter(nums[cnpj])) if len(nums[cnpj]) == 1 else str(termo_num.get(termo) or "")
        item = next(iter(itens[cnpj])) if len(itens[cnpj]) == 1 else ""
        if not numero:
            continue
        acoes.append({"cnpj": cnpj, "numero": numero, "placa_chave": pk,
                      "placa_texto": texto or pk, "item": item,
                      "valor": next(iter(cobr[cnpj]))})
    return acoes


def gravar(c, acoes):
    agora = datetime.now(timezone.utc).isoformat()
    n = 0
    for a in acoes:
        cur = c.execute(
            "INSERT OR IGNORE INTO carteira_placa (cnpj, numero, placa_chave, placa_texto, placa_tipo, "
            "item, valor_vigente, valor_motivo, vigente_desde, reservado, situacao, fonte, por, criado_em) "
            "VALUES (?,?,?,?,?,?,?,?,?,0,'COBRAVEL',?,?,?)",
            (a["cnpj"], a["numero"], a["placa_chave"], a["placa_texto"], "herdada", a["item"],
             a["valor"], MOTIVO, COMP, FONTE, POR, agora))
        if cur.rowcount:
            c.execute(
                "INSERT INTO carteira_ficha (cnpj, numero, placa_chave, item, acao, valor_de, valor_para, "
                "competencia, fonte, motivo, por, criado_em) VALUES (?,?,?,?,'ENTRA',NULL,?,?,?,?,?,?)",
                (a["cnpj"], a["numero"], a["placa_chave"], a["item"], a["valor"], COMP, FONTE, MOTIVO,
                 POR, agora))
            n += 1
    return n


def main():
    modo = sys.argv[1] if len(sys.argv) > 1 else "--listar"
    c = sqlite3.connect(str(storage.DB_PATH))
    acoes = plano(c)
    print("a herdar:", len(acoes), "placas em", len({a["cnpj"] for a in acoes}), "clientes")
    if modo == "--listar":
        for a in acoes[:5]:
            print("  ", a)
        return
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='carteira_placa_copia_0912'").fetchone():
        c.execute("CREATE TABLE carteira_placa_copia_0912 AS SELECT * FROM carteira_placa")
        c.execute("CREATE TABLE carteira_ficha_copia_0912 AS SELECT * FROM carteira_ficha")
        print("cópias criadas")
    lote = acoes[:1] if modo == "--gravar-um" else acoes
    with c:
        print("gravadas:", gravar(c, lote))
    # releitura pelo estado
    for a in lote[:1]:
        print("relido:", c.execute(
            "SELECT cnpj, numero, placa_chave, valor_vigente, situacao, fonte FROM carteira_placa "
            "WHERE cnpj=? AND placa_chave=? AND fonte=?", (a["cnpj"], a["placa_chave"], FONTE)).fetchall())


if __name__ == "__main__":
    main()
