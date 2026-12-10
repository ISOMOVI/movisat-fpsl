"""Ponte de CADASTRO — o MoviZap lê as entidades do FPSL (09/12/2026, mescla 2.2b).

🔵 Dele, 08/12: *"a aba no movizap 'cadastro'... deve ser caminho API para o
cadastros do FPSL, mesclado, deve permanecer em FPSL porém acessado pelo
movizap"*. O FPSL é a base oficial de entidades (`cadastro_empresa`); o MoviZap
passa a ser espelho dela (`movizap/sync_fpsl.py`).

🚨 SÓ LEITURA. A decisão E de 03/12 diz *"a ponte com o MoviZap é leitura"*; a
escrita pela ponte espera a palavra dele. Mesma chave das outras pontes
(`X-Ponte-Key`, `verificar_segredo`).

⚠️ CAMPOS ESCOLHIDOS UM A UM: o que a ficha do MoviZap precisa para casar e
mostrar a entidade, e a ORIGEM (`harmonit`, `contrato`, `manual`), que a tela
mostra de forma discreta.
"""
import sqlite3

from fastapi import APIRouter, Depends, Query

from .. import storage
from ..painel import cadastro_tabelas as tabelas
from .os_ponte import verificar_segredo

router = APIRouter(prefix="/api/cadastro", tags=["cadastro-ponte"],
                   dependencies=[Depends(verificar_segredo)])

CAMPOS = ("cnpj", "tipo_pessoa", "razao", "fantasia", "email", "telefone",
          "cidade", "uf", "harmonit_id", "ativo", "fonte", "situacao",
          "atualizado_em")


@router.get("/entidades")
def entidades(desde: str | None = Query(None, description="ISO; só as atualizadas desde")):
    """Todas as entidades do cadastro oficial (ou as atualizadas desde `desde`)."""
    with sqlite3.connect(storage.DB_PATH, timeout=30) as conn:
        tabelas.criar(conn)
        tabelas.migrar(conn)
        existentes = {r[1] for r in conn.execute("PRAGMA table_info(cadastro_empresa)")}
        usar = [c for c in CAMPOS if c in existentes]
        sql = f"SELECT {', '.join(usar)} FROM cadastro_empresa"
        params: tuple = ()
        if desde:
            sql += " WHERE atualizado_em >= ?"
            params = (desde,)
        linhas = [dict(zip(usar, r)) for r in conn.execute(sql + " ORDER BY cnpj", params)]
    for linha in linhas:
        linha["documento"] = linha.pop("cnpj")
        linha["origem"] = linha.pop("fonte", None)
        linha["ativo"] = bool(linha.get("ativo"))
    return {"entidades": linhas, "total": len(linhas)}
