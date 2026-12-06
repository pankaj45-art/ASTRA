"""Astra Agent — Multi-Provider Hub & Failover Engine.

Supports multiple configurable AI providers simultaneously:
  - Groq (OpenAI-compatible)
  - OpenAI (OpenAI-compatible)
  - Google Gemini (OpenAI-compatible endpoint)
  - Anthropic Claude (native /v1/messages SSE adapter)
  - OpenRouter (OpenAI-compatible)
  - Local Ollama
  - Any custom OpenAI-compatible provider configured by the Owner

Never exposes raw API keys via API responses.
"""
import json
import os
import time
from typing import AsyncIterator, Optional

import httpx

from . import config as cfg_mod
from .provider import CloudProvider, OllamaProvider, get_provider

BUILTIN_PROVIDERS = [
    {
        "id": "groq",
        "name": "Groq Cloud",
        "kind": "openai_compat",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "ASTRA_GROQ_API_KEY",
        "default_model": "llama-3.3-70b-versatile",
        "cost_tier": "free",
        "priority": 10,
    },
    {
        "id": "gemini",
        "name": "Google Gemini",
        "kind": "openai_compat",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key_env": "GEMINI_API_KEY",
        "default_model": "gemini-2.5-flash",
        "cost_tier": "low",
        "priority": 20,
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "kind": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
        "cost_tier": "medium",
        "priority": 30,
    },
    {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "api_key_env": "ANTHROPIC_API_KEY",
        "default_model": "claude-3-5-sonnet-latest",
        "cost_tier": "medium",
        "priority": 35,
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "kind": "openai_compat",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "cost_tier": "free",
        "priority": 25,
    },
]


class AnthropicProvider:
    """Adapter for Anthropic's /v1/messages SSE streaming API."""

    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com/v1"):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(120.0, connect=10.0),
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def check(self) -> dict:
        return {"ok": True, "message": "Anthropic key configured", "installed": []}

    async def chat_stream(
        self,
        model: str,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        extra_options: Optional[dict] = None,
    ) -> AsyncIterator[dict]:
        system_parts = []
        anth_msgs = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content") or ""
            if role == "system":
                system_parts.append(str(content))
            elif role in ("user", "assistant"):
                anth_msgs.append({"role": role, "content": str(content)})
            elif role == "tool":
                anth_msgs.append({"role": "user", "content": f"[Tool Result]\n{content}"})

        if not anth_msgs:
            anth_msgs = [{"role": "user", "content": "Hello"}]

        payload: dict = {
            "model": model,
            "messages": anth_msgs,
            "max_tokens": int(max_tokens or 1500),
            "temperature": float(temperature),
            "stream": True,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if tools:
            payload["tools"] = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"].get("description", ""),
                    "input_schema": t["function"].get("parameters", {"type": "object", "properties": {}}),
                }
                for t in tools
                if t.get("function")
            ]

        try:
            async with self._client.stream("POST", f"{self.base_url}/messages", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode(errors="replace")[:400]
                    yield {"kind": "error", "message": f"Anthropic {resp.status_code}: {body}"}
                    return
                content_parts: list[str] = []
                tool_calls: list[dict] = []
                cur_tool: dict | None = None
                cur_tool_json: list[str] = []

                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        evt = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    etype = evt.get("type")
                    if etype == "content_block_start":
                        blk = evt.get("content_block") or {}
                        if blk.get("type") == "tool_use":
                            cur_tool = {"id": blk.get("id", ""), "name": blk.get("name", "")}
                            cur_tool_json = []
                    elif etype == "content_block_delta":
                        delta = evt.get("delta") or {}
                        if delta.get("type") == "text_delta":
                            txt = delta.get("text") or ""
                            if txt:
                                content_parts.append(txt)
                                yield {"kind": "token", "text": txt}
                        elif delta.get("type") == "input_json_delta" and cur_tool is not None:
                            cur_tool_json.append(delta.get("partial_json") or "")
                    elif etype == "content_block_stop" and cur_tool is not None:
                        raw_args = "".join(cur_tool_json).strip()
                        try:
                            args = json.loads(raw_args) if raw_args else {}
                        except Exception:
                            args = {}
                        tool_calls.append({"name": cur_tool["name"], "args": args})
                        cur_tool = None
                        cur_tool_json = []
                    elif etype == "message_stop":
                        break

                yield {
                    "kind": "end",
                    "content": "".join(content_parts).strip(),
                    "tool_calls": tool_calls or None,
                }
        except Exception as e:
            yield {"kind": "error", "message": f"Anthropic error: {e}"}


class ProviderHub:
    """Manages multiple configured providers with health & failover."""

    def __init__(self, db=None, cfg: dict | None = None):
        self.db = db
        self.cfg = cfg or cfg_mod.load_config()

    def list_effective_providers(self) -> list[dict]:
        """Merge built-in providers, config.json cloud, and DB provider_configs."""
        by_id: dict[str, dict] = {p["id"]: dict(p, enabled=True, has_key=False) for p in BUILTIN_PROVIDERS}

        # Apply config.json cloud settings to groq (or custom)
        cloud = self.cfg.get("cloud") or {}
        if cloud.get("base_url"):
            cid = "groq" if "groq" in cloud["base_url"].lower() else "custom_cloud"
            by_id.setdefault(cid, {
                "id": cid, "name": "Cloud API", "kind": "openai_compat",
                "cost_tier": "medium", "priority": 15,
            })
            by_id[cid].update({
                "base_url": cloud["base_url"],
                "api_key_env": cloud.get("api_key_env", "ASTRA_GROQ_API_KEY"),
                "default_model": cloud.get("chat_model", "llama-3.3-70b-versatile"),
                "enabled": bool(cloud.get("enabled", True)),
            })

        # Override/extend with DB provider_configs
        if self.db is not None:
            for row in self.db.list_provider_configs():
                pid = row["id"]
                by_id[pid] = {
                    "id": pid,
                    "name": row["name"],
                    "kind": row["kind"],
                    "base_url": row["base_url"],
                    "api_key_env": row["api_key_env"],
                    "api_key_enc": row.get("api_key_enc", ""),
                    "default_model": row["default_model"],
                    "enabled": bool(row["enabled"]),
                    "priority": int(row["priority"]),
                    "cost_tier": row["cost_tier"],
                }

        # Resolve key presence without leaking raw keys
        out = []
        for pid, spec in by_id.items():
            raw_key = (spec.get("api_key_enc") or "").strip() or os.environ.get(spec.get("api_key_env") or "", "").strip()
            item = dict(spec)
            item.pop("api_key_enc", None)
            item["has_key"] = bool(raw_key)
            item["ready"] = bool(item.get("enabled", True) and raw_key)
            out.append(item)

        out.sort(key=lambda x: (int(x.get("priority", 50)), x["id"]))
        return out

    def _resolve_key(self, pid: str) -> str:
        if self.db is not None:
            for row in self.db.list_provider_configs():
                if row["id"] == pid and (row.get("api_key_enc") or "").strip():
                    return row["api_key_enc"].strip()
        for p in BUILTIN_PROVIDERS:
            if p["id"] == pid:
                return os.environ.get(p["api_key_env"], "").strip()
        cloud = self.cfg.get("cloud") or {}
        if cloud.get("api_key_env"):
            return os.environ.get(cloud["api_key_env"], "").strip()
        return ""

    def build_client(self, pid: str):
        specs = {p["id"]: p for p in self.list_effective_providers()}
        spec = specs.get(pid)
        if not spec:
            return None, ""
        key = self._resolve_key(pid)
        if not key:
            return None, ""
        if spec["kind"] == "anthropic":
            return AnthropicProvider(key, spec.get("base_url") or "https://api.anthropic.com/v1"), spec.get("default_model", "")
        return CloudProvider(spec.get("base_url") or "https://api.openai.com/v1", key), spec.get("default_model", "")

    async def test_provider(self, pid: str) -> dict:
        if cfg_mod.is_mock():
            return {"ok": True, "provider": pid, "message": "Demo mode — provider check simulated"}
        if pid == "ollama":
            return await OllamaProvider(cfg_mod.get_ollama_url(self.cfg)).check()
        client, model = self.build_client(pid)
        if client is None:
            return {"ok": False, "provider": pid, "message": "API key not configured"}
        t0 = time.time()
        try:
            res = await client.check()
            res["latency_ms"] = int((time.time() - t0) * 1000)
            res["provider"] = pid
            res["default_model"] = model
            return res
        finally:
            await client.close()

    async def chat_stream_failover(
        self,
        preferred_provider: str | None,
        model: str,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> AsyncIterator[dict]:
        """Try preferred provider first, then fail over across ready providers."""
        if cfg_mod.is_mock():
            async for evt in get_provider().chat_stream(model, messages, tools, temperature, max_tokens):
                yield evt
            return

        ready = [p for p in self.list_effective_providers() if p["ready"]]
        if preferred_provider:
            ready.sort(key=lambda p: (0 if p["id"] == preferred_provider else 1, p.get("priority", 50)))

        last_err = None
        for spec in ready:
            client, default_model = self.build_client(spec["id"])
            if client is None:
                continue
            use_model = model if (not preferred_provider or spec["id"] == preferred_provider) and model else default_model
            got_token = False
            try:
                async for evt in client.chat_stream(use_model, messages, tools, temperature, max_tokens):
                    if evt.get("kind") == "token":
                        got_token = True
                        yield evt
                    elif evt.get("kind") == "error":
                        last_err = evt.get("message")
                        if got_token:
                            yield evt
                            return
                        break
                    else:
                        yield evt
                        return
            finally:
                await client.close()

        # Final fallback to existing Hybrid/Ollama provider
        async for evt in get_provider().chat_stream(model, messages, tools, temperature, max_tokens):
            if evt.get("kind") == "error" and last_err:
                yield {"kind": "error", "message": f"{evt['message']} (prior provider error: {last_err})"}
                return
            yield evt
