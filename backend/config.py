"""Central configuration (environment / .env driven).

Thresholds are configurable prototype demonstration values, NOT medically validated boundaries.
All secrets come from the environment; the app refuses to start in production with the dev secret.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = Path(os.getenv("MAITRI_MODELS_DIR", ROOT / "models"))
REPORTS_DIR = ROOT / "reports"
for _d in (DATA_DIR, REPORTS_DIR, REPORTS_DIR / "evaluation"):
    try:
        _d.mkdir(parents=True, exist_ok=True)
    except OSError:  # read-only filesystem in some containers
        pass

DEV_SECRET = "dev-insecure-secret-change-me-0123456789"


def _f(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Thresholds:
    """EPI alert thresholds. One instance per user (copied from these defaults)."""
    relaxed: float = _f("EPI_RELAXED", 0.70)      # EPI above  -> Relaxed
    moderate: float = _f("EPI_MODERATE", 0.40)    # EPI below  -> Stress mitigation
    critical: float = _f("EPI_CRITICAL", 0.25)    # EPI below  -> critical candidate
    self_assist_persist_s: float = 6.0            # EPI must stay low this long
    critical_persist_s: float = 12.0
    cooldown_s: float = 60.0                      # min gap between same-level alerts
    min_confidence: float = 0.30                  # modality masked below this


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), env_prefix="MAITRI_", extra="ignore")

    env: str = "development"                      # development | production
    secret_key: str = DEV_SECRET
    database_url: str = f"sqlite:///{(DATA_DIR / 'maitri.db').as_posix()}"
    allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    cookie_secure: bool = False                   # set true behind HTTPS
    access_ttl_min: int = 15
    refresh_ttl_days: int = 7
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    login_rate_per_min: int = 10                  # per client IP
    min_password_length: int = 10
    retention_days: int = 90
    admin_email: str = ""                         # optional bootstrap admin (created if no users exist)
    admin_password: str = ""
    admin_name: str = "Administrator"
    max_request_bytes: int = 1_000_000
    max_ws_message_bytes: int = 2_000_000
    trust_proxy: bool = False          # true only behind the bundled Caddy proxy (uses X-Forwarded-For)
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3"
    ground_control_url: str = ""
    window_seconds: float = 8.0
    telemetry_hz: float = 1.0
    audio_sr: int = 16000
    pipeline_idle_minutes: int = 30
    thresholds: Thresholds = Field(default_factory=Thresholds)

    @property
    def is_production(self):
        return self.env.lower() == "production"

    def validate_for_runtime(self):
        """Refuse insecure production configuration."""
        problems = []
        if self.is_production:
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                problems.append("MAITRI_SECRET_KEY must be set to a random string of at least 32 characters")
            if not self.cookie_secure:
                problems.append("MAITRI_COOKIE_SECURE must be true in production (serve over HTTPS)")
        if problems:
            raise RuntimeError("Insecure production configuration: " + "; ".join(problems))


settings = Settings()

EMOTIONS = ["Happy", "Sad", "Angry", "Fear", "Surprise", "Disgust", "Neutral"]

# Research-paper reported results (reference only; NOT results of this prototype)
PAPER_METRICS = [
    {"name": "FER accuracy", "value": "85.6%"},
    {"name": "SER accuracy", "value": "82.3%"},
    {"name": "Multimodal emotion detection accuracy", "value": "88.4%"},
    {"name": "Critical alert true-positive rate", "value": "91%"},
    {"name": "False alert rate", "value": "< 5%"},
    {"name": "HRV estimation deviation", "value": "< 5 BPM"},
    {"name": "Conversational response latency", "value": "1.3 s"},
    {"name": "Inter-modality correlation", "value": "0.73 → 0.91"},
]
