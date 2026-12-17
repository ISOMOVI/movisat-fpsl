"""Rotas da aba OPERAÇÕES (`OPR_1.1`) — a aba única que substitui Cadastro de
Placas e Gerar OS.

🚨 ROUTER PRÓPRIO, SEM IMPORTAR `os_router` NEM `placas_router`. Os dois vão
ser desmontados quando a substituição acontecer (F7) -- o `placas_router`
inteiro, e o `os_router` partido em dois, porque ele hospeda as rotas da tela
de Vínculos, que fica. Qualquer import daqui para lá seria uma dependência num
arquivo com data de validade.

O que este arquivo PODE usar sem medo, porque é infraestrutura e não some:
    fpsl_weso.client / harmonit_client   falam HTTP com os fornecedores
    fpsl_weso.storage                    banco (com tabelas próprias desta aba)
    fpsl_weso.painel.auth                permissão
    fpsl_weso.painel.pdf_extractor       leitura do termo -- a regra NÃO muda

O que ele CLONA, porque carrega regra que mudou:
    operacoes_config.py                  os 11 perfis

Escopo, as 14 regras e as fases: `docs/fpsl/28_Operacoes.md`.

⚠️ PREFIXO PRÓPRIO `/painel/api/operacoes`. Não reaproveita `/painel/api` (do
`os_router`) nem `/painel/api/placas`: quando aqueles saírem, nenhuma rota
desta aba muda de endereço.
"""
import io
import asyncio
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

# 🚨 O CACHE DIÁRIO DO HARMONIT, irmão do `weso_cache/`. Um arquivo por
# sistema, um cron por arquivo (decisão do usuário, 24/08). Lido em modo
# somente-leitura: quem escreve é o cron, e a troca lá é atômica -- leitor
# nunca vê meio caminho.
CACHE_HARMONIT = Path("/home/claude/harmonit_cache/harmonit.db")
# 🆕 04/12: o banco do próprio FPSL, onde vive o espelho `harmonit_clientes`.
#
# 🚨 VEM DO `storage`, NÃO RECALCULADO AQUI. Montar o caminho com
# `parents[n]` daria um erro silencioso: o `storage.py` fica um nível acima
# deste arquivo, então o `n` certo não é o óbvio -- e caminho errado em SQLite
# com `mode=ro` não cria arquivo nenhum, só falha a leitura e o nome do cliente
# sairia vazio para sempre, sem ninguém ver erro.
#
# ⚠️ É FUNÇÃO, NÃO CONSTANTE, e isso não é estilo: constante aqui é avaliada
# ANTES da linha que importa o `storage`, lá embaixo -- foi exatamente o
# `NameError` que isto derrubou.
#
# ⚠️ E NÃO É O `CACHE_HARMONIT` acima: aquele é o cache diário de VEÍCULOS, em
# outro arquivo e com outro esquema. Ler clientes de lá devolveria vazio sempre.
def _banco_do_fpsl():
    return storage.DB_PATH

from fastapi import (APIRouter, Depends, File, HTTPException, Query,
                     Request, UploadFile)
from pydantic import BaseModel

from ..auth import requer_aba
from .. import operacoes_config as cfg
from ..pdf_extractor import extrair_campos
from .. import operacoes_conferencia as conf
from .. import operacoes_espera as esp
from .. import operacoes_registro as reg
from .. import operacoes_rotina as rot
from ... import storage
from ...client import weso_get, weso_post
from ...harmonit_client import harmonit_get, harmonit_post
from ... import placas as regra_placa
from .. import operacoes_equipamentos as eqp
from .. import operacoes_os as oos
from .. import nascimento_movizap
from .. import operacoes_retirada as retirada
from .. import operacoes_extracao as extracao
from ... import storage

log = logging.getLogger("fpsl.operacoes")

router = APIRouter(prefix="/painel/api/operacoes", tags=["operacoes"])


@router.get("/perfis")
async def listar_perfis(_=Depends(requer_aba("operacoes"))):
    """Os tipos de operação OFERECIDOS, com o que cada um implica.

    🆕 23/09: são 12, e sai daqui quem tiver `"ativo": False` (`cfg.ativos`).
    Desativar só tira da escolha: o `/extrair` e a montagem continuam
    aceitando o perfil, para um lote retomado não morrer no meio.

    🚨 A LISTA VEM DAQUI, NUNCA ESCRITA NA TELA. Duplicá-la no navegador
    criaria duas verdades, e a que o operador vê seria a errada -- é a mesma
    família do defeito de 17/08, em que a sidebar lia um contrato de JSON que
    o servidor tinha deixado de cumprir.

    ⚠️ Devolve o que a TELA consome, não o perfil inteiro. `tipo_id`,
    `problema_id` e templates de descrição não têm o que fazer no navegador.
    """
    return {
        "perfis": [
            {
                "id": nome,
                "label": p["label"],
                "sem_termo": bool(p.get("sem_termo")),
                "etapa_placas": p["etapa_placas"],
                "recipiente": p.get("placa_teste_sufixo"),
                "sem_financeira": bool(p.get("sem_financeira")),
                "os_por_placa": p.get("os_por_placa"),
                "agregada": bool(p.get("agregada")),
                "hibrida": bool(p.get("hibrida")),
                # 🆕 23/09: os perfis cuja OS cita o contrato do outro lado
                # (`descricao_titularidade`). É por isto que a etapa 1 mostra
                # o número, ou pede quando o termo não traz.
                "pede_relacionado": p.get("titularidade") in ("novo", "antigo"),
                # 🆕 09/12: o serviço do cabeçalho AMARRADO (o 1º é o padrão).
                # Lista vazia = o perfil escolhe livre (Venda: vem do termo).
                "servicos": cfg.servicos_do_perfil(nome),
            }
            for nome, p in cfg.PERFIS.items() if nome in cfg.ativos()
        ]
    }


# ── etapa 1: o documento ─────────────────────────────────────────────────────

def _so_doc(v) -> str:
    """CNPJ/CPF sem pontuação. Alfanumérico, não só dígito: o CNPJ novo tem
    letra (`WQ0P6GLD000108` é o da empresa de teste)."""
    return "".join(c for c in str(v or "") if c.isalnum())


@router.post("/extrair")
async def extrair(pedido: Request,
                  perfil: str = Query(...), arquivo: UploadFile = File(...),
                  _=Depends(requer_aba("operacoes"))):
    """Lê o termo. NÃO ESCREVE NADA e NÃO cruza cliente.

    ⚠️ SEPARADO DO CLIENTE, ao contrário da tela velha. Lá `/placas/extrair`
    lia o PDF e batia nos dois sistemas na mesma requisição -- e a consulta ao
    Harmonit e à WESO é justamente a parte que oscila. Se ela demora, a leitura
    do PDF, que é local e instantânea, demora junto e o operador não vê nada.
    Aqui a etapa 1 responde na hora e a etapa 2 pede o cliente quando chegar
    nela.

    Devolve os veículos NA ORDEM E NAS COLUNAS DO DOCUMENTO -- veículo primeiro,
    placa depois -- porque é assim que se confere linha a linha contra o papel.
    A tela oferece inverter por linha; padronizar isso é problema da origem.
    """
    if perfil not in cfg.PERFIS:
        raise HTTPException(400, f"Tipo de operação desconhecido: {perfil}")
    p = cfg.PERFIS[perfil]
    if p.get("sem_termo"):
        raise HTTPException(400,
            f"{p['label']} não nasce de documento — use a entrada digitada.")

    conteudo = await arquivo.read()
    try:
        # 🆕 23/09: O MODELO NOVO DE TRANSFERÊNCIA NÃO PASSA PELO EXTRATOR
        # COMPARTILHADO. Lido pelo perfil 6 ele dá ZERO placas (medido no 8873
        # e no 8880) e a etapa 3 trava sem dizer por quê -- então o perfil
        # errado é recusado aqui, com o nome do certo. E o contrário também:
        # termo velho no perfil novo leria três tabelas que não existem.
        # 🆕 04/12: A VENDA TEM LEITOR PRÓPRIO, pelo mesmo motivo do termo novo
        # de transferência: o extrator compartilhado não conhece o termo de
        # venda. Lido por ele, dá ZERO item -- e a etapa seguinte travaria sem
        # dizer por quê. Então o perfil errado é recusado AQUI, com o nome do
        # certo, nos dois sentidos.
        eh_venda = extracao.eh_termo_venda(io.BytesIO(conteudo))
        if p.get("venda") and not eh_venda:
            raise HTTPException(400,
                "Este documento não é um termo de venda (não achei o cabeçalho "
                "de itens com CÓDIGO, DESCRIÇÃO e QTDE). Escolha o tipo de "
                "operação do documento.")
        if eh_venda and not p.get("venda"):
            certo = next((q["label"] for q in cfg.PERFIS.values()
                          if q.get("venda")), "Venda")
            raise HTTPException(400,
                f"Este documento é um termo de VENDA. Escolha {certo!r} no "
                f"tipo de operação.")

        eh_novo = extracao.eh_termo_transf_novo(io.BytesIO(conteudo))
        if p.get("leitor_proprio") and not eh_novo:
            raise HTTPException(400,
                f"Este documento não é o termo novo de transferência (\"TERMO "
                f"DE TRANSF. DE TIT.\"). Escolha o tipo de operação do documento.")
        if eh_novo and not p.get("leitor_proprio"):
            certo = next((q["label"] for q in cfg.PERFIS.values()
                          if q.get("leitor_proprio")), "")
            raise HTTPException(400,
                f"Este documento é o termo NOVO de transferência. Escolha "
                f"\"{certo}\" no tipo de operação.")
        if p.get("venda"):
            campos = extracao.ler_termo_venda(io.BytesIO(conteudo))
        elif eh_novo:
            campos = extracao.ler_termo_transf_novo(io.BytesIO(conteudo))
        else:
            campos = extrair_campos(io.BytesIO(conteudo), perfil)
    except HTTPException:
        raise
    except Exception as exc:
        # 🚨 LOGA O QUE IDENTIFICA O CASO. "falha ao ler o PDF" no journal não
        # diz em QUE PDF nem com que perfil, e sem isso o stack sozinho não
        # reproduz. O `req_id` amarra esta linha à referência que a tela mostra.
        log.exception("operacoes: falha ao ler o PDF req=%s arquivo=%r "
                      "perfil=%s bytes=%d erro=%s",
                      getattr(getattr(pedido, "state", None), "req_id", "?"),
                      arquivo.filename, perfil, len(conteudo),
                      type(exc).__name__)
        raise HTTPException(422, f"Não foi possível ler o PDF: {exc}")

    # ---- A VENDA SAI AQUI, e não segue para a lógica de placa ---------------
    #
    # 🚨 VENDA NÃO TEM VEÍCULO. O perfil é `sem_placas`, e todo o resto deste
    # endpoint fala de placa, par de placas, modelo e conferência contra o que o
    # termo declara. Passar a Venda por ali devolveria "0 veículos" num
    # documento que não tem nenhum -- e o operador leria isso como defeito.
    if p.get("venda"):
        return await _extrair_venda(campos, avisos_extras)

    # 🚨 O QUE SÓ ESTA ABA LÊ. Vive em `operacoes_extracao` e NÃO no
    # `pdf_extractor`, que é compartilhado com a tela velha de Gerar OS e com o
    # Cadastro de Placas -- o ajuste de 26/08 é só da aba nova.
    #
    # ⚠️ SEGUNDA LEITURA DO MESMO PDF, e só no perfil upgrade: medido em 90 ms
    # no termo 8827 e 450 ms no 8800, o maior. Passar as páginas já lidas
    # exigiria mexer na assinatura do extrator compartilhado -- editar o
    # arquivo das três telas para poupar 450 ms num perfil não se paga.
    extras, avisos_extras = extracao.itens_extras(io.BytesIO(conteudo), perfil)
    avisos_extras = list(avisos_extras) + list(campos.get("avisos_extracao") or [])

    # 🆕 23/09: O CONTRATO DO OUTRO LADO, NO NOVO TITULAR. O extrator só
    # conhece as frases do antigo; a do novo mora em `operacoes_extracao`.
    # Terceira leitura do PDF, e só neste perfil.
    termo_relacionado = campos.get("termo_relacionado")
    if not termo_relacionado and p.get("titularidade") == "novo":
        termo_relacionado = extracao.relacionado_novo_titular(io.BytesIO(conteudo))

    # 🚨 A SUBSTITUIÇÃO NÃO USA `placas`, USA `pares` (medido em 19/08). O
    # extrator devolve `{placa_saida, veiculo_saida, placa_entrada,
    # veiculo_entrada}` -- é o único perfil com dois veículos por linha, porque
    # o equipamento muda de carro. Ler `placas` nele devolve LISTA VAZIA, e a
    # etapa 1 mostraria "0 veículos" num termo que tem 1.
    linhas = campos.get("placas") or []
    if not linhas and campos.get("pares"):
        linhas = [
            {"veiculo": par.get("veiculo_saida"), "placa": par.get("placa_saida"),
             "veiculo_entrada": par.get("veiculo_entrada"),
             "placa_entrada": par.get("placa_entrada"),
             "acessorios_entrada": par.get("acessorios_entrada")}
            for par in campos["pares"]
        ]

    itens = []
    for linha in linhas:
        bruta = str(linha.get("placa") or "").strip()
        entrada = str(linha.get("placa_entrada") or "").strip()
        item = {
            "veiculo": (linha.get("veiculo") or "").strip(),
            "placa": bruta,
            # 🚨 CHASSI E SÉRIE ENTRAM COMO ESTÃO -- provado nos dois sistemas
            # em 17/08. `convencional` é só rótulo para a tela destacar, não
            # tratamento diferente.
            "placa_gravada": regra_placa.formatar(bruta) or bruta,
            "convencional": regra_placa.eh_convencional(bruta),
            "sem_descricao": not (linha.get("veiculo") or "").strip(),
        }
        # 🆕 23/09, só o termo novo de transferência traz: para onde a placa
        # vai. Vazio = a placa rescinde. A chave só existe quando o termo a tem.
        if "novo_contrato" in linha:
            item["novo_contrato"] = linha.get("novo_contrato")
        if entrada:
            item.update({
                "veiculo_entrada": (linha.get("veiculo_entrada") or "").strip(),
                "placa_entrada": entrada,
                "placa_entrada_gravada": regra_placa.formatar(entrada) or entrada,
            })
        itens.append(item)

    # 🚨 O QUE NÃO FOI LIDO APARECE. Linha de veículo sem placa reconhecida vai
    # para `sem_placa` e é mostrada -- nunca vira identificador inventado. Foi
    # assim que `RFD 2447`, placa que não existe na WESO, nasceu de texto solto
    # no termo 8800. Antes disso a tela dizia "9 veículos" num termo de 11 sem
    # nada indicar os 2 que faltavam.
    # 🚨 A CONFERÊNCIA CONTRA O QUE O TERMO DECLARA (28/08). Ele mandou o 8687
    # acusando "placa não reconhecida": a placa estava certa, e o que entrou na
    # lista de veículos foi a LINHA DO TOTAL -- nesse layout ela mora dentro da
    # tabela de veículos, na coluna dos veículos.
    #
    # Não se classifica a linha: confere-se a CONTA. Todo termo de upgrade diz
    # quantos veículos tem na aritmética da taxa (total ÷ unitário), e quando a
    # leitura fecha com o declarado, o que sobrou não é veículo.
    #
    # ⚠️ E quando NÃO fecha, a sobra continua aparecendo -- ela pode ser o
    # veículo que faltou, que é justamente para o que a revisão humana existe.
    conferencia = conf.conferir(io.BytesIO(conteudo), campos)
    sem_placa = campos.get("veiculos_sem_placa") or []

    doc = _so_doc(campos.get("cnpj") or campos.get("cpf"))

    # 🚨 A RESCISÃO NÃO TRAZ O DOCUMENTO (medido em 19/08 nos dois fixtures,
    # 8788 e 8842: `cnpj` e `cpf` vêm `None`). O layout dela traz só o NOME.
    #
    # ⚠️ E NÃO SE CRUZA POR NOME -- é regra: o mesmo CNPJ é `Velasco Leite
    # Pastelaria ME` no Harmonit e `PASTELARIA VELASCO LTDA` na WESO, então
    # nome casa errado ou não casa. Quando falta o documento, quem informa é o
    # operador, com o nome do termo à vista para ele conferir.
    #
    # A tela precisa saber a diferença entre "o termo não tem" e "não consegui
    # ler" -- por isso o campo é explícito, não um vazio que ela adivinha.
    return {
        "perfil": perfil,
        "termo": campos.get("termo"),
        "documento": doc,
        "documento_no_termo": bool(doc),
        "nome_no_termo": campos.get("cliente_nome_sugerido"),
        # 🆕 16/12: aviso prévio PAGO (retirada imediata) × CUMPRIDO, lido da opção do termo.
        "aviso_modo": oos.modo_do_aviso(campos.get("texto_bruto")),
        "itens": itens,
        # 🆕 O que a leitura conferiu: quantos o termo declara, quantos eu li,
        # e o que foi descartado. Descartar é silencioso na tela, mas CONTADO
        # aqui -- sumiço calado é da mesma família da placa inventada.
        "conferencia": conferencia,
        # 🚨 OS ITENS DO CONTRATO, com nome proprio. O `itens` acima sao os
        # VEICULOS; estes sao as linhas de produto e servico do termo, e sao
        # eles que a etapa 4 resolve contra o catalogo do Harmonit. Sem eles a
        # OS sai so com o servico do cabecalho e o ENTREGA OS -- completa na
        # aparencia e vazia no conteudo.
        # 🆕 `extras` traz o que só esta aba lê -- hoje a TAXA DE MIGRAÇÃO do
        # Upgrade, cujo layout não tem tabela de itens. Sai como item comum: é
        # o VÍNCULO que diz qual serviço do Harmonit ele é, e sem vínculo ele
        # vira pendente e bloqueia, que é falha visível.
        "itens_contrato": (campos.get("itens") or []) + extras,
        "avisos_extracao": avisos_extras,
        "sem_placa": sem_placa,
        "recipiente_sufixo": (p.get("placa_teste_sufixo") or "").upper() or None,
        # 🆕 A SUBSTITUIÇÃO TRAZ AS DUAS TAXAS NO PRÓPRIO TERMO (medido em
        # 19/08: `299,90` local diferente e `199,90` mesmo local). Elas sobem
        # aqui porque valor de serviço fixado em código apodrece -- é a mesma
        # família do `tipo = 55`, que sumiu da lista do Harmonit e ninguém viu.
        "taxa_local_diferente": campos.get("taxa_local_diferente"),
        "taxa_mesmo_local": campos.get("taxa_mesmo_local"),
        # 🆕 23/09: o contrato do OUTRO lado e o novo titular. Existiam no
        # extrator desde julho e esta aba nunca os devolveu -- por isso a OS
        # de titularidade gerada aqui saía sem o "termo relacionado".
        "termo_relacionado": termo_relacionado,
        "novo_titular": campos.get("novo_titular"),
        "resumo": {
            "veiculos": len(itens),
            "nao_convencionais": sum(1 for i in itens if not i["convencional"]),
            "sem_descricao": sum(1 for i in itens if i["sem_descricao"]),
            "nao_lidos": len(sem_placa),
            "com_entrada": sum(1 for i in itens if i.get("placa_entrada")),
        },
    }


# ── etapa 2: o cliente ───────────────────────────────────────────────────────

async def _nome_do_cliente(cliente_id) -> str:
    """A razão social do cliente, pelo id do Harmonit. Vazio quando não sei.

    🔵 04/12: a descrição da Venda que ele ditou leva o nome do cliente dentro
    (*"... | VENDA 349 | MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | O.S: 17197"*).

    🚨 RESOLVIDO AQUI, NO SERVIDOR, e nunca aceito da tela. O `cliente_id` é o
    que vai gravado na OS; se o nome viajasse da tela, bastaria a tela estar com
    um cliente antigo em memória para a OS sair com o `cliente_id` de um e o
    nome de outro -- e nada acusaria, porque os dois campos são texto livre no
    Harmonit.

    📏 Medido em 04/12: `harmonit_clientes` tem 960 linhas e é o espelho do
    cadastro do ERP, carregado pela mesma rotina que o módulo Cadastros usa.

    ⚠️ VAZIO É RESPOSTA VÁLIDA, não erro. `montar_venda` só acrescenta o nome à
    descrição quando ele existe: a OS sai sem o nome, o que é honesto, em vez de
    sair com "None" no meio da frase ou de a geração falhar por causa de um
    espelho que não tem aquele cliente.
    """
    if not cliente_id:
        return ""
    try:
        with sqlite3.connect(f"file:{_banco_do_fpsl()}?mode=ro", uri=True) as c:
            r = c.execute("SELECT nome FROM harmonit_clientes WHERE id = ?",
                          (str(cliente_id),)).fetchone()
    except Exception as exc:
        log.info("operacoes: nome do cliente %s indisponivel no espelho: %s",
                 cliente_id, exc)
        r = None
    if r and (r[0] or "").strip():
        return r[0].strip()

    # 🚨 A RESERVA AO VIVO existe porque o espelho é diário: cliente cadastrado
    # hoje à tarde não está lá, e a Venda de hoje é justamente a do cliente que
    # acabou de comprar. ⚠️ Falha de rede devolve vazio, não estoura: a OS sai
    # sem o nome em vez de a geração morrer.
    try:
        r = await harmonit_get("/Cliente/ObterClientePorId",
                               params={"id": cliente_id})
    except Exception as exc:
        log.info("operacoes: nome do cliente %s nao veio do Harmonit: %s",
                 cliente_id, exc)
        return ""
    d = r.get("data", r) if isinstance(r, dict) else r
    if isinstance(d, list):
        d = d[0] if d else {}
    if not isinstance(d, dict):
        return ""
    for campo in ("nome", "razaoSocial", "razao_social", "nomeRazaoSocial"):
        if (d.get(campo) or "").strip():
            return d[campo].strip()
    return ""


async def _no_harmonit(doc: str) -> dict | None:
    """Cliente por CNPJ/CPF no Harmonit, ou None.

    🚨 O HARMONIT RESPONDE EM DUAS FORMAS: existe -> `list`; não existe ->
    `dict` com `data: []`. E o dict de "não encontrado" é TRUTHY -- tratar a
    resposta como verdade diria que todo documento já existe, inclusive um
    inventado.
    """
    if not doc:
        return None
    try:
        r = await harmonit_get("/ObterClientePorCpfCnpj", params={"CpfCnpj": doc})
    except Exception as exc:
        log.info("operacoes: busca de %s no Harmonit falhou: %s", doc, exc)
        return None
    if isinstance(r, list):
        itens = r
    elif isinstance(r, dict):
        itens = r.get("data") or []
        if not isinstance(itens, list):
            itens = [itens] if itens else []
    else:
        itens = []
    return itens[0] if itens else None


async def _na_weso(doc: str) -> dict | None:
    if not doc:
        return None
    r = await weso_get("/Clientes/Consultar", {"cnpjcpf": doc})
    lista = (r.get("clientes") if isinstance(r, dict) else r) or []
    return lista[0] if lista else None


def _situacao_cliente(no_harmonit, no_weso) -> tuple[str, str]:
    """(situação, o que a tela deve dizer). Uma função só, para os dois lados
    da decisão não divergirem entre o backend e a tela."""
    if not no_harmonit:
        return ("sem_harmonit",
                "Este documento não está no Harmonit. Termo existente implica "
                "cliente lá — confira o CNPJ do termo. O painel não cria "
                "cliente no Harmonit.")
    if not no_weso:
        return ("falta_na_weso",
                "Cliente existe no Harmonit e falta na WESO. Pode ser criado "
                "aqui, com os dados do Harmonit.")
    return ("ok", "Cliente existe nos dois sistemas.")


@router.get("/cliente")
async def conferir_cliente(documento: str = Query(...),
                           _=Depends(requer_aba("operacoes"))):
    """Os dois sistemas lado a lado. NÃO ESCREVE.

    🚨 CRUZA POR DOCUMENTO, NUNCA POR NOME. Medido em 17/08: o mesmo CNPJ é
    `Velasco Leite Pastelaria ME` no Harmonit e `PASTELARIA VELASCO LTDA` na
    WESO. A tela mostra os DOIS nomes, senão parece que achou o cliente errado.
    """
    doc = _so_doc(documento)
    if not doc:
        raise HTTPException(400, "Documento vazio.")

    no_harmonit = await _no_harmonit(doc)
    no_weso = await _na_weso(doc)
    situacao, recado = _situacao_cliente(no_harmonit, no_weso)

    return {
        "documento": doc,
        "situacao": situacao,
        "recado": recado,
        "harmonit": None if not no_harmonit else {
            "id": no_harmonit.get("id"),
            "nome": no_harmonit.get("nome"),
        },
        "weso": None if not no_weso else {
            "id": no_weso.get("id"),
            "nome": no_weso.get("razaoSocial"),
            "situacao": no_weso.get("situacao"),
        },
    }


# 🚨 `tipoCliente` E `cnpjcpf` SO GRAVAM NA CRIACAO. Medido em 30/09: cinco
# variantes de `/Clientes/Atualizar` (string e numerico, por id e por documento)
# devolveram "Cliente atualizado com sucesso." e nao mudaram nada -- a WESO mente
# no retorno, como o `ativar: false` do Harmonit. Quem nasce `NaoInformado` so se
# conserta na tela da WESO, e foi trocar o tipo lá que apagou o CNPJ do cliente
# 13690 (MAXI CONFORT), deixando-o invisivel para toda busca por documento e
# derrubando seis tentativas de lote entre 14 e 16/09. Por isso o tipo vai JUNTO
# com o cadastro: e a unica janela que existe.
def _tipo_pessoa(doc: str) -> str | None:
    """`Fisica`/`Juridica` pelo TAMANHO do documento, nunca por `isdigit()`: o
    CNPJ novo tem letra (`WQ0P6GLD000108`, o da empresa de teste). Tamanho fora
    de 11/14 devolve None -- deixar a WESO decidir e melhor que afirmar errado.
    """
    return {11: "Fisica", 14: "Juridica"}.get(len(doc))


class CriarClienteInput(BaseModel):
    documento: str


@router.post("/cliente/criar-na-weso")
async def criar_cliente_na_weso(body: CriarClienteInput,
                                _=Depends(requer_aba("operacoes"))):
    """Cria na WESO o cliente que já existe no Harmonit. ESCREVE.

    🚨 OS DADOS VÊM DO HARMONIT, NUNCA DA TELA. O operador não digita nome de
    cliente aqui: se o Harmonit é a fonte, deixar alguém redigitar é convidar
    duas verdades. `cnpjcpf` + `razaoSocial` bastam -- `situacao` vem
    `Adimplente` sozinha.

    🚨 A CONFIRMAÇÃO É RELER, NUNCA O HTTP. Este projeto já viu a WESO devolver
    erro HTML e GRAVAR, e devolver timeout com a escrita acontecendo depois.
    """
    doc = _so_doc(body.documento)
    if not doc:
        raise HTTPException(400, "Documento vazio.")

    no_harmonit = await _no_harmonit(doc)
    if not no_harmonit:
        # Falha fechado: sem o Harmonit não há de onde tirar o nome, e inventar
        # um cliente na WESO é pior que não criar.
        raise HTTPException(422,
            "Não achei este documento no Harmonit — não há de onde tirar os "
            "dados. O painel não cria cliente no Harmonit.")

    ja = await _na_weso(doc)
    if ja:
        return {"acao": "ja_existia", "id": ja.get("id"),
                "nome": ja.get("razaoSocial")}

    nome = (no_harmonit.get("nome") or "").strip()
    if not nome:
        raise HTTPException(422,
            "O cliente do Harmonit veio sem nome — não dá para cadastrar na "
            "WESO sem `razaoSocial`.")

    payload = {"cnpjcpf": doc, "razaoSocial": nome}
    tipo = _tipo_pessoa(doc)
    if tipo:
        payload["tipoCliente"] = tipo

    try:
        await weso_post("/Clientes/Cadastro", payload, allow_409=True)
    except HTTPException as exc:
        # ⚠️ NÃO DESISTE NO ERRO. A WESO já gravou devolvendo erro HTML, e já
        # processou depois de estourar o tempo. Quem decide é a releitura.
        log.warning("operacoes: cadastro do cliente %s devolveu erro: %s",
                    doc, exc.detail)

    conferido = await _na_weso(doc)
    if not conferido:
        raise HTTPException(502,
            "A WESO não recusou, mas o cliente não aparece na releitura. "
            "Nada foi confirmado — tente de novo.")
    return {"acao": "criado", "id": conferido.get("id"),
            "nome": conferido.get("razaoSocial"), "verificado_relendo": True}


# ── etapa 3: as placas ───────────────────────────────────────────────────────
#
# 🚨 A ETAPA 3 NÃO É "CADASTRAR", É "GARANTIR". Em rescisão, transferência e
# ressarcimento as placas já existem: a etapa CONFERE e casa. Em contrato novo
# ela CRIA. Mesma etapa, mesmo desenho, decisão por perfil (`etapa_placas`).
# Se ela fosse só cadastrar, metade dos perfis a pularia -- e a corrente
# cliente → placa → OS, que é a razão desta aba existir, se quebraria
# justamente onde ela serve.

TIPO_BANCADA = 2   # `complemento.tipoEqp` que marca recipiente na WESO


class LoteInput(BaseModel):
    perfil: str
    termo: str | None = None
    documento: str | None = None
    # 🚨 O CLIENTE VEM DA ETAPA 2, QUE JÁ ACONTECEU. O `guardar_cliente` existia
    # desde a F3 e NUNCA foi chamado: as colunas `cliente_harmonit_id` e
    # `cliente_weso_id` ficavam nulas em todo lote, e com elas o Histórico não
    # sabia de quem era a rodada. Não dá para gravar na rota `/cliente` porque
    # lá o lote ainda não existe -- ele nasce ao entrar na etapa 3.
    cliente_harmonit_id: int | None = None
    cliente_weso_id: int | None = None


@router.post("/lote")
async def abrir_lote(body: LoteInput, usuario=Depends(requer_aba("operacoes"))):
    """Abre a rodada. É o `lote` que permite RETOMAR.

    🚨 UM TERMO DE 11 PLACAS LEVA MAIS DE UM MINUTO só nesta etapa (~4s por
    placa), e a WESO oscila entre 6s e timeout de 30s. Se cair no meio, o
    operador não pode recomeçar do PDF -- metade já nasceu, e recriar devolve
    409 ou duplica. O lote diz de onde continuar.
    """
    if body.perfil not in cfg.PERFIS:
        raise HTTPException(400, f"Tipo de operação desconhecido: {body.perfil}")
    lote = await reg.abrir_lote((usuario or {}).get("login"), body.perfil,
                                body.termo, _so_doc(body.documento))
    # A etapa 2 já terminou quando o lote nasce -- gravar o cliente aqui é o
    # que faz a coluna `etapa` sair de 1.
    await reg.guardar_cliente(lote, body.cliente_harmonit_id,
                              body.cliente_weso_id)
    return {"lote": lote}


@router.get("/lote/{lote}")
async def ler_lote(lote: str, conferir: bool = Query(False),
                   _=Depends(requer_aba("operacoes"))):
    """O que já aconteceu nesta rodada -- é por aqui que a tela retoma.

    🆕 23/09 (C2): `conferir=1` pergunta ao Harmonit se cada OS da etapa 4
    ainda existe. Só o Histórico liga: a retomada não precisa, e pagaria uma
    ida ao Harmonit por OS a cada vez que a aba abre.
    """
    cabecalho = await reg.ler_lote(lote)
    if not cabecalho:
        raise HTTPException(404, "Lote não encontrado.")
    passos = await reg.passos(lote)
    if conferir:
        alvos = [p for p in passos if p["etapa"] == 4
                 and p["acao"] in reg.OS_CRIADA and p["id_externo"]]
        estados = await _conferir_varias([p["id_externo"] for p in alvos])
        for p in alvos:
            e = estados.get(p["id_externo"]) or {}
            p["no_harmonit"] = e.get("estado", "nao_conferida")
            p["numero_os"] = e.get("numero")
    return {"lote": cabecalho, "passos": passos,
            "resumo": await reg.resumo(lote),
            "resolvidas": {p: sorted(s) for p, s in (await reg.ja_resolvidas(lote)).items()}}


async def _existe_na_weso(texto: str) -> dict | None:
    """Consulta EXATA, nunca a base inteira.

    🚨 Medido: base inteira 15,6s a timeout de 30s; uma placa 0,2s. E a placa
    acabou de ser escrita com a grafia procurada, então a consulta exata acha.
    ⚠️ `?placa=` compara por IGUALDADE e devolve VAZIO, não erro -- por isso
    "não achou" aqui significa "não existe com esta grafia", nada além disso.
    """
    r = await weso_get("/Veiculos/Consultar", {"placa": texto})
    lista = (r.get("veiculos") if isinstance(r, dict) else r) or []
    # ⚠️ TRAVA: se o filtro for ignorado, a WESO devolve a base inteira e
    # qualquer placa "existiria". Confere que o que voltou é o que se pediu.
    for v in lista:
        if str(v.get("placa") or "").strip().upper() == texto.strip().upper():
            return v
    return None


def _no_espelho(texto: str) -> dict | None:
    """A placa no cache diário do Harmonit, no formato da resposta ao vivo.

    🚨 "ACHEI NO ESPELHO" É SEMPRE VERDADE, e é isto que sustenta a camada 1:
    **o Harmonit não tem exclusão de veículo** (medido, e a API não expõe
    DELETE). O espelho pode estar FALTANDO coisa criada depois das 04:50, mas
    nunca carrega fantasma. Então o único caso incerto é "não achei" -- e esse
    vai ao vivo.

    ⚠️ O FORMATO TEM DE SER O DA RESPOSTA AO VIVO. O cache grava `cliente_id`
    e a resposta do Harmonit devolve `clienteId`; quem chama lê o segundo. Sem
    esta tradução o dono sairia nulo na tela, e nada acusaria.
    """
    if not CACHE_HARMONIT.exists():
        return None
    chave = "".join(str(texto or "").split()).upper()
    try:
        with sqlite3.connect(f"file:{CACHE_HARMONIT}?mode=ro", uri=True) as c:
            r = c.execute(
                "SELECT id, placa, veiculo, cliente_id, cliente FROM veiculos "
                "WHERE chave_placa = ?", (chave,)).fetchone()
    except Exception as exc:
        log.warning("operacoes: espelho do Harmonit indisponivel: %s", exc)
        return None
    if not r:
        return None
    return {"id": r[0], "placa": r[1], "veiculo": r[2],
            "clienteId": r[3], "cliente": r[4]}


async def _existe_no_harmonit(texto: str) -> dict | None:
    """A placa existe no Harmonit? Espelho primeiro, rede só se ele não achar.

    🚨 NÃO USAR ESTA PARA CONFERIR O QUE ACABOU DE SER GRAVADO. Para isso
    existe `_no_harmonit_ao_vivo`: o espelho é das 04:50 e provaria nada.
    """
    achou = _no_espelho(texto)
    if achou:
        return achou
    # Não estar no espelho pode ser "nasceu depois das 04:50". Só este caso
    # paga rede -- e ele é o raro.
    return await _no_harmonit_ao_vivo(texto)


async def _no_harmonit_ao_vivo(texto: str) -> dict | None:
    """⚠️ `/Veiculo/ObterVeiculos` IGNORA TODOS OS FILTROS (medido). Lê a base
    e casa aqui. 9.118 registros, ~1,9s -- caro, mas é o que existe."""
    try:
        r = await harmonit_get("/Veiculo/ObterVeiculos")
    except Exception as exc:
        log.warning("operacoes: base do Harmonit indisponivel: %s", exc)
        return None
    d = r.get("data") if isinstance(r, dict) else r
    lista = (d.get("lista") if isinstance(d, dict) else d) or []
    alvo = "".join(str(texto or "").split()).upper()
    for v in lista:
        if "".join(str(v.get("placa") or "").split()).upper() == alvo:
            return v
    return None


class PlacaInput(BaseModel):
    lote: str
    placa: str
    descricao: str | None = None
    recipiente: bool = False
    cliente_harmonit_id: int | None = None
    documento: str | None = None


@router.post("/placas/uma")
async def criar_uma_placa(body: PlacaInput,
                          _=Depends(requer_aba("operacoes"))):
    """Garante UMA placa nos dois sistemas. Harmonit primeiro, WESO depois.

    🚨 HARMONIT ANTES DA WESO, E FALHA DO PRIMEIRO PARA. Na ordem inversa
    sobraria veículo na WESO sem par -- o estrago espelhado do de 27/07, quando
    um `PUT` sem `veiculoId` criou 88 veículos e quebrou 93 vínculos.

    🚨 RECIPIENTE SÓ NA WESO. Ele é bancada do setor de configuração, não
    veículo do cliente.

    🚨 A PROVA É RELER, NUNCA O CÓDIGO DE RETORNO. Este projeto já viu a WESO
    devolver erro HTML e GRAVAR, e devolver timeout com a escrita acontecendo
    depois. O que decide é a releitura.
    """
    cabecalho = await reg.ler_lote(body.lote)
    if not cabecalho:
        raise HTTPException(404, "Lote não encontrado.")
    perfil = cfg.PERFIS.get(cabecalho["perfil"])
    if not perfil:
        raise HTTPException(400, f"Perfil do lote é desconhecido: {cabecalho['perfil']}")

    texto = (regra_placa.formatar(body.placa) or body.placa or "").strip()
    if not texto:
        raise HTTPException(400, "Placa vazia.")
    # 🔵 09/12 (P6), dele: *"não tentar cadastrar se tiver mais do que os 50,
    # evitando a chamada e o retorno com erro"*. A WESO não grava descrição de
    # veículo acima de 50 caracteres; a tela mostra a contagem e não envia, e
    # isto aqui é a mesma regra para quem chamar a rota sem a tela.
    if len((body.descricao or "").strip()) > cfg.LIMITE_DESCRICAO_VEICULO:
        raise HTTPException(
            422, f"A descrição do veículo tem {len(body.descricao.strip())} "
                 f"caracteres; a WESO aceita até {cfg.LIMITE_DESCRICAO_VEICULO}. "
                 "Apague o excedente e tente de novo.")
    # 🚨 O RECIPIENTE NÃO SE FORMATA. `TST0A11-MANUT` não é placa convencional
    # e ganhar espaço quebraria a chave que a geração de OS procura.
    if body.recipiente:
        texto = (body.placa or "").strip()

    # Chegou a escrever placa: a rodada está na etapa 3.
    await reg.marcar_etapa(body.lote, 3)

    doc = _so_doc(body.documento or cabecalho.get("documento"))
    comum = dict(placa_digitada=body.placa, placa_gravada=texto,
                 descricao=body.descricao, recipiente=body.recipiente)
    fora = {"placa_gravada": texto, "recipiente": body.recipiente,
            "harmonit": None, "weso": None}

    confere_apenas = perfil["etapa_placas"] == "confere"

    # ── Harmonit ─────────────────────────────────────────────────────────────
    if body.recipiente:
        await reg.registrar(body.lote, 3, "harmonit", "ignorado",
                            erro="recipiente é bancada, não veículo do cliente",
                            **comum)
        fora["harmonit"] = {"acao": "ignorado",
                            "motivo": "recipiente é bancada, não veículo do cliente"}
    else:
        ja = await _existe_no_harmonit(texto)
        if ja:
            acao = "confere_ok" if confere_apenas else "ja_existia"
            await reg.registrar(body.lote, 3, "harmonit", acao,
                                id_externo=ja.get("id"), **comum)
            fora["harmonit"] = {"acao": acao, "id": ja.get("id"),
                                "dono": ja.get("cliente"),
                                "dono_id": ja.get("clienteId")}
        elif confere_apenas:
            # 🚨 CONFERIR NÃO CRIA. Perfil de rescisão/transferência/
            # ressarcimento opera sobre placa que já existe: se ela não existe,
            # o dado está errado e criar seria esconder o erro.
            await reg.registrar(body.lote, 3, "harmonit", "confere_falta",
                                erro="não existe no Harmonit", **comum)
            fora["harmonit"] = {"acao": "confere_falta",
                                "motivo": "não existe no Harmonit"}
        elif not (body.cliente_harmonit_id or cabecalho.get("cliente_harmonit_id")):
            await reg.registrar(body.lote, 3, "harmonit", "ignorado",
                                erro="cliente não encontrado no Harmonit", **comum)
            fora["harmonit"] = {"acao": "ignorado",
                                "motivo": "cliente não encontrado no Harmonit"}
        else:
            cid = body.cliente_harmonit_id or cabecalho["cliente_harmonit_id"]
            payload = {"id": 0, "veiculo": body.descricao or texto,
                       "placa": texto, "clienteId": cid}
            try:
                await harmonit_post("/Veiculo/Incluir", payload)
            except HTTPException as exc:
                msg = f"o Harmonit recusou: {exc.detail}"
                await reg.registrar(body.lote, 3, "harmonit", "falhou",
                                    erro=msg, **comum)
                await reg.registrar(body.lote, 3, "weso", "ignorado",
                                    erro="o Harmonit falhou antes", **comum)
                fora["harmonit"] = {"acao": "falhou", "erro": msg}
                fora["weso"] = {"acao": "ignorado",
                                "motivo": "o Harmonit falhou antes"}
                return fora
            # 🚨 AO VIVO, SEMPRE, E NUNCA PELO ESPELHO. Esta leitura é a PROVA
            # de que a escrita aconteceu -- o projeto já viu sistema devolver
            # erro e gravar, e devolver timeout com a gravação acontecendo
            # depois. O espelho é das 04:50: ele diria "não está lá" para toda
            # placa recém-criada, e a rodada inteira sairia como falha.
            conferido = await _no_harmonit_ao_vivo(texto)
            if conferido:
                await reg.registrar(body.lote, 3, "harmonit", "criado",
                                    id_externo=conferido.get("id"), **comum)
                fora["harmonit"] = {"acao": "criado", "id": conferido.get("id"),
                                    "verificado_relendo": True}
            else:
                msg = ("o Harmonit não recusou, mas a placa não aparece na "
                       "releitura")
                await reg.registrar(body.lote, 3, "harmonit", "falhou",
                                    erro=msg, **comum)
                await reg.registrar(body.lote, 3, "weso", "ignorado",
                                    erro="o Harmonit falhou antes", **comum)
                fora["harmonit"] = {"acao": "falhou", "erro": msg}
                fora["weso"] = {"acao": "ignorado",
                                "motivo": "o Harmonit falhou antes"}
                return fora

    # ── WESO ─────────────────────────────────────────────────────────────────
    try:
        ja_w = await _existe_na_weso(texto)
    except HTTPException as exc:
        msg = f"não consegui conferir na WESO: {exc.detail}"
        await reg.registrar(body.lote, 3, "weso", "falhou", erro=msg, **comum)
        fora["weso"] = {"acao": "falhou", "erro": msg}
        return fora

    if ja_w:
        acao = "confere_ok" if confere_apenas else "ja_existia"
        await reg.registrar(body.lote, 3, "weso", acao,
                            id_externo=ja_w.get("id"), **comum)
        fora["weso"] = {"acao": acao, "id": ja_w.get("id"),
                        "descricao_atual": ja_w.get("descricao")}
        return fora

    if confere_apenas:
        await reg.registrar(body.lote, 3, "weso", "confere_falta",
                            erro="não existe na WESO", **comum)
        fora["weso"] = {"acao": "confere_falta", "motivo": "não existe na WESO"}
        return fora

    if not doc:
        await reg.registrar(body.lote, 3, "weso", "falhou",
                            erro="sem documento do cliente", **comum)
        fora["weso"] = {"acao": "falhou", "erro": "sem documento do cliente"}
        return fora

    # 🚨 TRAVA: SÓ O DOCUMENTO vai para a WESO, nunca os dados do cliente.
    equipamento = {"placa": texto, "cliente": {"cnpjcpf": doc}}
    if body.descricao:
        equipamento["descricao"] = body.descricao
    if body.recipiente:
        equipamento["complemento"] = {"tipoEqp": TIPO_BANCADA}
    try:
        await weso_post("/Veiculos/Cadastro", {"equipamento": equipamento},
                        allow_409=True)
    except HTTPException as exc:
        # ⚠️ NÃO DESISTE NO ERRO. A WESO já gravou devolvendo erro HTML, e já
        # processou depois de estourar o tempo. Quem decide é a releitura.
        log.warning("operacoes: cadastro de %r devolveu erro: %s", texto, exc.detail)

    conferido = await _existe_na_weso(texto)
    if conferido:
        await reg.registrar(body.lote, 3, "weso", "criado",
                            id_externo=conferido.get("id"), **comum)
        fora["weso"] = {"acao": "criado", "id": conferido.get("id"),
                        "verificado_relendo": True}
    else:
        msg = "a WESO não recusou, mas a placa não aparece na releitura"
        await reg.registrar(body.lote, 3, "weso", "falhou", erro=msg, **comum)
        fora["weso"] = {"acao": "falhou", "erro": msg}
    return fora


# ── etapa 4: as OS ───────────────────────────────────────────────────────────
#
# 🚨 MOSTRA O QUE VAI SER GRAVADO, NÃO O QUE FOI DIGITADO. A prévia monta
# exatamente as mesmas operações que a gravação usa -- a montagem é uma função
# só, em `operacoes_os.montar`, e o cabeçalho é aplicado pela mesma função nos
# dois caminhos. Prévia que reconstrói o resultado por conta própria é prévia
# que mente, e o operador confia nela justamente por ser a última coisa que ele
# vê antes de escrever em dois sistemas.


@router.get("/modelos")
async def listar_modelos(_=Depends(requer_aba("operacoes"))):
    """O de-para modelo → produto: o seletor da regra 9."""
    return {"modelos": storage.listar_modelos_produto()}


async def _nascidas_no_lote(lote: str | None) -> set[str]:
    """As placas que ESTA rodada criou.

    🚨 É O QUE SEPARA OS DOIS ESTADOS. "Ainda não vinculado, porque a placa
    nasceu agora" e "não consegui ler a WESO" produziam o mesmo texto, e o
    segundo é o defeito da OS 16775. A tela sabe em qual está porque ela mesma
    criou a placa segundos antes -- o lote registrou `criado`. Sem isto,
    estaríamos adivinhando depois o que já sabíamos na hora.
    """
    if not lote:
        return set()
    return {eqp.chave(p["placa_gravada"]) for p in await reg.passos(lote)
            if p["acao"] == "criado" and p["placa_gravada"]}


# ── Tipo e Problema por NOME, não por id ────────────────────────────────────

async def _lista_do_harmonit(path: str) -> list[dict] | None:
    """Lista do Harmonit, ou None quando a chamada não respondeu.

    🚨 None É "NÃO SEI", e não autoriza recusar nada. É a diferença entre a rede
    ter falhado e o item ter sumido do cadastro -- só a segunda justifica parar
    a geração.
    """
    try:
        r = await harmonit_get(path, params={"empresaId": 98})
    except Exception as exc:
        log.warning("operacoes: lista %s indisponivel: %s", path, exc)
        return None
    d = r.get("data", r) if isinstance(r, dict) else r
    if isinstance(d, dict):
        d = d.get("lista") or d.get("itens") or []
    return list(d or [])


def _achar_por_codigo(lista: list[dict], codigo: str) -> dict | None:
    """O produto cujo CÓDIGO é o do termo, ou None.

    🔵 Decisão dele, 04/12: *"busca pelo código do termo"*, com a nota *"se nao
    encontrar, operador escolhe na tela mas informa ele"*.

    🚨 COMPARA TEXTO NORMALIZADO, NÃO NÚMERO. O termo traz `300031`, e o
    Harmonit já devolveu código como texto com zero à esquerda em outras listas
    desta aba. `int()` nos dois lados estouraria num código com letra, e
    comparar `"300031" == 300031` dá False calado -- que é o defeito de sempre:
    a busca não acha, ninguém vê erro, e o operador escolhe na mão achando que
    o termo não tinha código.
    """
    alvo = str(codigo or "").strip().lstrip("0").upper()
    if not alvo:
        return None
    for x in lista:
        for campo in ("codigo", "codigoProduto", "codigo_produto", "sku"):
            bruto = x.get(campo)
            if bruto is None:
                continue
            if str(bruto).strip().lstrip("0").upper() == alvo:
                return x
    return None


async def _extrair_venda(campos: dict, avisos: list[str]) -> dict:
    """A etapa 1 da Venda: o que o termo diz, e qual produto casou.

    🚨 UM ITEM, SEMPRE. 🔵 Ele descreveu a OS com um produto e uma quantidade
    (*"ENTREGA MATERIAL: 05 CARTÕES RFID | VENDA 349 | ..."*). Termo com dois
    itens não tem resposta certa: escolher um seria eu decidindo o que vai na OS
    do cliente. Então PARA e avisa.

    ⚠️ NÃO ESCREVE NADA e não cruza cliente -- mesma régua do resto do
    endpoint: a etapa 2 pede o cliente quando chegar nela.
    """
    itens = list(campos.get("itens") or [])
    avisos = list(avisos)

    if not itens:
        raise HTTPException(422,
            "Li o termo de venda e não achei nenhum item na tabela de "
            "CÓDIGO / DESCRIÇÃO / QTDE. Confira o documento.")
    if len(itens) > 1:
        quais = ", ".join(f"{i.get('codigo')} {i.get('descricao')}"
                          for i in itens[:4])
        raise HTTPException(400,
            f"Este termo tem {len(itens)} itens ({quais}). A OS de entrega "
            "leva UM produto e uma quantidade — não escolho qual. Gere uma "
            "venda por item, ou diga qual deve ir.")

    item = itens[0]
    produto = None
    # 🚨 `None` É "A LISTA NÃO RESPONDEU", e não é o mesmo que "não achei".
    # A primeira não autoriza dizer que o código não existe.
    lista = await _lista_do_harmonit("/Produto/ObterProdutos")
    if lista is None:
        avisos.append(
            "A lista de produtos do Harmonit não respondeu, então não pude "
            f"casar o código {item.get('codigo')!r} do termo. Escolha o produto "
            "na tela.")
    else:
        achado = _achar_por_codigo(lista, item.get("codigo"))
        if achado is None:
            avisos.append(
                f"Não achei no Harmonit nenhum produto com o código "
                f"{item.get('codigo')!r} que está no termo "
                f"({item.get('descricao')!r}). Escolha o produto na tela — e "
                "vale conferir o cadastro, porque o código vem do documento.")
        else:
            produto = {"id": achado.get("id"),
                       "codigo": achado.get("codigo"),
                       "descricao": achado.get("descricao") or achado.get("nome")}

    return {
        "perfil": "venda",
        # 🔵 *"Do termo, sempre"*: o número da venda sai do DOCUMENTO, não do
        # nome do arquivo. ⚠️ No exemplo dele o arquivo se chama "venda 349" e o
        # termo diz 439 -- e quem decide qual está certo é ele, não o código.
        "termo": campos.get("numero"),
        "data": campos.get("data"),
        "cliente_documento": campos.get("cliente_documento"),
        "item": item,
        # 🚨 O QUE CASOU APARECE NA TELA. 🔵 *"operador escolhe na tela mas
        # informa ele"*: sem mostrar qual produto casou, o operador gera a OS
        # sem saber se o código do termo virou o produto certo.
        "produto": produto,
        "itens": [],
        "sem_placas": True,
        "avisos_extracao": avisos,
    }


def _achar_por_nome(lista: list[dict], nome: str) -> int | None:
    alvo = oos.norm_desc(nome)
    for x in lista:
        for campo in ("descricao", "nome", "titulo"):
            if x.get(campo) and oos.norm_desc(x[campo]) == alvo:
                return x.get("id")
    return None


def _sem_acento_desc(item: dict) -> str:
    return oos._sem_acento(item.get("descricao") or "")


async def _conferir_ids_fixos() -> list[str]:
    """Os ids fixados em código ainda existem no catálogo do Harmonit?

    ⚠️ FALHA DE LEITURA NÃO ACUSA. Não saber é diferente de saber que sumiu, e
    aviso falso treina a equipe a ignorar aviso — é a regra de 19/08.
    """
    try:
        r = await harmonit_get("/Produto/ObterServicos",
                               params={"skip": 0, "take": 30,
                                       "search": "migra"})
    except Exception:
        log.info("operacoes: não deu para conferir os ids fixos no catálogo")
        return []
    vivos = (r.get("data") if isinstance(r, dict) else r) or []
    recado = cfg.conferir_taxa_de_migracao(vivos)
    return [recado] if recado else []


async def _resolver_cabecalho_por_nome(perfil: dict) -> tuple[dict, list[str]]:
    """{tipo_id, problema_id} resolvidos pelo NOME contra a lista viva.

    🚨 ID FIXO EM CÓDIGO APODRECE EM SILÊNCIO. Medido em 14/08: das 14 OS de
    manutenção que a casa abriu na mão, 7 usam `tipo = 55` -- que não está mais
    na lista de tipos do Harmonit. Se o painel tivesse nascido com aquele
    número, hoje estaria gravando um tipo morto sem ninguém perceber.

    Política: nome sumiu da lista => RECUSA, porque é apodrecimento e precisa de
    decisão humana. Lista não respondeu => usa o `*_id` do perfil e avisa,
    porque é transiente e travar a geração por causa de rede seria pior.
    """
    alvos = (("tipo_nome", "tipo_id",
              "/TipoOrdemServico/ObterListaTipoOrdemServico", "Tipo"),
             ("problema_nome", "problema_id", "/Problema/ObterProblemas",
              "Problema"))
    resolvido: dict[str, int] = {}
    avisos: list[str] = []
    for chave_nome, chave_id, path, rotulo in alvos:
        nome = perfil.get(chave_nome)
        if not nome:
            continue
        lista = await _lista_do_harmonit(path)
        if lista is None:
            resolvido[chave_id] = perfil.get(chave_id)
            avisos.append(
                f"A lista de {rotulo} do Harmonit não respondeu — usei o último "
                f"id conhecido para {nome!r}. Confira a OS gerada.")
            continue
        achado = _achar_por_nome(lista, nome)
        if achado is None:
            raise HTTPException(400,
                f"{rotulo} {nome!r} não existe mais na lista do Harmonit. "
                "Alguém renomeou ou removeu o cadastro — escolha o novo antes "
                "de gerar, em vez de eu mandar um id velho.")
        resolvido[chave_id] = achado
    return resolvido, avisos


def _aplicar_cabecalho(operacoes: list[dict], perfil: dict, cabecalho: dict,
                       body: "oos.MontarInput") -> None:
    """Aplica Tipo/Problema resolvidos, e a escolha da tela onde ela vale.

    ⚠️ A FINANCEIRA FICA DE FORA. Ela traz o próprio cabeçalho (Problema
    FINANCEIRO, situação Financeiro, técnico Karla) e sobrescrevê-lo com o
    Tipo/Problema da operação a transformaria noutra coisa.
    """
    for op in operacoes:
        if op.get("eh_financeira"):
            continue
        if cabecalho.get("tipo_id"):
            op["tipo_id"] = cabecalho["tipo_id"]
        if cabecalho.get("problema_id"):
            op["problema_id"] = cabecalho["problema_id"]
        # 🚨 A ESCOLHA DA TELA SÓ VENCE NOS PERFIS SEM TERMO. Num contrato o
        # problema é ditado pelo documento; deixar quem digita trocá-lo faria a
        # OS divergir do papel assinado.
        if body.problema_id and perfil.get("sem_termo"):
            op["problema_id"] = body.problema_id


# ── a leitura da WESO ────────────────────────────────────────────────────────

async def _ler_weso(body: "oos.MontarInput", perfil: dict) -> dict:
    """Séries, dados e recipientes -- com o custo que cada perfil justifica.

    🚨 AO VIVO SÓ NOS PERFIS SEM TERMO. O recipiente da manutenção nasce
    minutos antes da OS e o cache local só atualiza às 04:15 -- ler do cache ali
    devolveria "modelo nao localizado" para equipamento que existe. Nos perfis
    de contrato o cache basta: o termo demora dias, e pagar rede a cada geração
    não se justifica.

    🚨 UMA LEITURA SÓ, para a placa real E o recipiente juntos. Antes eram duas
    chamadas independentes, e cada uma que não achasse pela consulta exata caía
    na base inteira -- 16,65s cada. Uma geração de manutenção com recipiente
    ainda não criado levava 43s, perto do teto do nginx. Foi o erro visto em
    14/08.

    ⚠️ E POR ISSO O RECIPIENTE NÃO ENTRA NO `buscar_seriais` DA MANUTENÇÃO: a
    leitura ao vivo abaixo já traz série e modelo dele. No upgrade continua
    entrando, porque lá não há leitura ao vivo.
    """
    falhas: list[str] = []
    sufixo = perfil.get("placa_teste_sufixo")

    todas = [p.placa for p in body.placas]
    todas += [p.placa_entrada for p in body.placas if p.placa_entrada]
    if sufixo and not perfil.get("sem_termo"):
        todas += [eqp.placa_teste(p.placa, sufixo) for p in body.placas]
    seriais = await eqp.buscar_seriais(todas, falhas)

    dados: dict = {}
    recipientes: dict = {}
    if perfil.get("sem_termo"):
        alvos = [p.placa for p in body.placas]
        if sufixo:
            alvos += [eqp.placa_teste(p.placa, sufixo) for p in body.placas]
        lidos = await eqp.dados_das_placas(alvos, falhas)
        for p in body.placas:
            ch = eqp.chave(p.placa)
            if lidos.get(ch):
                dados[ch] = lidos[ch]
            if sufixo:
                rec = lidos.get(eqp.chave_recipiente(p.placa, sufixo))
                if rec:
                    recipientes[ch] = rec
    elif sufixo:
        # Upgrade: o recipiente é criado junto com o termo, então o cache basta
        # -- monta o mesmo formato a partir dele.
        for p in body.placas:
            pt = eqp.placa_teste(p.placa, sufixo)
            serie = eqp.serie_de(seriais, pt)
            recipientes[eqp.chave(p.placa)] = {
                "descricao": eqp.descricao_da_placa(pt),
                "modelo": eqp.modelo_da_placa(pt),
                "serie": None if serie == eqp.MARCADOR_NAO_LOCALIZADO else serie,
            }

    # 🚨 PLACA FORA DO CACHE VAI AO VIVO, uma a uma. O cache atualiza as 04:15
    # e envelhece dentro do dia -- a etapa 3 acabou de criar a placa, e sem isto
    # a etapa 4 diria "sem equipamento" para um veiculo que tem.
    dados = await eqp.completar_do_vivo(todas, dados, falhas)

    return {"seriais": seriais, "dados": dados, "recipientes": recipientes,
            "falhas": falhas}


async def _preparar(body: "oos.MontarInput"):
    """Tudo que a montagem precisa. Não escreve em lugar nenhum."""
    if body.perfil not in cfg.PERFIS:
        raise HTTPException(400, f"Tipo de operação desconhecido: {body.perfil}")
    perfil = cfg.PERFIS[body.perfil]

    # ---- A VENDA NÃO PASSA PELA MÁQUINA DE CONTRATO -------------------------
    #
    # 🚨 DOIS MOTIVOS MEDIDOS, e cada um sozinho já bastaria:
    #
    #   1. `sem_placas`. A Venda é o único perfil sem veículo. A guarda logo
    #      abaixo recusa lote sem placa, e `alocar_itens_por_placa` distribui
    #      item POR PLACA -- sem nenhuma, não há onde alocar.
    #   2. O item dela não é item de termo de contrato. `resolver_vinculos`
    #      casa a descrição contra o catálogo de serviços para decidir
    #      comodato, cobrança e vínculo. "CARTAO RFID" não é serviço
    #      contratado: ele voltaria como PENDENTE, e a tela mandaria o operador
    #      consertar um vínculo que não existe.
    #
    # ⚠️ O CABEÇALHO CONTINUA SENDO RESOLVIDO PELO NOME, igual a todos os
    # outros: é ele que impede o perfil de gravar um `tipo_id` que apodreceu no
    # Harmonit, e a Venda não tem isenção disso.
    if perfil.get("venda"):
        cabecalho, avisos_cab = {}, []
        if perfil.get("tipo_nome") or perfil.get("problema_nome"):
            cabecalho, avisos_cab = await _resolver_cabecalho_por_nome(perfil)
        return {"perfil": perfil, "alocacao": [], "itens_financeiro": [],
                "resolvidos": [], "ctx": {"seriais": {}, "recipientes": {},
                                          "dados": {}, "falhas": []},
                "avisos": [oos.aviso(t) for t in avisos_cab],
                "pendentes": [], "descartados": [], "ocultados": [],
                "cabecalho": cabecalho,
                # 🔵 A descrição que ele ditou leva a razão social do cliente.
                # 🚨 RESOLVIDA PELO SERVIDOR, nunca pela tela: nome que viaja da
                # tela pode não ser o do `cliente_id` que vai na OS.
                "cliente_nome": await _nome_do_cliente(body.cliente_id)}

    if not body.placas:
        raise HTTPException(400, "Nenhuma placa foi informada.")

    # 🚨 TUDO VIRA {texto, placa} AQUI. Lista misturada -- uns dicts, outros
    # strings -- seria pior que qualquer um dos dois: quem consome teria de
    # adivinhar item a item. O que não sabe de placa entra com `placa: None`,
    # que é a marca honesta de "isto é do lote".
    def _globais(textos):
        return [oos.aviso(t) for t in textos]

    body.placas, _dedup = oos.dedup_placas(body.placas)
    avisos = _globais(_dedup)
    resolvidos, pendentes, descartados, ocultados = \
        await oos.resolver_vinculos(body.itens, perfil_chave=body.perfil)

    # 🚨 SEPARA ANTES DE ALOCAR. A alocação por placa vale só para o que vai na
    # OS operacional; distribuir item de cobrança pelas placas o faria aparecer
    # nas DUAS OS -- que é o que a regra 7 acabou de proibir ao tirar o
    # `nas_duas`.
    itens_operacional, itens_financeiro = oos.separar_itens(perfil, resolvidos)
    alocacao, avisos_aloc = oos.alocar_itens_por_placa(
        itens_operacional, body.placas)
    avisos.extend(_globais(avisos_aloc))
    if descartados:
        avisos.append(oos.aviso(
            "Itens marcados NÃO CONTRATADO ou NÃO POSSUI no termo, fora da OS: "
            + "; ".join(descartados)))
    # 🔵 24/09: quem gera precisa ver POR QUE um item com valor no termo saiu
    # zerado -- silêncio aqui pareceria defeito de extração.
    do_cliente = [i["descricao"] for i in resolvidos if i.get("aquisicao_do_cliente")]
    if do_cliente:
        avisos.append(oos.aviso(
            "Aquisição do cliente (já é dele, não devolve e não é cobrado): "
            + "; ".join(do_cliente) + ". Vai na financeira com valor zero."))
    # 🚨 OCULTO NÃO PODE SER MUDO. Era a única forma de um item do termo
    # desaparecer da OS sem deixar rastro na tela -- e foi por ela que os
    # R$ 131,74 do termo 8848 saíram da financeira em 25/08. O texto diz onde
    # se desfaz, porque quem lê o aviso é quem acabou de marcar o vínculo.
    if ocultados:
        avisos.append(oos.aviso(
            "Itens com vínculo marcado OCULTO, fora das DUAS OS: "
            + "; ".join(ocultados)
            + " — se algum deles tem valor no termo, a cobrança não vai sair. "
              "Conserte em Vínculos ligando o item ao catálogo."))

    ctx = await _ler_weso(body, perfil)
    # 🚨 A FALHA DE LEITURA VIRA AVISO NA TELA, NÃO SUMIÇO NO LOG. Não bloqueia
    # -- continua valendo "lacuna é melhor que apagar" -- mas a pessoa vê antes
    # de clicar em Gerar.
    # As falhas de leitura são do LOTE, não de uma placa: "a base da WESO
    # mudou no meio da leitura", "sem tempo para consultar". Ficam globais.
    avisos.extend(_globais(ctx["falhas"]))

    # Sem "entrará" plausível, não inventa: o recipiente duvidoso é descartado
    # com aviso, e a OS sai sem o equipamento em vez de com um errado.
    ctx["recipientes"], avisos_rec = oos.conferir_recipientes(
        body, perfil, ctx["recipientes"])
    avisos.extend(avisos_rec)   # já vêm com a placa
    avisos.extend(_globais(
        oos.aviso_cobranca_sem_motivo(body, perfil, resolvidos)))

    cabecalho, avisos_cab = {}, []
    if perfil.get("tipo_nome") or perfil.get("problema_nome"):
        cabecalho, avisos_cab = await _resolver_cabecalho_por_nome(perfil)
        avisos.extend(_globais(avisos_cab))

    # 🚨 A GUARDA DO ID FIXO, E ELA É CHAMADA DE VERDADE. A do serviço 6967,
    # escrita em 21/08 com o mesmo propósito, nunca foi chamada em produção --
    # um grep pelos chamadores devolve só testes. Guarda que ninguém chama é
    # comentário caro.
    #
    # ⚠️ Custa UMA leitura do catálogo, e só quando o termo trouxe a taxa. Sem
    # taxa no termo não há id para apodrecer, e a chamada não acontece.
    if any(_sem_acento_desc(i) in cfg.ITENS_COM_ID_FIXO for i in resolvidos):
        avisos.extend(_globais(await _conferir_ids_fixos()))

    return {"perfil": perfil, "alocacao": alocacao,
            "itens_financeiro": itens_financeiro, "resolvidos": resolvidos,
            "ctx": ctx, "avisos": avisos, "pendentes": pendentes,
            "descartados": descartados, "ocultados": ocultados,
            "cabecalho": cabecalho}


def _montar_tudo(body: "oos.MontarInput", pre: dict) -> list[dict]:
    """A montagem, idêntica na prévia e na gravação."""
    operacoes = oos.montar(body, pre["perfil"], pre["alocacao"],
                           pre["itens_financeiro"], pre["resolvidos"],
                           pre["ctx"]["seriais"], pre["ctx"]["recipientes"],
                           pre["ctx"]["dados"],
                           # 🆕 04/12: só a Venda usa; os outros 13 perfis
                           # recebem vazio e nada muda para eles.
                           pre.get("cliente_nome", ""))
    _aplicar_cabecalho(operacoes, pre["perfil"], pre["cabecalho"], body)
    # 🔵 17/11, DECISÃO DELE: *"nenhuma OS de retirada pode ter item de comodato
    # flegado"*. A regra mora no `operacoes_retirada` porque a tela velha
    # (`os_router`) tem a dela e precisa da MESMA -- *"1 regra só para as duas,
    # evitar lixo"*.
    # 🚨 DEPOIS DO CABEÇALHO, que é quem fecha o `tipo_id`, e DENTRO da
    # montagem, que a prévia e a gravação dividem (o selo "comodato" aparece na
    # prévia: regra só na gravação faria a tela mentir).
    operacoes = retirada.aplicar(operacoes)
    # 🆕 09/12 (P3): a OP de rescisão com aviso leva a data de previsão
    # (geração + dias concedidos − 1). Aqui, e não só na gravação: a prévia
    # mostra a mesma data que será gravada.
    # 🆕 16/12: só o aviso CUMPRIDO empurra; o pago (retirada imediata) nasce com a data de criação.
    return oos.aplicar_previsao_da_rescisao(operacoes, pre["resolvidos"],
                                            modo=_modo_do_aviso(body, pre))


def _modo_do_aviso(body: "oos.MontarInput", pre: dict) -> str | None:
    return oos.modo_valido(body.aviso_modo, pre["perfil"].get("tipo_id"))


async def _estado_das_placas(body: "oos.MontarInput", ctx: dict) -> list[dict]:
    """Por placa: tem modelo? se não, POR QUÊ, e precisa de seletor?"""
    nascidas = await _nascidas_no_lote(body.lote)
    houve_falha = bool(ctx["falhas"])
    saida = []
    for p in body.placas:
        d = ctx["dados"].get(eqp.chave(p.placa)) or {}
        modelo = d.get("modelo") or eqp.modelo_da_placa(p.placa)
        linha = {"placa": p.placa, "veiculo": p.veiculo,
                 "modelo_na_weso": modelo,
                 "modelo_escolhido": p.modelo_escolhido,
                 "precisa_escolher": False, "motivo": None, "recado": None}
        if not modelo:
            motivo = oos.motivo_sem_equipamento(p.placa, nascidas, houve_falha)
            linha["motivo"] = motivo
            linha["recado"] = oos.RECADO_SEM_EQUIPAMENTO[motivo]
            # 🚨 NÃO SE INVENTA. Sem escolha, a OS sai com o marcador e sem
            # material -- que é visível -- em vez de um modelo plausível e
            # errado, que não é.
            linha["precisa_escolher"] = not p.modelo_escolhido
        saida.append(linha)
    return saida


# ── as OS que já existem: duplicidade (C1, N1) e o Histórico (C2) ────────────
#
# 🆕 23/09, da auditoria "mostrado × real". Medido nas 131 OS do registro:
#   - o termo 8872 gerou 11 OS DUAS VEZES no mesmo lote, com 3 min de
#     diferença, e o 8883 gerou em dois lotes, em dias seguidos;
#   - 13 OS que o Histórico mostrava "criado" não existiam mais no Harmonit.
# O registro sabia o que CRIOU e nunca o que EXISTE. Estas funções perguntam.

# Lotes com geração em andamento NESTE processo (o serviço roda 1 worker).
# Fecha o duplo envio que chega antes de a primeira geração registrar nada.
_gerando: set[str] = set()


async def _os_no_harmonit(os_id: int) -> dict:
    """{"estado": "existe"|"apagada"|"nao_conferida", "numero", "status"}.

    🚨 "NÃO CONSEGUI LER" NÃO É "APAGADA". Só a resposta do Harmonit dizendo
    que a OS não foi encontrada vira `apagada`; qualquer outra falha fica
    `nao_conferida` -- chamar de apagada uma OS que existe esconderia
    exatamente a duplicidade que a trava existe para mostrar.
    """
    try:
        r = await harmonit_get("/OrdemServico/ObterOrdemServico",
                               params={"osId": os_id})
    except HTTPException as exc:
        if "não encontrada" in str(exc.detail).lower():
            return {"estado": "apagada", "numero": None, "status": None}
        return {"estado": "nao_conferida", "numero": None, "status": None}
    except Exception:
        return {"estado": "nao_conferida", "numero": None, "status": None}
    d = r.get("data") if isinstance(r, dict) and "data" in r else r
    if isinstance(d, list):
        d = d[0] if d else None
    if not d:
        return {"estado": "nao_conferida", "numero": None, "status": None}
    return {"estado": "existe", "numero": d.get("numeroOrdem"),
            "status": d.get("statusStr")}


async def _conferir_varias(os_ids: list[int]) -> dict[int, dict]:
    """Confere várias OS em paralelo, no máximo 6 de cada vez."""
    limite = asyncio.Semaphore(6)

    async def _uma(i):
        async with limite:
            return i, await _os_no_harmonit(i)
    return dict(await asyncio.gather(*(_uma(i) for i in os_ids)))


async def _ja_gerado(body: "oos.MontarInput", perfil: dict) -> dict | None:
    """N1: as OS que ESTE termo já gerou em OUTRO lote, e se ainda existem.

    None quando não se aplica: perfil sem termo (manutenção, ressarcimento
    sem termo) não tem número de termo para comparar.
    """
    if perfil.get("sem_termo") or not (body.termo or "").strip():
        return None
    anteriores = await reg.os_criadas(termo=body.termo.strip(),
                                      exceto_lote=body.lote)
    if not anteriores:
        return None
    estados = await _conferir_varias([a["os_id"] for a in anteriores])
    saida = {"termo": body.termo.strip(), "existentes": [], "apagadas": 0,
             "nao_conferidas": 0}
    for a in anteriores:
        e = estados.get(a["os_id"]) or {"estado": "nao_conferida"}
        if e["estado"] == "apagada":
            saida["apagadas"] += 1
            continue
        if e["estado"] == "nao_conferida":
            saida["nao_conferidas"] += 1
        saida["existentes"].append({
            "numero": e.get("numero"), "os_id": a["os_id"],
            "quando": a["criado_em"], "usuario": a["usuario"],
            "perfil": (cfg.PERFIS.get(a["perfil"]) or {}).get("label", a["perfil"]),
            "placa": a["placa_gravada"], "conferida": e["estado"] == "existe"})
    # Todas apagadas: só informa, não trava.
    saida["trava"] = bool(saida["existentes"])
    return saida


@router.post("/os/previa")
async def previa_os(body: oos.MontarInput, _=Depends(requer_aba("operacoes"))):
    """O que SERÁ gravado. Não escreve nada."""
    pre = await _preparar(body)
    estado = await _estado_das_placas(body, pre["ctx"])
    operacoes = _montar_tudo(body, pre)
    # 🆕 09/12: o serviço do cabeçalho que a geração vai RECUSAR aparece já na
    # prévia, com o mesmo texto -- a operadora corrige antes de clicar em gerar.
    recusa = cfg.recusa_de_servico(body.perfil, body.produto_servico_id)
    falta_aviso = oos.falta_escolher_o_aviso(operacoes, pre["resolvidos"],
                                             _modo_do_aviso(body, pre))
    return {
        "perfil": body.perfil, "label": pre["perfil"]["label"],
        "operacoes": operacoes,
        "placas": estado,
        "avisos": ([recusa] if recusa else []) + pre["avisos"],
        # ⚠️ VÍNCULO PENDENTE NÃO É AVISO, É BLOQUEIO: item do termo sem vínculo
        # viraria OS sem o item, em silêncio.
        "pendentes": pre["pendentes"],
        "descartados": pre["descartados"],
        # ⚠️ Já vai como aviso em `avisos`; o campo existe para quem quiser
        # tratar diferente sem ter de reconhecer o item pelo texto do recado.
        "ocultados": pre["ocultados"],
        "falhas_de_leitura": pre["ctx"]["falhas"],
        # ⚠️ A PRÉVIA MOSTRA O MESMO TEXTO QUE SERÁ GRAVADO. Se ela rederivasse
        # o contexto de outro jeito, a pessoa conferiria uma coisa e o Harmonit
        # receberia outra -- prévia que diverge da gravação é pior que não ter.
        # 🔵 09/12 (P4): a Solução Técnica NÃO leva mais os passos do
        # checklist -- o checklist vive no card (MoviZap). Fica contexto + OBS.
        "solucao_tecnica_preview": oos.formatar_solucao_tecnica(
            oos.contexto_da_os(body.solucao_tecnica, pre["resolvidos"],
                               _modo_do_aviso(body, pre)),
            body.observacao, ""),
        # 🆕 16/12: aviso pago × cumprido. `falta_escolher` BLOQUEIA, como o vínculo pendente.
        "aviso": {"dias": oos.dias_concedidos_do_aviso(pre["resolvidos"]),
                  "modo": _modo_do_aviso(body, pre),
                  "falta_escolher": falta_aviso,
                  "retirada_em": next((o["data_previsao"] for o in operacoes
                                       if o.get("data_previsao")), None)},
        "pode_gerar": not pre["pendentes"] and not recusa and not falta_aviso,
        # 🆕 23/09 (N1): o que este termo já gerou noutro lote. Com `trava`,
        # a tela exige a confirmação e o `/os/gerar` recusa sem ela.
        "ja_gerado": await _ja_gerado(body, pre["perfil"]),
    }


async def _criar_uma_os(op: dict, solucao: str,
                        numero_na_descricao: bool = False) -> tuple[dict, int | None]:
    """Cria UMA OS no Harmonit: cabeçalho, materiais e técnico.

    ⚠️ NÃO LEVANTA. Erro vira campo do resultado, para uma OS que falha não
    derrubar as outras do mesmo termo.
    """
    # 🆕 10/12 (D21, dele): a OS nasce na etapa do mapa do MoviZap e, criada,
    # o MoviZap é avisado (`nascimento_movizap`, o MESMO da outra geração).
    await nascimento_movizap.aplicar_etapa_inicial(op)
    payload = {
        "id": 0, "empresaId": 98, "clienteId": op["cliente_id"],
        "tipoId": op.get("tipo_id"), "problemaId": op["problema_id"],
        "situacaoId": op["situacao_id"],
        "produtoServicoId": op["produto_servico_id"],
        "prioridadeId": op["prioridade_id"],
        "descricaoDetalhada": op["descricao"], "solucaoTecnica": solucao,
    }
    # 🆕 09/12 (P3): só a OP de rescisão com aviso traz a previsão; sem ela o
    # campo não vai e o Harmonit põe a data de criação, como sempre.
    if op.get("data_previsao"):
        payload["dataPrevisaoEntrega"] = op["data_previsao"]
    try:
        r = await harmonit_post("/OrdemServico/SalvarOrdemServico", payload)
    except HTTPException as exc:
        return ({"placa": op["placa"], "rotulo": op.get("rotulo"),
                 "ok": False, "erro": exc.detail}, None)
    os_id, numero = r.get("id"), r.get("numeroOrdem")

    # 🚨 O NÚMERO DA PRÓPRIA OS NA DESCRIÇÃO custa uma SEGUNDA chamada -- por
    # isso não se faz nos perfis de contrato. Na manutenção o usuário pediu
    # igual à mão (as 14 OS abertas manualmente terminam com `O.S: nnnnn`),
    # aceitando a demora com a caixa de progresso.
    #
    # ⚠️ Regravar com `id` ATUALIZA, não duplica -- medido em 14/08 na OS de
    # teste 16755. É um save COMPLETO, então o payload vai inteiro: mandar só a
    # descrição limparia o resto.
    if numero_na_descricao and os_id and numero:
        nova = f"{op['descricao']} | O.S: {numero}"
        try:
            await harmonit_post("/OrdemServico/SalvarOrdemServico",
                                {**payload, "id": os_id, "numeroOrdem": numero,
                                 "descricaoDetalhada": nova})
            op["descricao"] = nova
        except HTTPException as exc:
            log.warning("operacoes: OS %s -- nao gravei o numero na descricao: %s",
                        numero, exc.detail)

    materiais_ok, materiais_erro = [], []
    for mat in op["materiais"]:
        try:
            await harmonit_post("/OrdemServico/SalvarMaterialOrdemServico", {
                "id": 0, "empresaId": 98, "osId": os_id,
                "produtoId": mat["harmonit_id"],
                "quantidade": mat.get("quantidade", 1),
                "valor": mat["valor_unitario"], "cobrar": mat["cobrar"],
                "comodato": mat["comodato"]})
            materiais_ok.append(mat["descricao"])
        except HTTPException as exc:
            materiais_erro.append(f"{mat['descricao']}: {exc.detail}")

    tecnico = None
    if op.get("tecnico_id"):
        try:
            await harmonit_post("/OrdemServico/SalvarTecnicoOrdemServico",
                                {"id": 0, "empresaId": 98, "osId": os_id,
                                 "tecnicoId": op["tecnico_id"]})
            tecnico = op["tecnico_id"]
        except HTTPException as exc:
            materiais_erro.append(f"técnico {op['tecnico_id']}: {exc.detail}")

    await nascimento_movizap.avisar_nascimento(op, os_id, numero)
    return ({"placa": op["placa"], "rotulo": op.get("rotulo"),
             "os_id": os_id, "numero_ordem": numero, "ok": True,
             "materiais_ok": materiais_ok, "materiais_erro": materiais_erro,
             "tecnico": tecnico}, numero)


@router.post("/os/gerar")
async def gerar_os(body: oos.MontarInput, _=Depends(requer_aba("operacoes"))):
    """Grava as OS no Harmonit. ESCREVE."""
    if not body.confirmar:
        raise HTTPException(400,
            "A geração exige confirmação explícita. Use a prévia para conferir "
            "e mande `confirmar` quando for gravar.")

    # 🆕 23/09 (C1): UM LOTE GERA UMA VEZ. O 8872 gerou 11 OS duas vezes no
    # mesmo lote, com 3 minutos de diferença -- e alguém teve de apagar à mão.
    # Duas travas: a de memória pega o segundo envio que chega ANTES de o
    # primeiro registrar qualquer coisa; a do registro pega o que chega depois.
    if body.lote:
        if body.lote in _gerando:
            raise HTTPException(409,
                "Esta rodada já está gerando as OS. Aguarde o resultado — "
                "enviar de novo duplicaria.")
        ja = await reg.os_criadas(lote=body.lote)
        if ja:
            raise HTTPException(409,
                f"Esta rodada já gerou {len(ja)} OS — gerar de novo duplicaria. "
                "Confira no Histórico de Operações; para gerar outra vez, "
                "comece uma rodada nova.")

    pre = await _preparar(body)
    # 🆕 09/12: SEM SERVIÇO VÁLIDO NO CABEÇALHO, NADA É CRIADO. O termo 8973
    # (08/12) saiu com `produto_servico_id: 0`: o Harmonit recusou a OP e a
    # FINANCEIRA nasceu sozinha, porque a geração cria a FIN mesmo com todas as
    # OP falhas. A recusa vem ANTES da primeira escrita -- nenhuma OS sai.
    recusa = cfg.recusa_de_servico(body.perfil, body.produto_servico_id)
    if recusa:
        raise HTTPException(422, recusa)
    # 🆕 16/12: rescisão com aviso prévio sem dizer se é pago ou cumprido NÃO GERA.
    if oos.falta_escolher_o_aviso(_montar_tudo(body, pre), pre["resolvidos"],
                                  _modo_do_aviso(body, pre)):
        raise HTTPException(422, oos.PEDIDO_DO_AVISO)
    # ⚠️ PENDENTE BLOQUEIA. Item do termo sem vínculo sairia da OS em silêncio,
    # e OS incompleta ninguém percebe até a cobrança não bater.
    if pre["pendentes"]:
        raise HTTPException(422,
            "Há itens do termo sem vínculo no catálogo do Harmonit — a OS "
            "sairia sem eles, e ninguém veria: " + "; ".join(pre["pendentes"]))

    # 🆕 23/09 (N1): o termo que já gerou NOUTRO lote só gera de novo com a
    # confirmação explícita. A tela pede; aqui é a garantia -- quem chamar a
    # rota sem passar pela tela esbarra do mesmo jeito.
    dup = await _ja_gerado(body, pre["perfil"])
    if dup and dup["trava"] and not body.confirmar_duplicado:
        nums = ", ".join(str(e["numero"] or f"id {e['os_id']}")
                         for e in dup["existentes"])
        raise HTTPException(409,
            f"O termo {dup['termo']} já gerou {len(dup['existentes'])} OS que "
            f"ainda existem ({nums}). Para gerar de novo, confirme na prévia.")
    # 🆕 09/12: "só as operacionais" é para o termo que JÁ gerou a financeira
    # (o retroativo do 8973). Em termo novo, seria OP sem FIN.
    if body.so_operacionais and not (dup and dup["trava"]):
        raise HTTPException(422,
            "\"Gerar só as operacionais\" vale apenas para termo que já gerou OS "
            "antes -- num termo novo a financeira ficaria de fora.")

    if body.lote:
        _gerando.add(body.lote)
    try:
        return await _gravar_as_os(body, pre)
    finally:
        _gerando.discard(body.lote)


async def _gravar_as_os(body: "oos.MontarInput", pre: dict) -> dict:
    """A gravação de fato. Só é chamada por `gerar_os`, depois das travas."""
    operacoes = _montar_tudo(body, pre)
    contexto_base = oos.contexto_da_os(body.solucao_tecnica, pre["resolvidos"],
                                       _modo_do_aviso(body, pre))
    obs_base = body.observacao
    numero_na_desc = bool(pre["perfil"].get("numero_na_descricao"))

    # 🚨 FASE DUPLA. Operacionais primeiro, colhendo os números; a financeira
    # depois, citando esses números na solução técnica. Assim ela aponta as OS
    # de instalação/serviço geradas pelo mesmo termo -- que é o que faz a
    # cobrança ser conferível placa a placa.
    operacionais = [o for o in operacoes if not o.get("eh_financeira")]
    financeiras = [o for o in operacoes if o.get("eh_financeira")]
    if body.so_operacionais:
        financeiras = []  # 09/12: a FIN deste termo já existe (ver `gerar_os`)

    criadas, numeros = [], []
    for op in operacionais:
        # 🔵 09/12 (P4): sem os passos do checklist (ver a prévia).
        solucao = oos.formatar_solucao_tecnica(contexto_base, obs_base, "")
        resultado, numero = await _criar_uma_os(op, solucao, numero_na_desc)
        criadas.append(resultado)
        if numero:
            numeros.append(str(numero))

    for fin in financeiras:
        nums = ", ".join(f"nº {n}" for n in numeros) or "(nenhuma)"
        agora = datetime.now().strftime("%d/%m/%Y %H:%M")
        solucao_fin = (f"[{agora}] {len(numeros)} OS de instalação/serviço "
                       f"geradas neste termo: {nums}")
        resultado, _n = await _criar_uma_os(fin, solucao_fin)
        criadas.append(resultado)

    # 🆕 23/09 (C3): O SEMÁFORO NASCE AQUI, uma vez, e a tela e o registro
    # leem o mesmo. Antes a OS com material recusado voltava `ok` e era
    # gravada `criado` -- a tela dizia "N OS criadas" em verde e o Histórico
    # dizia o mesmo, para uma OS que saiu faltando item.
    for r in criadas:
        r["semaforo"] = ("vermelho" if not r.get("ok")
                         else "amarelo" if r.get("materiais_erro") else "verde")

    if body.lote:
        for r in criadas:
            acao = {"verde": "criado", "amarelo": "criado_incompleto",
                    "vermelho": "falhou"}[r["semaforo"]]
            erro = r.get("erro")
            if r["semaforo"] == "amarelo":
                erro = "materiais recusados: " + "; ".join(r["materiais_erro"])
            await reg.registrar(
                body.lote, 4, "harmonit", acao,
                placa_gravada=r.get("placa"), descricao=r.get("rotulo"),
                id_externo=r.get("os_id"), erro=erro)

    if body.lote:
        await reg.encerrar(body.lote)

    pendencias = await _gravar_pendencias(body, pre, operacionais, criadas)

    # 🆕 16/09: corrige o tipo do veículo na WESO, DEPOIS de saber quais OS
    # saíram bem. Ver `_corrigir_tipos_veiculo` -- nunca levanta.
    tipos_com_falha = await _corrigir_tipos_veiculo(body.placas, criadas)

    return {"criadas": criadas, "avisos": pre["avisos"],
            "pendencias": pendencias,
            "falhas_de_leitura": pre["ctx"]["falhas"],
            "total": len(criadas),
            "com_erro": sum(1 for r in criadas if not r.get("ok")),
            "com_incompleto": sum(1 for r in criadas
                                  if r.get("semaforo") == "amarelo"),
            "tipos_com_falha": tipos_com_falha}


def _placas_para_corrigir_tipo(placas: list["oos.PlacaOS"],
                               criadas: list[dict]) -> list[tuple[int, int]]:
    """(weso_veiculo_id, código) de cada placa que precisa da correção.

    Só entra quem tem os dois dados (a etapa 3 devolveu o id da WESO E a tela
    tinha um tipo escolhido) E cuja OS operacional saiu com `ok`. Corrigir
    tipo de veículo cuja OS nem existe é mexer numa operação que não terminou
    no Harmonit. A financeira tem `placa == "(financeira)"`
    (`montar_financeira`) -- nunca casa com placa real, então não precisa de
    filtro à parte para ela.
    """
    ok_por_placa = {r["placa"] for r in criadas if r.get("ok")}
    saida = []
    for p in placas:
        if not p.weso_veiculo_id or not p.tipo_veiculo:
            continue
        if p.placa not in ok_por_placa:
            continue
        codigo = cfg.resolver_tipo_veiculo(p.tipo_veiculo)
        if codigo is None:
            continue
        saida.append((p.weso_veiculo_id, codigo))
    return saida


async def _corrigir_tipos_veiculo(placas: list["oos.PlacaOS"],
                                  criadas: list[dict]) -> int:
    """Manda o `PUT /Veiculos/Atualizar` de cada placa pendente. Devolve
    quantas falharam.

    🚨 NUNCA LEVANTA. É pedido explícito do usuário: falhar aqui não pode
    virar erro na geração de OS, que já aconteceu e é o que importa. Por isso
    o `except` é largo (não só `HTTPException`, que é o que os outros pontos
    deste arquivo usam) e por placa, não em bloco -- uma falha não impede a
    correção das outras.
    """
    falhas = 0
    for veiculo_id, codigo in _placas_para_corrigir_tipo(placas, criadas):
        try:
            await weso_post("/Veiculos/Atualizar",
                            {"veiculo_id": veiculo_id, "tipo_eqp": codigo})
        except Exception:
            log.warning("operacoes: nao corrigi o tipo do veiculo %s (codigo %s)",
                       veiculo_id, codigo, exc_info=True)
            falhas += 1
    return falhas


async def _gravar_pendencias(body: "oos.MontarInput", pre: dict,
                             operacionais: list[dict],
                             criadas: list[dict]) -> list[dict]:
    """Grava o que a rotina (F5) vai ter de terminar depois.

    🚨 QUEM SABE É QUEM GEROU. Seis horas depois, a rotina não tem como saber
    qual OS estava esperando qual recipiente -- deduzir pela descrição é frágil
    e falha calado, que é a família de defeito mais cara deste projeto.

    Só OS criada com sucesso vira pendência: uma OS que falhou não deixou nada
    pendente, deixou um erro, e esse já está no registro do lote.

    Os quatro casos vêm do PERFIL, nunca do nome da placa:
      `libera_serie` .......... recipiente a devolver e apagar
      `desativa_apos_oficina` . rescisão e ressarcimento
      `vincula_apos_oficina` .. substituição, a única que vincula
    """
    perfil = pre["perfil"]
    recipientes = pre["ctx"]["recipientes"]
    pendencias: list[dict] = []

    # As criadas vêm na MESMA ordem das operacionais -- a financeira entra
    # depois, e por isso `criadas` é cortado no tamanho de `operacionais`.
    for op, criada in zip(operacionais, criadas):
        if not criada.get("ok"):
            continue

        caso = None
        if perfil.get("libera_serie") and perfil.get("placa_teste_sufixo"):
            caso = "recipiente"
        elif perfil.get("vincula_apos_oficina"):
            caso = "substituicao"
        elif perfil.get("desativa_apos_oficina"):
            caso = ("ressarcimento" if perfil.get("hibrida") else "rescisao")
        # 🆕 23/09: no termo novo de transferência o caso é da OS, não do
        # perfil -- só a placa que RESCINDE devolve o equipamento ao estoque.
        caso = caso or op.get("caso_rotina")
        if not caso:
            continue

        rec = recipientes.get(eqp.chave(op.get("placa") or "")) or {}
        # ⚠️ Na substituição a OS de RETIRADA é a que carrega a pendência: é
        # dela que sai o equipamento. A de instalação recebe, e recebe pela
        # mesma linha -- por isso `placa_entrada` viaja junto.
        if caso == "substituicao" and op.get("rotulo") != "Retirada":
            continue

        entrada = next((p.placa_entrada for p in body.placas
                        if p.placa == op.get("placa")), None)
        novo = await esp.registrar(
            lote=body.lote, perfil=body.perfil, caso=caso,
            os_id=criada.get("os_id"), numero_os=criada.get("numero_ordem"),
            placa=op.get("placa") or "", placa_entrada=entrada,
            recipiente_placa=(eqp.placa_teste(op.get("placa") or "",
                                              perfil["placa_teste_sufixo"])
                              if perfil.get("placa_teste_sufixo") else None),
            veiculo_id=rec.get("veiculo_id"),
            rastreador_id=rec.get("rastreador_id"))
        if novo:
            pendencias.append({"id": novo, "caso": caso,
                               "placa": op.get("placa"),
                               "numero_os": criada.get("numero_ordem")})
    return pendencias


@router.get("/pendencias")
async def listar_pendencias(caso: str | None = Query(None),
                            _=Depends(requer_aba("operacoes"))):
    """O que a rotina ainda deve, e o que ela desistiu de tentar."""
    return {"pendentes": await esp.pendentes(caso), "resumo": await esp.resumo(),
            "teto_tentativas": esp.TETO_TENTATIVAS}


@router.post("/rotina/rodar")
async def rodar_rotina(caso: str | None = Query(None),
                       _=Depends(requer_aba("operacoes"))):
    """Roda uma passada da rotina agora, sem esperar as 6 h.

    ⚠️ MESMA FUNÇÃO DO LAÇO. Um caminho manual que faça algo diferente do
    automático é um caminho que ninguém testa de verdade -- e o que se prova
    clicando deixa de valer para o que roda de madrugada.
    """
    return await rot.rodar(caso)


# ── apoio da etapa 4: as listas que os seletores consomem ───────────────────
#
# 🚨 PREFIXO PRÓPRIO, e não é preciosismo. As equivalentes do `os_router`
# exigem `gerar_os` — quem tem só `operacoes` toma 403 nas três, e isso só
# apareceria ao usar a tela. Aqui elas nascem sob `operacoes`, e quando as
# telas velhas saírem (F7) nenhuma rota desta aba muda de endereço.


@router.get("/placas/do-cliente")
async def placas_do_cliente(cliente_harmonit_id: int = Query(...),
                            _=Depends(requer_aba("operacoes"))):
    """As placas do cliente, do cache diário do Harmonit, para os perfis SEM
    TERMO.

    🚨 ANTES DE 24/08 ISTO LIA UMA TABELA QUE NADA ATUALIZAVA. A
    `harmonit_veiculos`, dentro do banco do app, foi populada à mão por um
    script avulso e não tinha cron nem carimbo. Medido no dia: Harmonit ao vivo
    **9.116** × espelho **9.114** — e uma das duas que faltavam, `FWB 0E36`,
    tinha sido criada pelo PRÓPRIO painel três horas antes.

    A regra da casa é que manutenção só acontece em placa que já está na WESO
    há pelo menos um dia. Essa regra só se sustenta se a base for refeita todo
    dia -- e ela não era refeita nunca. Agora vem de
    `/home/claude/harmonit_cache/`, irmão do `weso_cache/`, com cron diário e
    `meta.atualizado_em`.

    Devolve `atualizado_em` e `origem`. ⚠️ A tela ainda não os exibe: são o
    dado, não a apresentação.
    """
    def _ler():
        # 🚨 ORDEM ALFABÉTICA DE VERDADE, e ela não era (pedido dele, 24/08).
        # O `ORDER BY placa` cru ordenava pelo texto como ele está na base -- e
        # a base do Harmonit tem placa com ESPAÇO À ESQUERDA (`' 280574'`,
        # `' AHQ 7266'`), que ordena antes de tudo, e 902 das 9.114 sem espaço
        # nenhum (`AAA1234`), que se intercalam com as que têm. A tela mostrava
        # uma lista que parecia embaralhada, com a consulta "certa".
        #
        # No cache a chave já vem normalizada (`chave_placa`, a MESMA do
        # `weso_cache` -- duas normalizações diferentes não cruzariam).
        # ⚠️ O `TRIM` sai também no valor devolvido: o espaço à esquerda ia
        # para o `<option>`, para a lista da etapa 3 e para o payload.
        if CACHE_HARMONIT.exists():
            with sqlite3.connect(f"file:{CACHE_HARMONIT}?mode=ro", uri=True) as c:
                # 🚨 VEÍCULO SEM PLACA NÃO ENTRA. A base do Harmonit tem dois
                # (medido em 24/08): um `FORD F 4000` com placa vazia, num
                # cliente real, e um registro inteiramente em branco. Sem este
                # filtro o primeiro virava um `<option>` vazio na lista, e
                # escolher ele levaria uma placa vazia para a gravação.
                # ⚠️ O CACHE CONTINUA ESPELHANDO OS DOIS: espelho que edita a
                # origem deixa de servir para conferir a origem.
                linhas = c.execute(
                    "SELECT TRIM(placa), veiculo FROM veiculos "
                    "WHERE cliente_id = ? AND chave_placa <> '' "
                    "ORDER BY chave_placa",
                    (cliente_harmonit_id,)).fetchall()
                quando = c.execute(
                    "SELECT valor FROM meta WHERE chave = 'atualizado_em'"
                ).fetchone()
            return ([{"placa": p, "veiculo": v} for p, v in linhas],
                    quando[0] if quando else None, "cache")
        # ⚠️ SEM O CACHE, CAI NA TABELA VELHA -- e ela NÃO tem carimbo, então a
        # idade volta como `None`. Falhar aqui deixaria a etapa 3 sem lista
        # nenhuma, que é pior: o operador não teria como trabalhar, e a causa
        # (um cron que não rodou) não aparece em lugar nenhum da tela.
        with storage._connect() as conn:
            linhas = conn.execute(
                "SELECT TRIM(placa), veiculo FROM harmonit_veiculos "
                "WHERE clienteId = ? "
                "ORDER BY UPPER(REPLACE(TRIM(placa), ' ', ''))",
                (cliente_harmonit_id,)).fetchall()
        return ([{"placa": p, "veiculo": v} for p, v in linhas], None, "espelho")

    veiculos, atualizado_em, origem = await asyncio.get_running_loop(
        ).run_in_executor(None, _ler)
    return {"veiculos": veiculos, "total": len(veiculos),
            "atualizado_em": atualizado_em, "origem": origem}


@router.get("/clientes/buscar")
async def buscar_cliente(q: str = Query(..., min_length=3),
                         _=Depends(requer_aba("operacoes"))):
    """Cliente por nome, CNPJ ou CPF -- para TROCAR o que veio do termo.

    🚨 O TERMO MANDA, MAS NÃO É INFALÍVEL (decisão do usuário, 21/08): "o
    painel importa do termo e confirma, como no Gerar OS, mas é possível mudar
    pelo painel sim". Até aqui a etapa 2 só mostrava o resultado do cruzamento
    e não oferecia saída nenhuma quando ele vinha errado.

    ⚠️ MÍNIMO DE 3 CARACTERES, igual ao Gerar OS: `search` de 1 letra no
    `/ObterClientes` devolve a base com cara de resposta útil.

    🚨 DOCUMENTO ANTES DE NOME. Se o que foi digitado tem 11 ou 14 dígitos, é
    documento e a consulta é exata -- cruzar por nome é proibido nesta casa, e
    o mesmo CNPJ tem razão social diferente nos dois sistemas.
    """
    so_digitos = "".join(c for c in q if c.isdigit())
    if len(so_digitos) in (11, 14):
        achado = await _no_harmonit(so_digitos)
        if achado:
            return {"resultados": [{"id": achado.get("id"),
                                    "nome": achado.get("nome"),
                                    "documento": achado.get("cnpJ_CPF")}],
                    "por_documento": True}

    r = await harmonit_get("/ObterClientes",
                           params={"skip": 0, "take": 15, "search": q})
    itens = (r.get("lista") if isinstance(r, dict) else r) or []
    return {"resultados": [{"id": i.get("id"), "nome": i.get("nome"),
                            "documento": i.get("cnpJ_CPF") or i.get("cnpjCpf")}
                           for i in itens],
            "por_documento": False}


@router.get("/servicos/buscar")
async def buscar_servico(q: str = Query("", min_length=0),
                         _=Depends(requer_aba("operacoes"))):
    """Serviços do Harmonit para o Produto/Serviço do cabeçalho da OS."""
    params = {"skip": 0, "take": 30}
    if q:
        params["search"] = q
    r = await harmonit_get("/Produto/ObterServicos", params=params)
    itens = (r.get("data") if isinstance(r, dict) else r) or []
    return {"resultados": [{"id": i.get("id"), "descricao": i.get("descricao"),
                            "grupo": i.get("grupo")} for i in itens]}


@router.get("/prioridades")
async def listar_prioridades(_=Depends(requer_aba("operacoes"))):
    """Prioridade das OS OPERACIONAIS. A financeira é sempre Normal (regra 5).

    ⚠️ Lista muda não trava a tela: ela cai no padrão Normal, que é o que a
    esmagadora maioria das OS usa de qualquer forma.
    """
    lista = await _lista_do_harmonit("/PrioridadeAtendimento/ObterPrioridades")
    return {"default": cfg.PRIORIDADE_NORMAL_ID,
            "prioridades": [{"id": i.get("id"),
                             "descricao": i.get("descricao") or i.get("nome")}
                            for i in (lista or []) if i.get("id")]}


@router.get("/problemas")
async def listar_problemas(_=Depends(requer_aba("operacoes"))):
    """Problemas do Harmonit — só os perfis SEM TERMO mostram este seletor.

    🚨 Num contrato o problema é ditado pelo documento; oferecer escolha ali
    só convidaria a OS a divergir do papel assinado. Quem aplica essa distinção
    é `_aplicar_cabecalho`.
    """
    lista = await _lista_do_harmonit("/Problema/ObterProblemas")
    if lista is None:
        raise HTTPException(502, "A lista de Problemas do Harmonit não respondeu.")
    return {"problemas": [{"id": p.get("id"), "descricao": p.get("descricao")}
                          for p in lista if p.get("id")]}


@router.get("/historico")
async def historico(limite: int = Query(100, le=500),
                    _=Depends(requer_aba("operacoes"))):
    """O que esta aba fez, e o que a rotina ainda deve.

    🚨 AS PENDENCIAS VEM JUNTO, E NAO NUMA TELA A PARTE. Pendencia que
    `desistiu` e o unico jeito de alguem saber que um recipiente ficou preso ou
    que uma oficina nunca chegou -- se ela morar noutro lugar, ninguem abre.
    """
    return {"lotes": await reg.listar_lotes(limite),
            "pendentes": await esp.pendentes(),
            "resumo_pendencias": await esp.resumo(),
            "teto_tentativas": esp.TETO_TENTATIVAS}
