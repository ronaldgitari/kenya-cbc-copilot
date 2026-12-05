"""Central config, loaded from environment variables (via .env in development).

Nothing here hardcodes a secret. In production (on the T20), set these as real
OS environment variables instead of relying on a .env file at all.
"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()  # no-op in production if no .env file is present; reads one in dev


def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise RuntimeError(
            f"Missing required environment variable: {name}. "
            f"Copy .env.example to .env and fill it in, or set {name} directly."
        )
    return val


@dataclass(frozen=True)
class ModelGatewayConfig:
    api_key: str
    model_alias: str
    timeout_seconds: float
    max_retries: int


@dataclass(frozen=True)
class DatabaseConfig:
    dsn: str


@dataclass(frozen=True)
class AppConfig:
    env: str
    gateway: ModelGatewayConfig
    db: DatabaseConfig


def load_config() -> AppConfig:
    return AppConfig(
        env=os.environ.get("APP_ENV", "development"),
        gateway=ModelGatewayConfig(
            api_key=_require("OPENAI_API_KEY"),
            model_alias=os.environ.get("MODEL_ALIAS", "gpt-6-astra"),
            timeout_seconds=float(os.environ.get("MODEL_REQUEST_TIMEOUT_SECONDS", "30")),
            max_retries=int(os.environ.get("MODEL_MAX_RETRIES", "2")),
        ),
        db=DatabaseConfig(dsn=_require("POSTGRES_DSN")),
    )
