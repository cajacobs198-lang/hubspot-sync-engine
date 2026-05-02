from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    use_mock_hubspot: bool = True
    hubspot_private_app_token: str = ""
    hubspot_webhook_secret: str = "change-me"
    database_url: str = "sqlite:///./hssync.db"
    log_level: str = "INFO"


def settings() -> Settings:
    return Settings()
