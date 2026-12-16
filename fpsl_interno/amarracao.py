"""Amarra o que o cliente tem ao CÓDIGO do inventário (o do catálogo). 15/12/2026.

🔵 Dele, 15/12: *"a aba 'inventário' das telas de gestão de contrato deve ter a mesma
origem, é só amarrar os dados"* · *"itens de contrato ganham vínculo de nascimento do
inventário, quando chegarem no contrato, assim rastreabilidade fica máxima possível"* ·
*"mesmo que não tenha rastreador vinculado à placa, está ativo e cobrando no contrato"*.

Três amarras, todas pelo código (P-001), nunca pelo nome:
  · o RASTREADOR que está no veículo  → `modelo_produto.codigo` (modelo da WESO → item);
  · o CHIP que está no veículo        → o item de chip do inventário daquela operadora;
  · a LINHA DO CONTRATO (`inventario`) → `vinculo_item.codigo` (nome no termo → item),
    gravada quando a linha nasce.
O que não casa fica SEM código (a tela mostra "a definir"): nada se adivinha.
Veículo sem equipamento continua ATIVO -- o contrato existe mesmo sem o rastreador indicado.
"""

# A planilha de ativos da WESO traz a operadora pelo NOME; o inventário guarda o chip pelo
# id da operadora no Harmonit. Só entra aqui o que é um-para-um. "VIVO", "TIM" e "CLARO"
# existem em mais de um fornecedor/plano no inventário: ficam sem código até ele dizer.
# "Genérica" entrou em 16/12 pela palavra dele ("Generica é eseye"). As chaves são comparadas em minúsculas
# (o `upper()` do SQLite não mexe em letra acentuada).
OPERADORA_DA_PLANILHA = {"eseye": 853, "algar": 851, "1nce": 852, "genérica": 853, "generica": 853}

# 🔵 16/12 (dele, sobre os chips sem código): *"Generica é eseye, vivo pode ser virtueyes ou allcom, claro é
# virtueyes, mas essa lista consegue pelo harmonit, no inventario de la, se cruzar vai ver o item cadastrado"*.
# Por isso o PRIMEIRO caminho é o cruzamento com o Harmonit, chip a chip (ICCID) e aparelho a aparelho (série),
# gravado por `aplicar_cruzamento` em `chip_operadora_harmonit_id` e `rastreador_modelo_harmonit_id`. O nome da
# operadora da planilha só vale quando o Harmonit não conhece o chip. O cruzamento é um RETRATO: depois de uma
# carga nova da planilha da WESO, rodar de novo `deploy/cruzar_com_harmonit.py` (venv do FPSL atual) e reclonar.

COLUNAS = {
    "equipamento_instalado": ("rastreador_codigo", "chip_codigo", "chip_operadora_harmonit_id", "rastreador_modelo_harmonit_id"),
    "inventario": ("codigo",),
    "produto": ("estoque_tipo", "estoque_grupo", "estoque_subgrupo", "harmonit_operadora_id", "harmonit_modelo_id"),
}


def preparar(con) -> None:
    """Cria as colunas da amarra, se faltarem. Idempotente; não mexe em dado."""
    for tabela, colunas in COLUNAS.items():
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabela,)).fetchone():
            continue
        tem = [r[1] for r in con.execute(f"PRAGMA table_info({tabela})")]
        for c in colunas:
            if c not in tem:
                con.execute(f"ALTER TABLE {tabela} ADD COLUMN {c} " + ("INTEGER" if c.endswith("_id") else "TEXT"))
    # 🚨 SEM commit aqui: quem chama pode estar dentro de um SAVEPOINT (aplicar termo), e um commit o desfaz.


def amarrar_equipamentos(con) -> dict:
    """Recalcula o código do rastreador e do chip de TODO veículo. Idempotente. Não confirma: quem chama faz o commit."""
    con.execute("""UPDATE equipamento_instalado SET rastreador_codigo =
        (SELECT m.codigo FROM modelo_produto m WHERE upper(trim(m.modelo_weso)) = upper(trim(equipamento_instalado.rastreador_modelo))
          AND m.codigo IS NOT NULL LIMIT 1)""")
    # o aparelho cujo nome de modelo a WESO escreve de outro jeito: vale o modelo do Harmonit, achado pela série
    con.execute("""UPDATE equipamento_instalado SET rastreador_codigo =
        (SELECT p.codigo FROM produto p WHERE p.harmonit_modelo_id = equipamento_instalado.rastreador_modelo_harmonit_id
          ORDER BY p.ativo DESC LIMIT 1)
        WHERE rastreador_codigo IS NULL AND rastreador_modelo_harmonit_id IS NOT NULL""")
    con.execute("UPDATE equipamento_instalado SET chip_codigo = NULL")
    # 1º: o chip como o Harmonit o cadastrou (operadora 0 = o Harmonit conhece o chip e não diz a operadora)
    con.execute("""UPDATE equipamento_instalado SET chip_codigo =
        (SELECT p.codigo FROM produto p WHERE p.harmonit_operadora_id = equipamento_instalado.chip_operadora_harmonit_id
          ORDER BY p.ativo DESC LIMIT 1)
        WHERE chip_operadora_harmonit_id IS NOT NULL AND chip_operadora_harmonit_id <> 0""")
    # 2º: só para quem o Harmonit não resolveu, o nome da operadora na planilha
    for nome, operadora_id in OPERADORA_DA_PLANILHA.items():
        con.execute("""UPDATE equipamento_instalado SET chip_codigo =
            (SELECT p.codigo FROM produto p WHERE p.harmonit_operadora_id = ? ORDER BY p.ativo DESC LIMIT 1)
            WHERE chip_codigo IS NULL AND lower(trim(coalesce(chip_operadora, ''))) = ?""", (operadora_id, nome))
    um = lambda s: con.execute(s).fetchone()[0]
    return {
        "veiculos_ativos": um("SELECT count(*) FROM cliente_veiculo WHERE situacao='ATIVO'"),
        "sem_equipamento": um("""SELECT count(*) FROM cliente_veiculo v WHERE v.situacao='ATIVO'
                                  AND NOT EXISTS (SELECT 1 FROM equipamento_instalado e WHERE e.veiculo_id=v.id)"""),
        "rastreador_com_codigo": um("SELECT count(*) FROM equipamento_instalado WHERE rastreador_codigo IS NOT NULL"),
        "rastreador_sem_codigo": [tuple(r) for r in con.execute(
            """SELECT coalesce(rastreador_modelo, '(sem modelo)'), count(*) FROM equipamento_instalado
                WHERE rastreador_codigo IS NULL GROUP BY 1 ORDER BY 2 DESC""")],
        "chip_com_codigo": um("SELECT count(*) FROM equipamento_instalado WHERE chip_codigo IS NOT NULL"),
        "chip_sem_codigo": [tuple(r) for r in con.execute(
            """SELECT coalesce(nullif(trim(chip_operadora), ''), '(sem operadora)'), count(*) FROM equipamento_instalado
                WHERE chip_codigo IS NULL GROUP BY 1 ORDER BY 2 DESC""")],
    }


def aplicar_cruzamento(con, dados: dict) -> dict:
    """Grava o retrato do cruzamento com o Harmonit (`deploy/cruzar_com_harmonit.py`): a operadora de cada chip e
    o modelo de cada aparelho, por veículo. Substitui o retrato anterior. Não confirma: quem chama faz o commit."""
    con.execute("UPDATE equipamento_instalado SET chip_operadora_harmonit_id = NULL, rastreador_modelo_harmonit_id = NULL")
    chips = [(int(o), int(v)) for v, o in (dados.get("chip_operadora_por_veiculo") or {}).items() if o is not None]
    modelos = [(int(m), int(v)) for v, m in (dados.get("modelo_por_veiculo") or {}).items() if m is not None]
    con.executemany("UPDATE equipamento_instalado SET chip_operadora_harmonit_id = ? WHERE veiculo_id = ?", chips)
    con.executemany("UPDATE equipamento_instalado SET rastreador_modelo_harmonit_id = ? WHERE veiculo_id = ?", modelos)
    return {"chips": len(chips), "modelos": len(modelos)}


def amarrar_inventario(con) -> int:
    """Dá o código do inventário às linhas de contrato que ainda não têm (pelo vínculo do nome do termo).

    Chamado quando a linha NASCE (termo aplicado, reajuste) e na reclonagem. Linha que já tem código
    não muda: o código de nascimento fica. Não confirma: quem chama faz o commit."""
    return con.execute("""UPDATE inventario SET codigo =
        (SELECT v.codigo FROM vinculo_item v WHERE upper(trim(v.nome_contrato)) = upper(trim(inventario.item))
          AND v.codigo IS NOT NULL ORDER BY v.oculto LIMIT 1)
        WHERE codigo IS NULL AND EXISTS
        (SELECT 1 FROM vinculo_item v WHERE upper(trim(v.nome_contrato)) = upper(trim(inventario.item)) AND v.codigo IS NOT NULL)""").rowcount
