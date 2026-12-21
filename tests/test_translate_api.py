"""translate_api 模块测试：提示词与注入替身。"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from mcp_deep_researcher import translate_api


class FakeModel:
    def __init__(self, content: str) -> None:
        self.content = content
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return AIMessage(content=self.content)


def test_translate_text_uses_prompt_and_strips(monkeypatch):
    model = FakeModel("  你好  ")
    monkeypatch.setattr(translate_api, "get_translate_model", lambda: model)

    assert translate_api.translate_text("hello", "zh") == "你好"
    assert model.prompts == ["Translate the following text to zh:\n\nhello"]


def test_translate_text_default_target_language(monkeypatch):
    model = FakeModel("ok")
    monkeypatch.setattr(translate_api, "get_translate_model", lambda: model)

    translate_api.translate_text("hello")

    assert model.prompts[0].startswith("Translate the following text to zh:")


def test_get_translate_model_reads_env_lazily(monkeypatch):
    monkeypatch.setenv("Doubao_Seed_16_Flash", "translate-endpoint")
    monkeypatch.setenv("OPENAI_API_KEY", "key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/api/v3")

    model = translate_api.get_translate_model()

    assert model is not None
