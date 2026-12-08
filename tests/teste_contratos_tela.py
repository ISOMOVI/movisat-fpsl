"""Contrato das telas de Contratos: Gestão, Movimentação e Auditoria.

🔵 REESCRITO EM 08/12/2026 pelo padrão novo dele (proposta 3 do mockup):
*"Nenhuma delas precisam dos comentários mais"*, filtros *"no cabeçalho de
busca... não deve ficar nada solto"*, grid enxuto + "Abrir", ficha em abas, e
*"todos os botões de subir termo direciona para tela de 'Movimentação'"*.

A versão anterior (104 checagens) exigia do HTML as FRASES de explicação
("A conferência não grava nada", "Nasce desligada"...), as colunas e os chips
do grid antigo -- o desenho que ele mandou trocar. Esta mantém as checagens de
FUNÇÃO e as procura onde a coisa passou a morar:

- Gestão (`contratos.html`): grid padrão, ficha em abas Contrato/Auditoria.
- Movimentação (`contratos_movimentacao.html`): o extrato e o modal de subir termo.
- Auditoria (`contratos_auditoria.html`): os achados e a rotina (que morava na Gestão).

🚨 `M13` — o teste LÊ a página. ⚠️ Não vê layout (`M9`): isso continua pedindo
abrir no navegador.

Roda na VPS:  venv/bin/python tests/teste_contratos_tela.py
Só leitura.
"""
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
FRONT = RAIZ / "frontend"
GESTAO = (FRONT / "contratos.html").read_text(encoding="utf-8")
MOV = (FRONT / "contratos_movimentacao.html").read_text(encoding="utf-8")
AUD = (FRONT / "contratos_auditoria.html").read_text(encoding="utf-8")
TELAS = {"gestao": GESTAO, "movimentacao": MOV, "auditoria": AUD}
ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


def definida_e_usada(html, fn):
    """Função órfã deixa o recurso invisível, e `py_compile` não lê JS."""
    return bool(re.search(r"function\s+" + re.escape(fn) + r"\s*\(", html)) and html.count(fn) >= 2


print("\n[1] o esqueleto que toda tela do painel tem")
for nome, html in TELAS.items():
    checar(f"{nome}: barra de status antes do sidebar", True,
           "barra_status.js" in html and html.index("barra_status.js") < html.index("sidebar.js"))
    checar(f"{nome}: o CSS da barra no <head>", True,
           html.index("barra_status.css") < html.index("</head>"))
    checar(f"{nome}: a chave de token do painel", True, "'fpsl_painel_token'" in html)
    checar(f"{nome}: sem token, volta ao login", True, "window.location.href = '/painel'" in html)
    checar(f"{nome}: menu pela permissão da aba", True, "montarSidebar('contratos')" in html)
    checar(f"{nome}: escapa o que vem do servidor", True, "function esc(" in html or "grdEsc" in html)

print("\n[2] o padrão novo: grade, nada solto, nada de explicação")
for nome, html in TELAS.items():
    checar(f"{nome}: carrega a grade padrão", True,
           "/painel/static/grade.js" in html and "/painel/static/grade.css" in html and "criarGrade(" in html)
    checar(f"{nome}: nenhum parágrafo de explicação", 0, html.count('class="sub"'))
    checar(f"{nome}: não promete 'em breve'", False, "em breve" in html.lower())
    for proibido in ("Gerar termo", "Enviar para assinatura", "Cobrar etapa", "Enviar ao financeiro"):
        checar(f"{nome}: sem botão de '{proibido}'", False, proibido in html)
checar("gestão: as colunas que ele pediu", True,
       all(c in GESTAO for c in ("'Nome fantasia'", "'Razão social'", "'CNPJ/CPF'", "'Responsável'")))
# 🚨 Os filtros da tela seguem a MESMA regra do servidor (`contratos_grid._passa`).
checar("gestão: filtro de situação pela regra do servidor", True, "testar: (i, v) => i.estado === v" in GESTAO)
checar("gestão: filtro de aderência pela regra do servidor", True, "testar: (i, v) => i.aderencia === v" in GESTAO)
checar("gestão: sem chips nem filtros soltos", True,
       'id="chips"' not in GESTAO and "pintarChips" not in GESTAO and 'id="filtroEstado"' not in GESTAO)
checar("gestão: a placa que a lista não acha vai ao servidor", True,
       "semResultado" in GESTAO and definida_e_usada(GESTAO, "procurarNoServidor"))
checar("gestão: abre carregando a lista", True, "carregarGrid();\n</script>" in GESTAO)

print("\n[3] gestão: a ficha em abas, com as ações e a auditoria")
for fn in ("carregarGrid", "abrirGaveta", "fecharTudo", "verFicha", "pintarFicha", "mostrarPainel",
           "acao", "pedirSaida", "revisar", "corrigirNome", "exportar", "abrirPdf",
           "achadosDoCliente", "filaDoCliente", "aderenciaDoCliente", "celulaEmUso",
           "carteiraDoCliente", "contratosDaCarteira", "placasDaCarteira", "serieDaCarteira",
           "movimentoDaCarteira", "selo", "abrirModal"):
    checar(f"gestão: {fn} definida E usada", True, definida_e_usada(GESTAO, fn))
checar("gestão: a gaveta da ficha existe", True, 'id="gaveta"' in GESTAO and 'id="ficha"' in GESTAO)
checar("gestão: abas Contrato e Auditoria", True,
       'data-painel="contrato"' in GESTAO and 'data-painel="auditoria"' in GESTAO)
# As abas MOSTRAM/ESCONDEM: as leituras assíncronas escrevem nos painéis depois.
checar("gestão: achados e fila moram na aba Auditoria", True,
       GESTAO.index('data-painel-corpo="auditoria"') < GESTAO.index('<div id="achadosCliente">'))
checar("gestão: ação desabilitada mostra o motivo", True, 'title="${esc(a.motivo || a.label)}"' in GESTAO)
checar("gestão: as 4 situações da placa com rótulo", 4,
       sum(1 for s in ("'ATIVA'", "'EM_AVISO_PREVIO'", "'SUBSTITUIDA'", "'RESCINDIDA'") if s in GESTAO))
checar("gestão: a ficha mostra 'Na WESO' por placa", True, ">Na WESO<" in GESTAO)
checar("gestão: a ficha marca 'falta assinar'", True, "falta assinar" in GESTAO)
checar("gestão: a marca do Harmonit não vira assinatura", True, "Harmonit diz" in GESTAO)
checar("gestão: o PDF só aparece quando existe arquivo", True, "if (t.arquivo)" in GESTAO)
checar("gestão: o erro do PDF chega ao operador", True, "Não foi possível abrir o PDF" in GESTAO)
checar("gestão: a fila diz por que parou", True, "Por que parou" in GESTAO)
checar("gestão: oferece anexar ao termo que existe", True, "Anexar assinado" in GESTAO)

print("\n[4] subir termo: os botões da Gestão levam para a Movimentação")
checar("gestão: abrirModal leva para a Movimentação", True,
       "window.location.href = '/painel/contratos/movimentacao?' + q.toString()" in GESTAO)
checar("gestão: leva o termo a anexar junto", True, "q.set('termo', ctx.termoId)" in GESTAO)
checar("gestão: o modal antigo saiu", True, 'id="modal"' not in GESTAO and "function gravar(" not in GESTAO)
checar("movimentação: abre o modal com o que veio na URL", True,
       "new URLSearchParams(location.search)" in MOV and "abrirModal(ctx);" in MOV)

print("\n[5] movimentação: o extrato e o modal de subir termo")
checar("movimentação: lê o extrato dos lotes", True, "/painel/api/contratos/visao/extrato-operacoes" in MOV)
checar("movimentação: as colunas que ele pediu", True,
       all(c in MOV for c in ("'Tipo de termo'", "'OS criadas'", "'Quem'", "'Dia'", "'Hora'", "'Resultado'")))
checar("movimentação: o assistente mora dentro do modal", True, MOV.index('id="modal"') < MOV.index('id="perfil"'))
for fn in ("abrirModal", "fecharModal", "msgModal", "carregarPerfis", "conferir", "pintar",
           "prepararGravacao", "verDestino", "gravar"):
    checar(f"movimentação: {fn} definida E usada", True, definida_e_usada(MOV, fn))
checar("movimentação: grava com o termo_id quando anexa", True, "fd.append('termo_id'" in MOV)
checar("movimentação: avisa que gravar como novo duplicaria", True, "duplicaria o contrato" in MOV)
checar("movimentação: o botão diz que está trabalhando", True, "Lendo…" in MOV)
checar("movimentação: pede quem sai em vez de adivinhar", True, "falta dizer quem sai" in MOV)
checar("movimentação: veículo sem placa aparece", True, "veiculos_sem_placa" in MOV)
checar("movimentação: a vaga do 'a definir' aparece", True, "Vaga aguardando placa" in MOV)

print("\n[6] auditoria: os achados e a rotina (que morava na Gestão)")
for fn in ("carregarRotina", "mudarRotina", "rodarAgora", "msgAud", "lerAchados", "abrir"):
    checar(f"auditoria: {fn} definida E usada", True, definida_e_usada(AUD, fn))
checar("auditoria: tem o interruptor da rotina", True, 'id="chaveAuditoria"' in AUD)
checar("auditoria: relê o estado depois de mudar", True, "d.ativa ? 'true' : 'false'" in AUD)
checar("auditoria: oferece o 'Rodar agora'", True, "Rodar agora" in AUD)
# ⚠️ Quem não tem `config` toma 403 no interruptor: os controles somem e a tela segue.
checar("auditoria: sem permissão, os controles somem", True,
       "document.getElementById('rotina').style.display = 'none'" in AUD)
# 🚨 A rota entrega no máximo 2.000 achados; a base tem mais. Um pedido por tipo.
checar("auditoria: passa do teto de 2.000 pedindo por tipo", True, "limite=2000&tipo=" in AUD)
checar("auditoria: a rotina saiu da Gestão", True,
       "chaveAuditoria" not in GESTAO and "rodarAgora" not in GESTAO)

print("\n" + "=" * 52)
print(f"{ok} passaram, {len(falhas)} falharam")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
