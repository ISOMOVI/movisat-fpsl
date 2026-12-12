# -*- coding: utf-8 -*-
"""Gravar o PAGAMENTO DO TÉCNICO e o KM na OS do Harmonit — 11/12/2026.

🔵 Dele (11/12): *"proponha regra que altere o orçamento, no ato de salvá-lo já
dispara alteração do valor para a OS"* e, aprovada a proposta, *"siga com as
duas propostas"*. A referência é o pedido do técnico + o orçamento; a OS é
cópia. Até aqui a cópia era digitada à mão no Harmonit, e era ela que ficava
velha quando o orçamento mudava.

O QUE ESTA PORTA FAZ, para UMA OS: põe a linha de PAGAMENTO DE TECNICO (653939)
e a de KM DESLOCAMENTO (6971) com o valor que o MoviZap mandou.

AS REGRAS (medidas em 11/12, ver `docs/fpsl/34_Ponte_MoviZap.md`):
  · só mexe em linha com `cobrar: false` -- a de `cobrar: true` é cobrança do
    CLIENTE (OS 17185: 54,4 km x 1,30) e nunca é tocada;
  · linha que existe é ALTERADA pelo `id` (`SalvarMaterialOrdemServico` com
    `id` atualiza; com `id: 0` cria); linha que falta é incluída;
  · NUNCA remove linha: OS com valor e orçamento sem valor é recusa dita;
  · mais de uma linha do mesmo serviço, ou linha com quantidade diferente de 1,
    é recusa -- não se adivinha qual é a certa;
  · OS cujo artefato já saiu da Movimentação (lote) não é alterada;
  · TUDO OU NADA: havendo recusa, nada é escrito;
  · a prova é RELER a OS, nunca o retorno da escrita;
  · escrita feita, o cache da OS é relido e o quadro do pagamento acompanha.

🚨 DEVOLVE `ok` + `motivo`, nunca estoura: o orçamento já foi salvo do outro
lado, e a tela precisa dizer "OS não atualizada" com a causa.
"""
import logging

from fastapi import HTTPException

from .. import storage
from ..harmonit_client import harmonit_get, harmonit_post
from ..painel import pagamento_tabelas
from ..painel.templates_config import KM_DESLOCAMENTO_ID, PAGAMENTO_TECNICO_ID
from . import pagamento_servico

log = logging.getLogger(__name__)

EMPRESA_PADRAO = 98
PRODUTOS = (("pagamento", PAGAMENTO_TECNICO_ID, "pagamento do técnico"),
            ("km", KM_DESLOCAMENTO_ID, "km de deslocamento"))


def _desembrulhar(bruto):
    return bruto.get("data") if isinstance(bruto, dict) and "data" in bruto else bruto


def _uma(bruto) -> dict:
    d = _desembrulhar(bruto)
    if isinstance(d, list):
        d = d[0] if d else None
    return d or {}


def _brl(v) -> str:
    return ("R$ %.2f" % float(v or 0)).replace(".", ",")


def planejar(materiais: list, pagamento: float, km: float) -> dict:
    """O que fazer com as linhas da OS. PURO: não lê nem escreve nada."""
    alvo = {"pagamento": round(float(pagamento or 0), 2), "km": round(float(km or 0), 2)}
    acoes, recusas, iguais = [], [], []
    for campo, produto, rotulo in PRODUTOS:
        quer = alvo[campo]
        linhas = [m for m in (materiais or []) if isinstance(m, dict)
                  and m.get("produtoId") == produto and not m.get("cobrar")]
        if len(linhas) > 1:
            recusas.append(f"a OS tem {len(linhas)} linhas de {rotulo}: não sei qual alterar")
            continue
        if not linhas:
            if quer > 0:
                acoes.append({"o_que": "incluir", "campo": campo, "produtoId": produto,
                              "de": 0.0, "para": quer})
            else:
                iguais.append(campo)
            continue
        linha = linhas[0]
        tem = round(float(linha.get("valorTotal") or 0), 2)
        if abs(tem - quer) < 0.005:
            iguais.append(campo)
        elif quer <= 0:
            recusas.append(f"a OS tem {rotulo} de {_brl(tem)} e o orçamento não tem: "
                           "não removo linha da OS")
        elif abs(float(linha.get("quantidade") or 0) - 1) > 1e-9:
            recusas.append(f"a linha de {rotulo} da OS tem quantidade "
                           f"{linha.get('quantidade')}: só altero linha de quantidade 1")
        else:
            acoes.append({"o_que": "alterar", "campo": campo, "produtoId": produto,
                          "id": linha["id"], "de": tem, "para": quer, "linha": linha})
    return {"acoes": acoes, "recusas": recusas, "iguais": iguais, "alvo": alvo}


def _corpo(acao: dict, os_id: int, empresa_id: int) -> dict:
    linha = acao.get("linha") or {}
    return {
        "id": acao.get("id") or 0, "empresaId": empresa_id, "osId": os_id,
        "produtoId": acao["produtoId"], "quantidade": 1.0, "valor": acao["para"],
        # ⚠️ `cobrar: false` SEMPRE: é pagamento do técnico, não cobrança do cliente.
        "cobrar": False,
        "locacao": bool(linha.get("locacao")), "comodato": bool(linha.get("comodato")),
        "quantidade_Fator": linha.get("quantidade_Fator") or 0.0,
        "locacaoBens": bool(linha.get("locacaoBens")),
        "pesoBruto": linha.get("pesoBruto") or 0.0, "pesoLiquido": linha.get("pesoLiquido") or 0.0,
        # 🚨 `0`, NUNCA `null`: medido em 11/12, `null` nestes dois é erro de
        # conversão para Int64 e nada grava.
        "produtoConversaoUnidadeId": linha.get("produtoConversaoUnidadeId") or 0,
        "zonasParticoesId": linha.get("zonasParticoesId") or 0,
    }


def _trava_do_quadro(numero_os: int) -> str | None:
    """A frase de por que não se mexe, ou None. OS em lote não muda de valor."""
    with storage._connect() as conn:
        pagamento_tabelas.criar(conn)
        linhas = conn.execute(
            "SELECT coluna, lote_id FROM pagamento_artefato WHERE numero_os = ?",
            (int(numero_os),)).fetchall()
    for coluna, lote_id in linhas:
        if coluna != "movimentacao" or lote_id is not None:
            return (f"a OS {numero_os} já está em {coluna} no Serviço dos técnicos: "
                    "o valor não é alterado depois que entra em lote")
    return None


def _valores_lidos(materiais: list) -> dict:
    lido = {}
    for campo, produto, _ in PRODUTOS:
        lido[campo] = round(sum(float(m.get("valorTotal") or 0) for m in (materiais or [])
                                if isinstance(m, dict) and m.get("produtoId") == produto
                                and not m.get("cobrar")), 2)
    return lido


async def gravar(numero_os: int, pagamento: float, km: float, *, por: str | None = None,
                 detalhe: str | None = None, conferir: bool = False) -> dict:
    numero_os = int(numero_os)
    base = {"ok": False, "gravou": False, "numero_os": numero_os}
    trava = _trava_do_quadro(numero_os)
    if trava:
        return {**base, "causa": "em_lote", "motivo": trava}

    try:
        os_dict = _uma(await harmonit_get("/OrdemServico/ObterOrdemServicoPorNumero",
                                          params={"numeroOs": numero_os}))
        if not os_dict.get("id"):
            return {**base, "causa": "os_nao_encontrada",
                    "motivo": f"OS {numero_os} não encontrada no Harmonit"}
        os_id = os_dict["id"]

        async def ler() -> list:
            return _desembrulhar(await harmonit_get(
                "/OrdemServico/ObterMateriaisOrdemServico",
                params={"ordemServicoId": os_id})) or []

        antes = await ler()
    except Exception as e:  # noqa: BLE001 -- recusa é resposta
        log.warning("valores da OS %s: nao consegui ler: %s", numero_os, e)
        return {**base, "causa": "leitura",
                "motivo": f"não consegui ler a OS {numero_os} no Harmonit agora"}

    plano = planejar(antes, pagamento, km)
    resumo = [{k: a[k] for k in ("o_que", "campo", "de", "para")} for a in plano["acoes"]]
    if plano["recusas"]:
        return {**base, "causa": "recusado", "motivo": "; ".join(plano["recusas"]),
                "na_os": _valores_lidos(antes), "alvo": plano["alvo"]}
    if not plano["acoes"]:
        return {"ok": True, "gravou": False, "mudou": False, "numero_os": numero_os,
                "na_os": _valores_lidos(antes), "alvo": plano["alvo"]}
    if conferir:
        return {"ok": True, "conferido_sem_gravar": True, "numero_os": numero_os,
                "acoes": resumo, "na_os": _valores_lidos(antes), "alvo": plano["alvo"]}

    empresa = os_dict.get("empresaId") or EMPRESA_PADRAO
    feitas = 0
    try:
        for acao in plano["acoes"]:
            await harmonit_post("/OrdemServico/SalvarMaterialOrdemServico",
                                _corpo(acao, os_id, empresa))
            feitas += 1
    except Exception as e:  # noqa: BLE001
        motivo = e.detail if isinstance(e, HTTPException) else f"{type(e).__name__}: {e}"
        log.warning("valores da OS %s: o Harmonit recusou (%s de %s feitas): %s",
                    numero_os, feitas, len(plano["acoes"]), motivo)
        if not feitas:
            return {**base, "causa": "harmonit", "motivo": str(motivo)}
        # 🚨 Parte foi escrita: segue para a releitura, que é quem diz o estado.

    try:
        depois = await ler()
    except Exception as e:  # noqa: BLE001
        log.error("valores da OS %s: escrita ENVIADA e a releitura falhou: %s", numero_os, e)
        return {**base, "gravou": None, "causa": "releitura",
                "motivo": (f"a escrita foi ENVIADA e a releitura falhou: não se sabe o valor "
                           f"da OS {numero_os}. Confira a OS antes de tentar de novo")}
    lido = _valores_lidos(depois)
    certo = all(abs(lido[c] - plano["alvo"][c]) < 0.005 for c in ("pagamento", "km"))
    ids_antes = {m.get("id") for m in antes if isinstance(m, dict)}
    esperadas = sum(1 for a in plano["acoes"] if a["o_que"] == "incluir")
    novas = [m.get("id") for m in depois if isinstance(m, dict) and m.get("id") not in ids_antes]

    # o cache e o quadro acompanham -- mesmo com a escrita parcial, para a tela
    # mostrar o que a OS tem de verdade
    try:
        from ..painel.routers import os_scan_router
        relida = _uma(await harmonit_get("/OrdemServico/ObterOrdemServicoPorNumero",
                                         params={"numeroOs": numero_os}))
        if relida.get("id"):
            await os_scan_router._gravar_lida(numero_os, relida)
            pagamento_servico.varrer(horas=1)
    except Exception as e:  # noqa: BLE001 -- o cache se acerta na próxima rodada
        log.warning("valores da OS %s: gravei e nao atualizei o cache: %s", numero_os, e)

    with storage._connect() as conn:
        pagamento_servico._evento(
            conn, acao="gravar_valor_na_os",
            de="%.2f + %.2f" % (_valores_lidos(antes)["pagamento"], _valores_lidos(antes)["km"]),
            para="%.2f + %.2f" % (lido["pagamento"], lido["km"]),
            detalhe=("OS %s · %s" % (numero_os, detalhe or "sem detalhe"))[:200], por=por)
        conn.commit()

    if not certo or len(novas) != esperadas:
        return {**base, "gravou": None if feitas else False, "causa": "nao_conferiu",
                "motivo": (f"a OS {numero_os} ficou com {_brl(lido['pagamento'])} + km "
                           f"{_brl(lido['km'])}, e o orçamento pede "
                           f"{_brl(plano['alvo']['pagamento'])} + km {_brl(plano['alvo']['km'])}"),
                "na_os": lido, "alvo": plano["alvo"], "acoes": resumo}
    return {"ok": True, "gravou": True, "mudou": True, "numero_os": numero_os,
            "acoes": resumo, "na_os": lido, "alvo": plano["alvo"]}
