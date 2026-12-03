"""Registro central das telas do FPSL — fonte única de verdade.

Espelha o contrato do `movizap/telas.py`, em produção desde 12/08. Cada tela tem
um CÓDIGO IMUTÁVEL (`OSG_1.1`, `CAD_1.2`...), e é ele que aparece na conferência
e no log de auditoria.

Regras que não mudam:
  - tela que não está aqui NÃO EXISTE: rota sem código registrado não sobe;
  - o código é imutável -- título, rota e arquivo podem mudar, código não;
  - código aposentado NUNCA é reaproveitado (faria o log antigo mentir);
  - o owner enxerga tudo, independente do que estiver gravado;
  - conta nova nasce sem nenhuma tela: falha fechado.

🚨 `permissao` É O QUE JÁ ESTÁ GRAVADO EM `painel_usuarios.abas`. Os ids não
mudaram na adoção do registro (17/08) de propósito: mudar exigiria migrar a
coluna de todas as contas e reescrever as 25 chamadas de `requer_aba`, e
nenhuma das duas coisas melhora nada. O que o registro acrescenta é o CÓDIGO,
que a permissão não tinha.

Ver `docs/fpsl/27_Registro_Telas.md`.
"""

# `fase` documenta quando a tela entra. Só as de fase 1 sobem; as demais ficam
# registradas para o código já estar reservado e nunca ser reusado.
TELAS = [
    # ---- OPR: operações (a aba única, em construção desde 19/08) ----
    # 🚨 SUBSTITUI `CAD_1.1` E `OSG_1.1`, e nasce AO LADO delas. As duas
    # continuam no ar e intactas; a troca é a última fase, depois de uso real.
    # É o oposto do que se fez com o interruptor do Cadastro de Placas em
    # 19/08, onde a remoção veio antes da garantia do que dependia dela.
    #
    # 🆕 ENTROU NO MENU EM 20/08, por decisão sua. Ela nasceu `no_menu` porque
    # estava pela metade, e meia tela nas mãos de quem trabalha é pior que tela
    # nenhuma. Hoje o fluxo fecha de ponta a ponta -- termo, cliente, placas,
    # OS e a rotina que termina o que ficou pendente -- então o motivo caducou.
    #
    # ⚠️ A PERMISSÃO NÃO MUDOU, e não era ela que escondia. O owner sempre
    # alcançou (`pode_acessar` devolve True para owner); quem tirava do menu era
    # a flag `no_menu`, que o `do_usuario` filtra para TODO MUNDO. Continua
    # exigindo a permissão `operacoes` para as outras contas -- conceder é
    # decisão de quem administra, uma conta por vez.
    #
    # Escopo, regras e fases: `docs/fpsl/28_Operacoes.md`.
    {
        "codigo": "OPR_1.1",
        "titulo": "Operações",
        "rota": "/painel/operacoes",
        "icone": "bi-diagram-3",
        "descricao": "Termo, cliente, placas e OS numa tela só. Substitui Cadastro de Placas e Gerar OS.",
        "permissao": "operacoes",
        "fase": 1,
    },
    # ---- CAD: cadastro de placas ----
    # 🚨 A ORDEM DA LISTA É A ORDEM DO MENU, e ela segue o trabalho real: o
    # termo assinado vira placa na WESO e no Harmonit, e só depois vira OS. O
    # login manda para a primeira tela DO PERFIL.
    #
    # ⚠️ Desde 20/08 a primeira é `OPR_1.1` (Operações), que saiu de `no_menu`.
    # Ela vem antes porque FAZ as duas coisas abaixo numa tela só -- e é para
    # ela que a pessoa com a permissão nova cai ao entrar.
    # CAD_1.1 (Cadastro de Placas) e OSG_1.1 (Gerar OS) saíram do registro em
    # 02/10 (expurgo F7): a aba Operações as substituiu, ninguém mais tem as
    # permissões, e o uso humano era zero. Os códigos foram aposentados -- ver
    # CODIGOS_APOSENTADOS. As PÁGINAS ainda respondem por URL (os testes-espelho
    # da Operações leem o HTML delas); só saem da estrutura na fase seguinte.
    # ---- OSG: Vínculos (submódulo que ficou) ----
    {
        # Vínculos é submódulo do OSG e não módulo próprio: ele existe PARA a
        # geração de OS -- é o de-para entre o texto do contrato e o produto do
        # Harmonit. Sozinho não serve a nada.
        "codigo": "OSG_2.1",
        "titulo": "Vínculos",
        "rota": "/painel/vinculos",
        "icone": "bi-link-45deg",
        "descricao": "De-para entre item do contrato e produto/serviço do Harmonit.",
        "permissao": "vinculos",
        "fase": 1,
    },
    # ---- HST: históricos e auditoria ----
    {
        "codigo": "HST_1.1",
        "titulo": "Histórico de OS",
        "rota": "/painel/os-historico",
        "icone": "bi-clock-history",
        "descricao": "Varredura de OS por número e os eventos de oficina encontrados.",
        "permissao": "os_historico",
        "fase": 1,
    },
    # CAD_1.2 (Histórico de Placas) saiu do registro em 02/10 (expurgo F7),
    # junto com a tabela `cadastro_placas_log` que ela lia. Código aposentado.
    {
        "codigo": "HST_2.1",
        "titulo": "Serviços Harmonit",
        "rota": "/painel/harmonit-historico",
        "icone": "bi-activity",
        "descricao": "Audita as chamadas ao Harmonit: tempo, erro e resposta vazia.",
        "permissao": "harmonit_historico",
        "fase": 1,
    },
    # 🆕 F6 (20/08). O histórico da aba Operações.
    #
    # 🚨 NÃO SE CHAMA "Registro", e o nome foi escolhido para não colidir: já
    # existe `CFG_9.1 Registro de telas` NO MENU, e `operacoes_registro.py` é o
    # registro de lote e passos da aba. Três coisas com o mesmo nome, e a
    # primeira é um item que a pessoa vê. `HST_4.1` entra na família que já
    # existe -- Histórico de OS, Histórico de Placas.
    #
    # ⚠️ `HST_3.1` está QUEIMADO: era a tela de Aderência, apagada em 19/08
    # porque a premissa dela era minha. Código aposentado não se reaproveita.
    #
    # ⚠️ MESMA PERMISSÃO da aba principal, como `CAD_1.1`/`CAD_1.2` já fazem:
    # quem opera precisa ver o que operou.
    {
        "codigo": "HST_4.1",
        "titulo": "Histórico de Operações",
        "rota": "/painel/operacoes-historico",
        "icone": "bi-list-check",
        "descricao": "O que a aba Operações fez, e o que a rotina ainda deve terminar.",
        "permissao": "operacoes",
        "fase": 1,
    },
    # ---- FIN: Painel Financeiro (29/09) ----
    # 🔵 Pedido dele: primeira peça, uma rotina que confere se a OS marcada
    # "Finalizado" no Harmonit tem confirmação real no DataScope (checklist
    # do técnico) e na WESO (situação do equipamento). Substitui o desenho
    # de ERP de 03/08 -- ver `docs/fpsl/29_...` (histórico) e
    # `services/conferencia_fechamento.py` (a rotina).
    #
    # 🚨 NÃO CONFUNDIR COM A `HST_3.1` (Aderência, apagada em 19/08, código
    # queimado): aquela comparava os dois sistemas de forma genérica e virou
    # ruído sem dono. Esta pergunta é estreita e tem dono -- por OS, só as
    # que acabaram de fechar.
    {
        "codigo": "FIN_1.1",
        "titulo": "Conferência de Fechamento",
        "rota": "/painel/conferencia-fechamento",
        "icone": "bi-clipboard-check",
        "descricao": "OS finalizadas no Harmonit, cruzadas com DataScope e WESO.",
        "permissao": "financeiro",
        "fase": 1,
    },
    # 🆕 FIN_2.1 (06/10). Fechamento de Contas dos Tecnicos -- apura valores
    # a pagar com base nas OS finalizadas e conferidas pela E1-E3 acima.
    # Mesma permissao `financeiro`: quem confere tambem fecha.
    {
        "codigo": "FIN_2.1",
        "titulo": "Fechamento Tecnicos",
        "rota": "/painel/fechamento-tecnicos",
        "icone": "bi-wallet2",
        "descricao": "Apuracao de pagamento dos tecnicos por periodo.",
        "permissao": "financeiro",
        "fase": 1,
    },
    # ---- CTR: contratos ----
    # 🆕 CTR_1.1 (13/10). O termo ASSINADO sobe aqui, vira evento por placa, e
    # a situação de cada placa passa a ser consulta em vez de reconstrução à
    # mão. Spec: `docs/fpsl/31_Gestao_Contratos.md`.
    #
    # 🚨 NASCE SÓ PARA O OWNER, por decisão dele em 13/10: *"somente eu, como
    # padrão owner inicial para FPSL"*. Por isso `contratos` entra em
    # `PERMISSOES_SO_OWNER` lá embaixo, e NÃO em `PERMISSOES_CONCEDIVEIS` --
    # a trava de abas concedíveis do `teste_perfis` continua em 5.
    #
    # ⚠️ NÃO CONFUNDIR COM A ABA OPERAÇÕES: lá o termo gera OS; aqui ele
    # alimenta o contrato. Mesma leitura de PDF, regras diferentes -- e por
    # isso a CTR só LÊ o `pdf_extractor`, sem tocar nada de `operacoes_*`.
    {
        "codigo": "CTR_1.1",
        "titulo": "Gestão de Contratos",
        "rota": "/painel/contratos",
        "icone": "bi-file-earmark-text",
        "descricao": "Termo assinado vira a base do cliente: placas, recursos, histórico e situação.",
        "permissao": "contratos",
        "fase": 1,
    },
    # 🆕 CAR_1.1 (28/10). Contas a Receber: o que se cobra de cada cliente por
    # mês, conforme contrato. Spec: `docs/fpsl/32_Contas_a_Receber.md`.
    #
    # 🚨 PERMISSÃO PRÓPRIA, `contas_receber`, por decisão dele em 28/10 -- e não
    # a `financeiro` das duas FIN acima. O motivo é medido, não estético: esta
    # aba **cancela cobrança** e lança preço em 335 placas num clique, e quem
    # tem `financeiro` hoje confere OS e fecha pagamento de técnico. Reusar a
    # aba daria esse poder de carona, sem ninguém decidir. Ela nasce concedível
    # (7 -> 8) e **ligada em ninguém**: conceder é ato dele, no modal de perfil.
    #
    # ⚠️ ENTRA DEPOIS DA CTR_1.1 DE PROPÓSITO, e não ao lado das FIN: a ordem de
    # TELAS é a ordem do trabalho real -- o termo vira contrato na CTR, e o
    # contrato vira cobrança aqui. Pôr ao lado da FIN_1.1 mudaria a posição de
    # telas existentes no menu, e isso é decisão dele, não estilo (§12 item 4 do
    # documento de controle).
    {
        "codigo": "CAR_1.1",
        "titulo": "Contas a Receber",
        "rota": "/painel/contas-receber",
        "icone": "bi-cash-coin",
        "descricao": "O que se cobra de cada cliente por mês, conforme contrato.",
        "permissao": "contas_receber",
        "fase": 1,
    },
    # 🆕 CAR_1.2 (03/11). A TELA OPERACIONAL: é onde o contas a receber é de
    # fato gerado -- um documento por cliente, fixo de contrato × variável de
    # OS, e o lote no formato de lançamento do Harmonit. Blocos G1-G5 da §V7 do
    # documento de controle; mockup aprovado por ele em 30/10.
    #
    # 🚨 ELA ENTRA NO MENU EM 03/11, E A FALTA DISTO FOI DEFEITO MEU. Em 03/11
    # a tela subiu **sem entrada aqui**, alcançável só por um botão dentro da
    # `CAR_1.1` -- eu a deixei como "segunda página" porque *"a posição no
    # menu"* estava na lista de decisões dele em aberto desde 28/10. A
    # consequência veio na hora: ele foi ao menu procurar o que aprovou, não
    # achou, e perguntou *"o mockup do contas a receber e financeiro não esta
    # no ar do FPSL porque?"*. Estava no ar; era **invisível**. 🔵 Ele fechou a
    # decisão com *"ja foi aprovado"*.
    #
    # ⚠️ É O `M10` OUTRA VEZ, NA FORMA MAIS BARATA: tela que existe e ninguém
    # alcança é tela que não existe. A diferença para a porta trancada de 14/08
    # é que aqui nem 403 havia -- não havia porta.
    #
    # 🚨 MESMA PERMISSÃO `contas_receber`, de propósito: é a mesma aba, em dois
    # passos (conferir a carteira → gerar o lote). Permissão nova daria a
    # alguém o poder de gerar sem poder conferir, que é o contrário do desenho.
    # E porque a permissão se repete, **nada muda em `PERMISSOES_VALIDAS` nem em
    # `PERMISSOES_CONCEDIVEIS`** -- as duas são derivadas, e a trava de 8
    # concedíveis do `teste_perfis` continua em 8.
    {
        "codigo": "CAR_1.2",
        "titulo": "Gerar Contas a Receber",
        "rota": "/painel/contas-receber/gerar",
        "icone": "bi-file-earmark-plus",
        "descricao": "Gera o lote do mês: fixo de contrato e variável de OS, por cliente.",
        "permissao": "contas_receber",
        "fase": 1,
    },
    # 🆕 REC_1.1 (02/12). Financeiro: a RECEITA, de leitura. Mockup aprovado
    # por ele em 02/12. Spec: §5.2 do `Fin+Cont -Definitivo.md` (D19).
    #
    # 🚨 O TÍTULO É "Financeiro" E NÃO RENOMEIA NADA, e isto foi medido antes de
    # ser escolhido: as duas telas de despesa não se chamam Financeiro no menu
    # -- são "Conferência de Fechamento" (FIN_1.1) e "Fechamento Tecnicos"
    # (FIN_2.1). Elas só **usam** a permissão `financeiro`. Daí o código ser
    # `REC_1.1` e não `FIN_3.1`: chamar de FIN a terceira sugeriria que é a
    # terceira tela de despesa, e ela é o oposto -- é o que entra.
    #
    # 🚨 PERMISSÃO PRÓPRIA, `receita`, e NÃO a `financeiro`. Quem tem
    # `financeiro` hoje confere OS e fecha pagamento de técnico; dar de carona
    # a visão da receita inteira da empresa é decisão, não detalhe.
    #
    # ⚠️ Nasce concedível (8 -> 10, com a `cobranca`) e **ligada em ninguém**:
    # é o mesmo desenho da CAR_1.1 em 28/10. Sair de `PERMISSOES_SO_OWNER` não
    # concede nada -- só faz a permissão APARECER no modal, desligada, para ele
    # ligar em quem quiser (decisão dele, 23/10).
    {
        "codigo": "REC_1.1",
        "titulo": "Financeiro",
        "rota": "/painel/financeiro",
        "icone": "bi-graph-up-arrow",
        "descricao": "Quanto entrou e quanto falta entrar, por competência.",
        "permissao": "receita",
        "fase": 1,
    },
    # 🆕 COB_1.1 (02/12). Cobrança. Spec: §5.4 (D16, D20).
    #
    # 🚨 QUEM COBRA É O HARMONIT (decisão dele, 02/12). Esta aba **compara** e
    # mostra onde os dois discordam; ela não emite, não lança e não escreve no
    # financeiro de ninguém.
    #
    # 🚨 ELA ASSUME A ROTINA DE INADIMPLÊNCIA, E A ROTINA CONTINUA DESLIGADA --
    # *"bem explicitamente"*, decisão dele de 30/11. O interruptor, a carência e
    # a última passada ficam visíveis na própria tela, na convenção do FPSL
    # (nasce desligada, interruptor na tela; oposta à do MoviZap). A FIN_1.1
    # provou por quê: ficou desligada de 02/10 a 08/10 e nada na tela dizia.
    #
    # ⚠️ A rotina é a única escrita de "cobrança" do FPSL e ela é na WESO
    # (bloqueio de serviço), não no financeiro. Ligá-la é limite, logo é
    # decisão dele -- e a rota que a liga ainda NÃO existe, de propósito.
    {
        "codigo": "COB_1.1",
        "titulo": "Cobrança",
        "rota": "/painel/cobranca",
        "icone": "bi-exclamation-diamond",
        "descricao": "O que foi cobrado chegou, e o que o ERP não reconheceu.",
        "permissao": "cobranca",
        "fase": 1,
    },
    # ---- CFG: configuração ----
    {
        "codigo": "CFG_1.1",
        "titulo": "Configurações",
        "rota": "/painel/config",
        "icone": "bi-gear",
        "descricao": "Interruptores do sistema, incluindo o que libera escrita na WESO.",
        "permissao": "config",
        "fase": 1,
    },
    {
        "codigo": "CFG_2.1",
        "titulo": "Usuários",
        "rota": "/painel/usuarios",
        "icone": "bi-people",
        "descricao": "Contas do painel, e-mail de vínculo e o que cada uma enxerga.",
        "permissao": "usuarios",
        "fase": 1,
    },
    {
        # ⚠️ MESMO CÓDIGO DA CFG_9.1 DO MOVIZAP, e mesma função. Dois sistemas,
        # um vocabulário: quem entende o registro de um entende o do outro.
        "codigo": "CFG_9.1",
        "titulo": "Registro de telas",
        "rota": "/painel/config/telas",
        "icone": "bi-list-check",
        "descricao": "Este registro, para conferência e auditoria.",
        "permissao": "config",
        "fase": 1,
    },
    # ---- DMD: painel rápido, PÚBLICO ----
    # 🚨 SEM LOGIN E SEM PERMISSÃO, por decisão do usuário (05/08): quadro
    # compartilhado por link, com token na URL. Estão aqui porque o registro
    # promete ser fonte ÚNICA -- tela de fora do registro faria a promessa
    # mentir --, mas `permissao: None` as mantém fora da navegação e da trava.
    #
    # ⚠️ AS DUAS SÃO O MESMO MOTOR, vistas diferentes: `modo` escolhe. O código
    # separa porque são duas telas para quem olha, e é isso que o log registra.
    {
        "codigo": "DMD_1.1",
        "titulo": "Demandas — esteira",
        "rota": "/demandas/{token}",
        "icone": "bi-kanban",
        "descricao": "Quadro compartilhado por link, vista esteira. Sem login.",
        "permissao": None,
        "fase": 1,
        "no_menu": True,
    },
    {
        "codigo": "DMD_1.2",
        "titulo": "Demandas — planilha",
        "rota": "/demandas/{token}",
        "icone": "bi-table",
        "descricao": "O mesmo quadro na vista planilha. Sem login.",
        "permissao": None,
        "fase": 1,
        "no_menu": True,
    },
    # ---- reservados: código já ocupado, tela ainda não existe ----
    # 🚨 `HST_3.1` (Aderência) FOI APAGADA EM 19/08, e o código fica QUEIMADO --
    # código de tela nunca se reaproveita. Ela media "o quanto o Harmonit e a
    # WESO são iguais", e a premissa estava errada: os dois sistemas têm
    # trabalhos diferentes e DIVERGIR É O ESTADO NORMAL. Veículo do cliente sem
    # rastreador só existe no Harmonit; recipiente de bancada e equipamento em
    # estoque só existem na WESO. A tela produziria uma lista de "divergências"
    # que ninguém deveria tratar.
    #
    # A única pergunta desse assunto que tem dono é bem mais estreita -- "o par
    # que o FPSL escreveu nasceu dos DOIS lados?" -- e o `cadastro_placas_log`
    # já responde, gravando uma linha por (placa, sistema).
    #
    # ⚠️ ELA NUNCA FOI PEDIDA. Foi proposta minha em 17/08, e o comentário que
    # estava aqui dizia "que o cadastro de placas tornou necessária" -- uma
    # justificativa que eu mesmo escrevi. Reservar tela sem demanda queima
    # código e devolve pendência inventada para a mesa do usuário.
    {
        "codigo": "REL_1.1",
        "titulo": "Relatórios",
        "rota": "/painel/relatorios",
        "icone": "bi-file-earmark-bar-graph",
        "descricao": "Volume de OS, tempo de geração, desfecho.",
        "permissao": "config",
        "fase": 3,
    },
]

FASE_ATUAL = 1

# 🚨 CÓDIGO APOSENTADO NUNCA VOLTA. Esta lista existe para ninguém
# "redescobrir" um número livre daqui a três meses e fazer o log antigo mentir.
#
#   PLC_1.1  seria a tela de placas de julho -- cadastro avulso, desligado de
#            qualquer fluxo. Morreu em 14/08 (`cf16837`) por ser permissão que
#            não protegia nada: as rotas dela exigiam `gerar_os`. Nunca teve
#            código, e nunca terá. O Cadastro de Placas é CAD_1.1, outra coisa:
#            nasce do termo, tem id próprio e as rotas exigem esse id.
#
#   OFC_1.1  seria a tela de sincronização Oficina -> WESO. Removida em 17/08
#            com o fluxo inteiro: a tabela tinha ZERO linhas em toda a vida do
#            sistema e o endpoint nunca foi chamado. A documentação dela fica,
#            porque serve para rescisão.
#   CAD_1.1  Cadastro de Placas. OSG_1.1  Gerar OS. CAD_1.2  Histórico de
#   Placas. Os três saíram em 02/10 (expurgo F7): a aba Operações (OPR_1.1) faz
#   o que as duas primeiras faziam, o uso humano era zero e ninguém tinha as
#   permissões `gerar_os`/`cadastro_placas`. As páginas de Gerar OS e Cadastro
#   de Placas seguem respondendo por URL enquanto os testes-espelho da Operações
#   lerem o HTML delas; o Histórico de Placas foi removido inteiro.
CODIGOS_APOSENTADOS = {"PLC_1.1", "OFC_1.1", "CAD_1.1", "OSG_1.1", "CAD_1.2"}

CODIGOS_VALIDOS = {t["codigo"] for t in TELAS}
# `None` (as públicas) não é permissão e não entra.
PERMISSOES_VALIDAS = {t["permissao"] for t in TELAS if t["permissao"]}

# Permissões que o owner concede a outra conta. O que fica de fora daqui é o
# que não se delega.
#
# 🆕 23/10 -- DECISÃO DELE: *"ela precisa das abas que eu quiser, portanto
# todas devem permitir que eu escolha o que ela vê"*. `contratos` (só-owner
# desde 13/10) e `config` saíram daqui e viraram concedíveis: de 5 para 7.
# Sair daqui NÃO concede nada a ninguém -- só faz a permissão APARECER no
# modal de perfil, desligada, para ele ligar em quem quiser.
#
# 🚨 `usuarios` CONTINUA SÓ-OWNER, e não por tradição: NENHUMA ROTA EXIGE
# essa permissão. O `usuarios_router` inteiro é guardado por
# `get_owner_painel`, então conceder `usuarios` daria uma tela no menu que
# responde 403 em toda chamada -- a porta trancada que matou a aba `placas`
# em 14/08, e que o bloco [4] do teste prende. Delegá-la de verdade exige
# trocar a guarda do router, e aí quem recebe passa a criar contas e a
# conceder permissão a si mesmo. Isso é decisão dele, não conserto.
PERMISSOES_SO_OWNER = {"usuarios"}
PERMISSOES_CONCEDIVEIS = PERMISSOES_VALIDAS - PERMISSOES_SO_OWNER


class CodigoDeTelaInvalido(Exception):
    """Levantada quando uma rota referencia um código que não existe.

    É erro de programação, não de uso: por isso estoura em vez de degradar.
    """


def por_codigo(codigo: str) -> dict:
    for t in TELAS:
        if t["codigo"] == codigo:
            return t
    raise CodigoDeTelaInvalido(
        f"{codigo!r} não está no registro. Tela sem código registrado não sobe -- "
        f"ver docs/fpsl/27_Registro_Telas.md"
    )


def ativas() -> list[dict]:
    """Só as telas da fase atual. As reservadas existem, mas não sobem."""
    return [t for t in TELAS if t["fase"] <= FASE_ATUAL]


def pode_acessar(usuario: dict, codigo: str) -> bool:
    if usuario.get("owner"):
        return True
    tela = por_codigo(codigo)
    if tela["permissao"] is None:
        return True                      # pública, por token na URL
    if tela["permissao"] in PERMISSOES_SO_OWNER:
        return False
    return tela["permissao"] in set(usuario.get("abas") or [])


def do_usuario(usuario: dict) -> list[dict]:
    """As telas que ESTE usuário vê no MENU. Owner vê tudo que está ativo.

    ⚠️ `no_menu` sai daqui e continua acessível: são telas alcançadas por link
    (o histórico do cadastro) ou por token (as de demandas). Registro completo,
    menu enxuto.
    """
    return [
        {
            "codigo": t["codigo"],
            "titulo": t["titulo"],
            "rota": t["rota"],
            "icone": t["icone"],
            # 🚨 `id` E `nome` NAO SAO DUPLICATA -- SAO O CONTRATO DO sidebar.js.
            # Ele compara `a.id` com a PERMISSAO que a pagina passa em
            # `montarSidebar('cadastro_placas')` e escreve `a.nome` no link.
            # Em 17/08 este dicionario passou a sair so com `codigo`/`titulo`:
            # `a.id` virou undefined, nenhuma pagina se reconheceu e o painel
            # entrou em loop de redirecionamento. Nao remover sem trocar as 9
            # paginas -- `tests/teste_contrato_sidebar.py` reprova se sumir.
            "id": t["permissao"],
            "nome": t["titulo"],
        }
        for t in ativas()
        if not t.get("no_menu") and t["permissao"] is not None
        and pode_acessar(usuario, t["codigo"])
    ]


def permissoes_do_usuario(usuario: dict) -> list[str]:
    """TODA permissão que este usuário pode acessar -- inclusive as telas que
    ficam FORA do menu.

    🚨 NÃO É O MESMO QUE `do_usuario`, e confundir as duas custou caro. Aquela
    responde "o que desenhar no menu"; esta responde "o que a pessoa pode
    abrir". Enquanto toda tela `no_menu` dividia permissão com uma do menu, as
    duas respostas coincidiam por acaso. A `OPR_1.1` quebrou a coincidência: é
    a primeira com permissão própria e fora do menu, e o `sidebar.js` usava a
    lista do menu para decidir se a página era acessível -- ela se julgaria
    fora do perfil e redirecionaria, que é o loop de 17/08.
    """
    return sorted({
        t["permissao"] for t in ativas()
        if t["permissao"] is not None and pode_acessar(usuario, t["codigo"])
    })


def para_frontend() -> list[dict]:
    """O catálogo que o modal de perfil consome: uma linha por PERMISSÃO
    concedível, com as telas que ela destrava.

    🚨 POR PERMISSÃO, NÃO POR TELA. O que se concede é a permissão; mostrar
    tela a tela sugeriria que dá para dar o Histórico de Cadastros sem dar o
    Cadastro de Placas, e não dá -- é a mesma permissão.

    ⚠️ MAS A LINHA TEM DE DIZER TODAS AS TELAS QUE DESTRAVA (23/10). O
    `nome` é o da PRIMEIRA tela da permissão, e isso escondia as que
    vieram depois: quem ligava `financeiro` lia "Conferência de
    Fechamento" e não ficava sabendo que estava dando também o `FIN_2.1
    Fechamento Tecnicos`, de 06/10; `operacoes` escondia do mesmo jeito o
    `HST_4.1 Histórico de Operações`. Era a tela mentindo (`M12`): o texto
    era verdadeiro quando foi escrito e a entrega seguinte não voltou para
    matá-lo. A chave `telas` resolve -- nome E código de cada uma.
    """
    fora = []
    for p in sorted(PERMISSOES_CONCEDIVEIS):
        telas = [t for t in ativas() if t["permissao"] == p]
        if not telas:
            continue
        fora.append({
            "id": p,
            "nome": telas[0]["titulo"],
            "icone": telas[0]["icone"],
            "descricao": telas[0]["descricao"],
            "codigos": [t["codigo"] for t in telas],
            # 🆕 23/10: a lista inteira, para a tela parar de esconder.
            "telas": [{"codigo": t["codigo"], "titulo": t["titulo"],
                       "icone": t["icone"]} for t in telas],
            "sensivel": False,
        })
    return fora


def normalizar(ids) -> list[str]:
    """Filtra o que veio da UI: só permissões que existem e são concedíveis.

    Silenciosamente descarta desconhecido/só-owner em vez de estourar -- a
    lista chega de um formulário, e um id a mais não deve derrubar o cadastro.
    Preserva a ordem de TELAS para a sidebar sair sempre na mesma sequência.
    """
    if not ids:
        return []
    pedidos = {str(i) for i in ids}
    vistos, fora = set(), []
    for t in TELAS:
        p = t["permissao"]
        if p and p in pedidos and p in PERMISSOES_CONCEDIVEIS and p not in vistos:
            vistos.add(p)
            fora.append(p)
    return fora
