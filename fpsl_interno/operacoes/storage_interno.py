"""O que `operacoes_os.py` pede ao `storage` do FPSL atual, respondido pela BASE INTERNA. 14/12/2026.

`operacoes_os.py` é cópia sem mudança de regra; só o import aponta para cá. As duas
funções têm o MESMO nome, a mesma normalização e a mesma forma de resposta das originais
(`fpsl_weso/storage.py`); o que muda é a tabela lida: a cópia clonada por
`deploy/clonar_bases.py` (`vinculo_item` e `modelo_produto`).
"""
import sqlite3, unicodedata

BANCO = None            # o serviço põe o caminho do banco aqui ao subir


def _connect():
    return sqlite3.connect(BANCO, timeout=15)


def _normalizar_nome_item(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(sem_acento.strip().upper().split())


async def buscar_vinculo_item(nome_contrato: str) -> dict | None:
    nome_norm = _normalizar_nome_item(nome_contrato)
    with _connect() as conn:
        row = conn.execute("SELECT id, nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, oculto, nas_duas "
                           "FROM vinculo_item WHERE nome_contrato = ?", (nome_norm,)).fetchone()
    if not row:
        return None
    return {"id": row[0], "nome_contrato": row[1], "harmonit_id": row[2], "harmonit_tipo": row[3], "harmonit_descricao": row[4],
            "oculto": bool(row[5]), "nas_duas": bool(row[6])}


def produto_do_modelo(modelo: str) -> dict | None:
    alvo = str(modelo or "").strip()
    if not alvo:
        return None
    with _connect() as conn:
        row = conn.execute("SELECT harmonit_produto_id, harmonit_descricao, valor_patrimonial FROM modelo_produto WHERE modelo_weso = ? COLLATE NOCASE", (alvo,)).fetchone()
    if not row or not row[0]:
        return None
    return {"harmonit_id": row[0], "descricao": row[1], "valor": row[2] or 0.0}


def listar_modelos_produto() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT modelo_weso, harmonit_produto_id, harmonit_descricao FROM modelo_produto ORDER BY modelo_weso COLLATE NOCASE").fetchall()
    return [{"modelo": r[0], "tem_produto": bool(r[1]), "descricao": r[2]} for r in rows]
