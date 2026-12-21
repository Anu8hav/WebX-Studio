import pytest

from app.config import Settings, get_settings


@pytest.fixture(autouse=True)
def isolate_config_from_dotenv(monkeypatch):
    # Tests control credentials through the environment, never the developer .env.
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
