"""Configuration and Environment Settings."""
import os
from pathlib import Path
from pydantic import BaseModel, Field
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

class Settings(BaseModel):
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = Field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    
    targetqa_base_url: str = Field(default_factory=lambda: os.getenv("TARGETQA_BASE_URL", "https://targetqa.com"))
    targetqa_email: str = Field(default_factory=lambda: os.getenv("TARGETQA_EMAIL", "vinepab463@hopefunder.com"))
    targetqa_password: str = Field(default_factory=lambda: os.getenv("TARGETQA_PASSWORD", "Demo-CZg44aaUF4W2!7"))
    
    concurrency: int = Field(default_factory=lambda: int(os.getenv("CONCURRENCY", "5")))
    max_user_attempts: int = Field(default_factory=lambda: int(os.getenv("MAX_USER_ATTEMPTS", "3")))
    requests_per_minute_limit: int = Field(default_factory=lambda: int(os.getenv("REQUESTS_PER_MINUTE_LIMIT", "12")))
    
    headless: bool = Field(default_factory=lambda: os.getenv("HEADLESS", "true").lower() in ("true", "1", "yes"))
    browser_channel: str = Field(default_factory=lambda: os.getenv("BROWSER_CHANNEL", "chrome"))
    
    reports_dir: Path = ROOT_DIR / "reports"
    auth_state_path: Path = ROOT_DIR / "auth.json"

settings = Settings()
