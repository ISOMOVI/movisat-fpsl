import sqlite3
import asyncio
import json
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "fpsl.db"


def _connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    return sqlite3.connect(DB_PATH)


def init_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS veiculos (
                placa      TEXT PRIMARY KEY,
                veiculo_id INTEGER NOT NULL,
                criado_em  TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                harmonit_id INTEGER PRIMARY KEY,
                cnpjcpf     TEXT NOT NULL,
                criado_em   TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rastreadores (
                harmonit_id INTEGER PRIMARY KEY,
                serial      TEXT NOT NULL,
                criado_em   TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rastreadores_serials (
                serial    TEXT PRIMARY KEY,
                weso_id   INTEGER NOT NULL,
                criado_em TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS config (
                chave         TEXT PRIMARY KEY,
                valor         TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS painel_usuarios (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                login       TEXT UNIQUE NOT NULL,
                senha_hash  TEXT NOT NULL,
                admin       INTEGER NOT NULL DEFAULT 0,
                ativo       INTEGER NOT NULL DEFAULT 1,
                criado_em   TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS painel_vinculos_itens (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_contrato       TEXT UNIQUE NOT NULL,
                harmonit_id         INTEGER,
                harmonit_tipo       TEXT,
                harmonit_descricao  TEXT,
                oculto              INTEGER NOT NULL DEFAULT 0,
                criado_em           TEXT NOT NULL
            )
        """)
        # Histórico de OS varridas do Harmonit (scan sequencial por número) --
        # base do painel "Histórico de OS". `oficinas_json` guarda o array de
        # eventos de oficina embutido em cada OS do Harmonit.
        #
        # ⚠️ NÃO CONFUNDIR COM O FLUXO DE OFICINA, que saiu em 17/08. Isto aqui
        # é LEITURA do documento da OS e continua vivo (323 registros); aquilo
        # era a sincronização que gravava vínculo na WESO. Nomes parecidos,
        # coisas diferentes -- foi por isso que a auditoria da remoção precisou
        # separar linha por linha.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS os_historico (
                numero_os     INTEGER PRIMARY KEY,
                tipo          INTEGER,
                problema      INTEGER,
                produto_id    INTEGER,
                cliente_id    INTEGER,
                data_previsao TEXT,
                oficinas_json TEXT,
                n_oficinas    INTEGER NOT NULL DEFAULT 0,
                visto_em      TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            )
        """)
        # Conferência de Fechamento (29/09) — Painel Financeiro. Uma linha por
        # OS finalizada, cruzando Harmonit (status_str da própria os_historico)
        # com DataScope (form_state) e WESO (situação do rastreador).
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conferencia_fechamento (
                numero_os             INTEGER PRIMARY KEY,
                harmonit_ok           INTEGER NOT NULL,
                datascope_ok          INTEGER,
                datascope_form_state  TEXT,
                weso_ok               INTEGER,
                detalhe               TEXT,
                conferido_em          TEXT NOT NULL
            )
        """)
        # Cache local das respostas do DataScope (form "Serviços Técnicos"),
        # sincronizado incrementalmente por `updated_at` -- evita repuxar a
        # API inteira a cada rodada da rotina.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS datascope_respostas (
                form_answer_id  INTEGER PRIMARY KEY,
                numero_os       INTEGER,
                form_state      TEXT,
                updated_at      TEXT NOT NULL,
                sincronizado_em TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dr_numero_os ON datascope_respostas(numero_os)")
        # migração (01/10): quando a OS finalizou DE FATO, e por quem -- lido de
        # `ObterTimeLine`, a única fonte que tem isso. Pedido dele: a lista mostra
        # a mais antiga no topo, porque é fila de trabalho.
        #
        # 🚨 POR QUE NÃO SERVIA `conferido_em`: as 76 primeiras linhas desta
        # tabela foram todas gravadas no mesmo intervalo de 16 segundos (a
        # validação de 29/09). Ordenar por ela não ordena nada.
        _cols_cf = [r[1] for r in conn.execute(
            "PRAGMA table_info(conferencia_fechamento)").fetchall()]
        if "finalizado_em" not in _cols_cf:
            conn.execute("ALTER TABLE conferencia_fechamento ADD COLUMN finalizado_em TEXT")
        if "finalizado_por" not in _cols_cf:
            conn.execute("ALTER TABLE conferencia_fechamento ADD COLUMN finalizado_por TEXT")
        # migração (01/10, E3): os dois vereditos que a regra da oficina acrescenta.
        # 1 = bate, 0 = diverge, NULL = não dá para afirmar (nunca é vermelho).
        if "acao_ok" not in _cols_cf:
            conn.execute("ALTER TABLE conferencia_fechamento ADD COLUMN acao_ok INTEGER")
        if "modelo_ok" not in _cols_cf:
            conn.execute("ALTER TABLE conferencia_fechamento ADD COLUMN modelo_ok INTEGER")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS harmonit_chamadas (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                momento    TEXT NOT NULL,
                servico    TEXT NOT NULL,
                rota       TEXT NOT NULL,
                metodo     TEXT NOT NULL,
                ms         INTEGER NOT NULL,
                ok         INTEGER NOT NULL,
                http       INTEGER,
                erro       TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_hc_momento ON harmonit_chamadas(momento)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_hc_servico ON harmonit_chamadas(servico, momento)")
        cols_hc = [r[1] for r in conn.execute("PRAGMA table_info(harmonit_chamadas)").fetchall()]
        if "categoria" not in cols_hc:
            conn.execute("ALTER TABLE harmonit_chamadas ADD COLUMN categoria TEXT")
        # migração: coluna `excluida` (resync marca OS que sumiram do Harmonit)
        _cols = [r[1] for r in conn.execute("PRAGMA table_info(os_historico)").fetchall()]
        if "excluida" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN excluida INTEGER NOT NULL DEFAULT 0")
        # migração (29/09): status da OS no Harmonit, capturado de graça pela
        # mesma varredura que já lê `ObterOrdemServicoPorNumero` -- alimenta a
        # Conferência de Fechamento (quem virou "Finalizado" agora).
        if "status" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN status INTEGER")
        if "status_str" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN status_str TEXT")
        # migração (01/10): `materiais_json` e `situacao_id`, os dois últimos
        # campos que a varredura já lia e descartava. O material é o único lugar
        # onde o modelo do equipamento da OS existe -- sem ele não há como
        # comparar com o que a WESO diz do rastreador. `situacao_id` é a
        # "Situação de Ordem de Serviço" (catálogo `SituacaoOrdemServico`), que
        # é campo DIFERENTE de `status`/`status_str`: a OS nasce em 38 "Nova
        # Solicitação" e o fechamento de serviço é 15694 "Serviço Realizado".
        if "materiais_json" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN materiais_json TEXT")
        if "situacao_id" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN situacao_id INTEGER")
        # migração (01/10): `os_id`, o id INTERNO da OS no Harmonit -- que não é
        # o `numero_os`. `ObterTimeLine` só aceita o id, e sem guardá-lo aqui
        # toda leitura de linha do tempo gastaria uma chamada a mais só para
        # descobri-lo. A varredura já o recebe na mesma resposta.
        if "os_id" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN os_id INTEGER")

        # migracao (06/10): tabela de tecnicos para o Fechamento de Contas.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tecnicos (
                tecnico_id    INTEGER PRIMARY KEY,
                nome          TEXT NOT NULL,
                excluido      INTEGER NOT NULL DEFAULT 0,
                atualizado_em TEXT NOT NULL
            )
        """)
        # migracao (06/10): cards de fechamento de contas dos tecnicos.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fechamento_cartoes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                tecnico_id      INTEGER NOT NULL,
                tecnico_nome    TEXT NOT NULL,
                periodo_inicio  TEXT NOT NULL,
                periodo_fim     TEXT NOT NULL,
                estado          TEXT NOT NULL DEFAULT 'aberto',
                semaforo        TEXT,
                valor_servicos  REAL NOT NULL DEFAULT 0,
                valor_recibo    REAL,
                recibo_arquivo  TEXT,
                criado_em       TEXT NOT NULL,
                atualizado_em   TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fechamento_os (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                cartao_id       INTEGER NOT NULL REFERENCES fechamento_cartoes(id),
                numero_os       INTEGER NOT NULL,
                valor_pagamento REAL NOT NULL DEFAULT 0,
                valor_km        REAL NOT NULL DEFAULT 0,
                conferencia_ok  INTEGER NOT NULL DEFAULT 0,
                criado_em       TEXT NOT NULL,
                UNIQUE(cartao_id, numero_os)
            )
        """)
        # migracao (06/10): tecnicos_json na os_historico
        if "tecnicos_json" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN tecnicos_json TEXT")

        # migracao (08/12/2026): `prioridade`. 🚨 A COLUNA EXISTIA NA PRODUCAO
        # (posicao 17, antes de `termo`) E NENHUM CODIGO A CRIAVA: entrou em
        # 29/10 junto com a gravacao (`salvar_os_historico` a escreve) por um
        # ALTER feito a mao. Banco novo -- restauracao, ambiente novo, teste com
        # `DB` proprio -- quebrava toda gravacao de OS com "no such column:
        # prioridade"; tres testes contornavam criando a tabela na mao.
        # Achado em 08/12 pelo `teste_reler_abertas_0812.py`. Na producao e
        # no-op: a coluna ja esta la.
        if "prioridade" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN prioridade INTEGER")

        # migracao (05/11): `termo`, o numero do termo de contrato da OS.
        # 🚨 NAO E UM CAMPO DO HARMONIT -- o termo so existe DENTRO do texto da
        # `descricao`, e `descricao` nao esta neste cache (vem ao vivo, 1
        # chamada por OS). Sem esta coluna, procurar uma OS pelo termo custaria
        # uma leitura do ERP por card. A extracao vive em
        # `fpsl_weso/termo_da_os.py`, com a medicao que a desenhou.
        # ⚠️ TEXTO, nao inteiro: e identificador que se mostra e se procura.
        # ⚠️ NULO quer dizer "a varredura nao leu OU a OS nao tem termo", e as
        # duas coisas sao normais -- 27 de 200 OS medidas nao tem termo nenhum.
        if "termo" not in _cols:
            conn.execute("ALTER TABLE os_historico ADD COLUMN termo TEXT")

        # migracao (07/10): email do tecnico. O ObterTecnicos do Harmonit ja
        # devolve o e-mail (o sync ja o lia para a exclusao), mas a tabela nao
        # guardava -- agora guarda para a busca por nome OU e-mail no painel.
        # Anulavel: tecnico sem e-mail no Harmonit e estado valido.
        _cols_tec = [r[1] for r in conn.execute("PRAGMA table_info(tecnicos)").fetchall()]
        if "email" not in _cols_tec:
            conn.execute("ALTER TABLE tecnicos ADD COLUMN email TEXT")

        # migracao (07/10): auditoria do card de fechamento. O card virou o
        # registro duravel (nunca mais apagado no gerar); guarda quem/quando
        # pagou e quem/quando cancelou. "cancelado" e um estado novo, guardado.
        _cols_cart = [r[1] for r in conn.execute("PRAGMA table_info(fechamento_cartoes)").fetchall()]
        for _col in ("pago_em", "pago_por", "cancelado_em", "cancelado_por"):
            if _col not in _cols_cart:
                conn.execute(f"ALTER TABLE fechamento_cartoes ADD COLUMN {_col} TEXT")

        # migracao (08/10): a unicidade passa a ser "um card ABERTO por tecnico
        # e periodo". O UNIQUE de tabela contava o card cancelado e o ja
        # avancado: cancelar e gerar de novo o mesmo periodo dava 500, e OS
        # atrasada de card em conferencia..pago tambem. SQLite nao remove
        # constraint de tabela -- reconstroi preservando os ids (fechamento_os
        # aponta para eles; foreign_keys nao esta ligado no projeto).
        _sql_cart = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='fechamento_cartoes'"
        ).fetchone()[0]
        if "UNIQUE(tecnico_id" in _sql_cart:
            conn.commit()
            conn.executescript("""
                BEGIN;
                CREATE TABLE fechamento_cartoes_nova (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    tecnico_id      INTEGER NOT NULL,
                    tecnico_nome    TEXT NOT NULL,
                    periodo_inicio  TEXT NOT NULL,
                    periodo_fim     TEXT NOT NULL,
                    estado          TEXT NOT NULL DEFAULT 'aberto',
                    semaforo        TEXT,
                    valor_servicos  REAL NOT NULL DEFAULT 0,
                    valor_recibo    REAL,
                    recibo_arquivo  TEXT,
                    criado_em       TEXT NOT NULL,
                    atualizado_em   TEXT NOT NULL,
                    pago_em         TEXT,
                    pago_por        TEXT,
                    cancelado_em    TEXT,
                    cancelado_por   TEXT
                );
                INSERT INTO fechamento_cartoes_nova (id, tecnico_id, tecnico_nome, periodo_inicio, periodo_fim, estado, semaforo, valor_servicos, valor_recibo, recibo_arquivo, criado_em, atualizado_em, pago_em, pago_por, cancelado_em, cancelado_por)
                    SELECT id, tecnico_id, tecnico_nome, periodo_inicio, periodo_fim, estado, semaforo, valor_servicos, valor_recibo, recibo_arquivo, criado_em, atualizado_em, pago_em, pago_por, cancelado_em, cancelado_por FROM fechamento_cartoes;
                DROP TABLE fechamento_cartoes;
                ALTER TABLE fechamento_cartoes_nova RENAME TO fechamento_cartoes;
                COMMIT;
            """)
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_cartao_aberto ON fechamento_cartoes "
            "(tecnico_id, periodo_inicio, periodo_fim) WHERE estado = 'aberto'"
        )


        # migração (2026-08-14): `nas_duas` -- o item aparece TAMBÉM na OS
        # operacional, além da financeira. Nasceu do termo 8839: "Central 24
        # horas" vem como CONTRATADO com valor, cai em cobrança e some da OS
        # que o técnico lê. Marcar por vínculo, e não por nome no código, para
        # o próximo item ser um clique em vez de um deploy.
        _cols = [r[1] for r in conn.execute("PRAGMA table_info(painel_vinculos_itens)").fetchall()]
        if "nas_duas" not in _cols:
            conn.execute("ALTER TABLE painel_vinculos_itens "
                         "ADD COLUMN nas_duas INTEGER NOT NULL DEFAULT 0")

        # migração: perfil de acesso por aba + owner. Antes disso só existia o
        # booleano `admin`, e as 4 abas operacionais ficavam abertas a qualquer
        # usuário logado. `abas` guarda um JSON de ids de aba (ver painel/abas.py).
        _cols = [r[1] for r in conn.execute("PRAGMA table_info(painel_usuarios)").fetchall()]
        if "abas" not in _cols:
            conn.execute("ALTER TABLE painel_usuarios ADD COLUMN abas TEXT NOT NULL DEFAULT '[]'")
        if "owner" not in _cols:
            conn.execute("ALTER TABLE painel_usuarios ADD COLUMN owner INTEGER NOT NULL DEFAULT 0")
        # 17/08: entrada pelo Google. `email` e o vinculo com a conta Google;
        # `google_sub` e a identidade permanente dela (e-mail muda, sub nao).
        # 🚨 AS DUAS SAO ANULAVEIS DE PROPOSITO. Usuario que so entra por senha
        # nao tem nem uma nem outra, e isso e estado valido -- exigir e-mail
        # tiraria o acesso de quem ja usa o painel hoje.
        if "email" not in _cols:
            conn.execute("ALTER TABLE painel_usuarios ADD COLUMN email TEXT")
        # 🆕 MIGRAÇÃO 2026-12-03 -- E3: as 3 permissões de dinheiro viram uma.
        # 🔵 Decisão dele: *"por módulo, sem exceção -- quem recebe, recebe
        # todas"*. `contas_receber`, `receita` e `cobranca` saíram de
        # `painel/telas.py` e, por consequência, de `PERMISSOES_VALIDAS` --
        # que é derivada. As 6 telas de dinheiro pedem `financeiro`.
        #
        # 🚨 SEM ESTA MIGRAÇÃO A TROCA TERIA UM BURACO CALADO. A coluna `abas`
        # guarda os ids como texto solto; id que não existe mais é descartado
        # em SILÊNCIO -- `telas.normalizar` filtra por `PERMISSOES_CONCEDIVEIS`
        # e `pode_acessar` pergunta por pertencimento. A conta perderia a tela
        # sem erro, sem log e sem nada na cara de quem usa, e isso só
        # apareceria quando a pessoa fosse trabalhar e o menu estivesse menor.
        #
        # 📏 MEDIDO EM 03/12, ANTES DE RODAR: das 9 contas, NENHUMA tinha
        # qualquer uma das 3; a única com `financeiro` era a `Karla`, e ela
        # ganhou as 4 telas novas por decisão dele. Ou seja: neste banco a
        # migração não toca em nada. Ela existe para o banco que NÃO é este --
        # cópia de teste, restauração antiga, o próximo ambiente --, e porque
        # migração que só se escreve quando dói é migração que não existe.
        #
        # ⚠️ IDEMPOTENTE E SEM `ALTER`: reescreve só a linha que ainda cita um
        # dos 3 ids; a segunda passada não acha nenhuma.
        _mortas_e3 = ("contas_receber", "receita", "cobranca")
        for _id_conta, _abas_cru in conn.execute(
                "SELECT id, abas FROM painel_usuarios").fetchall():
            try:
                _tinha = json.loads(_abas_cru or "[]")
            except (TypeError, ValueError):
                continue      # linha corrompida: `_abas_de` já fecha o acesso
            if not isinstance(_tinha, list):
                continue
            if not any(_a in _mortas_e3 for _a in _tinha):
                continue
            _fica = [_a for _a in _tinha if _a not in _mortas_e3]
            if "financeiro" not in _fica:
                _fica.append("financeiro")
            conn.execute("UPDATE painel_usuarios SET abas = ? WHERE id = ?",
                         (json.dumps(_fica), _id_conta))

        if "google_sub" not in _cols:
            conn.execute("ALTER TABLE painel_usuarios ADD COLUMN google_sub TEXT")
            # o usuário original (menor id) vira o owner -- é a conta que já
            # existia antes de haver perfis, e não pode ficar órfã de dono.
            conn.execute(
                "UPDATE painel_usuarios SET owner = 1, admin = 1 "
                "WHERE id = (SELECT MIN(id) FROM painel_usuarios)"
            )

        # 🆕 13/10: as 4 tabelas da Gestão de Contratos (`CTR_1.1`). A DDL mora
        # em `painel/contratos_tabelas.py`, e não aqui, de propósito: a aba nova
        # precisa de 4 tabelas e de nenhuma alteração nas existentes, então o
        # diff neste arquivo -- que o painel inteiro lê -- é esta única linha.
        # Idempotente, no mesmo padrão do resto (`CREATE TABLE IF NOT EXISTS`).
        from .painel import contratos_tabelas
        contratos_tabelas.criar(conn)
        contratos_tabelas.migrar(conn)

        # 🆕 28/10: as 3 tabelas das Contas a Receber (`CAR_1.1`) -- `car_evento`,
        # `car_contrato` e `car_leitura`. Mesmo motivo do bloco de cima: a DDL
        # mora em `painel/car_tabelas.py` e o diff neste arquivo, que o painel
        # inteiro lê, são estas duas chamadas.
        # 🚨 A CAR **lê** as 8 tabelas `contrato_*` e não altera nenhuma delas:
        # é o que o `teste_car_tabelas` mede, não o que ele promete.
        from .painel import car_tabelas
        car_tabelas.criar(conn)
        car_tabelas.migrar(conn)

        # 🆕 02/12: as 4 tabelas da CARTEIRA -- `carteira_contrato`,
        # `carteira_placa`, `carteira_ficha` e `carteira_executado`. Mesmo
        # molde dos blocos vizinhos: a DDL mora em
        # `painel/carteira_tabelas.py` e o diff aqui são estas duas chamadas.
        # 🔵 D28, dele: *"toda a base de telas novas, irá armazenar os proprios
        # dados e integrar só com o que ja se tem em FPSL, se precisar"* -- a
        # frente **não altera** nenhuma tabela existente, nem `contrato_*`, nem
        # `car_*`. As três que pareciam servir são DERIVADAS e seriam
        # sobrescritas: `contrato_placa`, `car_contrato` e
        # `contrato_item.valor_mensal` (📏 preenchida em 1 de 6.463 linhas).
        from .painel import carteira_tabelas
        carteira_tabelas.criar(conn)
        carteira_tabelas.migrar(conn)

        # 🆕 18/11: as 3 tabelas de **Serviço dos Técnicos** (a aba 2 do
        # Financeiro do MoviZap) -- `pagamento_artefato`, `pagamento_lote` e
        # `pagamento_evento`. Mesmo motivo dos dois blocos de cima: a DDL mora
        # em `painel/pagamento_tabelas.py` e o diff neste arquivo, que o painel
        # inteiro lê, são estas duas chamadas.
        # 🔵 *"É possível fazer tudo no FPSL com as rotas e etc, mas o painel é
        # aqui"* -- os dados moram neste lado, a tela no MoviZap.
        # 🚨 A frente NÃO ALTERA nenhuma tabela existente: ela LÊ a
        # `os_historico` (o cache, 633 OS), a `tecnicos`, a
        # `conferencia_fechamento` (111 linhas) e a `datascope_respostas` (175).
        from .painel import pagamento_tabelas
        pagamento_tabelas.criar(conn)
        pagamento_tabelas.migrar(conn)

        # 🆕 21/10: o NOME de cada tipo de OS, para o cabecalho da mensagem do
        # agendamento (ponta 1 do plano). A rotina `sync_tipos_os` a preenche
        # 1x/dia. 🚨 DICIONARIO, NAO AUTORIDADE: 173 das 547 OS tem `tipo`
        # fora da lista do Harmonit (nove ids, medido em 21/10), e para essas
        # a resposta certa e "nao sei o nome" -- quem monta a mensagem omite o
        # segmento em vez de inventar rotulo.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tipos_os (
                tipo_id       INTEGER PRIMARY KEY,
                nome          TEXT NOT NULL,
                codigo        INTEGER,
                atualizado_em TEXT NOT NULL
            )
        """)


# ── veiculos ──────────────────────────────────────────────────────────────────

async def salvar_veiculo(placa: str, veiculo_id: int) -> None:
    def _run():
        criado_em = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO veiculos (placa, veiculo_id, criado_em) VALUES (?, ?, ?)",
                (placa, veiculo_id, criado_em),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_veiculo(placa: str) -> dict | None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT placa, veiculo_id, criado_em FROM veiculos WHERE placa = ?", (placa,)
            ).fetchone()
        return {"placa": row[0], "veiculo_id": row[1], "criado_em": row[2]} if row else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def remover_veiculo(placa: str) -> None:
    def _run():
        with _connect() as conn:
            conn.execute("DELETE FROM veiculos WHERE placa = ?", (placa,))
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def remover_veiculo_por_id(veiculo_id: int) -> None:
    def _run():
        with _connect() as conn:
            conn.execute("DELETE FROM veiculos WHERE veiculo_id = ?", (veiculo_id,))
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_veiculos() -> list[dict]:
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT placa, veiculo_id, criado_em FROM veiculos ORDER BY criado_em"
            ).fetchall()
        return [{"placa": r[0], "veiculo_id": r[1], "criado_em": r[2]} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── clientes ──────────────────────────────────────────────────────────────────

async def salvar_cliente(harmonit_id: int, cnpjcpf: str) -> None:
    def _run():
        criado_em = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO clientes (harmonit_id, cnpjcpf, criado_em) VALUES (?, ?, ?)",
                (harmonit_id, cnpjcpf, criado_em),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_cliente(harmonit_id: int) -> dict | None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT harmonit_id, cnpjcpf, criado_em FROM clientes WHERE harmonit_id = ?",
                (harmonit_id,),
            ).fetchone()
        return {"harmonit_id": row[0], "cnpjcpf": row[1], "criado_em": row[2]} if row else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_clientes() -> list[dict]:
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT harmonit_id, cnpjcpf, criado_em FROM clientes ORDER BY criado_em"
            ).fetchall()
        return [{"harmonit_id": r[0], "cnpjcpf": r[1], "criado_em": r[2]} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── rastreadores ──────────────────────────────────────────────────────────────

async def salvar_rastreador(harmonit_id: int, serial: str) -> None:
    def _run():
        criado_em = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO rastreadores (harmonit_id, serial, criado_em) VALUES (?, ?, ?)",
                (harmonit_id, serial, criado_em),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_rastreador(harmonit_id: int) -> dict | None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT harmonit_id, serial, criado_em FROM rastreadores WHERE harmonit_id = ?",
                (harmonit_id,),
            ).fetchone()
        return {"harmonit_id": row[0], "serial": row[1], "criado_em": row[2]} if row else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── rastreadores_serials (serial → weso_id) ───────────────────────────────────

async def salvar_rastreador_serial(serial: str, weso_id: int) -> None:
    def _run():
        criado_em = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO rastreadores_serials (serial, weso_id, criado_em) VALUES (?, ?, ?)",
                (serial, weso_id, criado_em),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_weso_id_por_serial(serial: str) -> int | None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT weso_id FROM rastreadores_serials WHERE serial = ?", (serial,)
            ).fetchone()
        return row[0] if row else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_serial_por_weso_id(weso_id: int) -> str | None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT serial FROM rastreadores_serials WHERE weso_id = ?", (weso_id,)
            ).fetchone()
        return row[0] if row else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_rastreadores_serials() -> list[dict]:
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT serial, weso_id, criado_em FROM rastreadores_serials ORDER BY criado_em"
            ).fetchall()
        return [{"serial": r[0], "weso_id": r[1], "criado_em": r[2]} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── config (chave-valor) ──────────────────────────────────────────────────────

async def get_config(chave: str, default: str = "") -> str:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT valor FROM config WHERE chave = ?", (chave,)
            ).fetchone()
        return row[0] if row else default
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def set_config(chave: str, valor: str) -> None:
    def _run():
        atualizado_em = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO config (chave, valor, atualizado_em) VALUES (?, ?, ?)",
                (chave, valor, atualizado_em),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_config() -> list[dict]:
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT chave, valor, atualizado_em FROM config ORDER BY chave"
            ).fetchall()
        return [{"chave": r[0], "valor": r[1], "atualizado_em": r[2]} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── os_historico (scan sequencial de OS) ─────────────────────────────────────

async def salvar_os_historico(numero_os: int, tipo, problema, produto_id, cliente_id,
                              data_previsao, oficinas: list,
                              status: int | None = None,
                              status_str: str | None = None,
                              materiais: list | None = None,
                              situacao_id: int | None = None,
                              os_id: int | None = None,
                              tecnicos: list | None = None,
                              prioridade: int | None = None,
                              termo: str | None = None) -> bool:
    """Grava/atualiza uma OS no histórico. Retorna True se era NOVA (não existia).

    🔵 29/09: `status`/`status_str` são opcionais, de propósito -- os dois
    únicos chamadores (`varrer_os`/`resync_os`) já leem esses campos da
    mesma resposta do Harmonit que usam para tudo o mais, então passam a
    mandar; um chamador futuro que não tenha esse dado não é obrigado.

    🔵 01/10: `materiais`/`situacao_id` entram pela mesma porta e pela mesma
    razão. ⚠️ `materiais=None` NÃO apaga o que já está gravado -- quem não
    tem o dado não sobrescreve quem tem. `oficinas` não ganhou essa proteção
    porque lista vazia ali é informação (OS sem oficina), e aqui não é.
    """
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            anterior = conn.execute(
                "SELECT visto_em, materiais_json, situacao_id, os_id, tecnicos_json, "
                "prioridade, termo FROM os_historico "
                "WHERE numero_os = ?", (numero_os,)
            ).fetchone()
            existe = anterior is not None
            visto = anterior[0] if existe else agora
            mat_json = (json.dumps(materiais, ensure_ascii=False)
                        if materiais is not None else (anterior[1] if existe else None))
            sit = situacao_id if situacao_id is not None else (anterior[2] if existe else None)
            oid = os_id if os_id is not None else (anterior[3] if existe else None)
            tec_json = (json.dumps(tecnicos, ensure_ascii=False)
                        if tecnicos is not None else (anterior[4] if existe else None))
            # ⚠️ A mesma protecao dos vizinhos: quem nao tem o dado nao
            # sobrescreve quem tem. 🚨 E `NULL` aqui quer dizer "a varredura
            # ainda nao releu", nao "sem prioridade".
            prio = (prioridade if prioridade is not None
                    else (anterior[5] if existe else None))
            # ⚠️ A MESMA PROTECAO: quem nao tem o dado nao sobrescreve quem
            # tem. 🚨 E aqui ela pesa mais que nos vizinhos -- o termo so
            # existe na `descricao`, que **nem todo chamador le**. Um chamador
            # sem a descricao na mao apagaria o termo de todas as OS.
            trm = (termo if termo is not None
                   else (anterior[6] if existe else None))
            conn.execute(
                "INSERT OR REPLACE INTO os_historico "
                "(numero_os, tipo, problema, produto_id, cliente_id, data_previsao, "
                " oficinas_json, n_oficinas, visto_em, atualizado_em, status, status_str, "
                " materiais_json, situacao_id, os_id, tecnicos_json, prioridade, "
                " termo) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (numero_os, tipo, problema, produto_id, cliente_id, data_previsao,
                 json.dumps(oficinas or [], ensure_ascii=False), len(oficinas or []), visto, agora,
                 status, status_str, mat_json, sit, oid, tec_json, prio,
                 trm),
            )
        return not existe
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_os_historico(limit: int = 300, apenas_com_oficina: bool = False) -> list[dict]:
    def _run():
        with _connect() as conn:
            sql = ("SELECT numero_os, tipo, problema, produto_id, cliente_id, data_previsao, "
                   "oficinas_json, n_oficinas, visto_em, atualizado_em, excluida, status, status_str "
                   "FROM os_historico ")
            if apenas_com_oficina:
                sql += "WHERE n_oficinas > 0 "
            sql += "ORDER BY numero_os DESC LIMIT ?"
            rows = conn.execute(sql, (limit,)).fetchall()
        return [{"numero_os": r[0], "tipo": r[1], "problema": r[2], "produto_id": r[3],
                 "cliente_id": r[4], "data_previsao": r[5], "oficinas": json.loads(r[6] or "[]"),
                 "n_oficinas": r[7], "visto_em": r[8], "atualizado_em": r[9], "excluida": bool(r[10]),
                 "status": r[11], "status_str": r[12]} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def os_nao_finalizadas_recentes(janela: int = 400) -> list[int]:
    """Números das últimas `janela` OS (por número, mesma ideia de
    `os_para_resync`) cujo `status_str` local AINDA NÃO é 'Finalizado' --
    são as candidatas a reler antes de cada rodada da Conferência de
    Fechamento, para pegar quem fechou desde a última passada.

    ⚠️ NÃO É O `resync_os` GERAL (12h, reoficina). Esta é focada só no
    campo de status, e roda a cada 1h -- reler as ~400 recentes de hora em
    hora é mais tráfego no Harmonit que o resync já faz; se isso pesar,
    o número certo de ajustar é `janela`, não duplicar o resync inteiro."""
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT numero_os FROM os_historico WHERE excluida = 0 "
                "AND (status_str IS NULL OR status_str != 'Finalizado') "
                "ORDER BY numero_os DESC LIMIT ?", (janela,),
            ).fetchall()
        return [r[0] for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# "Serviço Realizado" no catálogo `SituacaoOrdemServico` (empresaId 98). É a
# PORTA da Conferência de Fechamento: marcada por uma pessoa, depois que a
# resposta do DataScope existe (decisão dele, 01/10).
SITUACAO_SERVICO_REALIZADO = 15694


def _corte_dias(dias: int) -> str:
    """ISO em UTC de `dias` atrás -- mesmo formato do `visto_em`, então a
    comparação de texto ordena certo."""
    from datetime import timedelta                     # noqa: PLC0415
    return (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat()


def _linha_oficina(r) -> dict:
    return {"numero_os": r[0], "tipo": r[1], "problema": r[2],
            "situacao_id": r[3], "status_str": r[4],
            "oficinas": json.loads(r[5] or "[]"),
            "materiais": json.loads(r[6] or "[]")}


_COLS_OFICINA = ("numero_os, tipo, problema, situacao_id, status_str, "
                 "oficinas_json, materiais_json")


async def os_com_oficina(limit: int = 200, so_servico_realizado: bool = False) -> list[dict]:
    """OS que têm oficina registrada, com o que a conferência de oficina precisa.

    🔵 *"pegue as OS que tem oficina no historico de oficina e quando tiver traga
    para o grid dele"*. Mais recente primeiro: aqui não é fila de trabalho como a
    `FIN_1.1`, é diagnóstico -- divergência nova é a que interessa achar."""
    def _run():
        sql = (f"SELECT {_COLS_OFICINA} FROM os_historico "
               "WHERE n_oficinas > 0 AND excluida = 0 ")
        args: list = []
        if so_servico_realizado:
            sql += "AND situacao_id = ? "
            args.append(SITUACAO_SERVICO_REALIZADO)
        sql += "ORDER BY numero_os DESC LIMIT ?"
        args.append(limit)
        with _connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [_linha_oficina(r) for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def os_com_oficina_recentes(dias: int) -> list[int]:
    """Números das OS com oficina vistas nos últimos `dias` -- o que a rotina da
    Conferência relê no Harmonit a cada passada.

    🔵 *"deve varrer somente a partir dos ultimos 30 dias"* (01/10). Medido no
    dia: 63 OS cabem nessa janela. A data é o `visto_em` -- a varredura roda a
    cada 5 min desde 24/07, então ele é a criação da OS com atraso de minutos."""
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT numero_os FROM os_historico WHERE n_oficinas > 0 "
                "AND excluida = 0 AND visto_em >= ? ORDER BY numero_os DESC",
                (_corte_dias(dias),)).fetchall()
        return [r[0] for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def os_para_conferir(dias: int) -> list[dict]:
    """A FILA da Conferência de Fechamento: OS com oficina, em "Serviço
    Realizado", vistas nos últimos `dias`. Reconferidas a CADA passada -- a WESO
    e o DataScope mudam, e uma lista que guarda o veredito de ontem mente."""
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                f"SELECT {_COLS_OFICINA} FROM os_historico WHERE n_oficinas > 0 "
                "AND excluida = 0 AND situacao_id = ? AND visto_em >= ? "
                "ORDER BY numero_os", (SITUACAO_SERVICO_REALIZADO, _corte_dias(dias))
            ).fetchall()
        return [_linha_oficina(r) for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def os_id_de(numero_os: int) -> int | None:
    """O id INTERNO da OS no Harmonit (≠ `numero_os`), se a varredura já o viu.

    `None` = ainda não sei. Quem precisa dele (`ObterTimeLine`) trata isso como
    "fica para a próxima passada", nunca gasta chamada para descobrir."""
    def _run():
        with _connect() as conn:
            row = conn.execute("SELECT os_id FROM os_historico WHERE numero_os = ?",
                               (numero_os,)).fetchone()
        return row[0] if row else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def os_finalizadas_sem_conferencia(limit: int = 200) -> list[dict]:
    """OS com `status_str == 'Finalizado'` que ainda não têm linha em
    `conferencia_fechamento` -- a fila de trabalho da rotina nova."""
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT h.numero_os, h.oficinas_json FROM os_historico h "
                "LEFT JOIN conferencia_fechamento c ON c.numero_os = h.numero_os "
                "WHERE h.status_str = 'Finalizado' AND c.numero_os IS NULL "
                "ORDER BY h.numero_os DESC LIMIT ?", (limit,),
            ).fetchall()
        return [{"numero_os": r[0], "oficinas": json.loads(r[1] or "[]")} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def contar_os_historico() -> int:
    def _run():
        with _connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM os_historico").fetchone()[0]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def marcar_os_excluida(numero_os: int) -> None:
    def _run():
        with _connect() as conn:
            conn.execute(
                "UPDATE os_historico SET excluida = 1, atualizado_em = ? WHERE numero_os = ?",
                (datetime.now(timezone.utc).isoformat(), numero_os),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def os_para_resync(janela: int = 400) -> list[int]:
    """Números das últimas `janela` OS (não-excluídas) por número -- o resync
    re-lê essa janela recente pra pegar oficina adicionada depois e detectar
    exclusão. Janela por número (~2 dias úteis), simples e robusta."""
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT numero_os FROM os_historico WHERE excluida = 0 "
                "ORDER BY numero_os DESC LIMIT ?", (janela,),
            ).fetchall()
        return [r[0] for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── datascope_respostas (cache local, form "Serviços Técnicos") ─────────────

async def salvar_resposta_datascope(form_answer_id: int, numero_os: int | None,
                                    form_state: str | None, updated_at: str) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO datascope_respostas "
                "(form_answer_id, numero_os, form_state, updated_at, sincronizado_em) "
                "VALUES (?, ?, ?, ?, ?)",
                (form_answer_id, numero_os, form_state, updated_at, agora),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def resposta_datascope_por_os(numero_os: int) -> dict | None:
    """A resposta mais recente do DataScope para essa OS, se houver.

    ⚠️ PODE HAVER MAIS DE UMA resposta com o mesmo `Nº da O.S.` (reenvio,
    correção) -- pega a de `updated_at` mais recente, que é o estado atual
    do workflow, não a primeira que apareceu."""
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT form_answer_id, form_state, updated_at FROM datascope_respostas "
                "WHERE numero_os = ? ORDER BY updated_at DESC LIMIT 1", (numero_os,),
            ).fetchone()
        return ({"form_answer_id": row[0], "form_state": row[1], "updated_at": row[2]}
                if row else None)
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── conferencia_fechamento (Painel Financeiro, 29/09) ────────────────────────

def _tri(v):
    """True/False/None -> 1/0/NULL. `None` é "não sei", e não vira 0."""
    return None if v is None else int(v)


async def salvar_conferencia_fechamento(numero_os: int, harmonit_ok: bool,
                                        datascope_ok: bool | None,
                                        datascope_form_state: str | None,
                                        weso_ok: bool | None, detalhe: str,
                                        finalizado_em: str | None = None,
                                        finalizado_por: str | None = None,
                                        acao_ok: bool | None = None,
                                        modelo_ok: bool | None = None) -> None:
    """⚠️ `finalizado_em`/`finalizado_por` são opcionais e, quando vêm `None`,
    PRESERVAM o que já estava gravado -- mesma guarda do `salvar_os_historico`.
    Custam uma chamada a `ObterTimeLine`, então só se leem na primeira
    conferência de cada OS; reconferir não deve apagar o que já se sabe."""
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            anterior = conn.execute(
                "SELECT finalizado_em, finalizado_por FROM conferencia_fechamento "
                "WHERE numero_os = ?", (numero_os,)).fetchone()
            fim = finalizado_em if finalizado_em is not None else (
                anterior[0] if anterior else None)
            por = finalizado_por if finalizado_por is not None else (
                anterior[1] if anterior else None)
            conn.execute(
                "INSERT OR REPLACE INTO conferencia_fechamento "
                "(numero_os, harmonit_ok, datascope_ok, datascope_form_state, "
                " weso_ok, detalhe, conferido_em, finalizado_em, finalizado_por, "
                " acao_ok, modelo_ok) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (numero_os, int(harmonit_ok), _tri(datascope_ok),
                 datascope_form_state, _tri(weso_ok),
                 detalhe, agora, fim, por, _tri(acao_ok), _tri(modelo_ok)),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def salvar_conferencia_fechamento_datas(numero_os: int, finalizado_em: str,
                                              finalizado_por: str | None) -> None:
    """Só as duas datas, numa linha que JÁ existe (backfill).

    ⚠️ `UPDATE`, não `INSERT OR REPLACE`: aqui não se toca em veredito nenhum.
    Reescrever a linha inteira para gravar duas colunas é como se perde
    `conferido_em` e os `ok` sem querer."""
    def _run():
        with _connect() as conn:
            conn.execute(
                "UPDATE conferencia_fechamento SET finalizado_em = ?, finalizado_por = ? "
                "WHERE numero_os = ?", (finalizado_em, finalizado_por, numero_os))
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def conferencia_sem_finalizado_em(limit: int = 400) -> list[int]:
    """OS já conferidas que ainda não têm a data real de finalização.

    É a fila do backfill: as 76 linhas de 29/09 nasceram sem essa data, e cada
    uma custa uma chamada ao Harmonit para preencher."""
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT numero_os FROM conferencia_fechamento "
                "WHERE finalizado_em IS NULL ORDER BY numero_os DESC LIMIT ?",
                (limit,)).fetchall()
        return [r[0] for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_conferencia_fechamento(limit: int = 300) -> list[dict]:
    """🔵 MAIS ANTIGA NO TOPO, por pedido dele em 01/10 -- é fila de trabalho,
    não diário: *"exibir ordenadamente o que foi finalizado mais antiamente no
    topo"*.

    ⚠️ Ordena por `finalizado_em` e cai em `conferido_em` quando ela falta
    (OS cuja finalização foi cancelada, ou ainda não lida). Sem o `COALESCE`,
    toda linha sem data iria para uma ponta só e a fila mentiria."""
    def _b(v):
        return None if v is None else bool(v)

    def _run():
        # 🔵 E3 (01/10): só OS em "Serviço Realizado" -- *"a rotina valida ele
        # primeiro e parte dali"*. As linhas antigas da tabela (OS conferidas
        # pela porta velha, status "Finalizado") ficam guardadas, mas saem da
        # tela: a situação é relida do `os_historico`, então uma OS que sair de
        # 15694 também sai da lista sem precisar apagar nada.
        with _connect() as conn:
            rows = conn.execute(
                "SELECT c.numero_os, c.harmonit_ok, c.datascope_ok, c.datascope_form_state, "
                "c.weso_ok, c.detalhe, c.conferido_em, c.finalizado_em, c.finalizado_por, "
                "c.acao_ok, c.modelo_ok, h.status_str, h.problema "
                "FROM conferencia_fechamento c JOIN os_historico h USING (numero_os) "
                "WHERE h.situacao_id = ? "
                "ORDER BY COALESCE(c.finalizado_em, c.conferido_em) ASC LIMIT ?",
                (SITUACAO_SERVICO_REALIZADO, limit),
            ).fetchall()
        return [{"numero_os": r[0], "harmonit_ok": bool(r[1]),
                 "datascope_ok": _b(r[2]), "datascope_form_state": r[3],
                 "weso_ok": _b(r[4]), "detalhe": r[5], "conferido_em": r[6],
                 "finalizado_em": r[7], "finalizado_por": r[8],
                 "acao_ok": _b(r[9]), "modelo_ok": _b(r[10]),
                 "status_str": r[11], "problema": r[12]} for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── painel_usuarios ─────────────────────────────────────────────────────────

def _abas_de(bruto: str | None) -> list[str]:
    """Lê a coluna `abas`. Linha antiga/corrompida vira lista vazia (fecha o acesso)."""
    if not bruto:
        return []
    try:
        valor = json.loads(bruto)
    except (ValueError, TypeError):
        return []
    return [str(i) for i in valor] if isinstance(valor, list) else []


async def criar_usuario_painel(
    login: str, senha_hash: str, admin: bool = False, abas: list[str] | None = None, owner: bool = False
) -> None:
    def _run():
        with _connect() as conn:
            conn.execute(
                "INSERT INTO painel_usuarios (login, senha_hash, admin, ativo, criado_em, abas, owner) "
                "VALUES (?, ?, ?, 1, ?, ?, ?)",
                (
                    login,
                    senha_hash,
                    int(admin),
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(abas or []),
                    int(owner),
                ),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_usuario_painel(login: str) -> dict | None:
    """Acha o usuário do painel IGNORANDO MAIÚSCULA e espaço nas pontas.

    🚨 CORRIGIDO EM 07/08, depois de o acesso ser recusado com a senha certa.
    A busca era `WHERE login = ?`, exata: digitar `Admin` devolvia 401 SEM NEM
    CHEGAR NO BCRYPT, e a mensagem genérica ("login ou senha inválidos") não
    dava como desconfiar. Pior: o `ratelimit.chave_de` já usava `casefold`,
    então o log registrava `admin` mesmo quando o digitado era outro -- e a
    evidência apontava para o lado errado.

    Login é identificador de pessoa, não segredo: quem protege é a senha.
    Exigir a caixa exata só rende chamado. É a mesma correção que o MoviZap
    recebeu em 05/08 e que nunca foi propagada para cá.
    """
    login = (login or "").strip()

    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT id, login, senha_hash, admin, ativo, abas, owner, email, google_sub "
                "FROM painel_usuarios WHERE lower(login) = lower(?)",
                (login,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0], "login": row[1], "senha_hash": row[2], "admin": bool(row[3]),
            "ativo": bool(row[4]), "abas": _abas_de(row[5]), "owner": bool(row[6]),
        }
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_usuario_painel_por_google(sub: str | None, email: str) -> dict | None:
    """Acha a conta pelo `google_sub` (quem ja entrou) ou pelo e-mail (1a vez).

    🚨 NUNCA CRIA. Conta que nao existe e RECUSADA -- criar sozinho faria
    qualquer pessoa do dominio virar usuario do painel sem ninguem decidir.
    Cadastrar e ato de gestao e mora na tela de Usuarios.

    ⚠️ O `sub` vem primeiro de proposito: se a pessoa trocou de e-mail no
    Google, o `sub` continua igual e a conta e reencontrada. Casar so por
    e-mail perderia o vinculo em silencio.
    """
    email = (email or "").strip().lower()

    def _run():
        with _connect() as conn:
            row = None
            if sub:
                row = conn.execute(
                    "SELECT id, login, senha_hash, admin, ativo, abas, owner, email, google_sub "
                    "FROM painel_usuarios WHERE google_sub = ?", (sub,),
                ).fetchone()
            if row is None and email:
                row = conn.execute(
                    "SELECT id, login, senha_hash, admin, ativo, abas, owner, email, google_sub "
                    "FROM painel_usuarios WHERE lower(email) = ?", (email,),
                ).fetchone()
        if not row:
            return None
        return {
            "id": row[0], "login": row[1], "senha_hash": row[2], "admin": bool(row[3]),
            "ativo": bool(row[4]), "abas": _abas_de(row[5]), "owner": bool(row[6]),
            "email": row[7], "google_sub": row[8],
        }
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def gravar_google_sub(usuario_id: int, sub: str) -> None:
    """Carimba o `sub` na primeira entrada. Idempotente."""
    def _run():
        with _connect() as conn:
            conn.execute(
                "UPDATE painel_usuarios SET google_sub = ? "
                " WHERE id = ? AND (google_sub IS NULL OR google_sub <> ?)",
                (sub, usuario_id, sub),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def definir_email_painel(usuario_id: int, email: str | None) -> None:
    """Define o e-mail de vinculo.

    🚨 TROCAR O E-MAIL ZERA O `google_sub`. Sem isso, a conta Google antiga
    continuaria entrando na conta mesmo depois de o vinculo ter sido passado
    para outra pessoa -- que e exatamente o buraco que o MoviZap fechou em
    12/08 com a mesma regra.
    """
    email = (email or "").strip().lower() or None

    def _run():
        with _connect() as conn:
            conn.execute(
                "UPDATE painel_usuarios SET email = ?, google_sub = NULL WHERE id = ?",
                (email, usuario_id),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_usuario_painel_por_id(usuario_id: int) -> dict | None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT id, login, admin, ativo, abas, owner, email, google_sub "
                "FROM painel_usuarios WHERE id = ?",
                (usuario_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0], "login": row[1], "admin": bool(row[2]),
            "ativo": bool(row[3]), "abas": _abas_de(row[4]), "owner": bool(row[5]),
            # 17/08: faltavam aqui e o teste pegou. A busca por login ja
            # devolvia os dois; esta nao, e quem lesse por id concluiria que a
            # conta nao tem vinculo -- sem nada acusar.
            "email": row[6], "google_sub": row[7],
        }
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_usuarios_painel() -> list[dict]:
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT id, login, admin, ativo, criado_em, abas, owner, email, google_sub "
                "FROM painel_usuarios ORDER BY owner DESC, login"
            ).fetchall()
        return [
            {
                "id": r[0], "login": r[1], "admin": bool(r[2]), "ativo": bool(r[3]),
                "criado_em": r[4], "abas": _abas_de(r[5]), "owner": bool(r[6]),
                "email": r[7],
                "google_ligado": bool(r[8]),
            }
            for r in rows
        ]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def contar_usuarios_painel() -> int:
    def _run():
        with _connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM painel_usuarios").fetchone()[0]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def atualizar_usuario_painel(
    usuario_id: int, *, ativo: bool | None = None, admin: bool | None = None,
    senha_hash: str | None = None, abas: list[str] | None = None,
) -> None:
    def _run():
        campos, valores = [], []
        if ativo is not None:
            campos.append("ativo = ?"); valores.append(int(ativo))
        if admin is not None:
            campos.append("admin = ?"); valores.append(int(admin))
        if senha_hash is not None:
            campos.append("senha_hash = ?"); valores.append(senha_hash)
        if abas is not None:
            campos.append("abas = ?"); valores.append(json.dumps(abas))
        if not campos:
            return
        valores.append(usuario_id)
        with _connect() as conn:
            # o owner nunca é alterado por esta rota -- nem por ele mesmo, pra não
            # existir caminho que deixe o painel sem dono.
            conn.execute(
                f"UPDATE painel_usuarios SET {', '.join(campos)} WHERE id = ? AND owner = 0", valores
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


# ── painel_vinculos_itens ────────────────────────────────────────────────────

def _normalizar_nome_item(nome: str) -> str:
    # Sem stripping de acento antes: "Instalação" e "INSTALACAO" (sem cedilha
    # nem til, comum em texto extraído de PDF com fonte estranha) caíam em
    # 2 vínculos diferentes -- achado auditando os 7 documentos de exemplo.
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(sem_acento.strip().upper().split())


async def buscar_vinculo_item(nome_contrato: str) -> dict | None:
    nome_norm = _normalizar_nome_item(nome_contrato)
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT id, nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, "
                "oculto, nas_duas "
                "FROM painel_vinculos_itens WHERE nome_contrato = ?",
                (nome_norm,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0], "nome_contrato": row[1], "harmonit_id": row[2],
            "harmonit_tipo": row[3], "harmonit_descricao": row[4], "oculto": bool(row[5]),
            "nas_duas": bool(row[6]),
        }
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def salvar_vinculo_item(nome_contrato: str, harmonit_id: int | None, harmonit_tipo: str | None,
                                harmonit_descricao: str | None, oculto: bool = False,
                                nas_duas: bool = False) -> None:
    nome_norm = _normalizar_nome_item(nome_contrato)
    def _run():
        with _connect() as conn:
            conn.execute(
                "INSERT INTO painel_vinculos_itens "
                "(nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, oculto, "
                "nas_duas, criado_em) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(nome_contrato) DO UPDATE SET "
                "harmonit_id=excluded.harmonit_id, harmonit_tipo=excluded.harmonit_tipo, "
                "harmonit_descricao=excluded.harmonit_descricao, oculto=excluded.oculto, "
                "nas_duas=excluded.nas_duas",
                (nome_norm, harmonit_id, harmonit_tipo, harmonit_descricao, int(oculto),
                 int(nas_duas), datetime.now(timezone.utc).isoformat()),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_vinculos_itens() -> list[dict]:
    def _run():
        with _connect() as conn:
            rows = conn.execute(
                "SELECT id, nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, "
                "oculto, criado_em, nas_duas "
                "FROM painel_vinculos_itens ORDER BY nome_contrato"
            ).fetchall()
        return [
            {"id": r[0], "nome_contrato": r[1], "harmonit_id": r[2], "harmonit_tipo": r[3],
             "harmonit_descricao": r[4], "oculto": bool(r[5]), "criado_em": r[6],
             "nas_duas": bool(r[7])}
            for r in rows
        ]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── harmonit_chamadas (auditoria dos servicos ligados ao Harmonit) ───────────
# Grava TODA chamada. O custo e 1 insert; o valor e conseguir responder "o
# Harmonit esta lento hoje?" com numero em vez de impressao. Retencao de 30
# dias -- ver RETENCAO_CHAMADAS_DIAS.
RETENCAO_CHAMADAS_DIAS = 30


def _servico_de(rota: str) -> str:
    """Agrupa a rota no servico que o painel exibe como sub-aba.

    /OrdemServico/SalvarOrdemServico -> OrdemServico
    /ObterClientes                   -> Clientes
    """
    partes = [p for p in str(rota or "").split("/") if p]
    if not partes:
        return "(desconhecido)"
    if len(partes) > 1:
        return partes[0]
    nome = partes[0]
    for prefixo in ("Obter", "Salvar", "Cadastrar", "Atualizar", "Remover"):
        if nome.startswith(prefixo):
            return nome[len(prefixo):] or nome
    return nome


# "Ordem de Servico nao encontrada" NAO e falha da API -- e resposta legitima.
# A varredura sonda numeros de OS sequencialmente e a numeracao do Harmonit e
# global, com buracos; a maioria das sondagens volta vazia por natureza.
# Contar isso como falha faria o painel mostrar 100% de erro num sistema
# saudavel, que e exatamente o ruido que o usuario pediu para evitar (29/07).
_MARCAS_VAZIO = (
    "nao encontrad", "não encontrad", "not found",
    "nenhum registro", "sem resultado",
)


def _eh_resposta_vazia(erro: str | None) -> bool:
    e = (erro or "").lower()
    return any(m in e for m in _MARCAS_VAZIO)


async def registrar_chamada_harmonit(rota: str, metodo: str, ms: int,
                                     ok: bool, http: int | None = None,
                                     erro: str | None = None) -> None:
    """Nunca levanta: auditoria que derruba a operacao auditada e pior que
    auditoria nenhuma."""
    try:
        criado_em = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            categoria = "ok" if ok else ("vazio" if _eh_resposta_vazia(erro) else "erro")
            conn.execute(
                "INSERT INTO harmonit_chamadas "
                "(momento, servico, rota, metodo, ms, ok, http, erro, categoria) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (criado_em, _servico_de(rota), rota, metodo.upper(), int(ms),
                 1 if ok else 0, http, (erro or "")[:300] or None, categoria),
            )
            conn.commit()
    except Exception:
        pass


async def limpar_chamadas_antigas() -> int:
    corte = (datetime.now(timezone.utc) - timedelta(days=RETENCAO_CHAMADAS_DIAS)).isoformat()
    with _connect() as conn:
        cur = conn.execute("DELETE FROM harmonit_chamadas WHERE momento < ?", (corte,))
        conn.commit()
        return cur.rowcount


# ── De-para modelo da WESO -> produto do Harmonit ────────────────────────────
# 🚨 SINCRONO DE PROPOSITO. E lido de dentro de `_montar_operacoes`, que e
# sincrona. Envolver em executor so para manter o padrao async obrigaria a
# tornar toda a montagem assincrona sem ganho nenhum -- sqlite3 e sincrono de
# qualquer jeito e a consulta e por indice.

def produto_do_modelo(modelo: str) -> dict | None:
    """Produto do Harmonit para um modelo de rastreador da WESO, ou None.

    None e "nao ha de-para", e NUNCA bloqueia: sem produto a OS sai com o
    equipamento apenas na descricao. Modelos sem produto no catalogo do
    Harmonit (TK-100, ST500, NT2x, Concox...) sao exatamente esse caso.
    """
    alvo = str(modelo or "").strip()
    if not alvo:
        return None
    with _connect() as conn:
        row = conn.execute(
            "SELECT harmonit_produto_id, harmonit_descricao, valor_patrimonial "
            "FROM painel_modelos_produto WHERE modelo_weso = ? COLLATE NOCASE",
            (alvo,)).fetchone()
    if not row or not row[0]:
        return None
    return {"harmonit_id": row[0], "descricao": row[1], "valor": row[2] or 0.0}


def listar_modelos_produto() -> list[dict]:
    """O de-para inteiro, ordenado por modelo -- é o seletor da regra 9.

    🚨 A LISTA VEM DAQUI, NUNCA ESCRITA NA TELA. Duplicá-la no navegador criaria
    duas verdades, e a que o operador vê seria a errada. É a mesma família do
    defeito de 17/08, em que a sidebar lia um contrato de JSON que o servidor
    tinha deixado de cumprir.

    Devolve TODOS, inclusive os que não têm produto no Harmonit: o operador
    precisa ver que o modelo existe e não tem produto, em vez de achar que o
    modelo não existe. Quem decide o que fazer com `harmonit_id` nulo é quem
    monta a OS -- lacuna é melhor que apagar.
    """
    with _connect() as conn:
        linhas = conn.execute(
            "SELECT modelo_weso, harmonit_produto_id, harmonit_descricao, "
            "valor_patrimonial FROM painel_modelos_produto "
            "ORDER BY modelo_weso COLLATE NOCASE").fetchall()
    return [{"modelo": r[0], "harmonit_id": r[1], "descricao": r[2],
             "valor_patrimonial": r[3] or 0.0, "tem_produto": bool(r[1])}
            for r in linhas]


# ── cadastro_placas_log (registro do cadastro por termo) ─────────────────────
#
# 🚨 POR QUE ISTO EXISTE, E POR QUE VEIO ANTES DA ESCRITA. O cadastro grava em
# DOIS sistemas externos e o resultado é INVISÍVEL: OS errada alguém abre e vê;
# veículo criado errado some no meio de 9.107 no Harmonit e 1.962 na WESO. Sem
# registro, auditar exigiria comparar as bases inteiras.
#
# Foi construído ANTES do código que escreve, de propósito -- é com ele que a
# própria escrita é verificada durante o desenvolvimento. Mesmo raciocínio do
# expurgo da oficina, onde os testes vieram antes da remoção para acusar erro.
#
# UMA LINHA POR (PLACA, SISTEMA), não por placa. A mesma placa produz DUAS
# tentativas -- Harmonit e WESO -- e elas podem terminar diferente: criada no
# primeiro e recusada no segundo é o caso que mais importa registrar, porque é
# o que deixa os dois sistemas fora de sincronia.
#
# `lote` amarra a rodada: um termo subido = um lote. Sem ele o histórico é uma
# lista solta e não dá para ver "o termo 8800 gerou estas 11, e 2 falharam".
#
# ⚠️ SIMULAÇÃO TAMBÉM É REGISTRADA (`acao = 'simulado'`). Custa nada e responde
# "por que o operador achou que ia funcionar?". O histórico filtra por padrão.

def _init_cadastro_placas_log():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cadastro_placas_log (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                lote                TEXT NOT NULL,
                criado_em           TEXT NOT NULL,
                usuario             TEXT,
                termo               TEXT,
                perfil              TEXT,
                cnpjcpf             TEXT,
                cliente_weso_id     INTEGER,
                cliente_harmonit_id INTEGER,
                placa_digitada      TEXT,
                placa_gravada       TEXT,
                descricao           TEXT,
                recipiente          INTEGER NOT NULL DEFAULT 0,
                sistema             TEXT NOT NULL,
                acao                TEXT NOT NULL,
                id_externo          INTEGER,
                erro                TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cpl_lote ON cadastro_placas_log(lote)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cpl_placa ON cadastro_placas_log(placa_gravada)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cpl_termo ON cadastro_placas_log(termo)")


# Valores aceitos em `acao`. CHECK não entra na tabela de propósito: registro
# que se recusa a gravar perde justamente o caso que interessa -- o inesperado.
# A conferência é aqui, e um valor desconhecido vira `desconhecido` com o
# original preservado no erro.
ACOES_CADASTRO = ("criado", "ja_existia", "falhou", "simulado", "ignorado")


async def registrar_cadastro_placa(
    lote: str, sistema: str, acao: str, *,
    usuario: str | None = None, termo: str | None = None,
    perfil: str | None = None, cnpjcpf: str | None = None,
    cliente_weso_id: int | None = None, cliente_harmonit_id: int | None = None,
    placa_digitada: str | None = None, placa_gravada: str | None = None,
    descricao: str | None = None, recipiente: bool = False,
    id_externo: int | None = None, erro: str | None = None,
) -> int:
    """Grava UMA tentativa. Devolve o id da linha."""
    if acao not in ACOES_CADASTRO:
        erro = f"[acao desconhecida: {acao!r}] {erro or ''}".strip()
        acao = "desconhecido"

    def _run():
        _init_cadastro_placas_log()
        with _connect() as conn:
            cur = conn.execute(
                """INSERT INTO cadastro_placas_log
                   (lote, criado_em, usuario, termo, perfil, cnpjcpf,
                    cliente_weso_id, cliente_harmonit_id, placa_digitada,
                    placa_gravada, descricao, recipiente, sistema, acao,
                    id_externo, erro)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (lote, datetime.now(timezone.utc).isoformat(), usuario, termo,
                 perfil, cnpjcpf, cliente_weso_id, cliente_harmonit_id,
                 placa_digitada, placa_gravada, descricao, int(bool(recipiente)),
                 sistema, acao, id_externo, erro),
            )
            return cur.lastrowid
    return await asyncio.get_running_loop().run_in_executor(None, _run)


def _linha_cadastro(r) -> dict:
    return {"id": r[0], "lote": r[1], "criado_em": r[2], "usuario": r[3],
            "termo": r[4], "perfil": r[5], "cnpjcpf": r[6],
            "cliente_weso_id": r[7], "cliente_harmonit_id": r[8],
            "placa_digitada": r[9], "placa_gravada": r[10], "descricao": r[11],
            "recipiente": bool(r[12]), "sistema": r[13], "acao": r[14],
            "id_externo": r[15], "erro": r[16]}


_COLUNAS_CADASTRO = (
    "id, lote, criado_em, usuario, termo, perfil, cnpjcpf, cliente_weso_id, "
    "cliente_harmonit_id, placa_digitada, placa_gravada, descricao, "
    "recipiente, sistema, acao, id_externo, erro")


async def listar_cadastro_placas(limite: int = 500, lote: str | None = None,
                                 incluir_simulado: bool = False) -> list[dict]:
    def _run():
        _init_cadastro_placas_log()
        sql = f"SELECT {_COLUNAS_CADASTRO} FROM cadastro_placas_log"
        cond, args = [], []
        if lote:
            cond.append("lote = ?")
            args.append(lote)
        if not incluir_simulado:
            cond.append("acao <> 'simulado'")
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        # 🚨 DESC, nao ASC. Corte sem paginacao tem de cortar pelo lado certo:
        # `ORDER BY id ASC LIMIT n` devolve as MAIS ANTIGAS, e ninguem percebe
        # enquanto a tabela e pequena.
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limite)
        with _connect() as conn:
            return [_linha_cadastro(r) for r in conn.execute(sql, args).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_lotes_cadastro(limite: int = 100,
                                incluir_simulado: bool = False) -> list[dict]:
    """Um resumo por rodada -- e o que a tela de historico mostra primeiro."""
    def _run():
        _init_cadastro_placas_log()
        filtro = "" if incluir_simulado else " WHERE acao <> 'simulado'"
        with _connect() as conn:
            rows = conn.execute(f"""
                SELECT lote,
                       MIN(criado_em)                                  AS quando,
                       MAX(usuario)                                    AS usuario,
                       MAX(termo)                                      AS termo,
                       MAX(perfil)                                     AS perfil,
                       MAX(cnpjcpf)                                    AS cnpjcpf,
                       COUNT(DISTINCT placa_gravada)                   AS placas,
                       SUM(CASE WHEN acao = 'criado'     THEN 1 ELSE 0 END) AS criados,
                       SUM(CASE WHEN acao = 'ja_existia' THEN 1 ELSE 0 END) AS ja_existiam,
                       SUM(CASE WHEN acao = 'falhou'     THEN 1 ELSE 0 END) AS falhas
                  FROM cadastro_placas_log{filtro}
                 GROUP BY lote
                 ORDER BY MIN(id) DESC
                 LIMIT ?""", (limite,)).fetchall()
        return [{"lote": r[0], "quando": r[1], "usuario": r[2], "termo": r[3],
                 "perfil": r[4], "cnpjcpf": r[5], "placas": r[6],
                 "criados": r[7], "ja_existiam": r[8], "falhas": r[9]}
                for r in rows]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


def novo_lote() -> str:
    """Identificador da rodada. Curto o bastante para caber na tela."""
    return uuid.uuid4().hex[:12]



# ── tipos de OS ──────────────────────────────────────────────────────────────

async def salvar_tipo_os(tipo_id: int, nome: str, codigo=None) -> None:
    """Grava o nome de um tipo de OS. Chamada pela rotina `sync_tipos_os`."""
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO tipos_os "
                "(tipo_id, nome, codigo, atualizado_em) VALUES (?, ?, ?, ?)",
                (tipo_id, nome, codigo, agora),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


def nomes_dos_tipos_os(conn) -> dict[int, str]:
    """`tipo_id` -> nome, do que o Harmonit soube nomear na ultima varredura.

    🚨 RECEBE A CONEXAO e e SINCRONA de proposito: quem a usa e a ponte de OS,
    que ja esta dentro de um `with storage._connect()` montando a resposta.
    Abrir uma segunda conexao ali seria abrir duas vezes o mesmo arquivo por
    requisicao.

    ⚠️ Tipo que nao esta aqui NAO existe no dicionario, e a resposta certa e
    ausencia: 173 das 547 OS estao nessa situacao (nove ids fora da lista,
    medido em 21/10). Quem monta a mensagem omite o segmento.
    """
    try:
        return {r[0]: r[1] for r in conn.execute(
            "SELECT tipo_id, nome FROM tipos_os").fetchall()}
    except sqlite3.OperationalError:
        # Base antiga, antes da tabela existir: sem dicionario, nenhum nome --
        # e nenhuma consulta derrubada por causa disso.
        return {}


# ── tecnicos ─────────────────────────────────────────────────────────────────

async def salvar_tecnico(tecnico_id: int, nome: str, excluido: bool,
                         email: str | None = None) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO tecnicos "
                "(tecnico_id, nome, excluido, email, atualizado_em) "
                "VALUES (?, ?, ?, ?, ?)",
                (tecnico_id, nome, int(excluido), email or None, agora),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_tecnicos(apenas_reais: bool = True) -> list[dict]:
    def _run():
        with _connect() as conn:
            sql = "SELECT tecnico_id, nome, excluido, email, atualizado_em FROM tecnicos"
            if apenas_reais:
                sql += " WHERE excluido = 0"
            sql += " ORDER BY nome"
            return [{"tecnico_id": r[0], "nome": r[1], "excluido": bool(r[2]),
                     "email": r[3], "atualizado_em": r[4]}
                    for r in conn.execute(sql).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_tecnico(tecnico_id: int) -> dict | None:
    def _run():
        with _connect() as conn:
            r = conn.execute(
                "SELECT tecnico_id, nome, excluido, email, atualizado_em FROM tecnicos "
                "WHERE tecnico_id = ?", (tecnico_id,)
            ).fetchone()
            if not r:
                return None
            return {"tecnico_id": r[0], "nome": r[1], "excluido": bool(r[2]),
                    "email": r[3], "atualizado_em": r[4]}
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_ids_tecnicos_excluidos() -> list[int]:
    def _run():
        with _connect() as conn:
            return [r[0] for r in conn.execute(
                "SELECT tecnico_id FROM tecnicos WHERE excluido = 1"
            ).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ── fechamento_cartoes ───────────────────────────────────────────────────────

async def salvar_cartao_fechamento(tecnico_id: int, tecnico_nome: str,
                                   periodo_inicio: str, periodo_fim: str,
                                   estado: str, valor_servicos: float) -> int:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            cur = conn.execute(
                "INSERT INTO fechamento_cartoes "
                "(tecnico_id, tecnico_nome, periodo_inicio, periodo_fim, "
                " estado, valor_servicos, criado_em, atualizado_em) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (tecnico_id, tecnico_nome, periodo_inicio, periodo_fim,
                 estado, valor_servicos, agora, agora),
            )
            return cur.lastrowid
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_cartao_fechamento(cartao_id: int) -> dict | None:
    def _run():
        with _connect() as conn:
            r = conn.execute(
                "SELECT id, tecnico_id, tecnico_nome, periodo_inicio, periodo_fim, "
                "estado, semaforo, valor_servicos, valor_recibo, recibo_arquivo, "
                "criado_em, atualizado_em, pago_em, pago_por, cancelado_em, "
                "cancelado_por FROM fechamento_cartoes WHERE id = ?",
                (cartao_id,),
            ).fetchone()
            if not r:
                return None
            return {"id": r[0], "tecnico_id": r[1], "tecnico_nome": r[2],
                    "periodo_inicio": r[3], "periodo_fim": r[4], "estado": r[5],
                    "semaforo": r[6], "valor_servicos": r[7], "valor_recibo": r[8],
                    "recibo_arquivo": r[9], "criado_em": r[10], "atualizado_em": r[11],
                    "pago_em": r[12], "pago_por": r[13], "cancelado_em": r[14],
                    "cancelado_por": r[15]}
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_cartoes_fechamento(tecnico_id: int | None = None,
                                     estado: str | None = None,
                                     periodo_inicio: str | None = None,
                                     periodo_fim: str | None = None) -> list[dict]:
    def _run():
        sql = ("SELECT id, tecnico_id, tecnico_nome, periodo_inicio, periodo_fim, "
               "estado, semaforo, valor_servicos, valor_recibo, recibo_arquivo, "
               "criado_em, atualizado_em, pago_em, pago_por, cancelado_em, "
               "cancelado_por FROM fechamento_cartoes WHERE 1=1")
        args = []
        if tecnico_id is not None:
            sql += " AND tecnico_id = ?"
            args.append(tecnico_id)
        if estado:
            sql += " AND estado = ?"
            args.append(estado)
        # sobreposicao (08/10), a mesma regra do relatorio: antes so aparecia
        # card que coubesse INTEIRO no periodo, e o card de 01-11/10 sumia na
        # semana de 05-11/10.
        if periodo_fim:
            sql += " AND periodo_inicio <= ?"
            args.append(periodo_fim)
        if periodo_inicio:
            sql += " AND periodo_fim >= ?"
            args.append(periodo_inicio)
        sql += " ORDER BY periodo_inicio DESC, tecnico_nome"
        with _connect() as conn:
            return [_row_cartao(r) for r in conn.execute(sql, args).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


def _row_cartao(r) -> dict:
    """Mapeia uma linha de fechamento_cartoes (16 colunas) para dict."""
    return {"id": r[0], "tecnico_id": r[1], "tecnico_nome": r[2],
            "periodo_inicio": r[3], "periodo_fim": r[4], "estado": r[5],
            "semaforo": r[6], "valor_servicos": r[7], "valor_recibo": r[8],
            "recibo_arquivo": r[9], "criado_em": r[10], "atualizado_em": r[11],
            "pago_em": r[12], "pago_por": r[13], "cancelado_em": r[14],
            "cancelado_por": r[15]}


async def listar_cartoes_fechamento_ativos() -> list[dict]:
    """Cards vivos -- candidatos a atualizacao de semaforo (nem pago nem cancelado)."""
    def _run():
        with _connect() as conn:
            return [{"id": r[0], "tecnico_id": r[1], "estado": r[2],
                     "valor_servicos": r[3], "valor_recibo": r[4]}
                    for r in conn.execute(
                        "SELECT id, tecnico_id, estado, valor_servicos, valor_recibo "
                        "FROM fechamento_cartoes WHERE estado NOT IN ('pago','cancelado')"
                    ).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_numeros_os_consumidas() -> set[int]:
    """OS ja presas a algum card ativo (estado != cancelado). Trava: uma OS so
    pode estar em um card por vez; cancelar um card libera as OS dele."""
    def _run():
        with _connect() as conn:
            return {r[0] for r in conn.execute(
                "SELECT DISTINCT fo.numero_os FROM fechamento_os fo "
                "JOIN fechamento_cartoes c ON c.id = fo.cartao_id "
                "WHERE c.estado != 'cancelado'"
            ).fetchall()}
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_cartoes_relatorio(periodo_de: str | None = None,
                                   periodo_ate: str | None = None,
                                   tecnico_id: int | None = None,
                                   numero_os: int | None = None,
                                   estado: str | None = None) -> list[dict]:
    """Consulta de relatorio: faixa de datas por sobreposicao, tecnico, OS, estado."""
    def _run():
        sql = ("SELECT DISTINCT c.id, c.tecnico_id, c.tecnico_nome, c.periodo_inicio, "
               "c.periodo_fim, c.estado, c.semaforo, c.valor_servicos, c.valor_recibo, "
               "c.recibo_arquivo, c.criado_em, c.atualizado_em, c.pago_em, c.pago_por, "
               "c.cancelado_em, c.cancelado_por FROM fechamento_cartoes c")
        args = []
        if numero_os is not None:
            sql += " JOIN fechamento_os fo ON fo.cartao_id = c.id AND fo.numero_os = ?"
            args.append(numero_os)
        sql += " WHERE 1=1"
        # sobreposicao de faixas [periodo_inicio, periodo_fim] x [de, ate]
        if periodo_ate:
            sql += " AND c.periodo_inicio <= ?"
            args.append(periodo_ate)
        if periodo_de:
            sql += " AND c.periodo_fim >= ?"
            args.append(periodo_de)
        if tecnico_id is not None:
            sql += " AND c.tecnico_id = ?"
            args.append(tecnico_id)
        if estado:
            sql += " AND c.estado = ?"
            args.append(estado)
        sql += " ORDER BY c.periodo_inicio DESC, c.tecnico_nome"
        with _connect() as conn:
            return [_row_cartao(r) for r in conn.execute(sql, args).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def deletar_cartao_fechamento_por_periodo(tecnico_id: int,
                                                 periodo_inicio: str,
                                                 periodo_fim: str) -> None:
    def _run():
        with _connect() as conn:
            row = conn.execute(
                "SELECT id FROM fechamento_cartoes "
                "WHERE tecnico_id = ? AND periodo_inicio = ? AND periodo_fim = ?",
                (tecnico_id, periodo_inicio, periodo_fim),
            ).fetchone()
            if row:
                conn.execute("DELETE FROM fechamento_os WHERE cartao_id = ?", (row[0],))
                conn.execute("DELETE FROM fechamento_cartoes WHERE id = ?", (row[0],))
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def atualizar_estado_cartao(cartao_id: int, estado: str,
                                  usuario: str | None = None) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            if estado == "pago":
                conn.execute(
                    "UPDATE fechamento_cartoes SET estado = ?, atualizado_em = ?, "
                    "pago_em = ?, pago_por = ? WHERE id = ?",
                    (estado, agora, agora, usuario, cartao_id),
                )
            else:
                conn.execute(
                    "UPDATE fechamento_cartoes SET estado = ?, atualizado_em = ? WHERE id = ?",
                    (estado, agora, cartao_id),
                )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def cancelar_cartao(cartao_id: int, usuario: str | None = None) -> None:
    """Manda o card para 'cancelado' (fica no historico) e libera as OS dele --
    a liberacao e automatica: listar_numeros_os_consumidas ignora cancelados.
    Os vinculos em fechamento_os ficam para o relatorio."""
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "UPDATE fechamento_cartoes SET estado = 'cancelado', atualizado_em = ?, "
                "cancelado_em = ?, cancelado_por = ? WHERE id = ?",
                (agora, agora, usuario, cartao_id),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_cartao_aberto_por_periodo(tecnico_id: int, periodo_inicio: str,
                                           periodo_fim: str) -> dict | None:
    """O card 'aberto' do tecnico no periodo exato, se houver (para completar)."""
    def _run():
        with _connect() as conn:
            r = conn.execute(
                "SELECT id FROM fechamento_cartoes WHERE tecnico_id = ? AND "
                "periodo_inicio = ? AND periodo_fim = ? AND estado = 'aberto' "
                "ORDER BY id LIMIT 1",
                (tecnico_id, periodo_inicio, periodo_fim),
            ).fetchone()
            return {"id": r[0]} if r else None
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def atualizar_valor_servicos_cartao(cartao_id: int, valor: float) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "UPDATE fechamento_cartoes SET valor_servicos = ?, atualizado_em = ? "
                "WHERE id = ?",
                (valor, agora, cartao_id),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def atualizar_semaforo_cartao(cartao_id: int, semaforo: str) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "UPDATE fechamento_cartoes SET semaforo = ?, atualizado_em = ? WHERE id = ?",
                (semaforo, agora, cartao_id),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def atualizar_recibo_cartao(cartao_id: int, arquivo: str, valor: float) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "UPDATE fechamento_cartoes SET recibo_arquivo = ?, valor_recibo = ?, "
                "atualizado_em = ? WHERE id = ?",
                (arquivo, valor, agora, cartao_id),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


# ── fechamento_os ────────────────────────────────────────────────────────────

async def salvar_fechamento_os(cartao_id: int, numero_os: int,
                                valor_pagamento: float, valor_km: float,
                                conferencia_ok: bool) -> None:
    def _run():
        agora = datetime.now(timezone.utc).isoformat()
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO fechamento_os "
                "(cartao_id, numero_os, valor_pagamento, valor_km, conferencia_ok, criado_em) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (cartao_id, numero_os, valor_pagamento, valor_km, int(conferencia_ok), agora),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


async def listar_fechamento_os(cartao_id: int) -> list[dict]:
    def _run():
        with _connect() as conn:
            return [{"id": r[0], "cartao_id": r[1], "numero_os": r[2],
                     "valor_pagamento": r[3], "valor_km": r[4],
                     "conferencia_ok": bool(r[5]), "criado_em": r[6]}
                    for r in conn.execute(
                        "SELECT id, cartao_id, numero_os, valor_pagamento, valor_km, "
                        "conferencia_ok, criado_em FROM fechamento_os "
                        "WHERE cartao_id = ? ORDER BY numero_os", (cartao_id,)
                    ).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def atualizar_fechamento_os_conferencia(fos_id: int, conferencia_ok: bool) -> None:
    def _run():
        with _connect() as conn:
            conn.execute(
                "UPDATE fechamento_os SET conferencia_ok = ? WHERE id = ?",
                (int(conferencia_ok), fos_id),
            )
    await asyncio.get_running_loop().run_in_executor(None, _run)


# ── os_historico (periodo) ───────────────────────────────────────────────────

async def listar_os_historico_periodo(periodo_inicio: str, periodo_fim: str,
                                      situacao_id: int | None = None) -> list[dict]:
    """OS do periodo, filtrando opcionalmente por situacao_id."""
    def _run():
        dp_iso = ("substr(data_previsao,7,4)||'-'||"
                  "substr(data_previsao,4,2)||'-'||"
                  "substr(data_previsao,1,2)")
        sql = ("SELECT numero_os, tipo, problema, produto_id, cliente_id, "
               "data_previsao, materiais_json, situacao_id, tecnicos_json "
               f"FROM os_historico WHERE {dp_iso} >= ? AND {dp_iso} <= ?")
        args: list = [periodo_inicio, periodo_fim]
        if situacao_id is not None:
            sql += " AND situacao_id = ?"
            args.append(situacao_id)
        sql += " ORDER BY numero_os"
        with _connect() as conn:
            return [{"numero_os": r[0], "tipo": r[1], "problema": r[2],
                     "produto_id": r[3], "cliente_id": r[4], "data_previsao": r[5],
                     "materiais_json": r[6], "situacao_id": r[7],
                     "tecnicos_json": r[8]}
                    for r in conn.execute(sql, args).fetchall()]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def buscar_conferencia_fechamento(numero_os: int) -> dict | None:
    """Le uma linha da conferencia_fechamento."""
    def _run():
        with _connect() as conn:
            r = conn.execute(
                "SELECT numero_os, harmonit_ok, datascope_ok, datascope_form_state, "
                "weso_ok, detalhe, conferido_em, acao_ok, modelo_ok "
                "FROM conferencia_fechamento WHERE numero_os = ?", (numero_os,)
            ).fetchone()
            if not r:
                return None
            return {"numero_os": r[0], "harmonit_ok": r[1], "datascope_ok": r[2],
                    "datascope_form_state": r[3], "weso_ok": r[4], "detalhe": r[5],
                    "conferido_em": r[6], "acao_ok": r[7], "modelo_ok": r[8]}
    return await asyncio.get_running_loop().run_in_executor(None, _run)



async def listar_emails_painel() -> set[str]:
    """Emails dos usuarios do painel FPSL (segunda camada de exclusao de tecnicos)."""
    def _run():
        with _connect() as conn:
            return {r[0].strip().lower() for r in conn.execute(
                "SELECT email FROM painel_usuarios WHERE email IS NOT NULL AND email != ''"
            ).fetchall()}
    return await asyncio.get_running_loop().run_in_executor(None, _run)
