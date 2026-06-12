"""Application configuration.

Everything is loaded from environment variables / `backend/.env`.
All engine knobs live here so behavior is inspectable and tunable
without touching engine code.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Sentinel"
    host: str = "127.0.0.1"
    port: int = 8765
    database_path: str = "./sentinel.db"
    device_id: str = "desktop_01"

    # --- OpenRouter (reflective companion ONLY — never core logic) ---
    openrouter_api_key: str = ""
    openrouter_model: str = "anthropic/claude-haiku-4.5"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # --- Sessionization ---
    # A gap of inactivity longer than this starts a new behavioral session.
    session_gap_minutes: int = 30

    # --- Analysis windows ---
    analysis_window_hours: int = 2     # how far back the engine looks per pass
    known_host_days: int = 14          # history horizon for novelty detection

    # --- Intervention budget (anti alert-fatigue) ---
    # Conventional wisdom: a prompt the user has learned to swat away is
    # worse than no prompt. Budgets are deliberately conservative.
    max_interventions_per_day: int = 6
    intervention_base_gap_minutes: int = 20
    intervention_max_gap_minutes: int = 180

    # --- Lapse replay ---
    lapse_chain_minutes: int = 90      # how far back the behavioral chain reaches


settings = Settings()
