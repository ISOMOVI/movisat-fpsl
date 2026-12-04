from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    weso_base_url:       str = "http://apirota.wesotecnologia.com.br"
    weso_api_key:        str
    fpsl_secret_key:     str
    harmonit_base_url:   str = "https://api-hc.harmonit.com.br:8086"
    harmonit_client_id:  str = ""
    harmonit_secret_id:  str = ""

    # DataScope (29/09) — app onde o técnico fecha o checklist de campo.
    # Painel Financeiro / Conferência de Fechamento consome a API de leitura.
    datascope_base_url: str = "https://www.mydatascope.com/api/external"
    datascope_api_key:  str = ""

    # 21/10: a ponte de leitura de OS para o MoviZap (`routers/os_ponte.py`).
    # 🚨 CHAVE PRÓPRIA, não a `fpsl_secret_key` da API WESO: compartilhar a
    # mesma entre dois consumidores faz rotacionar um derrubar o outro.
    # Vazia desliga a ponte -- `verificar_segredo` recusa tudo com 401.
    ponte_fpsl_segredo: str = ""

    # 🆕 03/12: o endereco do MoviZap, para a ponte INVERSA -- o FPSL lendo as
    # pessoas de la (Cadastros > Interno). SO LEITURA, e a chave e a
    # `ponte_fpsl_segredo` acima, a mesma das duas pontes.
    #
    # 🚨 VAZIO = PONTE DESLIGADA, e e o padrao certo: endereco de producao por
    # acidente e pior que tela sem cruzamento.
    #
    # ⚠️ ESTE CAMPO E OBRIGATORIO AQUI, nao opcional: o `Settings` recusa chave
    # desconhecida do `.env` (`extra_forbidden`). Em 03/12 eu pus a linha no
    # `.env` sem declarar o campo e o app NAO SUBIU -- `activating` para
    # sempre, pagina `000`, tres suites vermelhas.
    movizap_base_url: str = ""

    # Painel de geração de OS por contrato — login básico até o Google OAuth
    # entrar em produção (previsto ~20/07). Trocar/desligar quando isso acontecer.
    painel_admin_login: str = "admin"
    painel_admin_senha: str = ""
    painel_jwt_secret:  str = ""

    # Entrada pelo Google (17/08). SO LOGIN -- escopo `openid email profile`,
    # nada de Gmail nem Calendar.
    # 🚨 PROJETO/CLIENTE PROPRIO, nao o do MoviZap: compartilhar o client
    # secret entre dois sistemas significa que rotacionar um derruba o outro,
    # e a tela de consentimento mostraria o nome do outro aplicativo.
    # Sem credencial, `google_auth.configurado()` devolve False e a tela nem
    # mostra o botao -- o painel segue 100% funcional por senha.
    google_client_id:     str = ""
    google_client_secret: str = ""
    google_redirect:      str = "https://fpsl.movisat.com.br/painel/api/auth/google/callback"
    google_dominio:       str = "movisat.com.br"

    class Config:
        env_file = ".env"


settings = Settings()
