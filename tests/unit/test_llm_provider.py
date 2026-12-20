from types import SimpleNamespace

import pytest

from src.services.llm.provider import LLMClient, LLMConfig, LLMProviderError


def test_config_raises_on_missing_hive_or_stu_env():
    with pytest.raises(ValueError, match="HIVE_API_KEY"):
        LLMConfig.from_env("hive", {"HIVE_BASE_URL": "https://hive.example/v1", "HIVE_MODEL": "deepseek-chat"})

    with pytest.raises(ValueError, match="STU_ANTHROPIC_BASE_URL"):
        LLMConfig.from_env("stu", {"STU_ANTHROPIC_API_KEY": "k", "STU_ANTHROPIC_MODEL": "claude-sonnet"})


def test_config_rejects_invalid_provider_and_missing_stu_credentials():
    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        LLMConfig.from_env("unknown-provider", {})

    with pytest.raises(ValueError, match="STU_ANTHROPIC_API_KEY"):
        LLMConfig.from_env(
            "stu",
            {
                "STU_ANTHROPIC_BASE_URL": "https://stu.example",
                "STU_ANTHROPIC_MODEL": "claude-sonnet-4",
            },
        )

    cfg = LLMConfig.from_env(
        None,
        {
            "LLM_PROVIDER": "stu",
            "LLM_THINKING": "on",
            "STU_ANTHROPIC_BASE_URL": "https://stu.example",
            "STU_ANTHROPIC_AUTH_TOKEN": "token-only",
            "STU_ANTHROPIC_MODEL": "claude-sonnet-4",
        },
    )
    assert cfg.provider == "stu"
    assert cfg.thinking_default is True
    assert cfg.api_key is None
    assert cfg.auth_token == "token-only"


def test_hive_thinking_mode_omits_temperature_and_preserves_reasoning():
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            tc = SimpleNamespace(
                id="call_1",
                type="function",
                function=SimpleNamespace(name="search", arguments='{"q":"rag"}'),
            )
            msg = SimpleNamespace(content="", reasoning_content="chain of thought", tool_calls=[tc])
            usage = SimpleNamespace(prompt_tokens=12, completion_tokens=8, total_tokens=20)
            return SimpleNamespace(model="deepseek-reasoner", choices=[SimpleNamespace(message=msg)], usage=usage)

    fake_sdk = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    cfg = LLMConfig(
        provider="hive",
        base_url="https://hive.example/v1",
        api_key="hive-secret",
        model="deepseek-reasoner",
        thinking_default=True,
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    resp = client.complete(
        messages=[{"role": "user", "content": "hi"}],
        thinking=True,
        tools=[{"type": "function", "function": {"name": "search"}}],
        temperature=0.7,
    )
    assert "temperature" not in captured
    assert resp.provider == "hive"
    assert resp.reasoning_content == "chain of thought"
    assert resp.tool_calls[0]["id"] == "call_1"

    assistant_msg = client.build_assistant_message(resp)
    assert assistant_msg["reasoning_content"] == "chain of thought"
    assert assistant_msg["tool_calls"][0]["id"] == "call_1"


def test_stu_anthropic_extracts_system_prompt_and_uses_base_url():
    captured = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            block = SimpleNamespace(type="text", text="hello from claude")
            usage = SimpleNamespace(input_tokens=10, output_tokens=4)
            return SimpleNamespace(model="claude-sonnet-4", content=[block], usage=usage)

    fake_sdk = SimpleNamespace(messages=FakeMessages())
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key="stu-key",
        auth_token="stu-token",
        model="claude-sonnet-4",
        thinking_default=False,
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    resp = client.complete(
        messages=[
            {"role": "system", "content": "You are concise."},
            {"role": "user", "content": "ping"},
        ],
        temperature=0.2,
    )
    assert captured["system"] == "You are concise."
    assert captured["messages"] == [{"role": "user", "content": "ping"}]
    assert captured["temperature"] == 0.2
    assert resp.provider == "stu"
    assert resp.content == "hello from claude"
    assert resp.usage == {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14}


def test_stu_anthropic_parses_thinking_and_tool_use_blocks():
    captured = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            blocks = [
                SimpleNamespace(type="thinking", thinking="step 1 then step 2"),
                SimpleNamespace(type="text", text="Calling search tool."),
                SimpleNamespace(type="tool_use", id="toolu_1", name="search", input={"q": "adlc"}),
            ]
            usage = SimpleNamespace(input_tokens=20, output_tokens=15)
            return SimpleNamespace(model="claude-sonnet-4", content=blocks, usage=usage)

    fake_sdk = SimpleNamespace(messages=FakeMessages())
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key="stu-key",
        model="claude-sonnet-4",
        thinking_default=True,
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    resp = client.complete(messages=[{"role": "user", "content": "find adlc"}], temperature=0.5)

    assert "temperature" not in captured
    assert resp.content == "Calling search tool."
    assert resp.reasoning_content == "step 1 then step 2"
    assert resp.tool_calls == [
        {
            "id": "toolu_1",
            "type": "function",
            "function": {"name": "search", "arguments": '{"q": "adlc"}'},
        }
    ]
    assert resp.usage == {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35}


def test_provider_error_redacts_all_secrets():
    api_key = "secret-api-key-999"
    auth_token = "secret-auth-token-888"

    class FailingMessages:
        def create(self, **kwargs):
            raise RuntimeError(f"401 failed with {api_key} and {auth_token}")

    fake_sdk = SimpleNamespace(messages=FailingMessages())
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key=api_key,
        auth_token=auth_token,
        model="claude-sonnet-4",
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    with pytest.raises(LLMProviderError) as exc_info:
        client.complete(messages=[{"role": "user", "content": "hi"}])
    assert api_key not in str(exc_info.value)
    assert auth_token not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_real_sdk_client_construction_for_hive_and_stu():
    hive_client = LLMClient(
        LLMConfig(
            provider="hive",
            base_url="https://hive.example/v1",
            api_key="hive-key",
            model="deepseek-chat",
        )
    )
    stu_both = LLMClient(
        LLMConfig(
            provider="stu",
            base_url="https://stu.example",
            api_key="stu-key",
            auth_token="stu-token",
            model="claude-sonnet-4",
        )
    )
    stu_token_only = LLMClient(
        LLMConfig(
            provider="stu",
            base_url="https://stu.example",
            auth_token="stu-token",
            model="claude-sonnet-4",
        )
    )
    assert hive_client._sdk_client is not None
    assert stu_both._sdk_client is not None
    assert stu_token_only._sdk_client is not None


def test_llm_config_repr_hides_secrets():
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key="super-secret-api-key",
        auth_token="super-secret-auth-token",
        model="claude-sonnet-4",
    )
    rendered = repr(cfg)
    assert "super-secret-api-key" not in rendered
    assert "super-secret-auth-token" not in rendered
    assert "claude-sonnet-4" in rendered


def test_hive_usage_computes_total_tokens_when_total_is_none():
    class FakeCompletions:
        def create(self, **kwargs):
            msg = SimpleNamespace(content="ok", reasoning_content=None, tool_calls=[])
            usage = SimpleNamespace(prompt_tokens=11, completion_tokens=7, total_tokens=None)
            return SimpleNamespace(model="deepseek-chat", choices=[SimpleNamespace(message=msg)], usage=usage)

    fake_sdk = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    cfg = LLMConfig(
        provider="hive",
        base_url="https://hive.example/v1",
        api_key="hive-secret",
        model="deepseek-chat",
    )
    resp = LLMClient(cfg, sdk_client=fake_sdk).complete(messages=[{"role": "user", "content": "hi"}])
    assert resp.usage == {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}


def test_redaction_orders_longer_secrets_first_to_avoid_partial_leaks():
    short_secret = "abc123"
    long_secret = "prefix-abc123-suffix"

    class FailingMessages:
        def create(self, **kwargs):
            raise RuntimeError(f"auth failed for {long_secret} and {short_secret}")

    fake_sdk = SimpleNamespace(messages=FailingMessages())
    cfg = LLMConfig(
        provider="stu",
        base_url="https://stu.example",
        api_key=short_secret,
        auth_token=long_secret,
        model="claude-sonnet-4",
    )
    client = LLMClient(cfg, sdk_client=fake_sdk)
    with pytest.raises(LLMProviderError) as exc_info:
        client.complete(messages=[{"role": "user", "content": "hi"}])
    message = str(exc_info.value)
    assert long_secret not in message
    assert short_secret not in message
    assert "prefix-" not in message
    assert "-suffix" not in message
