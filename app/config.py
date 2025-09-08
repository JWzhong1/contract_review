import os
from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # API 配置
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "合同审查系统"
    
    # 路径配置
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    UPLOAD_DIR: Path = BASE_DIR / "data" / "uploads"
    CACHE_DIR: Path = BASE_DIR / "data" / "cache"
    TEMPLATES_DIR: Path = BASE_DIR / "static" / "templates"
    
    # LLM 配置
    DEFAULT_LLM_MODEL: str = os.getenv("DEFAULT_LLM_MODEL", "qwen3:8b-fp16")
    BASE_URL: str = os.getenv("BASE_URL", "http://localhost:11434/v1")
    
    # 安全配置
    API_KEY: str = os.getenv("API_KEY", "YOUR_SECRET_KEY_HERE")
    ALLOWED_HOSTS: list = ["*"]
    
    # 服务配置
    PORT: int = int(os.getenv("PORT", "8000"))
    HOST: str = os.getenv("HOST", "0.0.0.0")
    
    class Config:
        case_sensitive = True


settings = Settings()