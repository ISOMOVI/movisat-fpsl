"""Tabelas da CARTEIRA — o contrato com dados, a ficha e o executado. 2026-12-02.

Spec: `C:\\Users\\Lenovo\\Desktop\\Fin+Cont -Definitivo.md` §6.2 e §11.
Validação que a produziu: `Desktop\\Fin+Cont_Validacao_0212.md`.

🚨 MÓDULO PRÓPRIO, no mesmo molde de `car_tabelas.py` e por motivo igual: o
`storage.py` é lido pelo painel inteiro, e esta frente precisa de 4 tabelas e de
**nenhuma alteração** nas existentes. A DDL mora aqui e o `init_db` chama
`criar(conn)` + `migrar(conn)` -- duas linhas de diff naquele arquivo.

🚨 **D28, dele, 02/12:** *"toda a base de telas novas, irá armazenar os proprios
dados e integrar só com o que ja se tem em FPSL, se precisar"*. Logo: nenhum
`ALTER` nas 8 `contrato_*` nem nas 4 `car_*`. A CTR e o espelho são
**integração**, não depósito.

🚨 POR QUE NÃO ESCREVER NAS TABELAS QUE JÁ EXISTEM -- as três são **derivadas**
e seriam sobrescritas no recálculo seguinte:
  · `contrato_placa`  -- calculada por `contratos_eventos.situacao_das_placas`
  · `car_contrato`    -- cache de régua, `calculado_em`; o próprio módulo diz
                         "DERIVADA, NÃO FONTE"
  · `contrato_item.valor_mensal` -- 📏 medido em 02/12: preenchido em **1 de
                         6.463** linhas. O degrau do PDF é ficção nesta base.

🚨 **D25, dele:** *"o contrato deve nascer e subir com os dados do cliente e
planilha, placas e valores e dai ter uma ficha que vai receber essas alterações.
Se entrou placa no meio do mês, a ficha recebe informação altera e o financeiro
tbm recebe a informação para o fechamento"*. Daí a divisão:
  1. `carteira_contrato`   -- o contrato: cliente, número, dia de vencimento
  2. `carteira_placa`      -- a placa e o **VALOR VIGENTE** (é daqui que o
                              financeiro puxa para o fechamento)
  3. `carteira_ficha`      -- a movimentação, IMUTÁVEL: histograma e linha do
                              tempo, e é ela que informa o fechamento
  4. `carteira_executado`  -- o que a planilha diz, linha por linha

🚨 **A PLANILHA É CARNÊ DE 12 PARCELAS, e isto custou um achado (§2.25).**
Medido em 02/12: dos 729 contratos que faturam em 10/2026, **171** não têm linha
em 12/2026 -- e só **14** por cancelamento. Os outros **157 param exatamente na
parcela 12**, e valiam **R$ 29.449,85**. Copiar competência futura da planilha
cobraria **R$ 123.976** onde o mês equivalente (10/2026) foi **R$ 160.357**.
🔵 Decisão dele (pendência 21): **o contrato guarda o valor vigente, e a
competência se GERA.** É por isso que `carteira_placa.valor_vigente` existe e é
o único lugar de onde o fechamento tira valor; `carteira_executado.futura = 1`
marca a cauda do carnê, que é **conferência e nunca fato**.

🚨 VALOR É TEXT, E GUARDA COMO VEIO. Pendência 12, decidida por ele em 02/12:
*"guardar como veio, arredondar só ao mostrar"*. 📏 A medição que decidiu:
somando com os 4 decimais originais, **1.681** pares cliente/competência batem
exatos com a parcela do hControl; arredondando cada linha para 2 casas, só
**907** -- o arredondamento criaria **774** divergências que hoje não existem.
As 2 casas da D5 acontecem na tela, no CSV e nos totais, **em lugar nenhum
antes**.

🚨 `carteira_ficha` É IMUTÁVEL, no mesmo molde de `car_evento` e
`contrato_evento`: nada de `UPDATE`. Corrigir é lançar `ANULA` apontando o
errado, que **continua visível** -- é o que permite responder "por que este
cliente pagou isto neste mês?" com o autor na mão. O índice único parcial
impede anular duas vezes.

🚨 A IDEMPOTÊNCIA DA IMPORTAÇÃO MORA NUM ÍNDICE, NÃO NUMA PROMESSA. Em 30/11 o
plano afirmava que `idx_car_evento_corrige` já a cobria; lido no `CREATE`, aquele
UNIQUE impede **anular duas vezes** e nada mais, e reimportar gravaria 24.933
linhas duplicadas **em silêncio**. Daqui a regra: garantia que não foi lida no
DDL não existe. 📏 A chave foi **medida** antes de ser escolhida:
`(cnpj, numero, placa_chave, item, competencia)` é única em **24.932 das 24.933**
linhas da fatia -- a única colisão real (PARTY TO GO, contrato 8038, placa
TMG9D15, item 2, 07/2026) tem de ser **recusada com motivo**, nunca somada.

🚨 NULO NUNCA É ZERO. `valor_vigente` nulo quer dizer "não sabemos", e o motivo
fica em `valor_motivo`. `'0,00'` afirma que o contrato não cobra nada -- é a
mesma régua do `valor_mensal_total` de `car_contrato`.
"""

# ── Ações da ficha. Enum no CÓDIGO, não em CHECK: o mesmo motivo do
# `car_tabelas` -- CHECK em SQLite exige recriar a tabela para mudar, e regra de
# negócio que mora no banco não aparece em diff de código.
ENTRA = "ENTRA"      # a placa passa a ser cobrável
SAI = "SAI"          # a placa deixa de ser cobrável (cancelamento na planilha)
VALOR = "VALOR"      # o valor vigente mudou (reajuste, renegociação)
RESERVA = "RESERVA"  # a CTR assinada não sustenta esta placa (D24)
ANULA = "ANULA"      # corrige um lançamento anterior, que continua visível
# 🚨 FIM_CARNE É FATO, NÃO VEREDITO, e a diferença custou R$ 47 mil de decisão.
# A ação nasceu chamada `RENOVA`, afirmando "o carnê terminou, logo segue
# vigente" -- e isso punha em dezembro R$ 29.541,57 de 310 placas que a
# planilha não lista, uma calada desde 03/2026. 🔵 D30, dele: *"é só seguir o
# que estiver na planilha"*, que é a D6 ao pé da letra (*"o que deverá ser
# cobrado no dia 05/12 + alterações − alterações"*). Então a linha registra o
# que aconteceu -- o carnê terminou na parcela N e a planilha não traz mais
# esta placa -- e **não** conclui nada sobre cobrar. É lista de auditoria.
FIM_CARNE = "FIM_CARNE"
ACOES = (ENTRA, SAI, VALOR, FIM_CARNE, RESERVA, ANULA)

# ── Fontes. D26, dele: *"não haverá outro upload em larga escala de dados - os
# demais serão por codigoAPI ou Manual pelas telas mesmo"*. Logo `planilha` é
# de uma passada só, e tudo depois entra por `api` ou `tela`.
PLANILHA = "planilha"
API = "api"
TELA = "tela"
FONTES = (PLANILHA, API, TELA)

# ── Tipos da coluna Placa. D14: dado aceito, a tela mostra como veio -- nada de
# normalizar chassi ou código. 📏 Medido na fatia de 12/2025 em diante (02/12):
# 17.852 casam com a CTR · 2.640 não existem nela · 2.260 em branco · 740 chassi.
PLACA_BR = "placa_br"
CHASSI = "chassi"
CODIGO = "codigo"
EM_BRANCO = "em_branco"
OUTRO = "outro"

# ── Motivos de reserva (D24). O que a CTR assinada diz da placa que a planilha
# cobra. 📏 Em 12/2026: 948 ATIVA · 176 não existem na CTR · 121 RESCINDIDA ·
# 36 EM_AVISO_PREVIO · 23 SUBSTITUIDA -- 356 de 1.304 (27%) não estão ATIVA.
RESERVA_SEM_CTR = "nao_existe_na_ctr"
RESERVA_RESCINDIDA = "rescindida"
RESERVA_SUBSTITUIDA = "substituida"
RESERVA_AVISO = "em_aviso_previo"
RESERVA_SEM_PLACA = "sem_placa"
RESERVA_CHASSI = "chassi"


def _colunas(conn, tabela: str) -> set:
    return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % tabela)}


def _tabelas(conn) -> set:
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def criar(conn) -> None:
    """DDL completa. Idempotente: `IF NOT EXISTS` em tudo."""

    # ─────────────────────────────────────────────────────────────────────
    # carteira_contrato — o contrato COM DADOS (D25). Nasce da planilha.
    # ─────────────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS carteira_contrato (
            cnpj          TEXT    NOT NULL,
            -- O número COMO VEIO da planilha (D14). 📏 02/12: casa com
            -- `contrato_termo.numero` em 23.372 de 23.492 linhas (99,5%); as
            -- 65 que não casam são 8 contratos, e entram com `termo_id` nulo.
            numero        TEXT    NOT NULL,
            -- NULO = a planilha cobra um contrato que a CTR não conhece. Não é
            -- motivo de recusa (D24: entra reservado); é achado de contraprova.
            termo_id      INTEGER,
            -- D10: o dia mais comum entre as linhas do cliente. 📏 02/12: em
            -- 278 clientes o "mais comum" NUNCA empata -- a regra funciona.
            dia_vencimento     INTEGER,
            -- 🚨 Quantos dias DISTINTOS a planilha trouxe para este cliente.
            -- 📏 272 de 278 (98%) têm mais de um, e em 254 deles o intervalo é
            -- de 2 dias -- fim de semana empurrando o vencimento, não
            -- desacordo. Contar "divergência" sem este número faria a tela
            -- acusar 98% da carteira: é a pendência 13.
            dias_distintos     INTEGER,
            -- ATIVO · ENCERRADO. `ENCERRADO` = `CANCELADA` na planilha, que é
            -- fim de verdade. 🚨 Fim de CARNÊ não encerra nada (§2.25).
            situacao      TEXT    NOT NULL,
            -- A competência do último executado que semeou este contrato
            -- ('AAAA-MM'). É o que separa "lei" de "cauda do carnê".
            vigente_desde TEXT,
            fonte         TEXT    NOT NULL,
            por           TEXT    NOT NULL,
            criado_em     TEXT    NOT NULL,
            PRIMARY KEY (cnpj, numero)
        )
    """)
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_contrato_cnpj
                      ON carteira_contrato(cnpj)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_contrato_termo
                      ON carteira_contrato(termo_id)""")

    # ─────────────────────────────────────────────────────────────────────
    # carteira_placa — a placa e o VALOR VIGENTE. É daqui que o fechamento
    # puxa o valor (D25, pendência 21).
    # ─────────────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS carteira_placa (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj          TEXT    NOT NULL,
            numero        TEXT    NOT NULL,
            -- Pela `chave()` de `contratos_eventos.py:100` -- equivalência
            -- Mercosul no 5º caractere. 🚨 NORMALIZAÇÃO DE PLACA SE COPIA DO
            -- CÓDIGO, NUNCA SE REESCREVE: em 02/12 eu reescrevi e a amarração
            -- deu 49% em vez de 76%. '' = linha sem placa (D8).
            placa_chave   TEXT    NOT NULL,
            -- Como veio, sempre (D14): placa BR, chassi, 'Cod: NN-NN',
            -- '(em branco)'. A tela mostra isto, não a chave.
            placa_texto   TEXT    NOT NULL,
            placa_tipo    TEXT    NOT NULL,
            -- A coluna Item da planilha. 🚨 ELA É PARTE DA CHAVE: sem ela,
            -- 323 pares (contrato, placa, competência) colidem; com ela, 1.
            item          TEXT    NOT NULL DEFAULT '',
            -- 🚨 COMO VEIO: '81,9055'. Pendência 12. Arredondar aqui derrubaria
            -- 774 conciliações que hoje fecham exatas.
            valor_vigente TEXT,
            -- 🚨 NULO NUNCA É ZERO: quando não há valor, o motivo vem aqui.
            valor_motivo  TEXT,
            -- A competência de onde o valor saiu ('AAAA-MM').
            vigente_desde TEXT,
            -- A parcela da última competência executada. 📏 O carnê é de 12 em
            -- 155 de 157 contratos que "terminam" -- é o número que distingue
            -- fim de carnê de fim de contrato (§2.25).
            parcela_fim   INTEGER,
            -- D24, dele: *"eles serão reservados apenas"*. 1 = a CTR assinada
            -- não sustenta esta placa. 🚨 RESERVADO NÃO IMPEDE COBRAR: pela
            -- D25 a pré-fatura segue a planilha, e a reconciliação é auditoria
            -- depois. O selo existe para a tela mostrar, não para barrar.
            reservado     INTEGER NOT NULL DEFAULT 0,
            reservado_motivo TEXT,
            -- COBRAVEL · ENCERRADA
            situacao      TEXT    NOT NULL,
            fonte         TEXT    NOT NULL,
            por           TEXT    NOT NULL,
            criado_em     TEXT    NOT NULL,
            -- 🆕 09/12 (inventário): rescisão com aviso prévio cobra até aqui.
            encerra_em    TEXT,
            -- 🆕 09/12 (pareamento): a placa do contrato que herdou esta linha.
            pareada_placa TEXT
        )
    """)
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_carteira_placa_chave
                      ON carteira_placa(cnpj, numero, placa_chave, item)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_placa_situacao
                      ON carteira_placa(situacao)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_placa_reservado
                      ON carteira_placa(reservado)""")

    # ─────────────────────────────────────────────────────────────────────
    # carteira_ficha — a movimentação. IMUTÁVEL (D25).
    # ─────────────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS carteira_ficha (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj          TEXT    NOT NULL,
            numero        TEXT    NOT NULL,
            -- '' quando o fato é do contrato inteiro, não de uma placa.
            placa_chave   TEXT    NOT NULL DEFAULT '',
            item          TEXT    NOT NULL DEFAULT '',
            -- ENTRA · SAI · VALOR · RENOVA · RESERVA · ANULA (enum no código).
            acao          TEXT    NOT NULL,
            -- Em `VALOR`, os dois lados -- é o que faz a linha do tempo contar
            -- história em vez de só marcar data. Ambos TEXT, como veio.
            valor_de      TEXT,
            valor_para    TEXT,
            -- 🚨 A competência em que o fato PASSA A VALER ('AAAA-MM'), não a
            -- data em que foi digitado. *"Se entrou placa no meio do mês, a
            -- ficha recebe informação altera e o financeiro tbm recebe a
            -- informação para o fechamento"* -- e a regra do mês cheio, sem
            -- pro rata, não muda.
            competencia   TEXT    NOT NULL,
            fonte         TEXT    NOT NULL,
            -- Obrigatório quando `fonte` = 'tela': quem valida é o registro,
            -- não o banco. Sem motivo, meses depois ninguém sabe por que o
            -- valor mudou -- e era essa a pergunta.
            motivo        TEXT,
            por           TEXT    NOT NULL,
            criado_em     TEXT    NOT NULL,
            -- Qual linha DESTA tabela esta anula. Corrigir sem apagar.
            anula_id      INTEGER,
            -- 🆕 09/12: o termo que moveu esta linha (idempotência do inventário).
            termo_id      INTEGER
        )
    """)
    # 🆕 09/12: falha do inventário ao gravar termo -- registrada, nunca calada.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS carteira_inventario_falha (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            termo_id   INTEGER,
            cnpj       TEXT,
            erro       TEXT NOT NULL,
            criado_em  TEXT NOT NULL
        )
    """)
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_ficha_contrato
                      ON carteira_ficha(cnpj, numero)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_ficha_comp
                      ON carteira_ficha(competencia)""")
    # 🚨 Impede anular duas vezes a mesma linha -- o mesmo molde do
    # `idx_car_evento_corrige`. Parcial, porque `anula_id` é nulo na maioria.
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_carteira_ficha_anula
                      ON carteira_ficha(anula_id)
                   WHERE anula_id IS NOT NULL""")

    # ─────────────────────────────────────────────────────────────────────
    # carteira_executado — o que a planilha diz, linha por linha.
    # ─────────────────────────────────────────────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS carteira_executado (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj          TEXT    NOT NULL,
            numero        TEXT    NOT NULL,
            placa_chave   TEXT    NOT NULL,
            placa_texto   TEXT    NOT NULL,
            item          TEXT    NOT NULL DEFAULT '',
            competencia   TEXT    NOT NULL,     -- 'AAAA-MM'
            parcela       TEXT,
            vencimento    TEXT,                 -- como veio
            -- COMO VEIO (pendência 12).
            valor         TEXT,
            -- O texto da coluna Situação, inteiro e sem interpretação:
            -- 'PLACA EM BRANCO', 'NAO GEROU: ...', 'CANCELADA em ...'.
            situacao_planilha TEXT,
            -- 1 = competência DEPOIS da última executada: a planilha a trazia
            -- como PARCELA AGENDADA, não como mês já cobrado.
            --
            -- 🚨 ISTO É PROCEDÊNCIA, NÃO PORTÃO DE COBRANÇA, e a distinção é
            -- da D30 dele: *"é só seguir o que estiver na planilha"*. A
            -- cobrança de um mês se lê desta tabela **com `futura` ou sem**,
            -- porque a D6 diz que a planilha é *"o que deverá ser cobrado no
            -- dia 05/12"*. O que a coluna impede é outra coisa: a contraprova
            -- tratar mês **agendado** como mês **executado** -- 📏 a cauda do
            -- carnê de 12 parcelas é rala por construção (12/2026 traz R$
            -- 123.976 onde 10/2026 executou R$ 160.357, §2.25), e comparar os
            -- dois sem este aviso acusaria a Movisat de erro que é do retrato.
            --
            -- ⚠️ A primeira versão deste comentário dizia *"serve de
            -- conferência, NUNCA de fato"*, e a D30 a desmentiu no mesmo dia.
            -- Ficou escrito porque comentário que sobrou de outra regra é a
            -- mesma doença do `M12`, só que no código.
            futura        INTEGER NOT NULL DEFAULT 0,
            importado_em  TEXT    NOT NULL,
            por           TEXT    NOT NULL
        )
    """)
    # 🚨 A IDEMPOTÊNCIA. Chave MEDIDA, não escolhida: única em 24.932 das
    # 24.933 linhas da fatia. A colisão real tem de ser recusada com motivo.
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_carteira_exec_chave
                      ON carteira_executado(cnpj, numero, placa_chave, item,
                                            competencia)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_exec_comp
                      ON carteira_executado(competencia)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_carteira_exec_futura
                      ON carteira_executado(futura)""")


def migrar(conn) -> list:
    """Colunas acrescentadas depois da primeira versão. Devolve o que mudou.

    🚨 Nasce vazia de propósito, e a função existe desde o começo pela regra
    que o `car_tabelas` aprendeu doendo: **coluna nova entra no `CREATE` E no
    `migrar()`**. O `CREATE` serve à base nova (teste, cópia); o `ALTER` serve à
    base que já existe -- e duas suítes quebraram em `no such column` quando
    isso foi esquecido, porque elas chamam `criar()` sem `migrar()`.
    """
    feitas: list = []
    tabelas = _tabelas(conn)
    # 🆕 09/12 (inventário de cobrança e pareamento).
    for tabela, coluna, tipo in (("carteira_placa", "encerra_em", "TEXT"),
                                 ("carteira_placa", "pareada_placa", "TEXT"),
                                 ("carteira_ficha", "termo_id", "INTEGER")):
        if tabela in tabelas and coluna not in _colunas(conn, tabela):
            conn.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
            feitas.append(f"{tabela}.{coluna}")
    if "carteira_ficha" in tabelas:
        conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_carteira_ficha_termo
                          ON carteira_ficha(termo_id, cnpj, placa_chave, acao)
                       WHERE termo_id IS NOT NULL AND anula_id IS NULL""")
    return feitas
