"""Montagem das OS da aba OPERAÇÕES (`OPR_1.1`) — a etapa 4.

🚨 CLONE DA MONTAGEM DO `os_router`, E É DE PROPÓSITO. O critério está em
`docs/fpsl/28_Operacoes.md`:

    Se a regra muda entre a aba velha e a nova, CLONA.
    Se é infraestrutura sem regra, REUSA.

A montagem é o coração das seis regras que mudaram (4, 7, 9, 10, 11 e 12).
Compartilhá-la obrigaria a escolher entre quebrar a tela velha e travar esta.

⚠️ NÃO IMPORTE `os_router` NEM `templates_config` AQUI. Nem "só uma constante".

O que muda em relação à montagem velha, e por quê:

  regra 4  a financeira LISTA os itens de cobrança SEMPRE; `cobrar` só é
           marcado quando o valor é maior que zero. Antes, financeira de valor
           zero saía com o corpo vazio e ninguém via o que tinha sido
           contratado -- é por isso que "teste de tecnologia" precisava de um
           perfil só dele.
  regra 7  cada item pertence a um lado só -- COM UMA EXCEÇÃO, aberta pelo
           usuário em 26/08: o item marcado `nas_duas` no vínculo (hoje só a
           Central 24h) vai para os DOIS lados, sempre com valor zero e sem
           `cobrar` nem `comodato`. Não é o `nas_duas` de 14/08 de volta:
           aquele copiava um item de COBRANÇA para a operacional e mantinha a
           cobrança na financeira. Este não cobra em lado nenhum.
  regra 9  a WESO manda no modelo; quando não há equipamento, o operador
           escolhe pelo de-para. Não escolheu, fica em branco COM AVISO.
  regra 10 transferência novo titular vira DUAS OS: 1 operacional de comodato
           + 1 financeira. A híbrida antiga (cobrança + comodato juntos) morreu
           porque a regra 7 proíbe item de cobrança na OS de comodato.
  regra 11 ressarcimento é híbrida NOVA: cobrança + oficina, SEM comodato.
           Não é a mesma híbrida da regra 10 -- esta não tem item de comodato,
           então não esbarra na regra 7.
  regra 12 substituição ganha financeira.
"""
import logging
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from datetime import datetime

from fastapi import HTTPException
from pydantic import BaseModel

from . import operacoes_config as cfg
from . import operacoes_equipamentos as eqp
from .. import storage

log = logging.getLogger("fpsl.operacoes.os")


# ── O que a tela manda ───────────────────────────────────────────────────────

class PlacaOS(BaseModel):
    placa: str
    veiculo: str = ""
    # achado 2026-07-15: marca quem NÃO recebe bloqueio veicular. Não é "os N
    # primeiros da lista" -- a marcação está no texto do próprio veículo.
    sem_bloqueio: bool = False
    # só na substituição: o veículo que RECEBE o equipamento
    placa_entrada: str | None = None
    veiculo_entrada: str = ""
    # só na transferência: o cliente que passa a ser dono
    cliente_id_destino: int | None = None
    # 🆕 23/09, só no termo novo de transferência: o contrato para onde a placa
    # vai. Preenchido = a placa TRANSFERE; vazio = a placa RESCINDE.
    novo_contrato: str | None = None
    # 🆕 REGRA 9: o modelo escolhido na tela quando a WESO não tem equipamento
    # nesta placa. Vem do de-para, não é texto livre.
    modelo_escolhido: str | None = None
    # 🆕 16/09: tipo do veículo na WESO, só nos perfis que CRIAM veículo
    # (etapa_placas="cria"). `weso_veiculo_id` vem da etapa 3 (a criação já
    # devolve o id) -- sem ele não tem o que corrigir na etapa 4. `tipo_veiculo`
    # é o nome escolhido no `<select>` ("carro", "moto"...), resolvido contra
    # `operacoes_config.TIPO_VEICULO_WESO` -- nunca o código direto, pra não
    # espalhar o número em dois lugares.
    weso_veiculo_id: int | None = None
    tipo_veiculo: str | None = None


class ItemContrato(BaseModel):
    descricao: str
    quantidade: str | None = None
    valor_unitario: str | None = None
    comodato_ou_aquisicao: str | None = None


class MontarInput(BaseModel):
    perfil: str
    cliente_id: int
    lote: str | None = None
    termo: str = ""
    observacao: str = ""
    problema_id: int | None = None
    termo_relacionado: str = ""
    produto_servico_id: int
    placas: list[PlacaOS]
    itens: list[ItemContrato] = []
    solucao_tecnica: str | None = None
    prioridade_id: int = cfg.PRIORIDADE_NORMAL_ID
    motivo_financeira_zero: str = ""
    # 🆕 REGRA 12: a substituição pergunta se foi no mesmo local ou em local
    # diferente, e o VALOR vem do termo. Ver `financeira_substituicao`.
    local_diferente: bool = True
    valor_substituicao: float | None = None
    # ressarcimento sem termo: o operador digita o valor
    valor_ressarcimento: float | None = None
    confirmar: bool = False
    # 🆕 23/09 (N1): o termo já gerou OS noutro lote e a pessoa marcou "sei
    # que já existe e quero gerar de novo". Sem isto o `/os/gerar` recusa.
    confirmar_duplicado: bool = False
    # 🆕 09/12: "gerar só as operacionais" -- o retroativo do termo 8973, cuja
    # FIN (17215) nasceu sozinha em 08/12. Só vale com o termo já gerado antes
    # (o `/os/gerar` recusa o resto): senão seria OP sem FIN, o defeito ao contrário.
    so_operacionais: bool = False
    # 🆕 16/12: rescisão com aviso prévio -- "imediata" (aviso PAGO, retirada já) ou
    # "cumprindo" (retirada depois do prazo). Lido do termo no `/extrair`; a pessoa
    # escolhe na prévia quando a leitura não reconhece. Ver `modo_do_aviso`.
    aviso_modo: str | None = None


# ── Conversões ───────────────────────────────────────────────────────────────

def parse_valor(txt) -> float:
    if txt is None or txt == "":
        return 0.0
    if isinstance(txt, (int, float)):
        return float(txt)
    try:
        return float(str(txt).replace(".", "").replace(",", "."))
    except ValueError:
        return 0.0


def parse_qtd(txt) -> int:
    if not txt:
        return 0
    try:
        return int(str(txt).strip())
    except ValueError:
        return 0


def formatar_solucao_tecnica(contexto: str | None, observacao: str = "", checklist: str = "") -> str:
    """`solucaoTecnica` é o campo que o técnico preenche DEPOIS do serviço --
    não sobrescrevemos, só deixamos um cabeçalho com data e um separador,
    orientando a preencher dali para baixo. Combinado com o usuário em 15/07.

    A OBS do painel entra ABAIXO da linha de criação e ACIMA do separador: é
    contexto de quem abriu, não resultado de quem atendeu."""
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    linhas = [f"[{agora}] Contexto da extração automática:"]
    if (contexto or "").strip():
        linhas.append(contexto.strip())
    if (observacao or "").strip():
        linhas.append(f"OBS: {observacao.strip()}")
    texto = "\n".join(linhas) + "\n-------------\n"
    if checklist:
        texto += checklist + "\n"
    return texto


# ── O aviso prévio, e a redação que muda a cada termo ────────────────────────
#
# 🚨 O VÍNCULO CASA POR TEXTO EXATO, E O TERMO NEGOCIA O PRAZO. O modelo traz
# "90 DIAS DE AVISO PRÉVIO DE CANCELAMENTO"; quando o comercial concede prazo
# menor, o mesmo campo vira "(90) 30 DIAS DE AVISO PRÉVIO DE CANCELAMENTO" --
# outra grafia, mesmo encargo. Sem isto o item vira PENDENTE, bloqueia a
# geração, e a saída fácil na tela de Vínculos é marcar OCULTO: foi assim que
# os R$ 131,74 do termo 8848 sumiram da financeira, em silêncio (25/08).
#
# ⚠️ MEDE O SUFIXO E O QUE VEM ANTES DELE, não a ocorrência da palavra. Só
# normaliza quando a parte à esquerda for exclusivamente número, parêntese,
# barra ou espaço -- "SEM AVISO PRÉVIO DE CANCELAMENTO", se um dia existir,
# NÃO é este item e continua pendente, que é o comportamento honesto.

AVISO_PREVIO_SUFIXO = "DIAS DE AVISO PREVIO DE CANCELAMENTO"
AVISO_PREVIO_CANONICO = "90 DIAS DE AVISO PREVIO DE CANCELAMENTO"
_SO_PRAZO_RE = re.compile(r"^[\d()/\s.\-]*$")


def _sem_acento(txt: str) -> str:
    t = unicodedata.normalize("NFKD", str(txt or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def eh_aviso_previo(descricao: str) -> bool:
    """A descrição é a linha de aviso prévio do termo, em qualquer redação?"""
    norm = _sem_acento(descricao)
    if not norm.endswith(AVISO_PREVIO_SUFIXO):
        return False
    prefixo = norm[: -len(AVISO_PREVIO_SUFIXO)]
    return bool(_SO_PRAZO_RE.match(prefixo))


def nome_para_vinculo(descricao: str) -> str:
    """O nome com que este item procura o vínculo. Igual à descrição, exceto no
    aviso prévio -- onde o prazo negociado muda a grafia sem mudar o item.

    🚨 A DESCRIÇÃO ORIGINAL NÃO SE PERDE: ela continua no item resolvido, é ela
    que a financeira lista e é dela que sai o prazo na solução técnica. Isto
    aqui é só a chave de busca.
    """
    return AVISO_PREVIO_CANONICO if eh_aviso_previo(descricao) else descricao


# ── 🆕 16/12: aviso PAGO × aviso CUMPRIDO ───────────────────────────────────
# 🔵 Dele, 16/12 (termo 8985, OS 17241): a linha "N DIAS DE AVISO PRÉVIO DE
# CANCELAMENTO" está na tabela nos DOIS casos; quem distingue é a OPÇÃO escrita
# acima da tabela. 📏 Medido nas 22 rescisões 8917-8985: 20 "retirada imediata"
# (o aviso é pago e a retirada é já), 1 "cumprindo o aviso prévio" (8976), 1 sem
# aviso. A regra de 09/12 empurrava a previsão nas duas, e a 17241 nasceu para
# 15/03/2027 num termo de retirada imediata.
AVISO_MODOS = ("imediata", "cumprindo")


def modo_do_aviso(texto) -> str | None:
    """`imediata`, `cumprindo`, ou None quando o texto não diz (ou diz os dois).
    🚨 None NÃO é padrão: a prévia pergunta e a geração recusa sem a resposta."""
    t = _sem_acento(texto)
    cumprindo = bool(re.search(r"CUMPRINDO (O )?AVISO PREVIO", t))
    imediata = bool(re.search(r"RETIRADA IMEDIATA", t)
                    or re.search(r"PAGAMENTO REFERENTE A [^.]{0,20}DIAS DE AVISO PREVIO", t))
    if cumprindo == imediata:
        return None
    return "cumprindo" if cumprindo else "imediata"


def modo_valido(modo, tipo_id) -> str | None:
    """O modo só vale na RESCISÃO e só se for um dos dois."""
    if tipo_id == cfg.PERFIS["rescisao"]["tipo_id"] and modo in AVISO_MODOS:
        return modo
    return None


def falta_escolher_o_aviso(operacoes: list[dict], resolvidos: list[dict], modo) -> bool:
    """Há OP de rescisão, o termo traz aviso prévio e ninguém disse se é pago ou cumprido."""
    if modo in AVISO_MODOS or not dias_concedidos_do_aviso(resolvidos):
        return False
    tipo = cfg.PERFIS["rescisao"]["tipo_id"]
    return any(op.get("tipo_id") == tipo and not op.get("eh_financeira") for op in operacoes)


PEDIDO_DO_AVISO = ("Este termo traz aviso prévio e não deu para ler se ele é PAGO (retirada "
                   "imediata) ou CUMPRIDO (retirada depois do prazo). Escolha na prévia antes de gerar.")


def prazo_do_aviso(descricao: str) -> str:
    """Os prazos escritos na linha, na ordem: '(90) 30' -> '90/30'."""
    numeros = re.findall(r"\d+", _sem_acento(descricao).split(AVISO_PREVIO_SUFIXO)[0])
    return "/".join(numeros)


def dias_concedidos_do_aviso(resolvidos: list[dict]) -> int | None:
    """🆕 09/12 (P3): os dias de aviso CONCEDIDOS no termo, ou None sem aviso.

    📏 `(90) 30 DIAS DE AVISO PREVIO...`: o modelo traz 90 e a cláusula
    concedeu 30 (caso do termo 8848, `docs/fpsl/28`). Os concedidos são o
    ÚLTIMO número da linha; com um número só, é ele.
    """
    for item in resolvidos:
        if not eh_aviso_previo(item.get("descricao") or ""):
            continue
        numeros = [int(n) for n in prazo_do_aviso(item["descricao"]).split("/") if n.isdigit()]
        if numeros and numeros[-1] > 0:
            return numeros[-1]
    return None


def previsao_da_rescisao(dias: int, hoje: date | None = None) -> str:
    """🆕 09/12 (P3), regra DELE: *"data da geração"* + dias concedidos − 1,
    às 08:00, no ISO que o Harmonit aceita em `dataPrevisaoEntrega` (o mesmo
    formato que a ponte já grava, `routers/os_ponte.py`)."""
    hoje = hoje or datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    alvo = hoje + timedelta(days=dias - 1)
    return f"{alvo.isoformat()}T08:00:00"


def aplicar_previsao_da_rescisao(operacoes: list[dict], resolvidos: list[dict],
                                 hoje: date | None = None, modo: str | None = None) -> list[dict]:
    """🆕 09/12 (P3): põe `data_previsao` na OP de RESCISÃO (tipo do perfil
    `rescisao`) quando o termo traz aviso prévio. A financeira não leva; sem
    aviso no termo nada muda (a OS segue nascendo com a data de criação, que é
    o que o Harmonit põe sozinho). Chamado pela montagem que a prévia e a
    gravação dividem: a prévia mostra a data que será gravada."""
    # 🆕 16/12: SÓ o aviso CUMPRIDO empurra a data. Aviso pago (retirada imediata) e
    # modo não informado nascem com a data de criação.
    dias = dias_concedidos_do_aviso(resolvidos)
    if not dias or modo != "cumprindo":
        return operacoes
    tipo = cfg.PERFIS["rescisao"]["tipo_id"]
    data = previsao_da_rescisao(dias, hoje)
    for op in operacoes:
        if op.get("tipo_id") == tipo and not op.get("eh_financeira"):
            op["data_previsao"] = data
    return operacoes


def contexto_do_termo(resolvidos: list[dict], modo: str | None = None,
                      hoje: date | None = None) -> str:
    """As linhas do termo que o técnico e o financeiro precisam LER, e que não
    cabem em material: hoje, o prazo do aviso prévio.

    Decisão do usuário (26/08): "essas informações de prazo podem aparecer no
    final da OS, no campo de soluções, conforme traço, data e detalhes do
    termo". O cabeçalho com data e o separador já existiam e vinham sempre
    vazios -- a aba nunca preencheu o `solucao_tecnica`.
    """
    linhas = []
    for item in resolvidos:
        if not eh_aviso_previo(item.get("descricao") or ""):
            continue
        prazo = prazo_do_aviso(item["descricao"])
        valor = float(item.get("valor_unitario") or 0)
        texto = f"Aviso prévio: {prazo} dias conforme termo" if prazo \
            else "Aviso prévio conforme termo"
        # 🆕 16/12: na rescisão a OS diz QUAL é o caso (ver `modo_do_aviso`).
        dias = dias_concedidos_do_aviso([item])
        if modo == "imediata":
            texto = (f"Aviso prévio: {prazo} dias, pago (retirada imediata)" if prazo
                     else "Aviso prévio pago (retirada imediata)")
        elif modo == "cumprindo" and dias:
            ate = datetime.fromisoformat(previsao_da_rescisao(dias, hoje)).strftime("%d/%m/%Y")
            texto = f"Aviso prévio: {prazo} dias, cumprindo (retirada a partir de {ate})"
        if valor > 0:
            texto += f" — R$ {valor:,.2f}".replace(",", "X").replace(
                ".", ",").replace("X", ".")
        linhas.append(texto + ".")
    return "\n".join(linhas)


def contexto_da_os(contexto_da_tela: str | None, resolvidos: list[dict],
                   modo: str | None = None) -> str:
    """O que vai acima do traço: o que a tela mandou, mais o que o termo diz.

    ⚠️ A tela NUNCA mandou `solucao_tecnica` -- o campo existe no `MontarInput`
    desde sempre e todas as OS saíram com o cabeçalho seguido direto do traço.
    Somar os dois em vez de escolher um evita que preencher a tela um dia
    apague o que o termo diz.
    """
    partes = [p for p in ((contexto_da_tela or "").strip(),
                          contexto_do_termo(resolvidos, modo)) if p]
    return "\n".join(partes)


# ── O que o termo diz na coluna "COMODATO OU AQUISIÇÃO" ──────────────────────
#
# 🚨 O PAINEL SÓ CONHECIA DUAS PALAVRAS: `COMODATO` e `NÃO CONTRATADO`. Todo o
# resto -- `CONTRATADO`, `DESATIVAR NO SISTEMA`, `NÃO POSSUI` -- caía no mesmo
# balde de aquisição e ia para a financeira, cobrando se tivesse valor. Medido
# em 26/08 nos termos 8848 e 8842.

_NAO_TEM = ("NAO CONTRATAD", "NAO POSSUI")


def eh_nao_tem(tipo_normalizado: str) -> bool:
    """O termo diz que este veículo NÃO tem o item — não entra em OS nenhuma.

    ⚠️ Recebe o texto JÁ normalizado (`_sem_acento`). Receber cru e normalizar
    aqui dobraria a normalização em quem chama e faria a regra depender de
    quem lembra de aplicá-la.
    """
    return any(marca in tipo_normalizado for marca in _NAO_TEM)


# ── Vínculos ─────────────────────────────────────────────────────────────────

async def resolver_vinculos(itens: list[ItemContrato], perfil_chave: str | None = None):
    """(resolvidos, pendentes, descartados, ocultados).

    🚨 O QUARTO VALOR NASCEU DE UM PREJUÍZO. Item com vínculo marcado OCULTO
    sumia da OS sem deixar rastro: nem aviso, nem linha na prévia, nada. No
    termo 8848 (25/08) o operador ocultou o aviso prévio para destravar a
    geração -- porque a redação do prazo não casava com o vínculo -- e a
    financeira saiu sem R$ 131,74, com a prévia aberta 6 segundos antes.
    `NÃO CONTRATADO` sempre virou aviso; oculto era mudo. Agora os dois falam.

    A decisão de COBRAR vem da coluna Tipo do contrato, NÃO do valor (regra do
    negócio, 20/07): comodato nunca cobra -- o valor da linha é patrimonial,
    vai para a DANFE de comodato, não é preço. Assim `cobrar` e `comodato`
    nunca são verdadeiros ao mesmo tempo.

    🚨 O `nas_duas` VOLTOU A SER LIDO EM 26/08, COM OUTRA REGRA. Histórico, que
    é o que impede de desfazer isto por engano:

      14/08  nasce do termo 8839: a Central vinha CONTRATADO com valor, caía só
             em cobrança e sumia da OS que o técnico lê. A cópia operacional
             ia com valor zero, mas a financeira continuava COBRANDO.
      19/08  a regra 7 tira o conceito: cada item de um lado só. Na prática a
             Central passou a existir só na financeira, cobrando.
      26/08  o usuário pede as duas de volta -- e fecha a cobrança: "a central
             nunca vai ter flag de cobrar ou comodato em ambas OS, nunca",
             entrando "com valor zerado". Não é o de 14/08: lá cobrava de um
             lado; aqui não cobra de nenhum.

    ⚠️ A coluna sempre esteve no banco, marcada por você na tela de Vínculos.
    Entre 19 e 26/08 ela existia e não era lida.
    """
    resolvidos, pendentes, descartados, ocultados = [], [], [], []
    for item in itens:
        tipo = _sem_acento(item.comodato_ou_aquisicao)
        # 'NÃO CONTRATADO' é por LINHA do contrato, não pelo vínculo oculto: o
        # mesmo item pode ser contratado em outro termo. Descarta antes do
        # lookup, senão viraria 'pendente' e bloquearia a geração.
        #
        # 🆕 'NÃO POSSUI' entra no mesmo caminho (usuário, 26/08). Até aqui o
        # painel não conhecia essa palavra: item 'NÃO POSSUI' COM valor caía no
        # balde de aquisição e ia COBRADO para a financeira.
        if eh_nao_tem(tipo):
            descartados.append(item.descricao)
            continue
        # 🚨 ID FIXO ANTES DO VÍNCULO, e só para os itens que o usuário mandou
        # fixar (hoje: a TAXA DE MIGRAÇÃO, decisão de 26/08). Sem isto o item
        # nasceria pendente e bloquearia a geração até alguém criar o vínculo
        # à mão -- que é o trabalho que a decisão de fixar existe para evitar.
        fixo = cfg.ITENS_COM_ID_FIXO.get(_sem_acento(item.descricao))
        vinc = ({"harmonit_id": fixo, "oculto": False, "nas_duas": False}
                if fixo else
                await storage.buscar_vinculo_item(nome_para_vinculo(item.descricao)))
        if vinc is None:
            pendentes.append(item.descricao)
            continue
        if vinc["oculto"]:
            ocultados.append(item.descricao)
            continue
        comodato = tipo.startswith("COMODATO")
        valor = parse_valor(item.valor_unitario)
        resolvido = {
            "descricao": item.descricao,
            "harmonit_id": vinc["harmonit_id"],
            "quantidade": parse_qtd(item.quantidade) or 1,
            "valor_unitario": valor,
            "comodato": comodato,
            "cobrar": False if comodato else valor > 0,
        }
        # 🚨 A REGRA DA CENTRAL, E ELA NASCE AQUI DE PROPÓSITO. Decisão do
        # usuário em 26/08: "a central nunca vai ter flag de cobrar ou comodato
        # em ambas OS, nunca" -- e entra "com valor zerado".
        #
        # Aplicar na ORIGEM e não no corte é o que faz a regra valer nos onze
        # perfis sem depender de eu lembrar de cada caminho: o antigo titular,
        # a manutenção e o ressarcimento montam a OS a partir de `resolvidos`
        # SEM passar por `separar_itens`, e ficariam de fora se a regra vivesse
        # lá. Um deles -- a transferência novo titular -- já tinha me escapado
        # na auditoria, com placar verde.
        #
        # 🚨 E NUNCA SOBRE COMODATO. Um item de comodato marcado `nas_duas` na
        # tela de Vínculos perderia a flag e o VALOR PATRIMONIAL -- a DANFE de
        # comodato sairia zerada e o rastreador do contrato viraria linha
        # informativa. Comodato já vai na operacional e já não cobra: não há o
        # que a regra acrescente ali, e há muito o que ela estrague.
        # Achado pelo `teste_operacoes_f4`, cujo dublê marcava o RASTREADOR
        # assim -- e em produção `nas_duas` nunca esteve num comodato.
        if vinc.get("nas_duas") and not comodato:
            resolvido.update({"nas_duas": True, "valor_unitario": 0.0,
                              "comodato": False, "cobrar": False})
        # 🚨 AQUISIÇÃO NA RETIRADA NÃO COBRA (24/09, termo 8893). O cliente já
        # comprou o item: não devolve e não paga de novo. Até aqui a regra era a
        # do contrato -- "não é comodato e tem valor, cobra" -- e o LEITOR
        # I-BUTTON de R$ 150,00 saía COBRADO na financeira da rescisão (medido:
        # 4 de 13 rescisões, uma ainda cobrando). Decisão dele (1a): entra na
        # financeira ZERADO e sem cobrar, como a Central -- o financeiro vê que
        # o item existe e que não é cobrado.
        #
        # ⚠️ ZERA O VALOR, NÃO SÓ A FLAG: `itens_de_cobranca` RECALCULA o
        # `cobrar` a partir do valor, e desfaria uma flag sozinha.
        if (perfil_chave in cfg.PERFIS_RETIRADA and not comodato
                and tipo.startswith("AQUISI")):
            resolvido.update({"valor_unitario": 0.0, "cobrar": False,
                              "aquisicao_do_cliente": True})

        # 🔵 13/11, DECISAO DELE: *"os termos de rescisao, a informacao de
        # comodato so serve para informar que aquele item sera devolvido. O
        # flag do Harmonit em 'comodato' e para emitir NF. E nao e o caso deste
        # termo, ja que e um distrato ... So nao marcar o 'comodato' no item."*
        #
        # 🚨 E NAO BASTA DESMARCAR A FLAG. O corte entre operacional e
        # financeira e feito POR ELA (`separar_itens`), e `itens_de_cobranca`
        # RECALCULA o `cobrar` a partir do valor -- desmarcar sozinho jogaria o
        # rastreador de R$ 1.100 no lado financeiro COBRADO. Seria o mesmo
        # defeito do LEITOR I-BUTTON, corrigido em 24/09, de volta e maior.
        # Por isso o item vira `sem_flag_retirada`: continua na OPERACIONAL,
        # sem comodato e sem cobrar, COM O VALOR preservado -- o tecnico tem de
        # saber o que esta retirando.
        #
        # ⚠️ VALE SO NA RESCISAO. Os outros dois perfis de retirada
        # (transferencia antigo titular e termo novo) ja saiam sem comodato por
        # caminho proprio, e o `financeira_embutida` da substituicao nao passa
        # por este corte.
        if perfil_chave == "rescisao" and resolvido.get("comodato"):
            resolvido.update({"comodato": False, "cobrar": False,
                              "sem_flag_retirada": True})
        resolvidos.append(resolvido)
    return resolvidos, pendentes, descartados, ocultados


def alocar_itens_por_placa(resolvidos: list[dict], placas: list[PlacaOS]):
    """Distribui a quantidade de cada item pelas placas, em ordem, com uma
    exceção: item de bloqueio veicular só aloca nas placas que NÃO estão
    marcadas `sem_bloqueio` (achado 15/07: 28 veículos, só 11 recebem bloqueio,
    e quem é está no texto do próprio veículo)."""
    n = len(placas)
    alocacao: list[list[dict]] = [[] for _ in range(n)]
    avisos: list[str] = []
    for item in resolvidos:
        qtd = item["quantidade"]
        # 🚨 O INFORMATIVO É PRESENÇA, NÃO CONTAGEM. A Central entra em TODAS as
        # placas, uma linha cada, sem passar pela regra de quantidade: um termo
        # que escreve "01 CENTRAL 24 HORAS" para 2 veículos não quer dizer que
        # só um deles tem Central -- e alocar pela quantidade deixaria o
        # segundo técnico sem o recado. Como o valor é zero, repetir não soma
        # nada em lugar nenhum.
        if item.get("nas_duas"):
            for i in range(n):
                alocacao[i].append({**item, "quantidade": 1})
            continue
        if "BLOQUEIO" in item["descricao"].upper():
            elegiveis = [i for i, p in enumerate(placas) if not p.sem_bloqueio]
        else:
            elegiveis = list(range(n))
        if qtd > len(elegiveis):
            # DOIS NÍVEIS (decisão do usuário, 29/07). Rastreador e chip são 1
            # por placa SEMPRE: divergência neles significa veículo faltando no
            # termo. Acessório pode legitimamente ser menor que a frota. Um
            # aviso único treinava a pessoa a ignorar o alerta justamente
            # quando ele importava.
            desc = item["descricao"].upper()
            um_por_placa = any(t in desc for t in ("RASTREADOR", "CHIP", "EQUIPAMENTO"))
            if um_por_placa:
                avisos.append(
                    f"ERRO - '{item['descricao']}': o contrato tem {qtd} e "
                    f"chegaram {len(elegiveis)} placas. Este item é 1 por "
                    "veículo, então a diferença indica veículo faltando no "
                    "termo ou cadastrado fora do FPSL. Confira ANTES de gerar.")
            else:
                avisos.append(
                    f"'{item['descricao']}': {qtd} para {len(elegiveis)} placas "
                    "- acessório pode ser menor que a frota; alocado nas "
                    "primeiras, confira se são as certas.")
            qtd = len(elegiveis)
        for i in elegiveis[:qtd]:
            # cópia com quantidade=1 -- é a unidade alocada NESTA placa, não a
            # quantidade total do contrato
            alocacao[i].append({**item, "quantidade": 1})
    return alocacao, avisos


def dedup_placas(placas: list[PlacaOS]):
    """Colapsa placas repetidas, mantendo a primeira ocorrência. A mesma placa
    nunca deve gerar 2 OS (achado real, termo 8788: o documento listava as
    mesmas 3 placas em 2 referências diferentes)."""
    def _norm(p: PlacaOS) -> str:
        return " ".join((p.placa or "").upper().split())

    contagem = Counter(_norm(p) for p in placas if _norm(p))
    vistas: set[str] = set()
    unicas: list[PlacaOS] = []
    for p in placas:
        chave = _norm(p)
        if not chave:
            unicas.append(p)
            continue
        if chave in vistas:
            continue
        vistas.add(chave)
        unicas.append(p)

    avisos = []
    duplicadas = {k: v for k, v in contagem.items() if v > 1}
    if duplicadas:
        detalhe = "; ".join(f"{pl} ({n}x)" for pl, n in duplicadas.items())
        avisos.append("Placas repetidas no termo — gerada 1 OS por placa "
                      f"(não duplicada): {detalhe}")
    return unicas, avisos


# ── REGRA 9: o modelo, e os DOIS estados que produziam o mesmo texto ─────────
#
# 🚨 "AINDA NÃO VINCULADO" E "NÃO CONSEGUI LER A WESO" SÃO COISAS DIFERENTES, e
# até aqui produziam o mesmo texto. O primeiro é normal nesta aba: a etapa 3
# acabou de criar a placa, e placa criada há segundos não tem rastreador. O
# segundo é o defeito da OS 16775, em que `_rastreador_id_por_placa` engoliu a
# exceção e devolveu `{}` -- indistinguível de "a WESO respondeu e nenhuma
# placa tem equipamento".
#
# A tela SABE em qual estado está, porque ela mesma criou a placa segundos
# antes: o lote registra a ação `criado`. Por isso o motivo é calculado aqui,
# com o conjunto de placas nascidas no lote, e não adivinhado depois.

SEM_EQUIPAMENTO_NASCEU_AGORA = "nasceu_agora"
SEM_EQUIPAMENTO_WESO_MUDA = "weso_nao_respondeu"
SEM_EQUIPAMENTO_SEM_REGISTRO = "sem_equipamento"

RECADO_SEM_EQUIPAMENTO = {
    SEM_EQUIPAMENTO_NASCEU_AGORA:
        "A placa foi criada nesta rodada e ainda não tem equipamento "
        "vinculado na WESO — isso é esperado. Escolha o modelo que vai ser "
        "instalado.",
    SEM_EQUIPAMENTO_WESO_MUDA:
        "NÃO CONSEGUI LER A WESO para esta placa. Não é 'sem equipamento': é "
        "leitura falhada. Confira antes de gerar — foi assim que a OS 16775 "
        "saiu sem rastreador.",
    SEM_EQUIPAMENTO_SEM_REGISTRO:
        "A WESO respondeu e esta placa não tem equipamento vinculado. "
        "Escolha o modelo, ou deixe em branco e a OS sai sem material.",
}


def motivo_sem_equipamento(placa: str, nascidas_no_lote: set[str],
                           houve_falha_de_leitura: bool) -> str:
    """Por que esta placa não tem modelo. Ordem importa: falha de leitura vence
    tudo, porque é a única que significa 'não sei'."""
    if houve_falha_de_leitura:
        return SEM_EQUIPAMENTO_WESO_MUDA
    if eqp.chave(placa) in nascidas_no_lote:
        return SEM_EQUIPAMENTO_NASCEU_AGORA
    return SEM_EQUIPAMENTO_SEM_REGISTRO


def modelo_da_operacao(perfil: dict, placa: PlacaOS, materiais: list[dict],
                       recipientes: dict | None = None,
                       dados: dict | None = None) -> str | None:
    """Modelo do rastreador para a descrição da OS.

    🚨 IGNORA O VÍNCULO PARA ESTE ITEM (decisão do usuário, 13/08): o vínculo
    diz o que o TERMO escreveu, a WESO diz o que ESTÁ no veículo.

    🆕 REGRA 9: sem equipamento na WESO, vale o que o operador escolheu no
    de-para. Não escolheu, devolve None -- e None vira aviso na tela, nunca
    texto inventado. É a mesma família da placa inventada da regra 13.
    """
    origem = perfil.get("modelo_origem")
    if origem == "placa_teste" and perfil.get("placa_teste_sufixo"):
        d = (recipientes or {}).get(eqp.chave(placa.placa)) or {}
        bruto = d.get("modelo")
    else:
        d = (dados or {}).get(eqp.chave(placa.placa)) or {}
        bruto = d.get("modelo") or eqp.modelo_da_placa(placa.placa)

    if not bruto and placa.modelo_escolhido:
        bruto = placa.modelo_escolhido
    if not bruto:
        return None
    return eqp.modelo_efetivo(bruto, eqp.tem_leitor_rfid(materiais))


# ── o recipiente: sem "entrará" plausível, não inventa ───────────────────────

def norm_desc(t: str) -> str:
    """Texto comparável: espaço colapsado, caixa alta e SEM ACENTO.

    🚨 O ACENTO QUASE DERRUBOU A MANUTENÇÃO INTEIRA. Os recipientes `-MANUT` da
    WESO estão gravados `MANUTENCAO`, sem cedilha e sem til; o usuário
    padroniza escrevendo `MANUTENÇÃO`. Sem dobrar acento aqui, os dois nunca
    casariam e TODA geração de manutenção morreria em HTTP 400 -- com uma
    mensagem falando de upgrade anterior, que não tem nada a ver.
    """
    t = unicodedata.normalize("NFKD", str(t or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def conferir_recipientes(body: MontarInput, perfil: dict,
                         recipientes: dict) -> tuple[dict, list[dict]]:
    """Separa os recipientes CONFIÁVEIS dos demais, e avisa sobre cada descarte.

    🚨 SEM "ENTRARÁ" PLAUSÍVEL, NÃO INVENTA (decisão do usuário, 14/08). Até
    aquela data o upgrade derrubava a geração com HTTP 400 quando o recipiente
    não batia. Agora o duvidoso é DESCARTADO: a descrição sai com
    `NUMERO DE SERIE` para o técnico preencher e o equipamento NÃO entra nos
    materiais. Nenhum dado errado entra, sem travar quem está trabalhando.

    ⚠️ TODO DESCARTE VIRA AVISO NA TELA. Recipiente ignorado em silêncio seria
    pior que o 400: a OS pareceria completa e sairia sem o equipamento -- que é
    exatamente o defeito achado auditando o termo 8820.

    Quatro motivos, cada um com o seu texto: ausente, ambíguo, divergente
    (recipiente de uma rodada anterior) e sem série.
    """
    sufixo = perfil.get("placa_teste_sufixo")
    if not sufixo:
        return {}, []
    modelo = perfil.get("placa_teste_descricao") or "TERMO {termo}"
    esperado = modelo.format(termo=body.termo or "")
    bons: dict[str, dict] = {}
    avisos: list[dict] = []
    for p in body.placas:
        ch = eqp.chave(p.placa)
        pt = eqp.placa_teste(p.placa, sufixo)
        dado = recipientes.get(ch)
        if not dado:
            avisos.append(aviso(
                f"O recipiente {pt} não existe na WESO. A OS sai com "
                f"'{eqp.MARCADOR_SERIE_A_PREENCHER}' e SEM o equipamento nos "
                "materiais — peça ao setor de configuração para vincular.",
                p.placa))
            continue
        if dado.get("ambiguo"):
            achados = ", ".join(str(x) for x in dado["ambiguo"])
            avisos.append(aviso(
                f"Mais de um recipiente na WESO casa com {pt} ({achados}). "
                "Ambiguidade não se resolve por escolha automática — a OS sai "
                "sem o equipamento.", p.placa))
            continue
        achado = dado.get("descricao")
        if achado is not None and norm_desc(achado) != norm_desc(esperado):
            avisos.append(aviso(
                f"O recipiente {pt} está descrito como {achado!r}, e o "
                f"esperado é {esperado!r} — provavelmente é o recipiente de "
                "uma rodada ANTERIOR desta placa. A OS sai sem o equipamento.",
                p.placa))
            continue
        if not dado.get("serie"):
            avisos.append(aviso(
                f"O recipiente {pt} existe mas não tem rastreador vinculado. "
                f"A OS sai com '{eqp.MARCADOR_SERIE_A_PREENCHER}'.",
                p.placa))
            continue
        bons[ch] = dado
    return bons, avisos


_MARCA_RASTREADOR = ("RASTREADOR", "EQUIPAMENTO RASTREADOR")


def eh_rastreador(material: dict) -> bool:
    d = str(material.get("descricao") or "").upper()
    return any(marca in d for marca in _MARCA_RASTREADOR)


def substituir_rastreador(materiais: list[dict], equip: dict | None) -> list[dict]:
    """Troca o rastreador que veio do VÍNCULO pelo que a WESO diz estar no
    veículo. Sem equipamento resolvido NÃO mexe: apagar o item do contrato e
    não pôr nada no lugar é pior que a imprecisão."""
    if not equip:
        return list(materiais or [])
    restantes = [m for m in materiais or [] if not eh_rastreador(m)]
    return restantes + [equip]


def material_do_equipamento(perfil: dict, placa: PlacaOS, materiais: list[dict],
                            recipientes: dict | None = None,
                            dados: dict | None = None) -> dict | None:
    """Material do equipamento que a WESO diz estar (ou entrar) nesta placa.

    ⚠️ COMODATO, NUNCA COBRA -- nos perfis de contrato. O valor é PATRIMONIAL.

    🚨 MANUTENÇÃO NÃO FLEGA NADA (`sem_flags`, decisão do usuário 14/08): ali o
    equipamento não está saindo do patrimônio nem sendo vendido.

    🆕 REGRA 9: quando o modelo veio da escolha do operador, o produto e o
    valor patrimonial vêm do de-para, exatamente como viriam se a WESO tivesse
    respondido. O que muda é a origem do NOME, não o resto.
    """
    if not perfil.get("modelo_origem"):
        return None
    modelo = modelo_da_operacao(perfil, placa, materiais, recipientes, dados)
    if not modelo or modelo == eqp.MARCADOR_MODELO:
        return None
    produto = storage.produto_do_modelo(modelo)
    if not produto:
        # None é "não há de-para", e NUNCA bloqueia: a OS sai com o equipamento
        # apenas na descrição. TK-100, ST500, NT2x e Concox são esse caso.
        log.info("operacoes: modelo %r sem produto no de-para — fica só na "
                 "descrição", modelo)
        return None

    # ⚠️ O DE-PARA SÓ TEM VALOR PATRIMONIAL NOS MODELOS 4G; nos 2G é vazio. Ao
    # substituir, herda o valor do item do contrato que está saindo — senão a OS
    # trocaria um valor patrimonial real por nada.
    #
    # 🚨 ZERO AQUI É "NÃO SEI", NÃO "VALE NADA". `produto_do_modelo` devolve
    # `row[2] or 0.0`, então o de-para sem valor chega como 0.0 e não como
    # None — testar `is not None` nunca herdaria nada, e o comodato sairia
    # zerado. Medido em 14/08 ensaiando a Substituição: o ST310U saiu com
    # R$ 0,00 enquanto o contrato dizia R$ 1.100,00.
    substituidos = [m for m in materiais or [] if eh_rastreador(m)]
    herdado = next((m.get("valor_unitario") for m in substituidos
                    if m.get("valor_unitario")), 0.0)
    valor = produto["valor"] or herdado

    sem_flags = bool(perfil.get("sem_flags"))
    return {"harmonit_id": produto["harmonit_id"], "quantidade": 1,
            "valor_unitario": 0.0 if sem_flags else (valor or 0.0),
            "comodato": not sem_flags, "cobrar": False,
            "descricao": produto["descricao"],
            # 🚨 MARCA INTERNA, e a F5 depende dela: é por ela que a liberação
            # da série confirma que o equipamento REALMENTE foi anexado antes
            # de apagar o recipiente. `_criar_uma_os` só lê as chaves que o
            # Harmonit espera, então esta sobra não viaja no payload.
            "_equipamento": True}


# ── Materiais ────────────────────────────────────────────────────────────────

def material_fixo(harmonit_id: int, descricao: str) -> dict:
    return {"harmonit_id": harmonit_id, "quantidade": 1, "valor_unitario": 0.0,
            "comodato": False, "cobrar": False, "descricao": descricao}


def materiais_operacional(alocados: list[dict], produto_servico_id: int) -> list[dict]:
    """Ordem da OS operacional (regra 6, mantida): linha do Produto/Serviço do
    cabeçalho SEM flag -> itens alocados -> ENTREGA OS (fixo em toda OS)."""
    servico = material_fixo(produto_servico_id, "SERVIÇO DO CABEÇALHO (sem flag)")
    entrega = material_fixo(cfg.ENTREGA_OS_ID, "ENTREGA OS")
    return [servico] + list(alocados) + [entrega]


# ── REGRA 4: a financeira lista os itens SEMPRE ──────────────────────────────

def itens_de_cobranca(resolvidos: list[dict]) -> list[dict]:
    """Os itens que pertencem ao lado financeiro: tudo que NÃO é comodato.

    🚨 REGRA 4: entram TODOS, inclusive os de valor zero. O `cobrar` é que
    depende do valor. Antes, a financeira só listava o que tinha `cobrar`
    marcado, e uma financeira de valor zero saía com o corpo vazio -- ninguém
    via o que tinha sido contratado. Era por isso que "teste de tecnologia"
    precisava de um perfil próprio; agora quem separa contrato pago de teste
    gratuito é o VALOR, não uma flag.
    """
    saida = []
    for item in resolvidos:
        # 🔵 13/11: `sem_flag_retirada` e o equipamento que volta na rescisao.
        # Ele nao tem mais a flag de comodato (distrato nao emite NF), mas
        # continua sendo da OPERACIONAL -- se caisse aqui, o `cobrar` abaixo o
        # recalcularia pelo valor e a casa cobraria o rastreador devolvido.
        if item.get("comodato") or item.get("sem_flag_retirada"):
            continue
        copia = dict(item)
        copia["cobrar"] = float(copia.get("valor_unitario") or 0) > 0
        saida.append(copia)
    return saida


def separar_itens(perfil: dict, resolvidos: list[dict]):
    """(itens_operacional, itens_financeiro). A separação vem ANTES da alocação.

    🚨 A ALOCAÇÃO POR PLACA RODA SÓ SOBRE O QUE VAI NA OPERACIONAL. Distribuir
    item de cobrança pelas placas o faria aparecer nas duas OS -- que é
    exatamente o que a regra 7 acabou de proibir.

    🆕 REGRA 4 MUDA O CORTE. Antes, o operacional levava tudo que não tinha
    `cobrar` marcado, e item sem comodato com valor zero caía lá. Agora o corte
    é por NATUREZA, não por valor: comodato é da operacional, o resto é do lado
    financeiro -- listado sempre, com `cobrar` dependendo do valor.

    ⚠️ Dois perfis fogem do corte, e continuam como estavam:
      `financeira_embutida` (substituição, desde 16/09) manda TUDO por placa,
        cobrança inclusive, preservando o `cobrar` de cada item -- muda só
        ONDE, não O QUÊ. A rescisão USOU esta mesma saída de 29/07 a 21/08,
        quando foi revertida pra financeira agregada (regra 3 da spec 28) --
        não confundir as duas decisões, são perfis diferentes.
      `sem_flags` (manutenção) zera as duas flags e não gera financeira.

    🆕 O ITEM `nas_duas` (a Central) É O ÚNICO QUE VAI PARA OS DOIS LADOS.
    Decisão do usuário em 26/08: o técnico precisa ver que o veículo tem
    Central -- é ele quem desativa -- e o financeiro precisa saber que ela
    existe para parar de cobrar. Ele já chega aqui zerado e sem flags, então
    aparecer duas vezes não soma valor em lugar nenhum.

    ⚠️ NÃO É O `nas_duas` DE 14/08 DE VOLTA. Aquele copiava um item de
    COBRANÇA para a operacional com valor zero, deixando a cobrança de pé na
    financeira. Este não cobra em lado nenhum.
    """
    if perfil.get("financeira_embutida"):
        return list(resolvidos), []
    if perfil.get("sem_flags"):
        return [{**i, "cobrar": False, "comodato": False}
                for i in resolvidos], []
    return ([i for i in resolvidos
             if i.get("comodato") or i.get("nas_duas")
             or i.get("sem_flag_retirada")],
            itens_de_cobranca(resolvidos))


def montar_financeira(body: MontarInput, itens_financeiro: list[dict],
                      extras: list[dict] | None = None) -> dict:
    """OS financeira: 1 por termo, agregada de todas as placas.

    Cabeçalho fixo (regra 5): situação Financeiro, técnico Karla, prioridade
    sempre Normal -- a prioridade escolhida na tela é das operacionais.

    ⚠️ Recebe a lista JÁ SEPARADA, não `resolvidos`. Se ela rederivasse aqui, a
    prévia e a gravação poderiam divergir no dia em que o corte mudasse de
    lugar -- e prévia que diverge da gravação é pior que não ter prévia.
    """
    placas_txt = ", ".join(p.placa for p in body.placas)
    corpo = [dict(i) for i in itens_financeiro] + list(extras or [])
    itens_txt = "; ".join(i["descricao"] for i in corpo) or "—"
    descricao = (f"FINANCEIRO — TERMO {body.termo} | placas: {placas_txt} | "
                 f"itens: {itens_txt}")
    if not any(i.get("cobrar") for i in corpo):
        motivo = body.motivo_financeira_zero.strip() or "(não informado)"
        descricao += f" | SEM CUSTO — motivo: {motivo}"
    materiais = [dict(i) for i in corpo] + [
        material_fixo(cfg.ENTREGA_OS_ID, "ENTREGA OS")]
    return {
        "cliente_id": body.cliente_id,
        "placa": "(financeira)", "veiculo": "",
        "tipo_id": cfg.TIPO_CONTRATO_ID,
        "problema_id": cfg.FINANCEIRO_PROBLEMA_ID,
        "situacao_id": cfg.SITUACAO_FINANCEIRO_ID,
        "produto_servico_id": cfg.FINANCEIRO_PRODUTO_SERVICO_ID,
        "prioridade_id": cfg.PRIORIDADE_NORMAL_ID,
        "tecnico_id": cfg.FINANCEIRO_TECNICO_ID,
        "rotulo": "Financeira",
        "descricao": descricao,
        "materiais": materiais,
        "eh_financeira": True,
    }


# ── REGRA 12: o item de cobrança da substituição ──────────────────────────────

def financeira_substituicao(body: MontarInput, perfil: dict) -> dict:
    """O item de serviço da substituição -- desde 16/09 entra na OS de
    RETIRADA de cada placa (`financeira_embutida`), não numa financeira
    agregada separada. Chamado uma vez por placa, então o termo com N trocas
    cobra N x o valor, cada linha amarrada ao veículo que a gerou.

    🚨 O ID FOI RESOLVIDO PELO USUÁRIO EM 21/08, e falha alto se sumir. O nome
    "substituição em local diferente" tem DOIS registros idênticos no Harmonit
    (6967 e 54845); resolver por nome pegaria um no chute, então o id ficou
    fixo em `SUBSTITUICAO_LOCAL_DIFERENTE_ID` (`operacoes_config.py`).

    🆕 O VALOR TAMBÉM É FIXO EM CÓDIGO (decisão de 21/08, não do termo). O
    termo já trazia `taxa_local_diferente` (299,90) e `taxa_mesmo_local`
    (199,90) e o usuário recusou ler de lá: "preferiu o caminho automático".
    `body.valor_substituicao` continua tendo prioridade se algum dia for
    enviado, mas hoje nada no painel o preenche.
    """
    servico_id = perfil.get("financeira_servico_id")
    if not servico_id:
        raise HTTPException(422,
            "A financeira da substituição precisa do serviço de "
            "'substituição em local diferente', e ele ainda não foi escolhido. "
            "Há dois registros com o nome idêntico no Harmonit (6967 e 54845) "
            "e resolver por nome pegaria um no chute. Escolha o id antes de "
            "gerar.")
    valor = body.valor_substituicao
    if valor is None:
        valor = perfil.get("financeira_servico_valor") or 0.0
    valor = float(valor)
    onde = "local diferente" if body.local_diferente else "mesmo local"
    return {"harmonit_id": servico_id, "quantidade": 1,
            "valor_unitario": valor, "comodato": False,
            "cobrar": valor > 0,
            "descricao": f"SUBSTITUIÇÃO — {onde}"}


# ── REGRA 10: novo titular vira DUAS OS ──────────────────────────────────────

def equipamentos_agregados(body: MontarInput, perfil: dict, itens: list[dict],
                           dados: dict | None = None) -> list[dict]:
    """Na OS agregada (titularidade), UMA linha de equipamento POR PLACA.

    🚨 O VÍNCULO TRAZIA UM ÚNICO ITEM COM A QUANTIDADE DO TERMO -- 28 unidades
    de "RASTREADOR" para 28 veículos -- e todas viravam o mesmo ST310U, porque
    o vínculo mapeia TEXTO para produto fixo. Aqui cada veículo entra com o
    modelo que a WESO diz que ele tem.

    ⚠️ Sem nenhum equipamento resolvido, devolve a lista como estava: apagar o
    item do contrato e não pôr nada no lugar é pior que a imprecisão.
    """
    achados = []
    for p in body.placas:
        e = material_do_equipamento(perfil, p, itens, None, dados)
        if e:
            achados.append(e)
    if not achados:
        return list(itens)
    return [m for m in itens if not eh_rastreador(m)] + achados


def aviso(texto: str, placa: str | None = None) -> dict:
    """Um aviso, e de qual placa ele é.

    🚨 `placa=None` NÃO É DESCUIDO: é a marca de "isto é do lote, não de um
    veículo". "A base da WESO mudou no meio da leitura" não pertence a placa
    nenhuma, e forçar uma poria o recado numa OS ao acaso.
    """
    return {"texto": texto, "placa": placa}


def aviso_cobranca_sem_motivo(body: MontarInput, perfil: dict,
                              resolvidos: list[dict]) -> list[str]:
    """Cobrança zerada exige motivo, e vale nos DOIS caminhos.

    🚨 Com a financeira embutida (rescisão) a lista de cobrança separada fica
    sempre vazia por construção, então checar "não há itens financeiros"
    deixaria de valer justamente onde mais importa: no termo 8788 a TAXA DE
    RETIRADA vem riscada, valendo R$ 0,00. Por isso olha os itens de cobrança
    de verdade e o VALOR deles.
    """
    if perfil.get("sem_financeira"):
        return []
    # 🆕 23/09: no termo novo de transferência a financeira SÓ EXISTE SE HOUVER
    # COBRANÇA. Sem cobrança não há OS financeira, então pedir o motivo de
    # "cobrança zero" seria aviso falso -- em todo termo só de transferência.
    if perfil.get("financeira_so_com_cobranca"):
        return []
    # 🚨 O PERFIL PODE TRAZER O PROPRIO VALOR, e ate 21/08 isto nao era
    # olhado. `resolvidos` sao os itens do TERMO; num perfil SEM TERMO a lista
    # e vazia por construcao, entao `not cobrancas` dava True e o aviso
    # disparava mesmo com o perfil carregando valor. O operador lia "preencha o
    # motivo" com a cobranca ja preenchida -- e aviso falso treina a equipe a
    # ignorar aviso, que e a regra escrita em 19/08.
    # Espelha a linha que monta a hibrida: o valor e o DIGITADO, e o padrao do
    # perfil so entra quando ninguem digitou.
    _valor = (body.valor_ressarcimento if body.valor_ressarcimento is not None
              else perfil.get("servico_valor_inicial"))
    if float(_valor or 0) > 0:
        return []
    cobrancas = [i for i in resolvidos if i.get("cobrar")]
    sem_valor = (not cobrancas) or all(
        float(i.get("valor_unitario") or 0) == 0 for i in cobrancas)
    if sem_valor and not body.motivo_financeira_zero.strip():
        return ["Cobrança sem valor (saldo 0) e sem motivo informado — "
                "preencha o motivo (mudança de gestão, acordo interno, etc.) "
                "antes de gerar."]
    return []


def descricao_titularidade(perfil: dict, body: MontarInput,
                           dados: dict | None = None) -> str:
    """Aponta o termo do OUTRO lado (novo titular cita o anterior; antigo, o
    posterior) e lista as placas, cada uma com o modelo lido da WESO."""
    partes = []
    for p in body.placas:
        d = (dados or {}).get(eqp.chave(p.placa)) or {}
        modelo = d.get("modelo") or eqp.modelo_da_placa(p.placa)
        partes.append(f"{p.placa} ({eqp.modelo_efetivo(modelo)})" if modelo
                      else p.placa)
    rel = (f" | termo relacionado {body.termo_relacionado}"
           if body.termo_relacionado else "")
    return (f"{perfil['descricao_prefixo']}: TERMO {body.termo}{rel} | "
            f"placas: {', '.join(partes)}")


def montar_novo_titular(body: MontarInput, perfil: dict, resolvidos: list[dict],
                        dados: dict | None = None) -> list[dict]:
    """🆕 REGRA 10: DUAS OS, não mais uma híbrida.

    A híbrida antiga punha financeiro e comodato JUNTOS na mesma OS. A regra 7
    proíbe item de cobrança na OS de comodato, então ela não pode continuar
    existindo. Passa a ser 1 operacional só de comodato + 1 financeira com o
    cabeçalho padrão.

    ⚠️ NÃO CONFUNDIR com a híbrida que NASCE no ressarcimento (regra 11): lá é
    cobrança + oficina, sem nenhum item de comodato -- por isso não esbarra na
    regra 7. São compatíveis e não são a mesma coisa.
    """
    # 🆕 O `nas_duas` (a Central) entra aqui também. Esta OS não passa por
    # `separar_itens` -- foi o caminho que escapou na auditoria de 26/08, e
    # escaparia com placar verde. Como a OS é AGREGADA, a quantidade é o número
    # de placas, e não uma linha por placa.
    informativos = [{**i, "quantidade": len(body.placas)}
                    for i in resolvidos if i.get("nas_duas")]
    comodato = equipamentos_agregados(
        body, perfil, [i for i in resolvidos if i.get("comodato")], dados)
    comodato = list(comodato) + informativos
    descricao = descricao_titularidade(perfil, body, dados)
    placas_txt = ", ".join(p.placa for p in body.placas)
    operacional = {
        "cliente_id": body.cliente_id,
        "placa": placas_txt, "veiculo": "",
        "tipo_id": perfil.get("tipo_id", cfg.TIPO_CONTRATO_ID),
        "problema_id": perfil["problema_id"],
        "situacao_id": cfg.SITUACAO_NOVA_ID,
        "produto_servico_id": body.produto_servico_id,
        "prioridade_id": body.prioridade_id,
        "rotulo": "Novo titular (comodato)",
        "checklist": perfil.get("checklist", ""),
        "descricao": descricao,
        "materiais": materiais_operacional(comodato, body.produto_servico_id),
    }
    financeira = montar_financeira(body, itens_de_cobranca(resolvidos))
    financeira["rotulo"] = "Novo titular (financeira)"
    return [operacional, financeira]


def montar_antigo_titular(body: MontarInput, perfil: dict,
                          resolvidos: list[dict],
                          dados: dict | None = None) -> list[dict]:
    """1 OS agregada, com TODOS os itens do termo e SEM flegar nada.

    Decisão de 29/07, mantida: o contrato antigo está encerrando; quem assume
    comodato e cobrança é o novo titular, na OS dele. Por isso também NÃO tem
    financeira.
    """
    sem_flag = equipamentos_agregados(
        body, perfil,
        [{**i, "comodato": False, "cobrar": False} for i in resolvidos], dados)
    # ⚠️ O equipamento resolvido pela WESO volta com `comodato=True` nos perfis
    # de contrato; aqui ele também não flega, porque o contrato antigo está
    # encerrando e quem assume o comodato é o novo titular, na OS dele.
    sem_flag = [{**i, "comodato": False, "cobrar": False} for i in sem_flag]
    return [{
        "cliente_id": body.cliente_id,
        "placa": ", ".join(p.placa for p in body.placas), "veiculo": "",
        "tipo_id": perfil.get("tipo_id", cfg.TIPO_CONTRATO_ID),
        "problema_id": perfil["problema_id"],
        "situacao_id": cfg.SITUACAO_NOVA_ID,
        "produto_servico_id": body.produto_servico_id,
        "prioridade_id": body.prioridade_id,
        "rotulo": "Antigo titular",
        "checklist": perfil.get("checklist", ""),
        "descricao": descricao_titularidade(perfil, body, dados),
        "materiais": materiais_operacional(sem_flag, body.produto_servico_id),
    }]


# ── REGRA 11: a híbrida do ressarcimento ─────────────────────────────────────

def montar_ressarcimento(body: MontarInput, perfil: dict,
                         resolvidos: list[dict],
                         dados: dict | None = None) -> list[dict]:
    """🆕 REGRA 11: UMA OS híbrida por termo — cobrança + oficina, SEM comodato.

    🚨 POR QUE ELA PODE SER HÍBRIDA E A DO NOVO TITULAR NÃO. A regra 7 proíbe
    item de COBRANÇA na OS de COMODATO. Esta OS não tem item de comodato
    nenhum: é cobrança mais o trabalho de oficina que devolve o equipamento ao
    estoque. Sem comodato, sem conflito.

    A oficina não é exclusiva da OS operacional (decisão do usuário, 19/08) --
    é justamente ela que dispara a rotina de devolver ao estoque, na F5.

    O valor: no perfil COM termo ele vem do documento; no perfil SEM termo o
    operador digita. Zero mantém `cobrar` desmarcado, pela regra 4, sem
    exceção.
    """
    corpo = itens_de_cobranca(resolvidos)
    if perfil.get("produto_servico_id"):
        # 🚨 `is None`, NAO `or`: `or` nao distingue "nao informou" de
        # "informou zero", e zero e um valor legitimo -- o ramo "SEM CUSTO —
        # motivo" existe exatamente para ele. Enquanto o padrao do perfil era
        # 0,00 dava na mesma; com 0,01 passaria a ser impossivel digitar zero.
        valor = float(body.valor_ressarcimento
                      if body.valor_ressarcimento is not None
                      else (perfil.get("servico_valor_inicial") or 0.0))
        corpo.append({"harmonit_id": perfil["produto_servico_id"],
                      "quantidade": 1, "valor_unitario": valor,
                      "comodato": False, "cobrar": valor > 0,
                      "descricao": "RESSARCIMENTO"})
    placas_txt = ", ".join(p.placa for p in body.placas)
    termo_txt = f"TERMO {body.termo} | " if body.termo else ""
    descricao = f"{perfil['descricao_prefixo']}: {termo_txt}placas: {placas_txt}"
    if not any(i.get("cobrar") for i in corpo):
        motivo = body.motivo_financeira_zero.strip() or "(não informado)"
        descricao += f" | SEM CUSTO — motivo: {motivo}"
    return [{
        "cliente_id": body.cliente_id,
        "placa": placas_txt, "veiculo": "",
        "tipo_id": cfg.TIPO_CONTRATO_ID,
        "problema_id": perfil["problema_id"],
        # A híbrida nasce no Financeiro, com a técnica Karla -- é dali que a
        # cobrança sai. A oficina acontece na mesma OS.
        "situacao_id": perfil.get("situacao_id", cfg.SITUACAO_FINANCEIRO_ID),
        "produto_servico_id": body.produto_servico_id,
        "prioridade_id": cfg.PRIORIDADE_NORMAL_ID,
        "tecnico_id": perfil.get("tecnico_id"),
        "rotulo": "Ressarcimento (híbrida: cobrança + oficina)",
        "checklist": perfil.get("checklist", ""),
        "descricao": descricao,
        "materiais": [dict(i) for i in corpo] + [
            material_fixo(cfg.ENTREGA_OS_ID, "ENTREGA OS")],
        "hibrida": True,
    }]


def montar_venda(body: MontarInput, perfil: dict,
                 cliente_nome: str = "") -> list[dict]:
    """UMA OS de entrega de material por termo de venda. 2026-12-04.

    🔵 Ele, 04/12, dictou a descrição inteira: *"ENTREGA MATERIAL: 05 CARTÕES
    RFID | VENDA 349 | MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | O.S: 17197"*. O
    `| O.S: nnnnn` do fim NÃO sai daqui: ele é anexado depois que o Harmonit
    devolve o número (`numero_na_descricao`), porque antes disso o número não
    existe.

    🚨 SEM PLACA, E É A NATUREZA DELA. Uma venda entrega material; não há
    veículo, não há comodato, não há financeira (a venda já é cobrada no
    sistema de vendas -- o termo real traz "Boleto 09/12/2026 200,00", e pôr
    cobrança aqui cobraria duas vezes).

    🚨 UM ITEM POR TERMO, E MAIS DE UM É RECUSA, não escolha minha. 🔵 Decisão
    dele, 04/12: *"Mais de 1 item no termo -> para e avisa"*. Escolher "o
    primeiro" poria no cabeçalho um produto que o operador não viu.

    📏 OS DOIS MATERIAIS SÃO OS DA OS REAL. A 17197 tem `n_materiais = 2`, e
    `materiais_operacional([], ...)` produz exatamente dois: a linha do
    Produto/Serviço do cabeçalho e o ENTREGA OS fixo. ⚠️ A ponte devolve só a
    CONTAGEM, não as duas linhas -- então se a composição dela for outra, a
    diferença aparece na primeira venda gerada, visível, e não calada.

    ⚠️ O NOME DO PRODUTO SAI LITERAL DO TERMO. Ele escreveu "CARTÕES" e o termo
    diz "CARTAO RFID": pluralizar seria inventar dado. O que se formata é só a
    quantidade, com o zero à esquerda que ele escreveu ("05").
    """
    itens = list(body.itens or [])
    if len(itens) != 1:
        raise HTTPException(400,
            "A Venda gera uma OS por termo, com UM item. Este termo tem "
            f"{len(itens)} item(ns) — confira o documento. Qual produto vai no "
            "cabeçalho é decisão de quem lê o termo, não minha.")
    item = itens[0]
    # 🚨 `parse_valor`, NÃO `parse_qtd`: a quantidade do termo vem "5,000" e o
    # `parse_qtd` faz `int("5,000")`, que estoura e devolve ZERO -- a OS sairia
    # "00 CARTAO RFID" sem erro nenhum.
    quantidade = int(parse_valor(item.quantidade))
    if quantidade <= 0:
        raise HTTPException(400,
            f"O item do termo ({item.descricao or 'sem descrição'}) está com "
            f"quantidade {item.quantidade!r}, que não dá um número maior que "
            "zero. Confira o documento antes de gerar.")
    if not body.termo:
        raise HTTPException(400,
            "A Venda precisa do número da venda, que sai do termo. "
            "🔵 Decisão dele, 04/12: o número vem do termo, sempre.")

    partes = [f"{perfil['descricao_prefixo']}: {quantidade:02d} "
              f"{item.descricao}".rstrip(),
              f"VENDA {body.termo}"]
    # ⚠️ CLIENTE VAZIO NÃO VIRA "None" NEM SEGMENTO VAZIO: a descrição fica mais
    # curta. Escrever um separador sem conteúdo é a tela mentindo em miniatura.
    if (cliente_nome or "").strip():
        partes.append(cliente_nome.strip())
    return [{
        "cliente_id": body.cliente_id,
        "placa": "", "veiculo": "",
        "tipo_id": perfil["tipo_id"],
        "problema_id": perfil["problema_id"],
        "situacao_id": perfil.get("situacao_id", cfg.SITUACAO_NOVA_ID),
        "produto_servico_id": body.produto_servico_id,
        "prioridade_id": body.prioridade_id,
        "tecnico_id": perfil.get("tecnico_id"),
        "rotulo": "Venda (entrega de material)",
        "checklist": perfil.get("checklist", ""),
        "descricao": " | ".join(partes),
        "materiais": materiais_operacional([], body.produto_servico_id),
    }]


# ── A montagem ───────────────────────────────────────────────────────────────

def _op_por_placa(body: MontarInput, perfil: dict, p: PlacaOS,
                  materiais: list[dict], seriais: dict, recipientes: dict,
                  dados: dict) -> dict:
    """Uma OS operacional para uma placa."""
    d = (dados or {}).get(eqp.chave(p.placa)) or {}
    serie_saida = d.get("serie") or eqp.serie_de(seriais, p.placa)
    modelo = modelo_da_operacao(perfil, p, materiais, recipientes, dados)
    saida_bruto = d.get("modelo") or eqp.modelo_da_placa(p.placa)
    return {
        "cliente_id": body.cliente_id,
        "placa": p.placa, "veiculo": p.veiculo,
        "tipo_id": perfil["tipo_id"],
        # ⚠️ O `problema_id` da TELA não entra aqui. Ele só vence nos perfis
        # SEM TERMO -- num contrato o problema é ditado pelo documento, não
        # escolhido por quem digita. Quem aplica isso é `_aplicar_cabecalho`,
        # no router, junto com a resolução por nome.
        "problema_id": perfil["problema_id"],
        "situacao_id": cfg.SITUACAO_NOVA_ID,
        "produto_servico_id": body.produto_servico_id,
        "prioridade_id": body.prioridade_id,
        "descricao": perfil["descricao_template"].format(
            placa=p.placa, veiculo=p.veiculo, termo=body.termo,
            serie=serie_saida,
            serie_entrada=eqp.serie_que_entra(perfil, recipientes, p.placa),
            # 🚨 MODELO AUSENTE NÃO VIRA TEXTO INVENTADO. Sai o marcador, que é
            # honesto e visível, e a tela avisa antes do botão Gerar.
            modelo=modelo or eqp.MARCADOR_MODELO,
            modelo_saida=eqp.modelo_efetivo(saida_bruto,
                                            eqp.tem_leitor_rfid(materiais))),
        "rotulo": perfil["label"],
        "checklist": perfil.get("checklist", ""),
        "materiais": materiais_operacional(materiais, body.produto_servico_id),
    }


def montar_transf_novo(body: MontarInput, perfil: dict, resolvidos: list[dict],
                       seriais: dict, recipientes: dict,
                       dados: dict) -> list[dict]:
    """🆕 23/09 -- o termo novo de transferência: UMA OS POR PLACA, cada placa
    com o seu papel (decisão do usuário: o modelo é "meio híbrido").

      placa com NOVO CONTRATO -> TRANSFERE. A regra de 29/07 do antigo titular,
        só que por placa: todos os itens do termo, NENHUM flegado, sem
        financeira. Quem assume comodato e cobrança é o novo titular.
      placa sem NOVO CONTRATO -> RESCINDE. A lógica do perfil `rescisao`
        inteira -- tipo, problema, texto, comodato flegado, rotina de
        devolução -- lida do PRÓPRIO perfil `rescisao`, nunca copiada, para as
        duas não divergirem no dia em que a rescisão mudar.

    🚨 A FINANCEIRA SÓ EXISTE SE O TERMO TROUXER COBRANÇA (usuário, 23/09), e
    só das placas que rescindem. Um termo só de transferência não gera
    financeira nenhuma -- é o antigo titular, que não tem.

    ⚠️ Não usa a `alocacao` do `_preparar`: cada item do termo é "um por
    veículo" (o termo não tem coluna de quantidade), então cada placa leva
    uma unidade de cada, sem regra de distribuição.
    """
    rescisao = cfg.PERFIS["rescisao"]
    itens_resc_op, itens_resc_fin = separar_itens(rescisao, resolvidos)
    operacoes: list[dict] = []
    rescindem: list[PlacaOS] = []
    # 🚨 NO HÍBRIDO A COBRANÇA É DA RESCISÃO. Com placa rescindindo, o item
    # de cobrança vai para a financeira dela e NÃO entra, nem sem flag, na OS
    # de quem transfere -- ali seria um encargo que aquela placa não tem. Num
    # termo só de transferência vale a regra de 29/07 inteira: todos os itens.
    ha_rescisao = any(not p.novo_contrato for p in body.placas)
    da_transferencia = [i for i in resolvidos
                        if not (ha_rescisao and i.get("cobrar"))]

    for p in body.placas:
        if p.novo_contrato:
            sem_flag = [{**i, "quantidade": 1, "comodato": False, "cobrar": False}
                        for i in da_transferencia]
            equip = material_do_equipamento(perfil, p, sem_flag, recipientes, dados)
            # ⚠️ O equipamento da WESO volta com `comodato=True`; aqui também
            # não flega -- mesma razão do `montar_antigo_titular`.
            materiais = [{**m, "comodato": False, "cobrar": False}
                         for m in substituir_rastreador(sem_flag, equip)]
            op = _op_por_placa(body, perfil, p, materiais,
                               seriais, recipientes, dados)
            op["descricao"] += f" | NOVO CONTRATO {p.novo_contrato}"
            op["checklist"] = perfil.get("checklist_transfere", "")
            op["rotulo"] = f"Transfere para o contrato {p.novo_contrato}"
        else:
            rescindem.append(p)
            materiais = [{**i, "quantidade": 1} for i in itens_resc_op]
            equip = material_do_equipamento(rescisao, p, materiais,
                                            recipientes, dados)
            materiais = substituir_rastreador(materiais, equip)
            op = _op_por_placa(body, rescisao, p, materiais,
                               seriais, recipientes, dados)
            op["checklist"] = perfil.get("checklist_rescinde", "")
            op["rotulo"] = "Rescisão"
            # 🚨 A ROTINA LÊ ISTO, NÃO O PERFIL. O perfil 12 não tem
            # `desativa_apos_oficina` -- só a placa que rescinde devolve o
            # equipamento ao estoque; a que transfere fica onde está.
            op["caso_rotina"] = "rescisao"
        operacoes.append(op)

    cobranca = [{**i, "quantidade": len(rescindem)}
                for i in itens_resc_fin if i.get("cobrar")]
    if rescindem and cobranca:
        so_rescindem = body.model_copy(update={"placas": rescindem})
        fin = montar_financeira(so_rescindem, cobranca)
        fin["rotulo"] = "Financeira (rescisão)"
        operacoes.append(fin)
    return operacoes


def montar(body: MontarInput, perfil: dict, alocacao: list[list[dict]],
           itens_financeiro: list[dict], resolvidos: list[dict],
           seriais: dict | None = None, recipientes: dict | None = None,
           dados: dict | None = None, cliente_nome: str = "") -> list[dict]:
    """1 operação = 1 OS a criar. Devolve a lista completa, operacionais e
    financeira, na ordem em que serão gravadas.

    🆕 04/12: `cliente_nome` existe só para a descrição da Venda, que ele
    dictou com a razão social dentro. ⚠️ Ele vem RESOLVIDO PELO SERVIDOR, do
    espelho do Harmonit, nunca da tela -- nome que viaja da tela é nome que
    pode não ser o do `cliente_id` que vai na OS.
    """
    seriais = seriais or {}
    recipientes = recipientes or {}
    dados = dados or {}

    # ── perfis agregados: uma OS por termo, não por placa ────────────────────
    if perfil.get("venda"):
        return montar_venda(body, perfil, cliente_nome)
    if perfil.get("hibrida"):
        return montar_ressarcimento(body, perfil, resolvidos, dados)
    if perfil.get("titularidade") == "novo":
        return montar_novo_titular(body, perfil, resolvidos, dados)
    if perfil.get("titularidade") == "antigo":
        return montar_antigo_titular(body, perfil, resolvidos, dados)
    if perfil.get("titularidade") == "antigo_por_placa":
        return montar_transf_novo(body, perfil, resolvidos,
                                  seriais, recipientes, dados)

    operacoes: list[dict] = []
    for idx, p in enumerate(body.placas):
        materiais = alocacao[idx]
        equip = material_do_equipamento(perfil, p, materiais, recipientes, dados)
        materiais = substituir_rastreador(materiais, equip)

        if perfil["os_por_placa"] == 1:
            operacoes.append(_op_por_placa(body, perfil, p, materiais,
                                           seriais, recipientes, dados))
            continue

        if body.perfil == "substituicao":
            if not p.placa_entrada:
                raise HTTPException(400,
                    f"Placa {p.placa}: a Substituição exige a placa de entrada "
                    "(o veículo que recebe o equipamento).")
            base = dict(cliente_id=body.cliente_id,
                        situacao_id=cfg.SITUACAO_NOVA_ID,
                        produto_servico_id=body.produto_servico_id,
                        prioridade_id=body.prioridade_id)
            modelo = modelo_da_operacao(perfil, p, materiais, recipientes, dados)
            # 🆕 A COBRANÇA É POR PLACA, SÓ NA RETIRADA (usuário, 16/09). As
            # duas OS nasciam com o MESMO objeto `materiais` (a retirada e a
            # instalação apontavam pro mesmo `base`) -- por isso agora cada
            # uma monta a sua lista, senão o item de cobrança apareceria
            # duplicado na instalação também.
            materiais_retirada = materiais_operacional(
                (materiais + [financeira_substituicao(body, perfil)])
                if perfil.get("financeira_embutida") else materiais,
                body.produto_servico_id)
            operacoes.append({
                **base,
                "placa": p.placa, "veiculo": p.veiculo,
                "tipo_id": perfil["tipo_id_retirada"],
                "problema_id": perfil["problema_id_retirada"],
                "descricao": perfil["descricao_template_retirada"].format(
                    placa=p.placa, veiculo=p.veiculo, termo=body.termo,
                    serie=eqp.serie_de(seriais, p.placa),
                    modelo=modelo or eqp.MARCADOR_MODELO),
                "rotulo": "Retirada",
                "checklist": perfil.get("checklist_retirada", ""),
                "materiais": materiais_retirada,
            })
            # 🚨 SÉRIE E MODELO VÊM DA PLACA QUE SAI -- decisão do usuário
            # em 2026-09-02: "a OS de instalação sempre terá o mesmo ID que a
            # da correspondente da retirada". Na Substituição o equipamento é
            # O MESMO e só muda de veículo; no momento em que a OS é gerada ele
            # ainda está vinculado ao veículo antigo, então a placa de entrada
            # não tem o que devolver.
            #
            # ANTES lia da placa de entrada, e o resultado era "série não
            # localizada" na instalação -- medido no termo 8867 (OS 16829/16830,
            # 02/09), que a Erika teve de corrigir à mão. O comentário antigo
            # dizia que ler da mesma placa evitava "007933914 (modelo nao
            # localizado)": continua verdadeiro, e a placa coerente é a de
            # SAÍDA, onde série e modelo existem juntos.
            #
            # ⚠️ PLACA E VEÍCULO continuam vindo da entrada: quem RECEBE é o
            # veículo novo. Só o equipamento é que vem do antigo.
            operacoes.append({
                **base,
                "placa": p.placa_entrada, "veiculo": p.veiculo_entrada,
                "tipo_id": perfil["tipo_id_instalacao"],
                "problema_id": perfil["problema_id_instalacao"],
                "descricao": perfil["descricao_template_instalacao"].format(
                    placa=p.placa_entrada, veiculo=p.veiculo_entrada,
                    termo=body.termo,
                    serie=eqp.serie_de(seriais, p.placa),
                    modelo=modelo or eqp.MARCADOR_MODELO),
                "rotulo": "Instalação",
                "checklist": perfil.get("checklist_instalacao", ""),
                "materiais": materiais_operacional(
                    materiais, body.produto_servico_id),
            })
            continue

        raise HTTPException(500,
            f"Perfil '{body.perfil}' tem os_por_placa=2 e nenhum tratamento "
            "explícito. Isto é erro de configuração, não de uso.")

    # ── a financeira, uma por termo ──────────────────────────────────────────
    #
    # ⚠️ `financeira_embutida` hoje é a SUBSTITUIÇÃO (usuário, 16/09): a
    # cobrança já foi embutida por placa, na OS de retirada, lá no laço acima
    # -- chegar aqui com a flag ligada significa que não há financeira
    # agregada nenhuma pra montar. A rescisão usou esta mesma saída de 29/07 a
    # 21/08, quando foi revertida pra financeira agregada (regra 3 da spec 28)
    # -- perfis diferentes, decisões independentes.
    if perfil.get("sem_financeira") or perfil.get("financeira_embutida"):
        return operacoes

    operacoes.append(montar_financeira(body, itens_financeiro))
    return operacoes
