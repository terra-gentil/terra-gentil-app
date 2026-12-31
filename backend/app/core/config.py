from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Terra Gentil API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = Field(
        default="development",
        description="Ambiente de execução: development, staging, production",
    )

    DATABASE_URL: str = Field(
        default="",
        description="URL de conexão do Supabase Postgres (preencher quando usar)",
    )

    GEMINI_API_KEY: str = Field(
        default="",
        description="API key do Google Gemini",
    )
    GEMINI_MODEL: str = Field(
        default="gemini-3.8-flash",
        description="Modelo do Gemini a usar (o 2.5 nao esta mais disponivel para projetos novos): gemini-3.8-flash",
    )

    # Diagnostico v2 no Claude. Sem chave ou com liberacao em 0, tudo segue no Gemini.
    ANTHROPIC_API_KEY: str = Field(default="", description="API key da Anthropic (vazio desliga o Claude)")
    CLAUDE_MODEL: str = Field(default="claude-opus-5-5", description="Modelo do Claude no diagnostico v2")
    CLAUDE_ROLLOUT_PERCENT: int = Field(
        default=0, ge=0, le=100,
        description="Porcentagem dos diagnosticos enviados ao Claude, de 0 a 100",
    )
    CLAUDE_DAILY_LIMIT: int = Field(
        default=100, ge=0,
        description="Maximo de diagnosticos no Claude por dia (horario de Brasilia); depois, Gemini",
    )
    CLAUDE_EFFORT: str = Field(
        default="low",
        pattern="^(low|medium|high|xhigh|max)$",
        description="Esforco de raciocinio do Claude (output_config.effort). Fixo para nao invalidar o cache",
    )
    CLAUDE_CACHE_TTL: str = Field(
        default="5m",
        pattern="^(5m|1h)$",
        description="Validade do cache do prompt fixo. 5m grava mais barato; 1h compensa com 2+ consultas por hora",
    )
    EBOOKS_PELO_BACKEND: bool = Field(
        default=True,
        description="True: catalogo fora do prompt e guias escolhidos pelo backend. False volta ao Claude escolher",
    )
    CLAUDE_CONSERTO: bool = Field(
        default=True,
        description="Resposta fora do schema: pede ao Claude so os campos com erro antes de cair no Gemini",
    )
    CLAUDE_TIMEOUT_S: float = Field(
        default=40.0, gt=0,
        description="Limite de tempo da chamada ao Claude, sem nova tentativa",
    )
    CLAUDE_MAX_TOKENS: int = Field(
        default=8000, gt=0,
        description="Teto de tokens de saida (raciocinio mais JSON) do Claude",
    )

    GOOGLE_CLIENT_ID: str = Field(default="", description="Google OAuth client ID")
    GOOGLE_CLIENT_SECRET: str = Field(default="", description="Google OAuth client secret")
    JWT_SECRET: str = Field(default="", description="Segredo para assinar JWTs do fórum")
    BACKEND_URL: str = Field(
        default="http://localhost:8000",
        description="URL pública do backend (usado no redirect OAuth)",
    )
    FORUM_CORS_ORIGIN: str = Field(
        default="https://setlists-pj-ev.pages.dev",
        description="Origem do frontend do fórum (usado no redirect OAuth)",
    )
    SITE_ORIGINS: str = Field(
        default="https://setlists-pj-ev.pages.dev=pj",
        description="Mapeamento origem→site: 'https://a.com=pj,https://b.com=terra-gentil'",
    )
    ADMIN_USER_IDS: str = Field(
        default="",
        description="UUIDs/Google sub dos admins do fórum, separados por vírgula",
    )
    MODERADORES: str = Field(
        default="",
        description="Moderadores por site (app/core/moderacao.py): 'pj:<uuid>,pj:<uuid>'",
    )

    @property
    def admin_user_ids(self) -> set[str]:
        return {x.strip() for x in self.ADMIN_USER_IDS.split(",") if x.strip()}

    def is_admin(self, user_id: str | None) -> bool:
        return bool(user_id and user_id in self.admin_user_ids)

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.ENVIRONMENT == "production" and not self.JWT_SECRET:
            raise ValueError("JWT_SECRET nao pode ser vazio em producao. Configure a variavel de ambiente.")
        return self

    @property
    def site_origin_map(self) -> dict[str, str]:
        result = {}
        for pair in self.SITE_ORIGINS.split(","):
            pair = pair.strip()
            if "=" in pair:
                origin, site = pair.split("=", 1)
                result[origin.strip()] = site.strip()
        return result


settings = Settings()
