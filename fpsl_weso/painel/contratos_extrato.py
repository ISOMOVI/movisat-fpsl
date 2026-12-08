# -*- coding: utf-8 -*-
"""O EXTRATO da Movimentação (`CTR_2.2`) — 08/12/2026.

🔵 Plano dele, 08/12: *"Essa tela deve servir para registrar a movimentação dos
contratos e organizar o que entra e sai de cada contrato - como de exemplo a
tela de 'Histórico de OS' - Então aqui o grid é um extrato dessa movimentação da
aba 'Operações' da Operação. Os termos enviados pelo painel que geram OS devem
compor os dados... Grid com resumo de tipos de termo, OS's criadas, quem, dia,
hora, e resultado da importação."*

🚨 SÓ LEITURA, e a lista vem INTEIRA: paginar, buscar, filtrar e ordenar é da
tela, no navegador (decisão de 08/12 para os grids do padrão novo). 📏 08/12:
223 lotes — cabe numa resposta.

Uma linha por LOTE de `operacoes_lote`. OS criadas = `operacoes_passo` da
ETAPA 4 com `acao` `criado` ou `criado_incompleto`; falhas = `falhou`. Passo de
outra etapa não conta. 📏 08/12: 381 criadas e 3 falhas.
"""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

_BRT = ZoneInfo("America/Sao_Paulo")


def _quando(iso: str | None) -> tuple[str | None, str | None]:
    """`criado_em` é UTC ISO; a tela mostra dia e hora de Brasília."""
    if not iso:
        return None, None
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return None, None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(_BRT)
    return local.strftime("%d/%m/%Y"), local.strftime("%H:%M")


def resultado(etapa, encerrado_em, criadas: int, incompletas: int, falhas: int) -> str:
    """A palavra da coluna "resultado da importação".

    🚨 ENCERRADO NÃO É SUCESSO: em 08/12 o lote do termo 8973 foi encerrado com
    a OS de comodato RECUSADA pelo Harmonit. Falha manda na palavra.
    """
    if falhas:
        return "com falha"
    if incompletas:
        return "incompleto"
    if encerrado_em:
        return "concluído" if criadas else "concluído sem OS"
    return f"parado na etapa {etapa}" if etapa else "aberto"


def extrato(conn) -> dict:
    """`{total, itens}`, um item por lote, o mais recente primeiro."""
    linhas = conn.execute("""
        SELECT l.lote, l.criado_em, l.usuario, l.perfil, l.termo, l.etapa, l.encerrado_em,
               COALESCE(SUM(s.acao = 'criado'), 0),
               COALESCE(SUM(s.acao = 'criado_incompleto'), 0),
               COALESCE(SUM(s.acao = 'falhou'), 0)
        FROM operacoes_lote l
        LEFT JOIN operacoes_passo s ON s.lote = l.lote AND s.etapa = 4
        GROUP BY l.lote
        ORDER BY l.criado_em DESC, l.lote
    """).fetchall()
    itens = []
    for lote, criado, usuario, perfil, termo, etapa, enc, cri, inc, fal in linhas:
        dia, hora = _quando(criado)
        cri, inc, fal = int(cri), int(inc), int(fal)
        itens.append({
            "id": lote, "perfil": perfil, "termo": termo, "quem": usuario,
            "dia": dia, "hora": hora, "criado_em": criado,
            "os_criadas": cri + inc, "os_incompletas": inc, "os_falharam": fal,
            "etapa": etapa, "encerrado_em": enc,
            "resultado": resultado(etapa, enc, cri, inc, fal),
        })
    return {"total": len(itens), "itens": itens}
