"""Tabelas das Regras de Cobrança (E6) e dos Gastos (E7). 2026-12-09.

🔵 Dele, 09/12: *"Hoje, com padrão meu"*. As telas moram no MoviZap
(`COB_2.1` Regras de Cobrança, `FIN_3.1` Gastos) e falam com estas tabelas
pela ponte (`/api/fpsl/cobranca/regras*`, `/api/fpsl/gastos*`).

🚨 MÓDULO PRÓPRIO, no molde de `car_tabelas.py`: duas tabelas novas e
nenhuma alteração nas existentes; o diff no `storage.init_db` são duas linhas.

🚨 `cobranca_regra` GUARDA, NÃO DISPARA. Nenhum laço, cron ou envio lê esta
tabela -- ligar o envio é outra decisão dele (o canal do WhatsApp foi restrito
por disparo em 08/12). As 5 regras-padrão nascem DESLIGADAS.

🚨 `gasto.valor_centavos` É INTEIRO. Dinheiro em TEXT faz o `SUM` do SQLite
ler "77,22" como 77 e perder os centavos sem erro (medido em produção: R$
1.036,08 sumiram numa competência). A conversão "1.234,56" -> 123456 acontece
NO SERVIDOR (`cobranca_gastos.centavos_de`), num lugar só.

⚠️ SEM `CHECK` em `canal`/`acao`/`categoria`: os conjuntos vivem no código
(`CANAIS`, `ACOES`, `CATEGORIAS`) e são travados por teste -- CHECK no SQLite
exigiria recriar a tabela para mudar a lista.

⚠️ NADA SE APAGA: regra "removida" vira `ativa = 0` + `removida_em`; gasto
errado é `anulado_em` + motivo. É o que responde "quem tirou isto, e quando".
"""
import asyncio
import sqlite3
from datetime import datetime, timezone

from .. import storage

TABELAS = ("cobranca_regra", "gasto")

CANAIS = ("whatsapp", "email")
ACOES = ("lembrete", "aviso", "inadimplencia", "bloqueio_sugerido")
CHAVES_DO_MODELO = ("Nome", "Valor", "Vencimento", "Competencia")

CATEGORIAS = (
    "Pessoal",
    "Técnicos e serviços de campo",
    "Equipamentos e rastreadores",
    "Chips e telecom",
    "Software e infraestrutura",
    "Impostos e taxas",
    "Administrativo",
    "Comercial e marketing",
    "Outros",
)
CENTROS_PADRAO = ("Operação", "Administrativo", "Comercial")
FORMAS_DE_PAGAMENTO = ("Boleto", "PIX", "Transferência", "Cartão de crédito",
                       "Débito automático", "Dinheiro")

# As 5 regras-padrão (E6, "padrão meu"), DESLIGADAS. Textos curtos e neutros.
REGRAS_PADRAO = (
    ("Lembrete antes do vencimento", -3, "whatsapp", "lembrete",
     "Olá, {{Nome}}. Lembramos que a mensalidade de {{Competencia}}, no valor de "
     "{{Valor}}, vence em {{Vencimento}}. Se o pagamento já foi feito, "
     "desconsidere esta mensagem."),
    ("Aviso no dia seguinte ao vencimento", 1, "whatsapp", "aviso",
     "Olá, {{Nome}}. Não identificamos o pagamento da mensalidade de "
     "{{Competencia}} ({{Valor}}), vencida em {{Vencimento}}. Se já pagou, "
     "desconsidere; se precisar, enviamos a segunda via."),
    ("Aviso por e-mail com 7 dias", 7, "email", "aviso",
     "Prezado(a) {{Nome}}, a mensalidade de {{Competencia}}, no valor de "
     "{{Valor}} e vencida em {{Vencimento}}, continua em aberto. Pedimos a "
     "gentileza de regularizar ou responder este e-mail para recebermos a "
     "segunda via."),
    ("Inadimplência com 15 dias", 15, "whatsapp", "inadimplencia",
     "Olá, {{Nome}}. A mensalidade de {{Competencia}} ({{Valor}}, vencida em "
     "{{Vencimento}}) segue em aberto há 15 dias. Para evitar restrições no "
     "serviço, regularize o pagamento ou fale conosco."),
    ("Bloqueio sugerido com 30 dias", 30, "email", "bloqueio_sugerido",
     "Prezado(a) {{Nome}}, a mensalidade de {{Competencia}} ({{Valor}}, vencida "
     "em {{Vencimento}}) está em aberto há 30 dias. Sem a regularização, o "
     "serviço poderá ser suspenso. Estamos à disposição para negociar."),
)


def agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def criar(conn) -> None:
    """Cria o que falta e semeia as regras-padrão. Idempotente."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cobranca_regra (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            nome          TEXT    NOT NULL,
            -- relativo ao VENCIMENTO: negativo = antes, positivo = depois
            dias          INTEGER NOT NULL,
            canal         TEXT    NOT NULL,
            acao          TEXT    NOT NULL,
            modelo        TEXT    NOT NULL,
            ativa         INTEGER NOT NULL DEFAULT 0,
            ordem         INTEGER NOT NULL DEFAULT 0,
            criado_em     TEXT    NOT NULL,
            atualizado_em TEXT    NOT NULL,
            por           TEXT,
            removida_em   TEXT,
            removida_por  TEXT
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gasto (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            data            TEXT    NOT NULL,     -- AAAA-MM-DD
            competencia     TEXT    NOT NULL,     -- AAAA-MM
            descricao       TEXT    NOT NULL,
            valor_centavos  INTEGER NOT NULL,     -- 🚨 inteiro, nunca TEXT
            categoria       TEXT    NOT NULL,
            centro_custo    TEXT    NOT NULL,
            fornecedor      TEXT,
            forma_pagamento TEXT,
            observacao      TEXT,
            por             TEXT,
            criado_em       TEXT    NOT NULL,
            atualizado_em   TEXT,
            anulado_em      TEXT,
            anulado_por     TEXT,
            motivo_anulacao TEXT
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_gasto_competencia ON gasto (competencia)")
    # ⚠️ Semeia só com a tabela VAZIA: como nada se apaga, ela nunca volta a
    # zero -- uma regra "removida" por ele não ressuscita no próximo start.
    if conn.execute("SELECT count(*) FROM cobranca_regra").fetchone()[0] == 0:
        t = agora()
        conn.executemany(
            "INSERT INTO cobranca_regra (nome, dias, canal, acao, modelo, ativa, ordem, "
            "criado_em, atualizado_em, por) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, 'padrao')",
            [(n, d, c, a, m, i, t, t) for i, (n, d, c, a, m) in enumerate(REGRAS_PADRAO, 1)])


def migrar(conn) -> None:
    """Alterações posteriores. Vazia hoje; existe para o padrão ficar."""
    return None


def _connect():
    conn = sqlite3.connect(storage.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


async def exec_(fn, *a, **kw):
    """Roda `fn(conn, ...)` fora do laço, com as tabelas garantidas."""
    def _run():
        with _connect() as conn:
            criar(conn)
            migrar(conn)
            r = fn(conn, *a, **kw)
            conn.commit()
            return r
    return await asyncio.get_running_loop().run_in_executor(None, _run)
