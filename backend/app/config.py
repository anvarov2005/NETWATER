import sys
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

if getattr(sys, "frozen", False):
    # PyInstaller standalone executable environment
    EXE_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", EXE_DIR)).resolve()
    BASE_DIR = EXE_DIR
    if (BUNDLE_DIR / "frontend").exists():
        STATIC_DIR = BUNDLE_DIR / "frontend"
    elif (EXE_DIR / "frontend").exists():
        STATIC_DIR = EXE_DIR / "frontend"
    else:
        STATIC_DIR = BUNDLE_DIR / "frontend"
    DEFAULT_DB_FILE = EXE_DIR / "netwater.db"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent.parent
    STATIC_DIR = BASE_DIR / "frontend"
    DEFAULT_DB_FILE = BASE_DIR / "netwater.db"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="NETWATER_",
        extra="ignore"
    )

    APP_NAME: str = "NETWATER - Smart Water SCADA & Network Simulator"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # Database Configuration (SQLite default with PostgreSQL migration compatibility)
    DATABASE_URL: str = f"sqlite:///{DEFAULT_DB_FILE}"

    # Simulation engine parameters
    SIMULATION_TICK_INTERVAL_SEC: float = 1.0
    SIMULATION_AUTO_START: bool = True

    # Optional local MQTT Simulation parameters
    MQTT_ENABLED: bool = False
    MQTT_BROKER_HOST: str = "127.0.0.1"
    MQTT_BROKER_PORT: int = 1883
    MQTT_TOPIC_PREFIX: str = "netwater"
    MQTT_CLIENT_ID: str = "netwater_virtual_scada"

    # Localization
    DEFAULT_LANGUAGE: str = "uz"  # 'uz' (Uzbek Latin) or 'ru' (Russian)

    # Authentication & Security
    SECRET_KEY: str = "netwater-industrial-scada-super-secret-key-2026-auth-rbac"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

settings = Settings()
