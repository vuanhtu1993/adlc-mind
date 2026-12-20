"""Multi-provider LLM client supporting Hive (OpenAI-compatible) and STU (Anthropic Messages)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import json
import os
from typing import Any, Literal

ProviderName = Literal["hive", "stu"]
SUPPORTED_PROVIDERS: tuple[str, ...] = ("hive", "stu")
_TRUTHY_FLAGS = frozenset({"on", "true", "1", "yes"})


class LLMProviderError(Exception):
    """Raised when an upstream LLM gateway call fails (with secrets redacted)."""


@dataclass(frozen=True)
class LLMConfig:
    """Validated runtime configuration for a single LLM gateway provider."""

    provider: ProviderName
    base_url: str
    model: str
    api_key: str | None = field(default=None, repr=False)
    auth_token: str | None = field(default=None, repr=False)
    thinking_default: bool = False
    timeout_seconds: float = 60.0

    @classmethod
    def from_env(
        cls,
        provider: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> LLMConfig:
        """Build an ``LLMConfig`` from environment variables with strict validation."""
        source = os.environ if env is None else env
        selected = (provider or source.get("LLM_PROVIDER") or "hive").strip().lower()
        if selected not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unsupported LLM_PROVIDER: {selected!r}. Expected one of: {', '.join(SUPPORTED_PROVIDERS)}."
            )

        thinking_raw = (source.get("LLM_THINKING") or "off").strip().lower()
        thinking_default = thinking_raw in _TRUTHY_FLAGS

        timeout_raw = (source.get("LLM_TIMEOUT_SECONDS") or "").strip()
        timeout_seconds = float(timeout_raw) if timeout_raw else 60.0

        if selected == "hive":
            base_url = (source.get("HIVE_BASE_URL") or "").strip()
            api_key = (source.get("HIVE_API_KEY") or "").strip()
            model = (source.get("HIVE_MODEL") or "").strip()
            missing = [
                name
                for name, value in (
                    ("HIVE_BASE_URL", base_url),
                    ("HIVE_API_KEY", api_key),
                    ("HIVE_MODEL", model),
                )
                if not value
            ]
            if missing:
                raise ValueError(f"Missing required environment variable(s) for hive provider: {', '.join(missing)}")
            return cls(
                provider="hive",
                base_url=base_url,
                api_key=api_key,
                auth_token=None,
                model=model,
                thinking_default=thinking_default,
                timeout_seconds=timeout_seconds,
            )

        base_url = (source.get("STU_ANTHROPIC_BASE_URL") or "").strip()
        api_key = (source.get("STU_ANTHROPIC_API_KEY") or "").strip()
        auth_token = (source.get("STU_ANTHROPIC_AUTH_TOKEN") or "").strip()
        model = (source.get("STU_ANTHROPIC_MODEL") or "").strip()
        missing = [
            name
            for name, value in (
                ("STU_ANTHROPIC_BASE_URL", base_url),
                ("STU_ANTHROPIC_MODEL", model),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"Missing required environment variable(s) for stu provider: {', '.join(missing)}")

        # STU gateway may authenticate via either x-api-key or Bearer auth_token (or both),
        # so at least one credential must be configured before making requests.
        if not api_key and not auth_token:
            raise ValueError(
                "Missing required credentials for stu provider: set STU_ANTHROPIC_API_KEY or STU_ANTHROPIC_AUTH_TOKEN"
            )

        return cls(
            provider="stu",
            base_url=base_url,
            api_key=api_key or None,
            auth_token=auth_token or None,
            model=model,
            thinking_default=thinking_default,
            timeout_seconds=timeout_seconds,
        )


@dataclass
class LLMResponse:
    """Normalized completion payload shared across all LLM providers."""

    content: str
    reasoning_content: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    model: str = ""
    provider: str = ""
    usage: dict[str, int] = field(default_factory=dict)


class LLMClient:
    """Unified completion client over Hive (DeepSeek/OpenAI) and STU (Anthropic)."""

    def __init__(self, config: LLMConfig, sdk_client: Any | None = None) -> None:
        if config.provider not in SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported LLM provider: {config.provider!r}")
        self.config = config
        self._sdk_client = sdk_client if sdk_client is not None else self._build_sdk_client(config)

    @classmethod
    def from_env(
        cls,
        provider: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> LLMClient:
        """Convenience constructor loading configuration directly from environment variables."""
        return cls(LLMConfig.from_env(provider=provider, env=env))

    @staticmethod
    def _build_sdk_client(config: LLMConfig) -> Any:
        if config.provider == "hive":
            from openai import OpenAI

            return OpenAI(
                base_url=config.base_url,
                api_key=config.api_key,
                timeout=config.timeout_seconds,
            )

        from anthropic import Anthropic

        anthropic_kwargs: dict[str, Any] = {
            "base_url": config.base_url,
            "timeout": config.timeout_seconds,
        }
        # Newer anthropic SDK versions forbid passing both `api_key` and `auth_token`
        # simultaneously; pass `api_key` as the primary credential and forward `auth_token`
        # via the Authorization header when both are configured for the STU gateway.
        if config.api_key:
            anthropic_kwargs["api_key"] = config.api_key
            if config.auth_token:
                anthropic_kwargs["default_headers"] = {"Authorization": f"Bearer {config.auth_token}"}
        elif config.auth_token:
            anthropic_kwargs["auth_token"] = config.auth_token

        return Anthropic(**anthropic_kwargs)

    def complete(
        self,
        messages: list[dict[str, Any]],
        thinking: bool | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Send a chat completion request and return a provider-normalized ``LLMResponse``."""
        use_thinking = self.config.thinking_default if thinking is None else thinking
        try:
            if self.config.provider == "hive":
                return self._complete_hive(
                    messages=messages,
                    use_thinking=use_thinking,
                    tools=tools,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            return self._complete_stu(
                messages=messages,
                use_thinking=use_thinking,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except LLMProviderError:
            raise
        except Exception as exc:
            # Redact raw secrets before re-raising so upstream SDK error strings
            # (e.g. HTTP headers or auth failure payloads) never leak into logs or tracebacks.
            redacted = self._redact_secrets(str(exc))
            raise LLMProviderError(f"[{self.config.provider}] completion failed: {redacted}") from None

    def _complete_hive(
        self,
        messages: list[dict[str, Any]],
        use_thinking: bool,
        tools: list[dict[str, Any]] | None,
        temperature: float | None,
        max_tokens: int,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools

        # DeepSeek reasoning/thinking endpoints reject or degrade when `temperature` is supplied,
        # so omit `temperature` whenever thinking mode is enabled.
        if not use_thinking and temperature is not None:
            kwargs["temperature"] = temperature

        raw = self._sdk_client.chat.completions.create(**kwargs)
        msg = raw.choices[0].message
        content = getattr(msg, "content", None) or ""
        reasoning_content = getattr(msg, "reasoning_content", None)

        tool_calls: list[dict[str, Any]] = []
        for tc in getattr(msg, "tool_calls", None) or []:
            if isinstance(tc, dict):
                tool_calls.append(tc)
            else:
                fn = getattr(tc, "function", None)
                tool_calls.append(
                    {
                        "id": getattr(tc, "id", ""),
                        "type": getattr(tc, "type", "function"),
                        "function": {
                            "name": getattr(fn, "name", "") if fn is not None else "",
                            "arguments": getattr(fn, "arguments", "") if fn is not None else "",
                        },
                    }
                )

        usage: dict[str, int] = {}
        raw_usage = getattr(raw, "usage", None)
        if raw_usage is not None:
            prompt_tokens = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(getattr(raw_usage, "completion_tokens", 0) or 0)
            raw_total = getattr(raw_usage, "total_tokens", None)
            total_tokens = int(raw_total) if raw_total is not None else prompt_tokens + completion_tokens
            usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            }

        return LLMResponse(
            content=content,
            reasoning_content=reasoning_content,
            tool_calls=tool_calls,
            model=getattr(raw, "model", None) or self.config.model,
            provider="hive",
            usage=usage,
        )

    def _complete_stu(
        self,
        messages: list[dict[str, Any]],
        use_thinking: bool,
        tools: list[dict[str, Any]] | None,
        temperature: float | None,
        max_tokens: int,
    ) -> LLMResponse:
        # Anthropic Messages API forbids `role="system"` inside the `messages` list and instead
        # requires a top-level `system` string parameter.
        system_parts: list[str] = []
        conversation_messages: list[dict[str, Any]] = []
        for msg in messages:
            if msg.get("role") == "system":
                text = msg.get("content")
                if text:
                    system_parts.append(str(text))
            else:
                conversation_messages.append(msg)

        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": conversation_messages,
            "max_tokens": max_tokens,
        }
        if system_parts:
            kwargs["system"] = "\n\n".join(system_parts)
        if tools:
            # Note: OpenAI-format `tools` schema conversion for Anthropic Messages API
            # will be added in Phase 2 when multi-turn tool calling on STU is exercised.
            kwargs["tools"] = tools

        # Extended thinking on Anthropic also disallows custom temperature values.
        if not use_thinking and temperature is not None:
            kwargs["temperature"] = temperature

        raw = self._sdk_client.messages.create(**kwargs)

        text_parts: list[str] = []
        thinking_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        for block in getattr(raw, "content", None) or []:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                text_parts.append(getattr(block, "text", "") or "")
            elif block_type == "thinking":
                thinking_parts.append(getattr(block, "thinking", "") or "")
            elif block_type == "tool_use":
                raw_input = getattr(block, "input", {})
                arguments = raw_input if isinstance(raw_input, str) else json.dumps(raw_input)
                tool_calls.append(
                    {
                        "id": getattr(block, "id", ""),
                        "type": "function",
                        "function": {
                            "name": getattr(block, "name", ""),
                            "arguments": arguments,
                        },
                    }
                )

        usage: dict[str, int] = {}
        raw_usage = getattr(raw, "usage", None)
        if raw_usage is not None:
            prompt_tokens = int(getattr(raw_usage, "input_tokens", 0) or 0)
            completion_tokens = int(getattr(raw_usage, "output_tokens", 0) or 0)
            usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            }

        return LLMResponse(
            content="\n".join(part for part in text_parts if part),
            reasoning_content="\n".join(part for part in thinking_parts if part) or None,
            tool_calls=tool_calls,
            model=getattr(raw, "model", None) or self.config.model,
            provider="stu",
            usage=usage,
        )

    @staticmethod
    def build_assistant_message(response: LLMResponse) -> dict[str, Any]:
        """Serialize an ``LLMResponse`` back into a chat-history assistant message.

        Preserves ``reasoning_content`` because DeepSeek thinking mode requires the prior
        chain-of-thought field to be echoed on multi-turn tool-calling loops.
        """
        message: dict[str, Any] = {
            "role": "assistant",
            "content": response.content,
        }
        if response.reasoning_content is not None:
            message["reasoning_content"] = response.reasoning_content
        if response.tool_calls:
            message["tool_calls"] = response.tool_calls
        return message

    def _redact_secrets(self, text: str) -> str:
        redacted = text
        # Sort by descending length so a shorter secret that is a substring of a longer
        # secret cannot partially redact the longer value and leave fragments exposed.
        secrets = sorted(
            (secret for secret in (self.config.api_key, self.config.auth_token) if secret),
            key=len,
            reverse=True,
        )
        for secret in secrets:
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted
