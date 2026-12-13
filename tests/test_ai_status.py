import requests

from scam_checker.local_ai import AI_MODEL_MISSING, AI_NOT_RUNNING, AI_READY, ai_status
from tests.fakes import FakeResponse


def fake_get(models: list[str]):
    def get(url, timeout):
        return FakeResponse(200, {"models": [{"name": name} for name in models]})

    return get


def test_ready_when_the_model_is_downloaded():
    assert ai_status("qwen3.5:4b", get=fake_get(["qwen3.5:4b"])) == AI_READY


def test_model_missing():
    assert ai_status("qwen3.5:4b", get=fake_get(["llama3:8b"])) == AI_MODEL_MISSING


def test_not_running():
    def get(url, timeout):
        raise requests.ConnectionError

    assert ai_status(get=get) == AI_NOT_RUNNING
