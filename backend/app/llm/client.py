from __future__ import annotations

import asyncio
import json
import logging
import random
import time
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Any, AsyncIterator, Awaitable, Callable, Generator, Iterator, Optional, TypeVar
from urllib.parse import urlparse

import httpx
from openai import (
    APIConnectionError,
    APITimeoutError,
    AsyncOpenAI,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from ..settings import LLMProfile, settings
from .types import LLMCallRecord, LLMUsage

logger = logging.getLogger(__name__)

# Transient failures worth retrying: rate limit, 5xx, timeout, connection drop.
# Deterministic 4xx (bad request / auth) are NOT retried — retrying just wastes time.
_RETRYABLE_ERRORS = (RateLimitError, InternalServerError, APITimeoutError, APIConnectionError)

T = TypeVar("T")


def _retry_delay(attempt: int) -> float:
    """Exponential backoff with full jitter."""
    base = float(settings.llm_retry_base_delay_s)
    return base * (2 ** attempt) + random.uniform(0.0, base)


def _with_retry(fn: Callable[[], T]) -> T:
    """Call *fn*, retrying transient API errors. Use only for non-streaming requests
    or for establishing a stream (before any token is consumed) — never around an
    in-flight stream iteration, which would duplicate emitted output."""
    attempts = max(0, int(settings.llm_max_retries)) + 1
    last: Exception | None = None
    for i in range(attempts):
        try:
            return fn()
        except _RETRYABLE_ERRORS as e:
            last = e
            if i == attempts - 1:
                break
            delay = _retry_delay(i)
            logger.warning("LLM transient error (%s), retry %d/%d in %.2fs", type(e).__name__, i + 1, attempts - 1, delay)
            time.sleep(delay)
    raise last  # type: ignore[misc]


async def _with_retry_async(fn: Callable[[], Awaitable[T]]) -> T:
    attempts = max(0, int(settings.llm_max_retries)) + 1
    last: Exception | None = None
    for i in range(attempts):
        try:
            return await fn()
        except _RETRYABLE_ERRORS as e:
            last = e
            if i == attempts - 1:
                break
            delay = _retry_delay(i)
            logger.warning("LLM transient error (%s), retry %d/%d in %.2fs", type(e).__name__, i + 1, attempts - 1, delay)
            await asyncio.sleep(delay)
    raise last  # type: ignore[misc]


class LLMConfigError(RuntimeError):
    pass


def _require_llm_config() -> tuple[str, str, str]:
    if not getattr(settings, "llm_base_url", None):
        raise LLMConfigError("LLM_BASE_URL not set")
    if not getattr(settings, "llm_model", None):
        raise LLMConfigError("LLM_MODEL not set")
    if not getattr(settings, "dashscope_api_key", None):
        raise LLMConfigError("DASHSCOPE_API_KEY not set")
    return str(settings.llm_base_url), str(settings.llm_model), str(settings.dashscope_api_key)


def _safe_text(s: str, limit: int = 6000) -> str:
    if len(s) <= limit:
        return s
    return s[:limit] + "\n...(truncated)..."


class LLMClient:
    """
    Phase3: OpenAI SDK client in DashScope compatible mode.
    - streaming chat
    - structured output (json_object)
    - tool calling: parse only (execution handled by a future tool runtime; not used in chat-only mode)
    """

    def __init__(self, *, profile: LLMProfile | None = None) -> None:
        # Prefer explicit profile; fallback to legacy single-model env vars.
        if profile is None:
            base_url, model, api_key = _require_llm_config()
            profile = LLMProfile(
                id="default",
                label="Default",
                base_url=base_url,
                api_key=api_key,
                model=model,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                temperature_structured=settings.llm_temperature_structured,
            )
        self.profile = profile
        self.base_url = profile.base_url
        self.model = profile.model
        # Minimal chat-only mode still relies on LLM. Default SDK timeouts can be too aggressive for
        # some providers/models; set a more forgiving timeout to avoid APITimeoutError.
        api_key = (getattr(profile, "api_key", None) or "").strip()
        if not api_key:
            try:
                host = (urlparse(profile.base_url).hostname or "").strip().lower()
            except Exception:
                host = ""
            if host in ("127.0.0.1", "localhost", "0.0.0.0"):
                api_key = "local-key"
        # read= 约束流式两次 chunk 之间的最长等待；connect/write 单独设短一些。
        _timeout = httpx.Timeout(
            connect=30.0,
            read=float(settings.llm_timeout_s),
            write=60.0,
            pool=60.0,
        )
        self._client = OpenAI(base_url=profile.base_url, api_key=api_key, timeout=_timeout)
        self._async_client = AsyncOpenAI(base_url=profile.base_url, api_key=api_key, timeout=_timeout)

    def chat(
        self,
        *,
        run_id: str,
        audit,
        messages: list[dict[str, Any]],
        temperature: float | None = None,
        tools: Optional[list[dict[str, Any]]] = None,
        parallel_tool_calls: bool = False,
    ) -> dict[str, Any]:
        call_id = f"llm_{uuid.uuid4().hex[:10]}"
        t0 = time.time()
        try:
            req: dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "temperature": self.profile.temperature if temperature is None else temperature,
                "tools": tools,
                "parallel_tool_calls": parallel_tool_calls if tools else None,
            }
            if self.profile.extra_body:
                req["extra_body"] = self.profile.extra_body
            mt = getattr(self.profile, "max_tokens", None)
            if isinstance(mt, int) and mt > 0:
                req["max_tokens"] = mt
            resp = _with_retry(lambda: self._client.chat.completions.create(**req))
            duration_ms = int((time.time() - t0) * 1000)

            msg = resp.choices[0].message
            content = msg.content or ""
            tool_calls = []
            if getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    tool_calls.append(
                        {
                            "id": tc.id,
                            "type": tc.type,
                            "name": getattr(tc.function, "name", None),
                            "arguments": getattr(tc.function, "arguments", None),
                        }
                    )

            usage = None
            if getattr(resp, "usage", None):
                usage = LLMUsage(
                    prompt_tokens=getattr(resp.usage, "prompt_tokens", None),
                    completion_tokens=getattr(resp.usage, "completion_tokens", None),
                    total_tokens=getattr(resp.usage, "total_tokens", None),
                )

            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=self.model,
                base_url=self.base_url,
                mode="chat",
                input_summary={
                    "messages_head": messages[:3], 
                    "messages_count": len(messages), 
                    "tools_count": len(tools or []),
                    "parallel_tool_calls": parallel_tool_calls
                },
                output_summary={"content": _safe_text(content), "tool_calls": tool_calls, "duration_ms": duration_ms},
                usage=usage,
            )
            audit.append_llm_call(rec)
            return {"content": content, "tool_calls": tool_calls, "usage": asdict(usage) if usage else None, "call_id": call_id}
        except Exception as e:
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=self.model,
                base_url=self.base_url,
                mode="chat",
                input_summary={"messages_head": messages[:3], "messages_count": len(messages)},
                output_summary={},
                error_type=type(e).__name__,
                error_message=str(e),
            )
            audit.append_llm_call(rec)
            raise

    def chat_stream(
        self,
        *,
        run_id: str,
        audit,
        messages: list[dict[str, Any]],
        temperature: float | None = None,
        tools: Optional[list[dict[str, Any]]] = None,
        on_event: Optional[Callable[[dict[str, Any]], None]] = None,
        parallel_tool_calls: bool = False,
        check_cancel: Optional[Callable[[], None]] = None,
        on_stream_ready: Optional[Callable[[Any], None]] = None,
    ) -> Generator[str, None, dict[str, Any]]:
        """
        Yields content deltas as strings.
        Returns a dict with full output state (content, tool_calls, usage, thinking, etc).
        Records a single llm_call audit at the end.
        """
        call_id = f"llm_{uuid.uuid4().hex[:10]}"
        t0 = time.time()
        chunks: list[str] = []
        thinking_chunks: list[str] = []
        try:
            model_used = self.model
            base_url_used = self.base_url
            req: dict[str, Any] = {
                "model": model_used,
                "messages": messages,
                "temperature": self.profile.temperature if temperature is None else temperature,
                "tools": tools,
                "parallel_tool_calls": parallel_tool_calls if tools else None,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            if self.profile.extra_body:
                req["extra_body"] = self.profile.extra_body
            mt = getattr(self.profile, "max_tokens", None)
            if isinstance(mt, int) and mt > 0:
                req["max_tokens"] = mt
            # Retry only stream establishment (no token consumed yet); never the iteration.
            stream = _with_retry(lambda: self._client.chat.completions.create(**req))
            if on_stream_ready:
                on_stream_ready(stream)
            if on_event:
                on_event({"kind": "llm_event_started", "call_id": call_id, "model": model_used})

            usage_obj = None
            # Track tool_calls by index for robust streaming
            tool_calls_indexed: dict[int, dict[str, Any]] = {}
            finish_reason = None

            for ev in stream:
                if check_cancel:
                    check_cancel()
                if getattr(ev, "usage", None) is not None:
                    usage_obj = ev.usage
                    continue
                if not ev.choices:
                    continue
                
                choice = ev.choices[0]
                if choice.finish_reason:
                    finish_reason = choice.finish_reason
                
                delta = choice.delta
                
            # 1. Handle Thinking
                reasoning = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                if reasoning:
                    thinking_chunks.append(reasoning)
                    if on_event:
                        on_event({"kind": "llm_thinking_delta", "call_id": call_id, "delta": reasoning})
                
                # 2. Handle Tool Calls
                tool_calls_delta = getattr(delta, "tool_calls", None)
                if tool_calls_delta:
                    for tc_delta in tool_calls_delta:
                        idx = getattr(tc_delta, "index", 0)
                        if idx not in tool_calls_indexed:
                            tool_calls_indexed[idx] = {
                                "id": getattr(tc_delta, "id", None),
                                "name": None,
                                "arguments": "",
                            }
                            if on_event and tool_calls_indexed[idx]["id"]:
                                on_event({"kind": "tool_call_started", "call_id": call_id, "tool_call_id": tool_calls_indexed[idx]["id"]})
                        
                        target = tool_calls_indexed[idx]
                        if not target["id"] and getattr(tc_delta, "id", None):
                            target["id"] = tc_delta.id
                            if on_event:
                                on_event({"kind": "tool_call_started", "call_id": call_id, "tool_call_id": target["id"]})
                                
                        func = getattr(tc_delta, "function", None)
                        if func:
                            if getattr(func, "name", None):
                                target["name"] = func.name
                            if getattr(func, "arguments", None):
                                target["arguments"] += func.arguments
                                if on_event and target["id"]:
                                    on_event({
                                        "kind": "tool_call_args_delta",
                                        "call_id": call_id,
                                        "tool_call_id": target["id"],
                                        "tool_name": target.get("name"),
                                        "delta": func.arguments,
                                    })
                
                # 3. Handle Content
                part = getattr(delta, "content", None)
                if part:
                    chunks.append(part)
                    yield part
            
            # Finalize tool_calls
            final_tool_calls = []
            for idx in sorted(tool_calls_indexed.keys()):
                tc_data = tool_calls_indexed[idx]
                if tc_data["name"]:
                    args_str = tc_data["arguments"]
                    args_parsed = args_str
                    try:
                        args_parsed = json.loads(args_str)
                    except Exception:
                        pass
                    
                    final_tool_calls.append({
                        "id": tc_data["id"] or f"tc_{uuid.uuid4().hex[:8]}",
                        "type": "function",
                        "name": tc_data["name"],
                        "arguments": args_parsed,
                    })
                    
                    if on_event and tc_data["id"]:
                        on_event({
                            "kind": "tool_call_finished",
                            "call_id": call_id,
                            "tool_call_id": tc_data["id"],
                            "tool_name": tc_data["name"],
                            "arguments": args_parsed,
                        })

            duration_ms = int((time.time() - t0) * 1000)
            text = "".join(chunks)
            thinking = "".join(thinking_chunks)


            usage = None
            if usage_obj is not None:
                usage = LLMUsage(
                    prompt_tokens=getattr(usage_obj, "prompt_tokens", None),
                    completion_tokens=getattr(usage_obj, "completion_tokens", None),
                    total_tokens=getattr(usage_obj, "total_tokens", None),
                )
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=model_used,
                base_url=base_url_used,
                mode="chat_stream",
                input_summary={
                    "messages_head": messages[:3], 
                    "messages_count": len(messages), 
                    "tools_count": len(tools or []),
                    "parallel_tool_calls": parallel_tool_calls
                },
                output_summary={
                    "content": _safe_text(text), 
                    "thinking": _safe_text(thinking),
                    "tool_calls": final_tool_calls,
                    "duration_ms": duration_ms
                },
                usage=usage,
            )
            audit.append_llm_call(rec)
            if on_event:
                on_event({"kind": "llm_event_finished", "call_id": call_id, "duration_ms": duration_ms, "usage": asdict(usage) if usage else None})
            
            return {
                "content": text,
                "thinking": thinking,
                "tool_calls": final_tool_calls,
                "usage": asdict(usage) if usage else None,
                "call_id": call_id,
                "finish_reason": finish_reason,
            }
        except Exception as e:
            base_url_used = self.base_url
            model_used = self.model
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=model_used,
                base_url=base_url_used,
                mode="chat_stream",
                input_summary={"messages_head": messages[:3], "messages_count": len(messages), "tools_count": len(tools or [])},
                output_summary={},
                error_type=type(e).__name__,
                error_message=str(e),
            )
            audit.append_llm_call(rec)
            if on_event:
                on_event({"kind": "llm_event_failed", "call_id": call_id, "error_type": type(e).__name__, "error_message": str(e)})
            raise

    async def chat_stream_async(
        self,
        *,
        run_id: str,
        audit,
        messages: list[dict[str, Any]],
        temperature: float | None = None,
        tools: Optional[list[dict[str, Any]]] = None,
        on_event: Optional[Callable[[dict[str, Any]], None]] = None,
        parallel_tool_calls: bool = False,
        check_cancel: Optional[Callable[[], None]] = None,
        on_stream_ready: Optional[Callable[[Any], None]] = None,
        final_response: Optional[dict[str, Any]] = None,
    ) -> AsyncIterator[str]:
        """
        Async streaming chat; yields content text deltas (same strings as chat_stream).
        Final structured response is written to ``final_response`` (if provided) because
        async-for does not expose async-generator return values.
        """
        call_id = f"llm_{uuid.uuid4().hex[:10]}"
        t0 = time.time()
        chunks: list[str] = []
        thinking_chunks: list[str] = []
        _tick = 0
        try:
            model_used = self.model
            base_url_used = self.base_url
            req: dict[str, Any] = {
                "model": model_used,
                "messages": messages,
                "temperature": self.profile.temperature if temperature is None else temperature,
                "tools": tools,
                "parallel_tool_calls": parallel_tool_calls if tools else None,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            if self.profile.extra_body:
                req["extra_body"] = self.profile.extra_body
            mt = getattr(self.profile, "max_tokens", None)
            if isinstance(mt, int) and mt > 0:
                req["max_tokens"] = mt
            # Retry only stream establishment (no token consumed yet); never the iteration.
            stream = await _with_retry_async(lambda: self._async_client.chat.completions.create(**req))
            if on_stream_ready:
                on_stream_ready(stream)
            if on_event:
                on_event({"kind": "llm_event_started", "call_id": call_id, "model": model_used})

            usage_obj = None
            tool_calls_indexed: dict[int, dict[str, Any]] = {}
            finish_reason = None

            async for ev in stream:
                _tick += 1
                if _tick % 8 == 0:
                    await asyncio.sleep(0)
                if check_cancel:
                    check_cancel()
                if getattr(ev, "usage", None) is not None:
                    usage_obj = ev.usage
                    continue
                if not ev.choices:
                    continue

                choice = ev.choices[0]
                if choice.finish_reason:
                    finish_reason = choice.finish_reason

                delta = choice.delta

                reasoning = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                if reasoning:
                    thinking_chunks.append(reasoning)
                    if on_event:
                        on_event({"kind": "llm_thinking_delta", "call_id": call_id, "delta": reasoning})

                tool_calls_delta = getattr(delta, "tool_calls", None)
                if tool_calls_delta:
                    for tc_delta in tool_calls_delta:
                        idx = getattr(tc_delta, "index", 0)
                        if idx not in tool_calls_indexed:
                            tool_calls_indexed[idx] = {
                                "id": getattr(tc_delta, "id", None),
                                "name": None,
                                "arguments": "",
                            }
                            if on_event and tool_calls_indexed[idx]["id"]:
                                on_event({
                                    "kind": "tool_call_started",
                                    "call_id": call_id,
                                    "tool_call_id": tool_calls_indexed[idx]["id"],
                                })

                        target = tool_calls_indexed[idx]
                        if not target["id"] and getattr(tc_delta, "id", None):
                            target["id"] = tc_delta.id
                            if on_event:
                                on_event({
                                    "kind": "tool_call_started",
                                    "call_id": call_id,
                                    "tool_call_id": target["id"],
                                })

                        func = getattr(tc_delta, "function", None)
                        if func:
                            if getattr(func, "name", None):
                                target["name"] = func.name
                            if getattr(func, "arguments", None):
                                target["arguments"] += func.arguments
                                if on_event and target["id"]:
                                    on_event({
                                        "kind": "tool_call_args_delta",
                                        "call_id": call_id,
                                        "tool_call_id": target["id"],
                                        "tool_name": target.get("name"),
                                        "delta": func.arguments,
                                    })

                part = getattr(delta, "content", None)
                if part:
                    chunks.append(part)
                    yield part

            final_tool_calls = []
            for idx in sorted(tool_calls_indexed.keys()):
                tc_data = tool_calls_indexed[idx]
                if tc_data["name"]:
                    args_str = tc_data["arguments"]
                    args_parsed = args_str
                    try:
                        args_parsed = json.loads(args_str)
                    except Exception:
                        pass

                    final_tool_calls.append({
                        "id": tc_data["id"] or f"tc_{uuid.uuid4().hex[:8]}",
                        "type": "function",
                        "name": tc_data["name"],
                        "arguments": args_parsed,
                    })

                    if on_event and tc_data["id"]:
                        on_event({
                            "kind": "tool_call_finished",
                            "call_id": call_id,
                            "tool_call_id": tc_data["id"],
                            "tool_name": tc_data["name"],
                            "arguments": args_parsed,
                        })

            duration_ms = int((time.time() - t0) * 1000)
            text = "".join(chunks)
            thinking = "".join(thinking_chunks)

            usage = None
            if usage_obj is not None:
                usage = LLMUsage(
                    prompt_tokens=getattr(usage_obj, "prompt_tokens", None),
                    completion_tokens=getattr(usage_obj, "completion_tokens", None),
                    total_tokens=getattr(usage_obj, "total_tokens", None),
                )
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=model_used,
                base_url=base_url_used,
                mode="chat_stream",
                input_summary={
                    "messages_head": messages[:3],
                    "messages_count": len(messages),
                    "tools_count": len(tools or []),
                    "parallel_tool_calls": parallel_tool_calls,
                },
                output_summary={
                    "content": _safe_text(text),
                    "thinking": _safe_text(thinking),
                    "tool_calls": final_tool_calls,
                    "duration_ms": duration_ms,
                },
                usage=usage,
            )
            audit.append_llm_call(rec)
            if on_event:
                on_event({"kind": "llm_event_finished", "call_id": call_id, "duration_ms": duration_ms, "usage": asdict(usage) if usage else None})

            out = {
                "content": text,
                "thinking": thinking,
                "tool_calls": final_tool_calls,
                "usage": asdict(usage) if usage else None,
                "call_id": call_id,
                "finish_reason": finish_reason,
            }
            if final_response is not None:
                final_response.clear()
                final_response.update(out)
        except Exception as e:
            base_url_used = self.base_url
            model_used = self.model
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=model_used,
                base_url=base_url_used,
                mode="chat_stream",
                input_summary={"messages_head": messages[:3], "messages_count": len(messages), "tools_count": len(tools or [])},
                output_summary={},
                error_type=type(e).__name__,
                error_message=str(e),
            )
            audit.append_llm_call(rec)
            if on_event:
                on_event({"kind": "llm_event_failed", "call_id": call_id, "error_type": type(e).__name__, "error_message": str(e)})
            raise

    def structured_json(
        self,
        *,
        run_id: str,
        audit,
        messages: list[dict[str, Any]],
        temperature: float | None = None,
    ) -> dict[str, Any]:
        call_id = f"llm_{uuid.uuid4().hex[:10]}"
        t0 = time.time()
        try:
            resp = _with_retry(lambda: self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.profile.temperature_structured if temperature is None else temperature,
                response_format={"type": "json_object"},
            ))
            duration_ms = int((time.time() - t0) * 1000)
            content = resp.choices[0].message.content or "{}"
            obj = json.loads(content)
            usage = None
            if getattr(resp, "usage", None):
                usage = LLMUsage(
                    prompt_tokens=getattr(resp.usage, "prompt_tokens", None),
                    completion_tokens=getattr(resp.usage, "completion_tokens", None),
                    total_tokens=getattr(resp.usage, "total_tokens", None),
                )
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=self.model,
                base_url=self.base_url,
                mode="structured",
                input_summary={"messages_head": messages[:3], "messages_count": len(messages)},
                output_summary={"json_keys": sorted(list(obj.keys()))[:80], "duration_ms": duration_ms},
                usage=usage,
            )
            audit.append_llm_call(rec)
            return {"json": obj, "call_id": call_id, "usage": asdict(usage) if usage else None}
        except Exception as e:
            rec = LLMCallRecord(
                run_id=run_id,
                call_id=call_id,
                ts_iso=datetime.utcnow().isoformat(),
                model=self.model,
                base_url=self.base_url,
                mode="structured",
                input_summary={"messages_head": messages[:3], "messages_count": len(messages)},
                output_summary={},
                error_type=type(e).__name__,
                error_message=str(e),
            )
            audit.append_llm_call(rec)
            raise
