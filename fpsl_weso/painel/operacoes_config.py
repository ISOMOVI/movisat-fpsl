"""Perfis da aba OPERAÇÕES (`OPR_1.1`) — os 11 tipos de operação.

🚨 ESTE ARQUIVO É UM CLONE DE `templates_config.py`, E É DE PROPÓSITO.

A aba Operações substitui Cadastro de Placas e Gerar OS, e as duas velhas vão
ser apagadas. O critério de clonar está em `docs/fpsl/28_Operacoes.md`:

    Se a regra muda entre a aba velha e a nova, CLONA.
    Se é infraestrutura sem regra, REUSA.

Os perfis carregam regra e ela mudou: 9 viraram 11, dois foram renomeados e
seis regras de montagem de OS são outras. Importar o `templates_config` aqui
obrigaria a escolher entre quebrar as abas velhas e travar esta. Quando elas
saírem (F7), este arquivo já é autossuficiente e nada some junto.

⚠️ NÃO IMPORTE `templates_config` AQUI. Nem "só uma constante".

Os ids vieram de consulta ao vivo ao Harmonit; os novos foram conferidos em
2026-08-19 e a data está ao lado de cada um. Id fixo em código apodrece em
silêncio -- foi assim que 7 das 14 OS de manutenção ficaram com `tipo = 55`,
que não existe mais. Por isso Tipo e Problema, onde há nome confiável, são
resolvidos contra a lista viva; o id fica como último recurso para quando a
lista não responder.
"""

# ── Itens fixos ───────────────────────────────────────────────────────────────
ENTREGA_OS_ID = 285367  # serviço "ENTREGA OS" -- fixo em toda OS gerada aqui

# ── Campos fixos de OS ────────────────────────────────────────────────────────
# O "Tipo" da OS é SEMPRE Contrato nos perfis de contrato: a operação vive no
# Problema + Produto/Serviço, não no tipoId. A manutenção foge disto e resolve
# pelo nome.
TIPO_CONTRATO_ID = 2
# 🔵 09/12, DELE: toda OS OPERACIONAL gerada pelo FPSL (termo E Venda) nasce em
# 16487 "Pendente de ação da Movisat" -- era 38 "Novo Solicitação 1ª". Frase:
# *"só nasce em pendente movisat o que vem de OS - o 'Nova solicitação' se não
# for usado para nada deve sumir"*; e, perguntado sobre a Venda, escolheu 16487.
# É o mapa de etapa inicial de 11/11 ("OP vai para Pendente Ação Movisat").
# 📏 Medido em 09/12: a 38 tinha 0 de 74 OS abertas no painel.
# ⚠️ O NOME FICOU (`SITUACAO_NOVA_ID`) de propósito: é a situação em que a OP
# NASCE. Trocar o nome mexeria em 8 chamadores sem mudar comportamento.
SITUACAO_NOVA_ID = 16487        # OS operacional nasce em "Pendente de ação da Movisat"
SITUACAO_FINANCEIRO_ID = 15746  # OS financeira

# "Pendente de ação da Movisat" -- uma das 17 colunas do painel da Operação.
#
# 🔵 DECISÃO DELE, 04/12, sobre o card do ressarcimento: *"nasce nos dois ja
# disse, é hibirda o checklist é só para o card do OP. Mas como tem OS, a do OP
# deve ir para 'pendente movisat'"*.
#
# 🚨 POR QUE A SITUAÇÃO DE NASCIMENTO MUDOU, e não a coluna do painel. O
# checklist do card é chaveado pela situação REAL da OS (`checklist.do_card`,
# migração 128: situação 16487 + problema 7524). Nascendo em 15746, os quatro
# itens que ele pediu em 03/12 -- "Desativar placa na Weso / na Oficina /
# Central 24h / Chip de Dados" -- nunca podiam aparecer: 📏 medido em 04/12, os
# 4 modelos existem e `checklist_item` para 16487 é ZERO.
#
# ⚠️ A OS DEIXA DE CONSTAR COMO "Financeiro" NO HARMONIT, e isso é consequência
# aceita por ele. O card do painel Financeiro continua nascendo -- o que passou
# a levá-lo lá é `recebe_situacao` 16487 **com escopo de problema** 7524
# (migração 130 do MoviZap), e não mais a situação sozinha.
SITUACAO_PENDENTE_MOVISAT_ID = 16487

FINANCEIRO_PROBLEMA_ID = 11701          # Problema "FINANCEIRO"
FINANCEIRO_PRODUTO_SERVICO_ID = 606037  # serviço "FINANCEIRO" (cabeçalho)
FINANCEIRO_TECNICO_ID = 9617            # técnico Karla Alves (só na financeira)

# 381 Baixa · 382 Normal · 383 Alta · 384 Urgente.
# A operacional usa a escolhida na tela; a FINANCEIRA é SEMPRE Normal.
PRIORIDADE_NORMAL_ID = 382

# ── O serviço do CABEÇALHO da OP, amarrado por perfil (09/12) ─────────────────
#
# 🔵 DELE, 09/12: *"os serviços já existem nas listas de tipo e na OS é só
# amarrar e pronto - nenhuma é criada de qualquer jeito, elas vêm do painel que
# foi validado e amarrado"*.
#
# 🚨 O DEFEITO QUE ISTO FECHA (termo 8973, 08/12): a tela mandava
# `produto_servico_id: 0` quando ninguém escolhia o serviço na busca livre; o
# Harmonit recusou a OP ("Produto é obrigatório") e a FINANCEIRA, que tem
# cabeçalho fixo, nasceu sozinha -- card no Financeiro sem OS na Operação.
# Mesmo erro em 08/09 e 07/10.
#
# A lista é o que a operação USOU de fato (📏 `operacoes_passo` × `os_historico`,
# 24/08 a 08/12), e o PRIMEIRO de cada lista é o padrão que a tela já traz
# escolhido. Nomes lidos do catálogo do Harmonit em 09/12.
#
# ⚠️ SUBSTITUIÇÃO: 6967 fica, por decisão dele em 09/12, embora o catálogo o
# mostre "Inativo" e o 54845 (mesmo nome) "Ativo". Reavaliar se o Harmonit
# recusar o 6967.
# ⚠️ SEM LISTA = só "nunca 0": a VENDA (o serviço vem do código do item do
# termo, decisão de 04/12) e a `manutencao_upgrade` (nenhuma OS no histórico
# para medir).
SERVICO_NOME = {
    141363: "INSTALAÇÃO",
    7277: "RETIRADA CLIENTE",
    6968: "RETIRADA CAMPINAS",
    87496: "UPGRADE",
    13645: "TRANSFERÊNCIA DE CONTRATO",
    6966: "MANUTENÇÃO",
    12809: "MANUTENÇÃO COBRADA - CAMPINAS",
    12810: "MANUTENÇÃO COBRADA - CLIENTE",
    6967: "SUBSTITUIÇÃO DIA, HORÁRIO OU LOCAL DIFERENTE - CLIENTE",
    12808: "SUBSTITUIÇÃO MESMO DIA, HORÁRIO OU LOCAL - CLIENTE",
    12807: "SUBSTITUIÇÃO DIA, LOCAL E HORÁRIO DIFERENTE - CAMPINAS",
    7276: "SUBSTITUIÇÃO MESMO DIA, LOCAL E HORÁRIO - CAMPINAS",
    48028: "RESSARCIMENTO",
}
SERVICOS_DO_PERFIL = {
    "contrato_novo": (141363,),
    "aditivo": (141363,),
    "rescisao": (7277, 6968),
    "upgrade": (87496,),
    "transferencia_novo_titular": (13645,),
    "transferencia_antigo_titular": (13645,),
    "transferencia_termo_novo": (13645,),
    "manutencao_local": (6966, 12809, 12810),
    "manutencao_troca": (6966, 12809, 12810),
    "substituicao": (6967, 12808, 12807, 7276),
    "ressarcimento_sem_termo": (48028,),
    "ressarcimento_com_termo": (48028,),
}


# 🔵 09/12 (P6): a WESO não grava descrição de veículo acima de 50 caracteres.
LIMITE_DESCRICAO_VEICULO = 50


def servicos_do_perfil(perfil: str) -> list[dict]:
    """A lista que a tela oferece, o padrão primeiro. Vazia = escolha livre."""
    return [{"id": i, "descricao": SERVICO_NOME.get(i, str(i))}
            for i in SERVICOS_DO_PERFIL.get(perfil, ())]


def recusa_de_servico(perfil: str, produto_servico_id) -> str | None:
    """O recado que impede a geração, ou None. Chamado ANTES de criar qualquer OS."""
    try:
        sid = int(produto_servico_id or 0)
    except (TypeError, ValueError):
        sid = 0
    if sid <= 0:
        return ("Escolha o serviço do cabeçalho da OS antes de gerar — sem ele o "
                "Harmonit recusa a OS operacional e a financeira sairia sozinha.")
    lista = SERVICOS_DO_PERFIL.get(perfil)
    if lista and sid not in lista:
        nomes = ", ".join(f"{i} {SERVICO_NOME.get(i, '')}".strip() for i in lista)
        return (f"O serviço {sid} não é deste tipo de operação. Use um destes: {nomes}.")
    return None

# ── Ids dos perfis novos (conferidos ao vivo em 2026-08-19) ──────────────────
RESSARCIMENTO_SERVICO_ID = 48028   # serviço "RESSARCIMENTO" -- nome bate exato
RESSARCIMENTO_PROBLEMA_ID = 7524   # problema "RESSARCIMENTO" -- nome bate exato

# ── A Venda (04/12) ─────────────────────────────────────────────────────────
# 📏 Os dois ids saíram da OS 17197, a venda real que ELE mandou usar de
# modelo -- lidos ao vivo, não escolhidos por nome parecido.
#
# 🔵 ELE DECIDIU O PROBLEMA EM 04/12. Ele havia escrito *"Problema = 'VENDA'"*,
# e o problema "VENDA" existe (10281); a OS real está em **ENTREGA MATERIAL**,
# e a descrição que ele dictou começa com "ENTREGA MATERIAL:". Perguntado,
# escolheu o da OS real -- *"ENTREGA MATERIAL (7549)"*.
#
# 🚨 `VENDA_TIPO_ID` NÃO É 1783, E O NOME NÃO É O QUE PARECIA. 📏 Medido no
# catálogo do ERP (`tipos_os`, 04/12): **1783 = "Solicitação de Cliente"** e
# **1784 = "Ordem de Serviço"**. "Solicitação do Cliente", que ele escreveu,
# NÃO EXISTE no catálogo -- o nome dele casa com o 1783, e a OS real usa o 1784.
# 🔵 Perguntado em 04/12 com os dois nomes medidos à vista, ele escolheu o
# **1784**, o da OS real.
# ⚠️ Eu havia afirmado que 1784 se chamava "Solicitação do Cliente". Era falso,
# e a correção está aqui para ninguém a refazer pelo nome.
#
# ⚠️ NÃO HÁ `VENDA_SERVICO_ID`, de propósito: o produto do cabeçalho sai do
# CÓDIGO DO ITEM DO TERMO, por busca no catálogo do Harmonit (decisão dele,
# 04/12). Id fixo aqui faria toda venda sair com o mesmo produto, calada.
VENDA_TIPO_ID = 1784       # "Solicitação do Cliente" (não é o 1783)
VENDA_PROBLEMA_ID = 7549   # problema "ENTREGA MATERIAL"

# 🚨 PENDENTE DO USUÁRIO, E FALHA ALTO DE PROPÓSITO.
#
# O serviço pedido foi "substituição em locais diferentes cliente". Ele NÃO
# existe com esse nome no Harmonit, e o mais próximo tem DOIS registros com o
# nome IDÊNTICO (medido em 19/08):
#
#      6967  SUBSTITUIÇÃO DIA, HORÁRIO OU LOCAL DIFERENTE - CLIENTE
#     54845  SUBSTITUIÇÃO DIA, HORÁRIO OU LOCAL DIFERENTE - CLIENTE
#     12808  SUBSTITUIÇÃO MESMO DIA, HORÁRIO OU LOCAL - CLIENTE
#     12807  SUBSTITUIÇÃO  DIA, LOCAL E HORÁRIO DIFERENTE - CAMPINAS
#      7276  SUBSTITUIÇÃO MESMO DIA, LOCAL E HORÁRIO - CAMPINAS
#
# A regra da casa é resolver por NOME, não por id -- mas aqui o nome não
# decide: `_achar_por_nome` pegaria o primeiro da lista, no chute.
#
# ✅ RESOLVIDO PELO USUÁRIO EM 21/08: é o `6967`, com valor fixo de 299,90 e
# `cobrar` marcado. A tela não pergunta nada. A alternativa apresentada -- o
# operador marcar mesmo local × local diferente e o valor vir do termo, que já
# traz os dois (199,90 e 299,90) -- foi recusada: ele preferiu o caminho
# automático.
SUBSTITUICAO_LOCAL_DIFERENTE_ID = 6967
SUBSTITUICAO_LOCAL_DIFERENTE_VALOR = 299.90

# 🚨 A GUARDA QUE ACOMPANHA A ESCOLHA, E QUE NÃO A CONTRADIZ. Id fixo em código
# apodrece EM SILÊNCIO: foi assim que 7 das 14 OS de manutenção ficaram com
# `tipo = 55`, que não existe mais na lista do Harmonit e ninguém percebeu. A
# decisão de fixar é do usuário; fazer o apodrecimento APARECER é trabalho meu.
#
# Quem chama isto é a geração, com a lista viva do catálogo em mãos. Se o 6967
# tiver sumido, a OS financeira PARA com recado, em vez de sair apontando para
# um serviço que não existe -- lacuna visível é melhor que cobrança errada.
def conferir_servico_de_substituicao(servicos_vivos) -> str | None:
    """Devolve o recado do problema, ou None se está tudo certo.

    `servicos_vivos` é a lista que o Harmonit devolve; item com `id`.
    Lista vazia ou ausente NÃO acusa: não saber é diferente de saber que sumiu,
    e aviso falso treina a equipe a ignorar aviso.
    """
    if not servicos_vivos:
        return None
    ids = {str(s.get("id")) for s in servicos_vivos if isinstance(s, dict)}
    if str(SUBSTITUICAO_LOCAL_DIFERENTE_ID) in ids:
        return None
    return (f"O serviço {SUBSTITUICAO_LOCAL_DIFERENTE_ID} (substituição em "
            "local diferente) não está mais no catálogo do Harmonit. A OS "
            "financeira da substituição não sai até alguém escolher o "
            "substituto — o id está fixado em `operacoes_config.py`.")


# ── O tipo do veículo na WESO (complemento.tipo_eqp) ─────────────────────────
#
# 🚨 A TABELA CERTA NÃO É A DA DOCUMENTAÇÃO. `docs/weso/01_Veiculos.md` e um
# comentário antigo em `translators/weso.py` diziam 2=Caminhão, 5=Motocicleta
# -- cópia de material do fornecedor, nunca testada contra a API real. Medido
# ao vivo em 16/09, criando e corrigindo veículos de teste na Velasco e
# conferindo o dropdown real da tela da WESO: 2 é Moto, 5 é Máquina. Só estes
# 7 foram confirmados (é o que a tela mostrou); o resto da lista antiga
# (Barco, Carreta, Reboque...) FICA DE FORA até alguém repetir a mesma prova.
# NÃO REABRIR sem nova evidência do mesmo tipo (print do dropdown + teste).
#
# 🚨 A CRIAÇÃO DO VEÍCULO IGNORA ESTE CAMPO, SEMPRE -- testado com `tipo_eqp`
# em camelCase E em snake_case, aninhado em `complemento` na hora do
# `/Veiculos/Cadastro`: nas duas formas o veículo nasce com tipo 1 (Carro) e
# ignora o que foi mandado. Só o `PUT /Veiculos/Atualizar`, com o campo
# achatado (fora do `complemento`) e em snake_case, realmente grava -- por
# isso o tipo é sempre um SEGUNDO passo, depois que o veículo já existe.
TIPO_VEICULO_WESO: dict[str, int] = {
    "carro": 1,
    "moto": 2,
    "caminhao": 3,
    "portatil": 4,
    "maquina": 5,
    "onibus": 6,
    "trator": 7,
}


def resolver_tipo_veiculo(nome: str | None) -> int | None:
    """Nome escolhido na tela -> código real da WESO, ou `None` se não bate
    com nenhum dos 7 confirmados. Nunca inventa um código -- quem chama isto
    decide o que fazer com `None` (hoje: não corrige nada, silenciosamente).
    """
    if not nome:
        return None
    return TIPO_VEICULO_WESO.get(nome.strip().lower())


# ── A taxa de migração do Upgrade ────────────────────────────────────────────
#
# ✅ FIXO POR DECISÃO DO USUÁRIO EM 26/08: "pode deixar fixo, o objetivo do
# total do valor de migração é justamente esse". A alternativa que eu tinha
# implementado -- resolver pelo vínculo, como todo item de termo -- devolvia
# para a mesa dele a criação de um vínculo, que é exatamente o trabalho que a
# decisão evitava. Corrigido no mesmo dia.
#
# O catálogo tem UM candidato, conferido ao vivo, e por isso não houve escolha
# a levar para ele (ele pediu a lista só se houvesse dúvida):
#
#     79746  TAXA DE MIGRAÇÃO  [SERVIÇOS]
#
# ⚠️ É CONTORNO ROTULADO, e o motivo é o mesmo do 6967: id fixo em código
# apodrece EM SILÊNCIO -- foi assim que 7 das 14 OS de manutenção ficaram com
# `tipo = 55`. Por isso vem com guarda, e desta vez a guarda É CHAMADA na
# geração (a do 6967 nunca foi: um grep pelos chamadores devolve só testes).
TAXA_MIGRACAO_ID = 79746

# Itens que o painel resolve por ID FIXO, sem passar pelo vínculo. A chave é a
# descrição normalizada -- sem acento, caixa alta, espaço colapsado.
#
# 🚨 ENTRAR AQUI É DECISÃO DO USUÁRIO, ITEM A ITEM. O caminho normal do painel
# é o vínculo, que ele edita na tela sem depender de mim; cada linha desta
# tabela é um item que deixou de ser editável por ele.
ITENS_COM_ID_FIXO = {
    "TAXA DE MIGRACAO": TAXA_MIGRACAO_ID,
}


def conferir_taxa_de_migracao(servicos_vivos) -> str | None:
    """Devolve o recado do problema, ou None se está tudo certo.

    Mesmo desenho da guarda do 6967: lista vazia NÃO acusa, porque não saber é
    diferente de saber que sumiu, e aviso falso treina a equipe a ignorar
    aviso.
    """
    if not servicos_vivos:
        return None
    ids = {str(s.get("id")) for s in servicos_vivos if isinstance(s, dict)}
    if str(TAXA_MIGRACAO_ID) in ids:
        return None
    return (f"O serviço {TAXA_MIGRACAO_ID} (TAXA DE MIGRAÇÃO) não está mais no "
            "catálogo do Harmonit, e o id está fixado em "
            "`operacoes_config.py`. A taxa do upgrade sairia apontando para um "
            "serviço que não existe — confira antes de gerar.")


# ── Checklists da Solução Técnica (OS operacional) ───────────────────────────
# Cada texto é colado ABAIXO do separador `-------------` no campo
# `solucaoTecnica` da OS. O técnico preenche os subcampos.

CHECKLIST_CONTRATO_NOVO = (
    "Configurar equipamento / Sistema ->\n"
    "Registro dos testes:\n"
    "\n"
    "Preparação para entrega ->\n"
    "Registro dos itens:\n"
    "\n"
    "Entrega ou Envio por correio/transportadora ->\n"
    "Entrega:\n"
    "Código de Rastreio:\n"
    "\n"
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço Realizado ->"
)

CHECKLIST_RETIRADA = (
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço realizado ->\n"
    "\n"
    "Aguardando devolução de equipamento ->\n"
    "Código de rastreio:\n"
    "\n"
    "Equipamento recebido->"
)

CHECKLIST_TRANSFERENCIA = (
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço Realizado ->"
)

CHECKLIST_MANUTENCAO_LOCAL = (
    "Pendente de ação da Movisat ->\n"
    "Diagnóstico:\n"
    "Solução ou Direcionamento:\n"
    "\n"
    "Configurar equipamento / Sistema ->\n"
    "Registro dos testes:\n"
    "\n"
    "Preparação para entrega ->\n"
    "Registro dos itens:\n"
    "\n"
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço Realizado ->"
)

CHECKLIST_MANUTENCAO_TROCA = (
    "Pendente de ação da Movisat ->\n"
    "Diagnóstico:\n"
    "Solução ou Direcionamento:\n"
    "\n"
    "Configurar equipamento / Sistema ->\n"
    "Registro dos testes:\n"
    "\n"
    "Preparação para entrega ->\n"
    "Registro dos itens:\n"
    "\n"
    "Entrega ou Envio por correio/transportadora ->\n"
    "Entrega:\n"
    "Código de Rastreio:\n"
    "\n"
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço Realizado ->"
)

CHECKLIST_SUBSTITUICAO_INSTALACAO = (
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço Realizado ->"
)

CHECKLIST_SUBSTITUICAO_RETIRADA = (
    "Agendar serviço ->\n"
    "Datas:\n"
    "Dados e valores:\n"
    "Acesso técnico:\n"
    "\n"
    "Serviço Agendado ->\n"
    "Validações:\n"
    "\n"
    "Serviço realizado ->"
)

CHECKLIST_RESSARCIMENTO = (
    "Cancelamento de items ->\n"
    "Linha móvel:\n"
    "ID Weso:\n"
    "Central 24hrs:\n"
    "\n"
    "Serviço realizado ->\n"
    "\n"
    "Aguardando devolução de equipamento ->\n"
    "Código de rastreio:\n"
    "\n"
    "Equipamento recebido->"
)


PERFIS = {
    # ── 1 ─────────────────────────────────────────────────────────────────────
    # ⚠️ RENOMEADO (usuário, 19/08). Era "Cliente novo".
    #
    # 🚨 POR QUE TESTE DE TECNOLOGIA CABE AQUI, e não vira perfil próprio: o
    # perfil é definido pelo que a OS FAZ, não pelo motivo comercial. Um teste
    # faz exatamente isto -- placa nova, instalação, comodato, 1 OS por placa.
    # Perfil separado duplicaria template e ids idênticos.
    #
    # E só ficou possível agora: antes da regra 4 nova, a financeira de valor
    # zero ESCONDIA os itens, e o teste saía com uma financeira vazia. Com os
    # itens aparecendo e o `cobrar` desmarcado, o mesmo perfil serve contrato
    # pago e teste gratuito -- quem separa é o VALOR, não uma flag.
    "contrato_novo": {
        "checklist": CHECKLIST_CONTRATO_NOVO,
        "label": "Contrato novo ou teste de tecnologia",
        "tipo_id": 76,
        "problema_id": 7457,   # "CONTRATO NOVO" -- nome bate exato
        "os_por_placa": 1,
        "etapa_placas": "cria",
        "modelo_origem": "placa",
        "descricao_template": "Instalação: {placa} | {veiculo} | {serie} ({modelo}) | TERMO {termo}",
    },

    # ── 2 ─────────────────────────────────────────────────────────────────────
    # ⚠️ RENOMEADO (usuário, 19/08). Era "Aditivo". Mesma razão do perfil 1.
    "aditivo": {
        "checklist": CHECKLIST_CONTRATO_NOVO,
        "label": "Aditivo ou teste upgrade",
        "tipo_id": 76,
        "problema_id": 7372,   # "ADITIVO" -- nome bate exato
        "os_por_placa": 1,
        "etapa_placas": "cria",
        "modelo_origem": "placa",
        "descricao_template": "Instalação: {placa} | {veiculo} | {serie} ({modelo}) | TERMO {termo}",
    },

    # ── 3 ─────────────────────────────────────────────────────────────────────
    # 🚨 A RESCISÃO TEM OS OPERACIONAL **E** OS FINANCEIRA (decisão do usuário,
    # 21/08: "rescisao tera OS OP e FIN, decisão nova do pessoal"). É a regra 3
    # da spec 28, e ela REVERTE a decisão de 29/07 -- com autorização, não por
    # engano.
    #
    # ⚠️ O QUE A DECISÃO DE 29/07 PROTEGIA, E QUE VOLTA A SER RISCO. Naquela
    # data o item de cobrança (Taxa de Retirada, aviso prévio) ia embutido em
    # CADA OS de placa, com o `cobrar` preservado, "porque é mais seguro
    # assim": a cobrança ficava amarrada ao veículo que a gerou, em vez de num
    # agregado que pode ser fechado sem conferir placa a placa. Agora ela é uma
    # OS só por termo, e conferir placa a placa passa a depender da etapa 3 --
    # que a aba nova tem e a tela velha não tinha. Foi essa a mudança de
    # contexto que tornou a reversão possível.
    #
    # Reavaliar se: aparecer financeira de rescisão fechada sem que as
    # operacionais do mesmo termo tenham sido conferidas.
    "rescisao": {
        "checklist": CHECKLIST_RETIRADA,
        "label": "Rescisão",
        "tipo_id": 57,
        "problema_id": 7502,   # "RESCISÃO" -- nome bate exato
        "os_por_placa": 1,
        "etapa_placas": "confere",
        "desativa_apos_oficina": True,   # rotina: devolve ao estoque
        "modelo_origem": "placa",
        "descricao_template": "Retirada: {placa} | {veiculo} | {serie} ({modelo}) | TERMO {termo}",
    },

    # ── 4 ─────────────────────────────────────────────────────────────────────
    # 🚨 SUBSTITUIÇÃO TROCA O VEÍCULO. O equipamento é o MESMO e vai do veículo
    # A para o B -- os dois reais, os dois no documento. Por isso 2 OS e por
    # isso o modelo se lê da placa que SAI, também na OS de instalação.
    # (O Upgrade é o contrário: troca o EQUIPAMENTO, veículo é o mesmo.)
    #
    # 🆕 GANHA FINANCEIRA (usuário, 19/08): serviço de local diferente, valor
    # fixo, `cobrar` MARCADO -- tem valor, flega, sem exceção à regra 2.
    #
    # 🆕 `placa_entrada` passa a ser CADASTRADA nos dois sistemas. Hoje ela só
    # existia na geração de OS e nunca nascia em lugar nenhum.
    #
    # 🆕 PAROU DE GERAR OS FINANCEIRA SEPARADA (usuário, 16/09): a cobrança
    # embutida vai em CADA OS de retirada, uma por placa -- termo com N trocas
    # cobra N x 299,90, e não mais um valor único agregado por termo. É o
    # oposto do que foi decidido pra rescisão em 21/08 (que SAIU do embutido
    # pra agregada), e é intencional: perfis diferentes, decisão dele nos dois
    # casos. Ver `financeira_embutida` em `operacoes_os.py`.
    "substituicao": {
        "checklist_retirada": CHECKLIST_SUBSTITUICAO_RETIRADA,
        "checklist_instalacao": CHECKLIST_SUBSTITUICAO_INSTALACAO,
        "label": "Substituição (troca de equipamento)",
        "tipo_id_retirada": 73,
        "tipo_id_instalacao": 72,
        "problema_id_retirada": 7471,    # "SUBSTITUIÇÃO/RETIRADA"
        "problema_id_instalacao": 7472,  # "SUBSTITUIÇÃO/INSTALAÇÃO"
        "os_por_placa": 2,
        "etapa_placas": "cria_entrada",
        "modelo_origem": "placa",
        "financeira_embutida": True,
        "financeira_servico_id": SUBSTITUICAO_LOCAL_DIFERENTE_ID,
        "financeira_servico_valor": SUBSTITUICAO_LOCAL_DIFERENTE_VALOR,
        "financeira_servico_cobrar": True,
        # rotina: solta do veículo antigo, confere Estoque relendo, vincula na
        # placa_entrada. É o ÚNICO perfil que vincula.
        "vincula_apos_oficina": True,
        "descricao_template_retirada": "SUBSTITUIÇÃO RETIRADA: {placa} | {veiculo} | {serie} ({modelo}) | TERMO {termo}",
        "descricao_template_instalacao": "SUBSTITUIÇÃO INSTALAÇÃO: {placa} | {veiculo} | {serie} ({modelo}) | TERMO {termo}",
    },

    # ── 5 e 6 ─────────────────────────────────────────────────────────────────
    # São 2 DOCUMENTOS separados (o antigo titular no formato Rescisão, o novo
    # no formato Contrato Novo), cada um subido no seu perfil. Fisicamente nada
    # se move: o veículo e o equipamento ficam no lugar, a transferência é
    # administrativa. Cada perfil gera OS AGREGADA -- independe do nº de placas.
    #
    # 🆕 O NOVO TITULAR VIRA DUAS OS (usuário, 19/08). Era 1 híbrida com
    # financeiro e comodato JUNTOS; a regra 7 nova proíbe item de cobrança na
    # OS de comodato, então a híbrida não pode continuar existindo. Passa a ser
    # 1 operacional de comodato + 1 financeira com o cabeçalho padrão.
    "transferencia_novo_titular": {
        # 🔵 09/12, dele: *"novo titular precisa de OS na OP para as ações
        # sistêmicas tbm, mas pode nascer com o checklist em branco por enquanto"*.
        "checklist": "",
        "label": "Transferência — Novo titular",
        "problema_id": 7474,   # TRANSFERÊNCIA DE TITULARIDADE
        "os_por_placa": 1,     # informativo; a geração é agregada
        "etapa_placas": "confere",
        "titularidade": "novo",
        "agregada": True,
        # ⚠️ `situacao_id` e `tecnico_id` SAÍRAM daqui. Eles existiam para
        # transformar a OS única em financeira; agora a financeira é separada e
        # traz o cabeçalho dela.
        "modelo_origem": "placa",
        "descricao_prefixo": "TRANSFERENCIA TITULARIDADE (NOVO TITULAR)",
    },
    # ⚠️ O ANTIGO TITULAR NÃO MUDA, e NÃO TEM FINANCEIRA.
    # Decisão de 29/07: gera tudo numa OS só, com TODOS os itens do termo, e
    # SEM flegar financeiro nem comodato -- só insere. O contrato antigo está
    # encerrando; quem assume comodato e cobrança é o novo titular, na OS dele.
    "transferencia_antigo_titular": {
        "checklist": CHECKLIST_TRANSFERENCIA,
        "label": "Transferência — Antigo titular",
        "problema_id": 7474,
        "os_por_placa": 1,
        "etapa_placas": "confere",
        "titularidade": "antigo",
        "agregada": True,
        "sem_financeira": True,
        "modelo_origem": "placa",
        "descricao_prefixo": "TRANSFERENCIA TITULARIDADE (ANTIGO TITULAR)",
    },

    # ── 12 ────────────────────────────────────────────────────────────────────
    # 🆕 O TERMO NOVO DE TRANSFERÊNCIA (usuário, 23/09): "TERMO DE TRANSF. DE
    # TIT.: RESCISÃO", medido nos termos 8873 e 8880. Perfil NOVO e não ajuste
    # do 6 porque o 6 continua recebendo o modelo velho enquanto ele existir;
    # o usuário desativa o 6 quando não houver mais nenhum.
    #
    # 🚨 1 OS POR PLACA, NÃO AGREGADA -- ao contrário do 6. O modelo é "meio
    # híbrido": mistura placa que TRANSFERE (tem NOVO CONTRATO) e placa que
    # RESCINDE (não tem). Cada placa sai com o seu papel:
    #   transfere -> este perfil: problema 7474, TODOS os itens SEM flag, sem
    #                financeira -- a regra de 29/07 do antigo titular, por placa;
    #   rescinde  -> a lógica do perfil `rescisao`, inteira: tipo 57, problema
    #                7502, comodato flegado, rotina de devolução ao estoque, e
    #                financeira SÓ SE O TERMO TROUXER COBRANÇA.
    # Ver `montar_transf_novo` em `operacoes_os.py`.
    #
    # ⚠️ O MESMO DOCUMENTO SERVE OS DOIS LADOS (usuário, 23/09): quando o novo
    # titular assinar, ele sobe AQUI. Por enquanto só existe a OS do antigo --
    # o lado novo se desenha quando houver um assinado.
    #
    # ⚠️ O "Contrato ATUAL" de cada placa é lido e NÃO vai para a OS: é
    # informação interna, não do painel (usuário, 23/09).
    "transferencia_termo_novo": {
        "checklist_transfere": CHECKLIST_TRANSFERENCIA,
        "checklist_rescinde": CHECKLIST_RETIRADA,
        "label": "NOVO - Termo de transf. de tit.: Rescisão",
        "tipo_id": TIPO_CONTRATO_ID,
        "problema_id": 7474,   # TRANSFERÊNCIA DE TITULARIDADE, o mesmo do 5 e do 6
        "os_por_placa": 1,
        "etapa_placas": "confere",
        "titularidade": "antigo_por_placa",
        "financeira_so_com_cobranca": True,
        "leitor_proprio": True,   # `operacoes_extracao.ler_termo_transf_novo`
        "modelo_origem": "placa",
        "descricao_template": ("TRANSFERENCIA TITULARIDADE (ANTIGO TITULAR): "
                               "{placa} | {veiculo} | {serie} ({modelo}) | TERMO {termo}"),
    },

    # ── 7 ─────────────────────────────────────────────────────────────────────
    # 🚨 UPGRADE TROCA O EQUIPAMENTO, o veículo é o mesmo -- por isso 1 OS só,
    # na placa real. A placa `-UPGRADE` é RECIPIENTE: nunca é veículo de OS,
    # entra só como chave para descobrir a série do que entra.
    #
    # 🚨 RECIPIENTE SÓ NA WESO. Ele é bancada do setor de configuração, não
    # veículo do cliente -- no Harmonit não entra.
    "upgrade": {
        "checklist": CHECKLIST_CONTRATO_NOVO,
        "label": "Upgrade de tecnologia",
        "tipo_id": 77,
        "problema_id": 7484,   # "UPGRADE" -- nome bate exato
        "os_por_placa": 1,
        "etapa_placas": "cria",
        "placa_teste_sufixo": "-UPGRADE",
        "recipiente_so_weso": True,
        # Confere que o recipiente pertence AO TERMO SUBIDO. Placa que já passou
        # por upgrade tem recipiente VELHO com outro termo; sem isto pegaríamos
        # a série do equipamento anterior, em silêncio.
        "placa_teste_descricao": "TERMO {termo}",
        # No upgrade o modelo que interessa é o que ENTRA.
        "modelo_origem": "placa_teste",
        "libera_serie": True,
        "descricao_template": "Upgrade: {placa} | {veiculo} | SAIRÁ: {serie} ({modelo_saida}) | ENTRARÁ: {serie_entrada} ({modelo}) | TERMO {termo}",
    },

    # ── 8 e 9 — sem termo ─────────────────────────────────────────────────────
    # 🚨 NÃO NASCEM DE DOCUMENTO. Os perfis de contrato vêm de um PDF assinado;
    # a manutenção vem de um chamado. Não há extração, não há número de termo e
    # não há item de contrato -- o que existe é uma placa e um defeito.
    #
    # 🚨 TIPO E PROBLEMA VÃO POR NOME. Das 14 OS de manutenção abertas na mão,
    # 7 usam `tipo = 55`, que não está mais na lista. Os `*_id` abaixo são só o
    # último recurso para quando a lista não responder: transiente de rede não
    # pode impedir a geração, mas nome que sumiu tem de impedir.
    #
    # 🚨 MANUTENÇÃO NÃO FLEGA COBRAR NEM COMODATO em nenhum item, e não gera
    # financeira. O equipamento aparece como material para o técnico saber com
    # o que vai lidar -- não é patrimônio saindo nem cobrança entrando.
    "manutencao_local": {
        "checklist": CHECKLIST_MANUTENCAO_LOCAL,
        "label": "Manutenção no local",
        "tipo_nome": "Solicitação de Cliente",
        "tipo_id": 1783,
        "problema_nome": "MANUTENÇÃO",
        "problema_id": 7384,
        "produto_servico_nome": "MANUTENÇÃO",
        "os_por_placa": 1,
        "etapa_placas": "confere",
        "sem_termo": True,
        "sem_flags": True,
        "sem_financeira": True,
        "numero_na_descricao": True,
        # Sem recipiente: interessa o equipamento que JÁ ESTÁ no veículo.
        "modelo_origem": "placa",
        "descricao_template": "MANUTENÇÃO NO LOCAL: {placa} | {veiculo} | {serie} ({modelo})",
    },
    "manutencao_troca": {
        "checklist": CHECKLIST_MANUTENCAO_TROCA,
        "label": "Manutenção com troca",
        "tipo_nome": "Solicitação de Cliente",
        "tipo_id": 1783,
        "problema_nome": "MANUTENÇÃO",
        "problema_id": 7384,
        "produto_servico_nome": "MANUTENÇÃO",
        "os_por_placa": 1,
        # 🆕 A TELA PASSA A CRIAR O RECIPIENTE (usuário, 19/08). Hoje ele nasce
        # pelo setor de configuração minutos antes da OS, e é POR ISSO que a
        # manutenção lê a WESO ao vivo (16 a 30s). Criando na tela, ela sabe o
        # que criou: a leitura ao vivo do recipiente deixa de ser necessária.
        "etapa_placas": "cria",
        "sem_termo": True,
        "sem_flags": True,
        "sem_financeira": True,
        "numero_na_descricao": True,
        "placa_teste_sufixo": "-MANUT",
        "recipiente_so_weso": True,
        # ⚠️ TRAVA MAIS FRACA QUE A DO UPGRADE, e de propósito: o upgrade
        # compara com `TERMO {termo}`, que identifica a rodada; a manutenção não
        # tem termo e todo recipiente se chama `MANUTENCAO`. Isto prova que é UM
        # recipiente de manutenção, não que é o DESTA. O que fecha o resto é
        # liberar a série no fim: recipiente usado deixa de existir.
        "placa_teste_descricao": "MANUTENCAO",
        "modelo_origem": "placa_teste",
        "libera_serie": True,
        "descricao_template": "MANUTENÇÃO COM TROCA: {placa} | {veiculo} | SAIRÁ: {serie} ({modelo_saida}) | ENTRARÁ: {serie_entrada} ({modelo})",
    },
    # ── 13. MANUTENÇÃO COM UPGRADE DE TECNOLOGIA (04/12) ─────────────────────
    #
    # 🔵 Pedido dele, 04/12: *"É identico ao 'Manutenção com troca', porém, no
    # texto que vai na descrição deve ir 'Manutenção com Upgrade'"*.
    #
    # 🚨 IDÊNTICO QUER DIZER IDÊNTICO: tipo 1783, problema 7384, produto
    # MANUTENÇÃO, uma OS por placa, recipiente criado pela tela, sem termo, sem
    # flags, sem financeira, série liberada no fim. Nada aqui é escolha minha
    # além das DUAS linhas que ele nomeou -- `label` e `descricao_template`.
    #
    # ⚠️ O SUFIXO É O ÚNICO EXTRA, e é para não colidir no NOME do recipiente:
    # a mesma placa em manutenção e em upgrade geraria dois recipientes com o
    # mesmo nome. A `placa_teste_descricao` fica **"MANUTENCAO"**, igual à da
    # troca, de propósito: mudá-la mudaria a força da trava, que é regra dele e
    # já está documentada como fraca no perfil acima.
    "manutencao_upgrade": {
        "checklist": CHECKLIST_MANUTENCAO_TROCA,
        "label": "Manutenção com Upgrade de tecnologia",
        "tipo_nome": "Solicitação de Cliente",
        "tipo_id": 1783,
        "problema_nome": "MANUTENÇÃO",
        "problema_id": 7384,
        "produto_servico_nome": "MANUTENÇÃO",
        "os_por_placa": 1,
        "etapa_placas": "cria",
        "sem_termo": True,
        "sem_flags": True,
        "sem_financeira": True,
        "numero_na_descricao": True,
        "placa_teste_sufixo": "-UPGRADE",
        "recipiente_so_weso": True,
        "placa_teste_descricao": "MANUTENCAO",
        "modelo_origem": "placa_teste",
        "libera_serie": True,
        "descricao_template": "MANUTENÇÃO COM UPGRADE: {placa} | {veiculo} | SAIRÁ: {serie} ({modelo_saida}) | ENTRARÁ: {serie_entrada} ({modelo})",
    },

    # ── 10 e 11 — ressarcimento (novos em 19/08) ──────────────────────────────
    # 🚨 HÍBRIDA: COBRANÇA + OFICINA, SEM COMODATO. Não confundir com a híbrida
    # que ACABOU (transferência novo titular), que era cobrança + comodato na
    # mesma OS e morreu pela regra 7. Esta não tem item de comodato nenhum,
    # então não esbarra nela.
    #
    # A oficina não é exclusiva da OS operacional (usuário, 19/08) -- é ela que
    # dispara a rotina de devolver o equipamento ao estoque.
    #
    # ⚠️ EQUIPAMENTO E CHIP NA WESO ESTÃO FORA DO ESCOPO DA TELA. Aqui se
    # cuida de placa, cliente e OS. Quem encosta em equipamento é a rotina.
    "ressarcimento_sem_termo": {
        "checklist": CHECKLIST_RESSARCIMENTO,
        "label": "Ressarcimento sem termo",
        "problema_id": RESSARCIMENTO_PROBLEMA_ID,
        "produto_servico_id": RESSARCIMENTO_SERVICO_ID,
        "os_por_placa": 1,
        "etapa_placas": "confere",
        "sem_termo": True,
        "agregada": True,
        "hibrida": True,          # cobrança + oficina na mesma OS
        # 🔵 04/12: 16487, não 15746 -- ver o comentário da constante.
        "situacao_id": SITUACAO_PENDENTE_MOVISAT_ID,
        "tecnico_id": FINANCEIRO_TECNICO_ID,
        # Valor nasce zero e o operador digita. Zero mantém `cobrar`
        # DESMARCADO, pela regra 4 -- sem exceção (usuário, 19/08).
        # 🚨 0,01 POR DECISAO DELE (21/08). O ressarcimento sem termo nao
        # nasce de documento, entao nao ha item de onde tirar valor -- e com
        # 0,00 a OS saia "SEM CUSTO", com `cobrar` desmarcado, para uma
        # operacao que por definicao e um reembolso. O centavo faz a linha de
        # cobranca existir e ser corrigida no Harmonit depois.
        "servico_valor_inicial": 0.01,
        "desativa_apos_oficina": True,
        "modelo_origem": "placa",
        "descricao_prefixo": "RESSARCIMENTO",
    },
    "ressarcimento_com_termo": {
        "checklist": CHECKLIST_RESSARCIMENTO,
        "label": "Ressarcimento com termo",
        "problema_id": RESSARCIMENTO_PROBLEMA_ID,
        "produto_servico_id": RESSARCIMENTO_SERVICO_ID,
        "os_por_placa": 1,
        "etapa_placas": "confere",
        "agregada": True,
        "hibrida": True,
        # 🔵 04/12: 16487, não 15746 -- ver o comentário da constante.
        "situacao_id": SITUACAO_PENDENTE_MOVISAT_ID,
        "tecnico_id": FINANCEIRO_TECNICO_ID,
        # Aqui o valor final vem do termo, não é digitado.
        "valor_do_termo": True,
        "desativa_apos_oficina": True,
        "modelo_origem": "placa",
        "descricao_prefixo": "RESSARCIMENTO",
    },
    # ── 15. VENDA (04/12) ────────────────────────────────────────────────────
    #
    # 🔵 Pedido dele, 04/12: *"Tambem precisamos de um novo tipo chamado
    # 'Venda', que será enviado o termo da venda; tipo dela é 'Solicitação do
    # Cliente' -- Problema = ... o campo produto ou serviço do cabeçalho deve
    # ser escolhido pelos dados do termo"*.
    #
    # 🚨 É O PRIMEIRO PERFIL SEM PLACA, e isso é a natureza dele: uma venda
    # entrega MATERIAL (5 cartões RFID), não mexe em veículo. Por isso
    # `sem_placas` e `agregada`: UMA OS por termo, e o laço por placa de
    # `montar` nunca a vê -- ela sai pelo `montar_venda`, como a híbrida do
    # ressarcimento sai pelo `montar_ressarcimento`.
    #
    # 🚨 SEM `produto_servico_id` FIXO. O cabeçalho vem do CÓDIGO do item do
    # termo, buscado no catálogo do Harmonit na extração. 🔵 E a nota dele,
    # 04/12, para quando a busca falha: *"se nao encontrar, operador escolhe na
    # tela mas informa ele"* -- a tela avisa qual código não casou e pede a
    # escolha; a geração não adivinha.
    #
    # ⚠️ SEM FINANCEIRA: a venda já é cobrada no sistema de vendas (o termo real
    # traz "Boleto 09/12/2026 200,00"). Pôr item de cobrança aqui cobraria duas
    # vezes.
    # ⚠️ `numero_na_descricao` porque ele dictou `| O.S: 17197` no fim da linha,
    # e o número só existe DEPOIS que o Harmonit cria a OS.
    "venda": {
        "checklist": "",
        "label": "Venda",
        # 📏 O nome é o do catálogo do ERP, não o que eu supus: 1784 é
        # "Ordem de Serviço". Ver o comentário de `VENDA_TIPO_ID`.
        "tipo_nome": "Ordem de Serviço",
        "tipo_id": VENDA_TIPO_ID,
        "problema_nome": "ENTREGA MATERIAL",
        "problema_id": VENDA_PROBLEMA_ID,
        "os_por_placa": 1,
        "etapa_placas": None,
        "sem_placas": True,
        "venda": True,
        "agregada": True,
        "sem_flags": True,
        "sem_financeira": True,
        "numero_na_descricao": True,
        "situacao_id": SITUACAO_NOVA_ID,
        "descricao_prefixo": "ENTREGA MATERIAL",
    },
}

# ── Conveniências de leitura ─────────────────────────────────────────────────
# Existem para a tela e os testes não repetirem `p.get(...)` em toda parte, e
# para que uma chave escrita errada apareça aqui em vez de virar `False` calado.

ETAPA_PLACAS = ("cria", "confere", "cria_entrada")


def perfil(nome: str) -> dict:
    """O perfil, ou KeyError. Nunca devolve `{}` -- perfil inexistente é erro
    de programação, e um dicionário vazio faria toda regra virar `False`."""
    return PERFIS[nome]


def com_termo() -> list[str]:
    return [n for n, p in PERFIS.items() if not p.get("sem_termo")]


def sem_termo() -> list[str]:
    return [n for n, p in PERFIS.items() if p.get("sem_termo")]


def com_recipiente() -> list[str]:
    return [n for n, p in PERFIS.items() if p.get("placa_teste_sufixo")]


def ativos() -> list[str]:
    """Os perfis que a tela OFERECE. `"ativo": False` num perfil o tira da
    escolha e NADA MAIS: continua existindo, lendo o registro e aceitando o
    lote retomado que já tinha começado nele. Existe para o perfil 6 sair
    quando o modelo velho de transferência acabar -- decisão do usuário, e
    ainda não tomada (23/09)."""
    return [n for n, p in PERFIS.items() if p.get("ativo", True)]


# 🔵 24/09 — PERFIS DE RETIRADA: onde "AQUISIÇÃO" no termo quer dizer que o
# cliente JÁ COMPROU o item e fica com ele. Decisão do usuário ao ver o termo
# 8893: *"quando é 'aquisição' na verdade, no caso da recisão, é que ele ja
# comprou e não vai devolver"* -- não devolve e NÃO é cobrado. Ele confirmou
# que vale para os outros perfis de retirada.
#
# ⚠️ Fora daqui (contrato novo, aditivo, upgrade, substituição, novo titular)
# "aquisição" é COMPRA NOVA e continua cobrando. Ressarcimento fica fora de
# propósito: ele existe para cobrar equipamento.
PERFIS_RETIRADA = frozenset({
    "rescisao",
    "transferencia_antigo_titular",
    "transferencia_termo_novo",
})
