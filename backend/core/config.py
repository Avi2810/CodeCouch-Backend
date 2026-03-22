from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    MONGO_URI: str
    DB_NAME: str
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str
    CODE_EXECUTION_URL: str
    ALLOWED_ORIGINS: list[str]

    class Config:
        env_file = ".env"

settings = Settings()