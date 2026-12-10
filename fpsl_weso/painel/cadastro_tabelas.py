"""As tabelas do modulo CADASTROS (`CAD_2.x`). 2026-12-03.

Estrutura pedida por ele em 03/12: Cadastros > Resumo · Empresas e Pessoas ·
Parceiros · Interno · Relatorios. Plano: `Desktop\\FinCont_Estrutura_0312.md`.

🚨 O FPSL PASSA A SER DONO DE CADASTRO, e ate aqui ele nunca foi. O que existia
era: `clientes` (de-para de id, sem nome), `contrato_cliente` (cnpj + nome, e
*"o nome NAO ESTA EM NENHUMA OUTRA TABELA DO FPSL"*) e `harmonit_clientes`
(espelho cru do ERP, que o `import_harmonit_clientes.py` recarrega inteiro).
Tres lugares, nenhum com endereco, contato ou documento.

🚨 `cadastro_empresa` NAO SUBSTITUI O ESPELHO, E A DIFERENCA E O ASSUNTO. O
espelho e do Harmonit e se apaga a cada carga; esta tabela e do FPSL e guarda o
que ELE decidiu. Por isso cada campo carrega de onde veio (`*_fonte`): sem
isso a tela mostraria "Rua X" sem dizer se foi o ERP que disse ou alguem que
digitou -- e na hora de escrever de volta no Harmonit (E1) a diferenca entre as
duas coisas e a diferenca entre atualizar e sobrescrever.

⚠️ A ESCRITA NO HARMONIT NAO MORA AQUI e ainda nao existe. `harmonit_id` e
`harmonit_sync_em` sao o lugar dela, vazios ate ele mandar. A E1 diz que o
payload tem de ser COMPLETO e que `id: 0` CRIA -- o precedente de 27/07 (88
veiculos criados por um `PUT` sem `veiculoId`) custou caro, e a prova de que
uma atualizacao atualizou e o TOTAL DA BASE antes e depois, nunca o HTTP 200.

⚠️ `cadastro_parceiro` E SO DO FPSL, de propósito: as 90 rotas do swagger do
Harmonit nao tem `/Fornecedor` nem `/Parceiro`. Nao ha com quem sincronizar, e
inventar um espelho seria inventar uma fonte.
"""

TABELAS = ("cadastro_empresa", "cadastro_parceiro", "cadastro_envio", "cadastro_interno")


def criar(conn) -> None:
    """Cria o que falta. Idempotente -- seguro em todo start do servico."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cadastro_empresa (
            -- 🚨 CNPJ/CPF SO COM DIGITO, nunca com ponto nem barra. O espelho
            -- do Harmonit guarda formatado (`12.345.678/0001-99`) e o
            -- `contrato_cliente` guarda limpo: casar os dois exige escolher
            -- um, e o limpo e o unico que nao depende de como foi digitado.
            cnpj            TEXT PRIMARY KEY,
            -- pessoa juridica = 1, fisica = 2 (o `tipoPessoa` do Harmonit).
            -- Nulo e estado valido: quem veio so do contrato nao tem.
            tipo_pessoa     INTEGER,
            razao           TEXT NOT NULL,
            fantasia        TEXT,
            cep             TEXT,
            endereco        TEXT,
            numero          TEXT,
            bairro          TEXT,
            cidade          TEXT,
            uf              TEXT,
            email           TEXT,
            telefone        TEXT,
            -- 🚨 DE ONDE VEIO CADA COISA. `harmonit` · `contrato` · `manual`.
            -- A tela mostra isto; sem ele, dado do ERP e dado digitado ficam
            -- com a mesma cara, e a correcao de um apaga o outro em silencio.
            fonte           TEXT NOT NULL DEFAULT 'manual',
            -- o id do cliente no Harmonit. ⚠️ NULO ENQUANTO NAO SE SOUBER, e
            -- nulo e o que impede a escrita: sem id, um POST CRIARIA.
            harmonit_id     INTEGER,
            harmonit_sync_em TEXT,
            situacao        TEXT,
            ativo           INTEGER NOT NULL DEFAULT 1,
            criado_em       TEXT NOT NULL,
            atualizado_em   TEXT NOT NULL,
            atualizado_por  TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cad_empresa_razao "
                 "ON cadastro_empresa(razao)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cad_empresa_harmonit "
                 "ON cadastro_empresa(harmonit_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cad_empresa_cidade "
                 "ON cadastro_empresa(cidade, uf)")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS cadastro_parceiro (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            -- ⚠️ O DOCUMENTO NAO E CHAVE AQUI, e nao e descuido: parceiro
            -- pessoa fisica as vezes chega sem CPF, e exigir documento para
            -- cadastrar deixaria a pessoa de fora do sistema em vez de dentro
            -- com um campo vazio. Quem tem, tem; e o indice e unico so quando
            -- preenchido.
            cnpj            TEXT,
            razao           TEXT NOT NULL,
            fantasia        TEXT,
            -- `fornecedor` · `parceiro` · `prestador`. Texto e nao enum: a
            -- lista de tipos e decisao dele e ainda nao veio fechada.
            tipo            TEXT NOT NULL DEFAULT 'fornecedor',
            contato         TEXT,
            email           TEXT,
            telefone        TEXT,
            cidade          TEXT,
            uf              TEXT,
            observacao      TEXT,
            ativo           INTEGER NOT NULL DEFAULT 1,
            criado_em       TEXT NOT NULL,
            criado_por      TEXT,
            atualizado_em   TEXT NOT NULL,
            atualizado_por  TEXT
        )
    """)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_cad_parceiro_cnpj "
                 "ON cadastro_parceiro(cnpj) WHERE cnpj IS NOT NULL AND cnpj != ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cad_parceiro_razao "
                 "ON cadastro_parceiro(razao)")

    # 🚨 TODA ESCRITA NO HARMONIT DEIXA LINHA AQUI, inclusive a que falhou e a
    # que nao se pode provar. E a primeira escrita do FPSL naquele ERP: sem
    # registro proprio, "o que o FPSL mandou para o ERP" so existiria no log
    # do servidor, que rotaciona, e na memoria de quem clicou.
    #
    # 🚨 `total_antes` E `total_depois` SAO A PROVA, e e por isso que eles
    # estao na TABELA e nao so na resposta da tela. O HTTP 200 do ERP nao
    # distingue atualizar de criar; o tamanho da base distingue. Em 27/07 um
    # `PUT` com 200 criou 88 veiculos, e so a contagem mostrou.
    #
    # ⚠️ ANULAVEIS de propósito: se o ERP nao devolver o contador, grava-se
    # `NULL` -- que quer dizer "nao ha prova" --, nunca zero, que diria "a base
    # esta vazia".
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cadastro_envio (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj           TEXT NOT NULL,
            harmonit_id    INTEGER,
            gesto          TEXT NOT NULL,     -- criar · atualizar
            total_antes    INTEGER,
            total_depois   INTEGER,
            veredito       TEXT NOT NULL,     -- criou · atualizou · DUPLICOU · ...
            explica        TEXT,
            enviado        TEXT,              -- o payload, em JSON
            resposta       TEXT,              -- o que o ERP devolveu, em JSON
            por            TEXT,
            em             TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cad_envio_cnpj "
                 "ON cadastro_envio(cnpj, em DESC)")

    # 🆕 08/12/2026 — A FICHA INTERNA DO COLABORADOR (`CAD_2.4`). 🔵 Dele: *"aqui
    # manteremos os cadastros dos colaboradores, então é uma Ficha, só que
    # interna. Para guardar os dados, e-mails, acessos"* e, sobre "acessos",
    # *"isso mesmo!"* -- quais sistemas e e-mails a pessoa tem, SEM SENHA.
    #
    # 🚨 A CHAVE É O E-MAIL, em minúscula: é o mesmo cruzamento medido da tela
    # (9 de 9 contas casam pelo e-mail; por login, 7 de 9). Uma pessoa pode ter
    # conta no FPSL, atendente no MoviZap, os dois ou nenhum -- e a ficha existe
    # nos quatro casos.
    #
    # 🚨 NADA AQUI DÁ ACESSO. Conceder permissão continua na `CFG_2.1`, guardada
    # por `get_owner_painel`; esta tabela é só registro de controle. Por isso
    # quem tem `cadastros` pode gravar nela sem poder se promover.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cadastro_interno (
            email           TEXT PRIMARY KEY,
            nome            TEXT,
            setor           TEXT,
            sistemas        TEXT,     -- texto livre, um por linha
            emails          TEXT,     -- os e-mails além do principal, um por linha
            observacao      TEXT,
            criado_em       TEXT NOT NULL,
            atualizado_em   TEXT NOT NULL,
            atualizado_por  TEXT
        )
    """)


def migrar(conn) -> None:
    """Colunas que nasceram depois. Vazio hoje, e o gancho fica.

    ⚠️ EXISTE DESDE O PRIMEIRO DIA de propósito: `car_tabelas` e
    `contratos_tabelas` ganharam o seu depois, e nos dois casos a primeira
    coluna nova entrou com um `ALTER` solto num script que ninguem reexecutou.
    """
    return


def so_digitos(doc: str | None) -> str:
    """O CNPJ/CPF sem pontuacao. `None` e texto vazio viram string vazia.

    🚨 E A UNICA FORMA DE CASAR AS TRES FONTES. `harmonit_clientes.cnpj_cpf`
    vem formatado do ERP e `contrato_cliente.cnpj` vem limpo da carga: comparar
    os dois como texto nao casa NENHUM dos 731, e o erro seria calado -- a tela
    diria "cliente sem contrato" para a base inteira.
    """
    return "".join(c for c in (doc or "") if c.isdigit())


_PADRAO_NUMERO = __import__("re").compile(r"\d[\d.\-/ ]{8,22}\d")


def nome_sem_documento(nome: str | None, documento: str | None) -> str | None:
    """Tira do NOME o documento escrito nele, SÓ quando é IGUAL ao da ficha.

    🔵 Dele, 09/12 ("2 sim"): limpar o nome quando o documento do texto é o
    mesmo do cliente (prova por VALOR, dígito a dígito). Número diferente fica
    (vai para lista); a raiz de 8 dígitos do MEI fica (é parte da razão social
    dele). Nome que é SÓ o documento não vira vazio: fica como está.
    ⚠️ Mora na semeadura: o espelho do Harmonit traz o nome com o número a cada
    rodada, e limpar só a ficha deixaria o número voltar às 05:20/17:20.
    """
    if not nome:
        return nome
    d = so_digitos(documento)
    if not d:
        return nome
    novo = nome
    for m in _PADRAO_NUMERO.finditer(nome):
        if so_digitos(m.group(0)) == d:
            novo = novo.replace(m.group(0), " ")
    novo = " ".join(novo.split()).strip(" -–—,;:/")
    return novo if novo else nome


def documento_serve(doc: str | None) -> bool:
    """O documento da para usar como CHAVE de cadastro?

    🚨 ACHADO NA PRIMEIRA SEMEADURA REAL (03/12), e era defeito calado meu.
    📏 Medido: dos 960 clientes ativos do Harmonit, **8 compartilham o
    documento `00000000000000`** -- CEASA CAMPINAS, AUDITEC, FACCO JUNIOR,
    AGILIS GROUP, THYSSEN KRUPP, MUNDO DO SOM, ITAU EMPRESAS e IMA
    INFORMATICA. Zero nao e documento: e o campo em branco com outra cara.
    Tratando-o como chave, as 8 empresas viravam UMA ficha, a ultima a entrar
    ganhava o nome, e as outras 7 sumiam do cadastro sem erro nenhum -- a tela
    diria 962 fichas e nenhuma delas acusaria a perda. Omissao tambem e tela
    que mente, e esta era a mais cara: some gente da base.

    ⚠️ DUPLICATA DE VERDADE CONTINUA JUNTANDO, e isso e certo: `HORSE
    LOCADORA` tem 3 linhas no ERP com o MESMO CNPJ real, e as tres sao a mesma
    empresa. 📏 Sao 7 documentos reais repetidos, 9 linhas a mais.

    ⚠️ O criterio e estreito de proposito -- so digito, tamanho de CPF (11) ou
    CNPJ (14), e nem todos iguais. Validar digito verificador recusaria
    cadastro antigo digitado errado, e tirar cliente do sistema por causa de
    um digito e pior que cadastra-lo torto.
    """
    d = so_digitos(doc)
    if len(d) not in (11, 14):
        return False
    return len(set(d)) > 1
