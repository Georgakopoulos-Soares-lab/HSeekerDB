"""
backend/config.py
=================
Application settings loaded from environment / .env file.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    duckdb_path: str = "data/db/hdnadb.duckdb"
    ncbi_api_key: str = ""
    ncbi_email: str = ""

    # API tunables
    default_page_size: int = 1000
    max_page_size: int = 5000
    export_chunk_size: int = 10_000


settings = Settings()
