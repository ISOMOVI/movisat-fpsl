"""A aba Operações, por dentro do FPSL interno. 14/12/2026.

🔵 Dele, 14/12: a guia "Gerar do termo" *"é exatamente o FPSL aba Operações, que
montamos internamente para esse propósito"*. Então este pacote é a Operações
COPIADA do FPSL atual (`~/fpsl_weso/fpsl_weso/painel/`), arquivo por arquivo, sem
reescrever regra -- o que muda é só a BORDA: a OS nasce interna, não no Harmonit.
O FPSL atual não se mexe; o que se copia de lá é lido, nunca alterado.

Copiados sem mudar regra (só o caminho de um import): pdf_extractor.py (e64f4e795398), operacoes_extracao.py (261194066e71), operacoes_conferencia.py (a0d2fc42f53d), operacoes_config.py (41709229b218), placas.py (3b9bf2ddaa72)
🚨 Se o FPSL atual mudar um destes arquivos, a cópia tem de ser refeita: a prova
de que são iguais é `tests/teste_operacoes_identica.py`, que roda os dois lado a lado.
"""
