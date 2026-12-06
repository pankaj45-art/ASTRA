"""Astra Agent — LLM providers.

OllamaProvider : the real thing, 100% local, zero API cost.
MockProvider    : demo mode (ASTRA_MOCK=1) so the UI can be previewed
                  on any machine without Ollama installed.
CloudProvider   : any OpenAI-compatible cloud API (Groq, OpenAI, DeepSeek…)
                  with the strict-format normalisation Groq requires.
HybridProvider  : local + cloud, dispatched by model name.
"""
import asyncio
import hashlib
import json
import math
import os
from typing import AsyncIterator, Optional

import httpx


# Preferred cloud models, ordered by free-tier usefulness (tokens/min).
# Used at startup for autofix AND per-request fallback on rate limits.
PREFERRED_CLOUD_MODELS = [
    "llama-3.3-70b-versatile",
    "moonshotai/kimi-k2-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-32b",
    "openai/gpt-oss-120b",   # demoted: harmony 400 / TPM 413 / silent replies
    "groq/compound",
    "llama-3.1-8b-instant",
]


def hash_embed(text: str) -> list[float]:
    """Deterministic hash-based pseudo-embedding (always available).

    Hashes full words AND their 4-letter prefixes so simple word variations
    (opens/opening, ship/shipping) still overlap — a cheap stand-in for real
    semantic embeddings. Used when no real embedding backend (Ollama or a
    cloud embeddings endpoint) is reachable, so memory & knowledge work on
    EVERY setup (including free Hugging Face Spaces)."""
    words = [w for w in text.lower().split() if w]
    vec = [0.0] * 128
    for w in words:
        tokens = {w}
        if len(w) >= 4:
            tokens.add(w[:4])
        for tok in tokens:
            h = int(hashlib.sha256(tok.encode()).hexdigest()[:8], 16)
            vec[h % 128] += 1.0
            vec[(h >> 7) % 128] += 0.5
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


# ---------------------------------------------------------------- Ollama ----
class OllamaProvider:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=10.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def check(self) -> dict:
        """Return {"ok": bool, "message": str, "installed": [model names]}"""
        try:
            r = await self._client.get(f"{self.base_url}/api/tags")
            if r.status_code == 200:
                names = [m["name"] for m in r.json().get("models", [])]
                return {"ok": True, "message": "Ollama is running", "installed": names}
            return {"ok": False, "message": f"Ollama answered with status {r.status_code}", "installed": []}
        except httpx.ConnectError:
            return {"ok": False,
                    "message": "Cannot reach Ollama. Install it from https://ollama.com and start it, "
                               "then run: python scripts/setup_models.py",
                    "installed": []}

    async def chat_stream(self, model: str, messages: list[dict],
                          tools: Optional[list[dict]] = None,
                          temperature: float = 0.7,
                          max_tokens: Optional[int] = None,
                          extra_options: Optional[dict] = None) -> AsyncIterator[dict]:
        options: dict = {"temperature": temperature}
        if max_tokens:
            options["num_predict"] = int(max_tokens)
        if extra_options:
            options.update(extra_options)
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "keep_alive": "24h",   # brain stays hot between questions
            "options": options,
        }
        if tools:
            payload["tools"] = tools

        try:
            async with self._client.stream("POST", f"{self.base_url}/api/chat",
                                           json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode(errors="replace")[:500]
                    yield {"kind": "error", "message": f"Ollama error {resp.status_code}: {body}"}
                    return
                content_parts: list[str] = []
                tool_calls: list[dict] = []
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("error"):
                        yield {"kind": "error", "message": str(chunk["error"])}
                        return
                    msg = chunk.get("message") or {}
                    text = msg.get("content")
                    if isinstance(text, str) and text:
                        content_parts.append(text)
                        yield {"kind": "token", "text": text}
                    if msg.get("tool_calls"):
                        for tc in msg["tool_calls"]:
                            fn = tc.get("function") or {}
                            args = fn.get("arguments") or {}
                            if isinstance(args, str):
                                try:
                                    args = json.loads(args)
                                except Exception:
                                    args = {}
                            tool_calls.append({"name": fn.get("name", ""), "args": args})
                    if chunk.get("done"):
                        yield {"kind": "end",
                               "content": "".join(content_parts).strip(),
                               "tool_calls": tool_calls or None}
                        return
                yield {"kind": "end", "content": "".join(content_parts).strip(),
                       "tool_calls": tool_calls or None}
        except httpx.ConnectError:
            yield {"kind": "error",
                   "message": "Cannot reach Ollama at " + self.base_url +
                              ". Make sure Ollama is running (start it from your Start menu)."}
        except Exception as e:  # noqa: BLE001 — surface anything to the UI
            yield {"kind": "error", "message": f"LLM error: {e}"}

    async def embed(self, text: str, embed_model: str) -> list[float]:
        r = await self._client.post(f"{self.base_url}/api/embed",
                                    json={"model": embed_model, "input": text})
        r.raise_for_status()
        return r.json()["embeddings"][0]

    async def vision_chat(self, model: str, prompt: str,
                          image_b64: str, mime: str = "image/jpeg") -> str:
        """Non-streaming chat with a vision model. Raises on failure.
        Note: Ollama expects RAW base64 (no 'data:image/...;base64,' prefix)."""
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt,
                          "images": [image_b64]}],
            "stream": False,
            "options": {"temperature": 0.2},
        }
        r = await self._client.post(f"{self.base_url}/api/chat", json=payload)
        r.raise_for_status()
        return (r.json().get("message") or {}).get("content", "").strip()


# ------------------------------------------------------------------ Mock ----
class MockProvider:
    """A tiny pretend-brain so the whole app works in demo mode."""

    async def close(self) -> None:
        pass

    async def check(self) -> dict:
        return {"ok": True, "message": "Demo mode (ASTRA_MOCK=1) — Ollama not required",
                "installed": ["demo-model"]}

    async def chat_stream(self, model: str, messages: list[dict],
                          tools: Optional[list[dict]] = None,
                          temperature: float = 0.7,
                          max_tokens: Optional[int] = None,
                          extra_options: Optional[dict] = None) -> AsyncIterator[dict]:
        user_text = ""
        sys_text = ""
        for m in messages:
            if m.get("role") == "system":
                sys_text += (m.get("content") or "") + "\n"
        for m in reversed(messages):
            if m.get("role") == "user":
                user_text = m.get("content", "")
                break

        # ---- autonomous task mode: canned plan / step / report ----
        if "JSON_PLAN" in sys_text:
            plan = json.dumps([
                {"title": "Gather information",
                 "detail": "Use web_search to find current facts and sources."},
                {"title": "Analyze the findings",
                 "detail": "Organize the facts and note key numbers."},
                {"title": "Write the final report",
                 "detail": "Produce a Markdown report with the findings."},
            ])
            for word in plan.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": plan, "tool_calls": None}
            return
        if "STEP_EXEC" in sys_text:
            tool_done = any(m.get("role") == "tool" for m in messages)
            if not tool_done:
                intro = "Let me search the web for information about this step. "
                for word in intro.split(" "):
                    yield {"kind": "token", "text": word + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "web_search",
                                       "args": {"query": user_text.split(":")[-1].strip(),
                                                "max_results": 3}}]}
                return
            summary = ("Step summary: The live web search above returned real results. "
                       "In demo mode these stand in for the research phase; on your PC "
                       "the Llama model writes the real analysis here.")
            for word in summary.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": summary.strip(), "tool_calls": None}
            return
        if "FINAL_REPORT" in sys_text:
            report = ("# Task Report\n\n## Findings\n"
                      "- The agent planned the task into steps and executed them.\n"
                      "- Live web results from the research step are shown above.\n\n"
                      "## Conclusion\nDemo mode completed the pipeline. On your PC, "
                      "the local model writes the real report from its research.")
            for word in report.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": report.strip(), "tool_calls": None}
            return

        lowered = user_text.lower()
        # Only consider tool results produced after the current user message.
        tool_already_used = False
        last_tool = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                break
            if m.get("role") == "tool":
                tool_already_used = True
                last_tool = (m.get("content") or "").split(" result]")[0].lstrip("[")
                break
        if not tool_already_used and (
                lowered.startswith("remember ") or "remember that" in lowered
                or lowered.startswith("my name is") or lowered.startswith("i am ")):
            # Demo mode: really save the memory so the magic is testable here.
            fact = user_text.strip()
            for word in ("Got it — saving that to my memory. ").split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": "Got it — saving that to my memory.",
                   "tool_calls": [{"name": "memory_save", "args": {"fact": fact}}]}
            return
        import re as _re2
        import re
        # ---- v5.4 agent modes (demo) ----
        _agent_names = ("research", "coding", "study", "writing", "career",
                        "business", "data", "document", "travel",
                        "productivity", "design", "general")
        if not tool_already_used and ("what agent am i" in lowered
                                      or "which agent" in lowered):
            intro = ("Here's your current agent. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "agent_mode", "args": {"action": "status"}}]}
            return
        if not tool_already_used and ("list agents" in lowered
                                      or "list agent modes" in lowered):
            intro = ("Here are Astra's agents. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "agent_mode", "args": {"action": "list"}}]}
            return
        if not tool_already_used and ("switch to" in lowered and "agent" in lowered):
            mode = "general"
            for a in _agent_names:
                if a in lowered:
                    mode = a
                    break
            intro = ("Switching agent mode. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "agent_mode",
                                   "args": {"action": "switch", "mode": mode}}]}
            return
        # ---- v5.8 personal profile & settings (demo) ----
        if not tool_already_used and ("my profile" in lowered
                                      or "what's my profile" in lowered
                                      or "my stuff" in lowered):
            intro = ("Here's your personal dashboard. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "my_profile", "args": {}}]}
            return
        if not tool_already_used and ("set my name" in lowered
                                      or "change my name" in lowered
                                      or "call me " in lowered):
            m = _re2.search(r"(?:name to|call me)\s+([A-Za-z][A-Za-z'-]*)",
                            lowered)
            val = m.group(1).title() if m else ""
            intro = ("Saving that to your profile. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "settings",
                                   "args": {"action": "set", "key": "name",
                                            "value": val}}]}
            return
        if not tool_already_used and ("set my home" in lowered
                                      or "set my city" in lowered):
            key = "home" if "home" in lowered else "city"
            m = _re2.search(r"to\s+([A-Za-z][A-Za-z ,'-]*)", lowered)
            val = m.group(1).strip() if m else ""
            intro = ("Saving that to your profile. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "settings",
                                   "args": {"action": "set", "key": key,
                                            "value": val}}]}
            return
        if not tool_already_used and ("my settings" in lowered
                                      or "show my settings" in lowered
                                      or "what are my settings" in lowered):
            intro = ("Here are your personal settings. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "settings",
                                   "args": {"action": "get"}}]}
            return
        # ---- v5.7 IoT & hardware (demo) ----
        if not tool_already_used and ("explain mqtt" in lowered
                                      or "what is mqtt" in lowered
                                      or "explain iot" in lowered
                                      or "what is iot" in lowered):
            topic = "mqtt" if "mqtt" in lowered else "iot"
            intro = ("Here's the IoT lesson. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "iot_tutorial",
                                   "args": {"topic": topic}}]}
            return
        if not tool_already_used and ("arduino code" in lowered
                                      or "esp32 code" in lowered
                                      or "code for esp32" in lowered
                                      or "code for arduino" in lowered
                                      or "raspberry pi code" in lowered
                                      or "pico code" in lowered
                                      or "iot code" in lowered):
            board = "esp32"
            for b, key in (("arduino", "arduino"), ("raspberry_pi",
                                                    "raspberry"),
                           ("pico", "pico")):
                if key in lowered:
                    board = b
                    break
            comp = "led"
            if "sensor" in lowered or "temperature" in lowered or "dht" in lowered:
                comp = "sensor"
            elif "light" in lowered or "relay" in lowered:
                comp = "relay"
            intro = ("Here's the code for your board. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "iot_code",
                                   "args": {"board": board,
                                            "component": comp}}]}
            return
        if not tool_already_used and ("sensor history" in lowered
                                      or "device history" in lowered):
            intro = ("Here are your past sensor readings. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_history", "args": {}}]}
            return
        if not tool_already_used and ("read my sensor" in lowered
                                      or "sensor reading" in lowered
                                      or "read the sensor" in lowered
                                      or "check my sensor" in lowered):
            intro = ("Reading your sensor. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_sensor",
                                   "args": {"name": "sensor"}}]}
            return
        if not tool_already_used and ("turn on my" in lowered
                                      or "turn off my" in lowered
                                      or "switch on my" in lowered
                                      or "switch off my" in lowered
                                      or "turn on the" in lowered
                                      or "turn off the" in lowered):
            cmd = "off" if (" off" in f" {lowered}") else "on"
            m = _re2.search(r"(?:on|off)\s+(?:my|the)\s+([a-z0-9 _\-]+)",
                            lowered)
            dev = m.group(1).strip() if m else "lamp"
            intro = ("Sending that command to your device. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_command",
                                   "args": {"name": dev, "command": cmd}}]}
            return
        if not tool_already_used and ("check my device" in lowered
                                      or "device status" in lowered
                                      or "check the device" in lowered):
            m = _re2.search(r"device\s+(?:called\s+|named\s+)?([a-z0-9 _\-]+)",
                            lowered)
            dev = m.group(1).strip() if m else "lamp"
            intro = ("Checking that device. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_status",
                                   "args": {"name": dev}}]}
            return
        if not tool_already_used and ("remove device" in lowered
                                      or "remove my device" in lowered
                                      or "forget device" in lowered):
            m = _re2.search(r"device\s+(?:called\s+|named\s+)?([a-z0-9 _\-]+)",
                            lowered)
            dev = m.group(1).strip() if m else "lamp"
            intro = ("Removing that device from your list. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_remove",
                                   "args": {"name": dev}}]}
            return
        if not tool_already_used and ("my devices" in lowered
                                      or "list my devices" in lowered):
            intro = ("Here are your registered devices. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_list", "args": {}}]}
            return
        if not tool_already_used and ("add a device" in lowered
                                      or "add device" in lowered
                                      or "register my device" in lowered
                                      or "register a device" in lowered):
            m = _re2.search(r"(?:device\s+)?(?:called\s+|named\s+)([a-z0-9 _\-]+)",
                            lowered)
            dev = m.group(1).strip() if m else "lamp"
            url = (_re2.search(r"(https?://[^\s]+)", lowered).group(1)
                   if _re2.search(r"(https?://[^\s]+)", lowered)
                   else "http://192.168.1.50")
            intro = ("Registering your device. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "device_add",
                                   "args": {"name": dev, "address": url,
                                            "dtype": "other"}}]}
            return
        # ---- v5.20.0 animated video (demo) ----
        if not tool_already_used and (
                "animated video" in lowered or "animation" in lowered
                or "animated" in lowered or "cartoon" in lowered
                or "short film" in lowered or "love story" in lowered
                or ("video" in lowered and (
                    "design" in lowered or "make me" in lowered
                    or "create" in lowered or "generate" in lowered))):
            scenario = user_text.strip(" ?")
            for lead in ("design ", "make me ", "make a ", "create ",
                         "generate "):
                if scenario.lower().startswith(lead):
                    scenario = scenario[len(lead):]
                    break
            dur = 20  # demo renders a shorter clip to stay snappy
            dm = _re2.search(r"(\d{1,3})\s*(?:min(?:ute)?s?)\b", lowered)
            if dm:
                dur = min(20, int(dm.group(1)) * 60)
            intro = ("Rendering your animated video — this takes a "
                     "moment. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_video",
                                   "args": {"scenario": scenario,
                                            "duration": dur}}]}
            return
                # ---- v5.19.0/v5.19.1 place photos (demo) ----
        _ph_how = lowered.startswith(("how ", "what "))
        _show_deny = ("code", "chart", "data", "file", "settings", "report",
                      "list", "my ", "results", "answer", "steps", "history",
                      "profile", "dashboard", "images", "photos")
        if not tool_already_used and not _ph_how and (
                "photo of" in lowered or "picture of" in lowered
                or "pic of" in lowered or "photos of" in lowered
                or "pictures of" in lowered
                or "show me a photo" in lowered
                or "show me a picture" in lowered
                or ("show me" in lowered and ("look" in lowered or "looks" in lowered))
                or ("show me the" in lowered
                    and not any(v in lowered for v in _show_deny))
                or "i want to see" in lowered
                or "let me see" in lowered):
            place = ""
            m = _re2.search(r"(?:photo|picture|pic|photos|pictures)\s+of\s+(.+)", lowered)
            if not m:
                m = _re2.search(r"show me\s+(?:how|what)\s+(.+?)\s+looks?(?:\s+like)?", lowered)
            if not m:
                m = _re2.search(r"(?:i want to see|let me see|show me the|show me)\s+(?:the\s+|a\s+)?(.+)", lowered)
            if m:
                place = (m.group(1) or "").strip(" .,!?")
                place = _re2.sub(r"^(the|a|an)\s+", "", place)
            place = place or "the taj mahal"
            intro = ("Let me get you a real picture of that place. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "place_photo",
                                   "args": {"place": place}}]}
            return
                # ---- v5.18.6/v5.19.0 distance & where-is questions (demo) ----
        if not tool_already_used and "convert" not in lowered and (
                "how far" in lowered or "how much distance" in lowered
                or "distance between" in lowered or "distance from" in lowered
                or "far apart" in lowered or "how many km" in lowered
                or " km " in f" {lowered} " or "kms" in lowered
                or "distance of" in lowered):
            m = _re2.search(
                r"(?:(?:far|distance|km|kms)\s+is\s+|distance\s+(?:between|of)\s+)"
                r"(.+?)\s+(?:located\s+)?(?:from|to)\s+(.+?)(?:\?|\.|$)",
                lowered)
            if not m:
                m = _re2.search(r"\bdistance\s+between\s+(.+?)\s+and\s+(.+?)(?:\?|\.|$)", lowered)
            if not m:
                m = _re2.search(r"\bhow\s+far\s+apart\s+are\s+(.+?)\s+and\s+(.+?)(?:\?|\.|$)", lowered)
            if not m:
                m = _re2.search(r"\b(.+?)\s+(?:from|to)\s+(.+?)\s+(?:far|distance|km|kms)\b", lowered)
            if m:
                origin = m.group(2).strip(" ,.?")
                dest = m.group(1).strip(" ,.?")
            else:
                origin, dest = "perungudi", "phoenix mall"
            intro = ("Let me check the road distance for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "travel_route",
                                   "args": {"origin": origin,
                                            "destination": dest}}]}
            return
        if not tool_already_used and ("where is" in lowered or "where's" in lowered) \
                and not any(w in lowered for w in ("nearest", "nearby",
                                                   "near me", "closest",
                                                   "around here")):
            m = _re2.search(
                r"(?:where is|where's)\s+(?:the\s+)?(.+?)\s*(?:located\s*)?\??$",
                lowered)
            place = m.group(1).strip(" .?!") if m else "the taj mahal"
            intro = ("Let me find that place on the map. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "geocode",
                                   "args": {"place": place}}]}
            return
        # ---- v5.13 design studio: logo & diagram (must win over v4.2) ----# ---- v5.13 design studio: logo & diagram (must win over v4.2) ----
        _how_q = lowered.startswith(("how ", "what ", "why ", "which ",
                                     "explain ", "teach ", "tell me how "))
        if not tool_already_used and not _how_q and ("logo options" in lowered
                                      or "logo ideas" in lowered
                                      or "logo concepts" in lowered):
            m = _re2.search(r"(?:for|of)\s+(.+)", lowered)
            brand = (m.group(1).strip() if m else
                     user_text.strip(" ?"))
            brand = _re2.sub(r"\b(please|for me)\b", "", brand).strip()
            intro = ("Here are the logo concepts — real generated "
                     "images. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_logo",
                                   "args": {"brand": brand,
                                            "variations": 2}}]}
            return
        if not tool_already_used and not _how_q and (("design" in lowered or "make me" in lowered)
                                      and "logo" in lowered):
            m = _re2.search(r"logo\s+(?:for|of)\s+(.+)", lowered)
            brand = m.group(1).strip() if m else user_text.strip(" ?")
            intro = ("Let me design a few logo concepts for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_logo",
                                   "args": {"brand": brand,
                                            "variations": 2}}]}
            return
        if not tool_already_used and not _how_q and (("design a diagram" in lowered)
                                      or "block diagram" in lowered
                                      or "flow diagram" in lowered
                                      or "draw a diagram" in lowered
                                      or "flowchart" in lowered
                                      or "flow chart" in lowered):
            m = _re2.search(r"(?:of|for)\s+(.+)", lowered)
            topic = (m.group(1).strip() if m else
                     user_text.strip(" ?").title())
            blocks = re.split(r"[,\u2192>]", topic)[:6]
            blocks = [b.strip().title() for b in blocks if b.strip()] or \
                     ["Start", "Process", "Result"]
            intro = ("Let me draw that diagram for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_diagram",
                                   "args": {"title": topic.title(),
                                            "blocks": blocks}}]}
            return
        if not tool_already_used and not _how_q and ("make a pdf" in lowered
                                      or "create a pdf" in lowered
                                      or "generate a pdf" in lowered
                                      or "write a pdf" in lowered
                                      or ("pdf" in lowered
                                          and ("about" in lowered
                                               or " on " in f" {lowered} "
                                               or "of" in lowered))):
            m = _re2.search(r"pdf\s*(?:about|on|of|for)?\s*(.+)", lowered)
            topic = (m.group(1).strip() if m else
                     user_text.strip(" ?").title())
            topic = _re2.sub(r"\b(please|for me)\b", "", topic).strip()
            intro = ("Let me make that PDF for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "report_file",
                                   "args": {"title": topic.title()[:60],
                                            "format": "pdf",
                                            "sections": [
                                                {"heading": "Overview",
                                                 "body": topic.title() + " — a "
                                                         "clear, simple "
                                                         "introduction to "
                                                         "the topic and why "
                                                         "it matters."},
                                                {"heading": "Key Points",
                                                 "body": "1. The core idea, "
                                                         "explained simply.\\n"
                                                         "2. The most "
                                                         "important detail "
                                                         "everyone should "
                                                         "know.\\n3. A real "
                                                         "example that makes "
                                                         "it practical."},
                                                {"heading": "Conclusion",
                                                 "body": "A short summary "
                                                         "and the one thing "
                                                         "to remember about "
                                                         + topic + "."}]}}]}
            return
        if not tool_already_used and ("design a project" in lowered
                                      or "design my project" in lowered
                                      or "project pack" in lowered):
            m = _re2.search(r"(?:for|of|:)\s*(.+)", lowered)
            idea = (m.group(1).strip() if m else
                    user_text.strip(" ?").title())
            intro = ("Let me design the whole project for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_project",
                                   "args": {"idea": idea}}]}
            return
        if not tool_already_used and ("design a website" in lowered
                                      or "design me a website" in lowered
                                      or "design a site" in lowered
                                      or ("website" in lowered
                                          and ("make me" in lowered
                                               or "create me" in lowered))):
            m = _re2.search(r"(?:for|of)\s+(.+)", lowered)
            biz = (m.group(1).strip() if m else
                   user_text.strip(" ?").title())
            biz = _re2.sub(r"\b(please|for me)\b", "", biz).strip().title()
            theme = "indigo"
            for t in ("sunset", "forest", "ocean", "royal", "mono"):
                if t in lowered:
                    theme = t
                    break
            intro = ("Let me design that website for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_website",
                                   "args": {"business": biz,
                                            "theme": theme}}]}
            return
        if not tool_already_used and ("design an app" in lowered
                                      or "design a app" in lowered
                                      or "design a prototype" in lowered
                                      or "app prototype" in lowered):
            m = _re2.search(r"(?:for|of)\s+(.+)", lowered)
            name = (m.group(1).strip() if m else
                    user_text.strip(" ?").title())
            name = _re2.sub(r"\b(please|for me)\b", "", name).strip()
            intro = ("Let me design that app for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "design_app",
                                   "args": {"name": name.title()}}]}
            return
        # ---- v5.3 three-tier memory (demo) ----
        if not tool_already_used and ("start a project" in lowered
                                      or "project called" in lowered
                                      or lowered.startswith("new project")):
            name = user_text.strip(" ?")
            for lead in ("start a project called ", "new project called ",
                         "project called "):
                if name.lower().startswith(lead):
                    name = name[len(lead):]
                    break
            intro = ("Project created — I'll keep its memory separate. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "project_create",
                                   "args": {"name": name}}]}
            return
        if not tool_already_used and ("save to project" in lowered):
            fact = user_text.strip(" ?")
            for lead in ("save to project ", "save to project: "):
                if fact.lower().startswith(lead):
                    fact = fact[len(lead):]
                    break
            intro = ("Saved to your active project. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "project_save", "args": {"fact": fact}}]}
            return
        if not tool_already_used and ("my projects" in lowered or "project list" in lowered):
            intro = ("Here are your projects. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "project_list", "args": {}}]}
            return
        if not tool_already_used and ("project status" in lowered
                                      or "what project am i" in lowered):
            intro = ("Here's your project status. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "project_status", "args": {}}]}
            return
        if not tool_already_used and ("what do we know about" in lowered
                                      or "recall everything" in lowered):
            q = user_text.strip(" ?")
            for lead in ("what do we know about ",):
                if q.lower().startswith(lead):
                    q = q[len(lead):]
                    break
            if "recall everything" in lowered:
                q = "all"
            intro = ("Let me check project memory. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "project_recall",
                                   "args": {"query": q, "project": "active"}}]}
            return
        if not tool_already_used and ("summarize this conversation" in lowered
                                      or "what have we discussed" in lowered):
            intro = ("Here's where we are. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "conversation_summary", "args": {}}]}
            return
        if not tool_already_used and ("what did i ask" in lowered
                                      or "what did you say about" in lowered
                                      or "earlier in this" in lowered):
            q = user_text.strip(" ?")
            for lead in ("what did i ask ", "what did you say about "):
                if q.lower().startswith(lead):
                    q = q[len(lead):]
                    break
            intro = ("Let me check this conversation. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "conversation_recall",
                                   "args": {"query": q}}]}
            return
        # ---- v5.2 safety (demo) ----
        if not tool_already_used and ("safety scan" in lowered or "is this a scam" in lowered
                                      or "scan this" in lowered):
            intro = ("Let me scan that. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "safety_scan",
                                   "args": {"text": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("redact" in lowered):
            intro = ("Let me redact the private data. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "privacy_redact",
                                   "args": {"text": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("verify this claim" in lowered
                                      or "verify this news" in lowered
                                      or "is this news true" in lowered):
            claim = user_text.strip(" ?")
            for lead in ("verify this claim ", "verify this claim: ",
                         "verify this news ", "is this news true: ",
                         "is this news true that "):
                if claim.lower().startswith(lead):
                    claim = claim[len(lead):]
                    break
            intro = ("Let me cross-check that claim. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "source_verify", "args": {"claim": claim}}]}
            return
        if not tool_already_used and ("check this file" in lowered
                                      or "is this file safe" in lowered):
            m = _re2.search(r"([a-zA-Z0-9._-]+\.[a-zA-Z0-9]{1,5})", user_text)
            fname = m.group(1) if m else "unknown.exe"
            intro = ("Let me check that filename. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_safety_check",
                                   "args": {"filename": fname}}]}
            return
        if not tool_already_used and ("safety status" in lowered
                                      or "what safety" in lowered):
            intro = ("Here's your safety setup. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "safety_status", "args": {}}]}
            return
        # ---- v5.1 advanced math (demo) ----
        if not tool_already_used and ("differentiate" in lowered or "derivative" in lowered
                                      or lowered.startswith("d/dx") or "integrate" in lowered
                                      or "integral" in lowered):
            op = "integrate" if ("integrate" in lowered or "integral" in lowered) else "differentiate"
            expr = user_text.strip(" ?")
            for lead in ("differentiate ", "derivative of ", "integrate ",
                         "integral of ", "d/dx "):
                if expr.lower().startswith(lead):
                    expr = expr[len(lead):]
                    break
            intro = ("Let me work that out step by step. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "calculus",
                                   "args": {"operation": op, "expression": expr}}]}
            return
        if not tool_already_used and ("determinant" in lowered or "inverse of" in lowered
                                      or "transpose" in lowered or "matrix" in lowered):
            if "inverse of" in lowered:
                op = "inverse"
            elif "transpose" in lowered:
                op = "transpose"
            elif "determinant" in lowered:
                op = "determinant"
            else:
                op = "determinant"
            m = _re2.search(r"\[\[[0-9,\s\]\[]+\]\]", user_text)
            mat = m.group(0) if m else "[[1,2],[3,4]]"
            intro = ("Let me compute that. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "matrix_ops",
                                   "args": {"operation": op, "matrix_a": mat}}]}
            return
        if not tool_already_used and ("dot product" in lowered or "cross product" in lowered
                                      or "magnitude" in lowered or "angle between" in lowered):
            op = ("cross" if "cross" in lowered else "dot" if "dot" in lowered
                  else "angle" if "angle" in lowered else "magnitude")
            nums = _re2.findall(r"\d+", user_text)
            a = ",".join(nums[:3]) if nums else "1,2,3"
            b = ",".join(nums[3:6]) if len(nums) > 3 else "4,5,6"
            intro = ("Let me compute that. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "vector_ops",
                                   "args": {"operation": op, "vector_a": a, "vector_b": b}}]}
            return
        if not tool_already_used and ("solve the system" in lowered
                                      or "simultaneous equations" in lowered
                                      or "linear system" in lowered):
            intro = ("Let me solve that system. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "linear_system",
                                   "args": {"equations": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("probability of" in lowered
                                      or "coin flip" in lowered or "coin flips" in lowered
                                      or "two dice" in lowered or lowered.startswith("c(")
                                      or "combination" in lowered or "permutation" in lowered):
            intro = ("Let me compute that probability. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "probability",
                                   "args": {"question": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("differential equation" in lowered
                                      or "growth rate" in lowered or "half-life" in lowered
                                      or "half life" in lowered or "y'" in user_text
                                      or "dy/dt" in lowered):
            intro = ("Let me solve that ODE. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            m_init = _re2.search(r"y\s*\(0\)\s*=\s*(-?[\d.]+)", lowered)
            init = "y(0)=" + m_init.group(1) if m_init else ""
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "diff_eq",
                                   "args": {"equation": user_text.strip(" ?"),
                                            "initial": init}}]}
            return
        if not tool_already_used and ("shortest path" in lowered
                                      or "graph theory" in lowered
                                      or "connected components" in lowered):
            intro = ("Let me analyze that graph. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "graph_theory",
                                   "args": {"edges": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("x^2" in lowered or "quadratic" in lowered):
            intro = ("Let me solve that quadratic. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "math_solver",
                                   "args": {"problem": user_text.strip(" ?")}}]}
            return
        # ---- v5.0 language learning (demo) ----
        if not tool_already_used and ("hiragana quiz" in lowered or "katakana quiz" in lowered
                                      or "language quiz" in lowered
                                      or "vocabulary quiz" in lowered):
            kind = "katakana" if "katakana" in lowered else "hiragana"
            if "vocabulary" in lowered:
                m = _re2.search(r"quiz in\s+([a-z]+)", lowered)
                lang = m.group(1) if m else "japanese"
                intro = ("Let's quiz! ")
                for w in intro.split(" "):
                    yield {"kind": "token", "text": w + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "language_quiz",
                                       "args": {"language": lang, "kind": "vocabulary"}}]}
                return
            intro = ("Let's quiz! ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "language_quiz",
                                   "args": {"language": "japanese", "kind": kind}}]}
            return
        if not tool_already_used and ("hiragana" in lowered or "katakana" in lowered
                                      or "kanji" in lowered):
            script = "katakana" if "katakana" in lowered else ("kanji" if "kanji" in lowered else "hiragana")
            intro = ("Here's your script lesson. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "script_lesson",
                                   "args": {"language": "japanese", "script": script}}]}
            return
            kind = "katakana" if "katakana" in lowered else "hiragana"
            intro = ("Let's quiz! ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "language_quiz",
                                   "args": {"language": "japanese", "kind": kind}}]}
            return
        if not tool_already_used and ("my answer is" in lowered
                                      or lowered.startswith("answer:")):
            m = _re2.search(r"\b([abcd])\b", lowered)
            intro = ("Let me grade that. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "language_quiz",
                                   "args": {"language": "japanese",
                                            "answer": m.group(1).upper() if m else "?"}}]}
            return
        if not tool_already_used and ("jlpt" in lowered):
            m = _re2.search(r"\bn[1-5]\b", lowered)
            intro = ("Here's your JLPT prep plan. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "jlpt_prep",
                                   "args": {"level": m.group(0) if m else "n5"}}]}
            return
        if not tool_already_used and ("japanese particles" in lowered or "particles" in lowered):
            intro = ("Here's the particle system. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "grammar_lesson",
                                   "args": {"language": "japanese", "topic": "particles"}}]}
            return
        if not tool_already_used and ("learn japanese" in lowered or "teach me japanese" in lowered
                                      or "language course" in lowered
                                      or "learn french" in lowered or "learn german" in lowered
                                      or "learn spanish" in lowered):
            lang = "japanese"
            for l in ("french", "german", "spanish"):
                if l in lowered:
                    lang = l
                    break
            intro = ("Let me plan your language journey. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "language_course",
                                   "args": {"language": lang}}]}
            return
        if not tool_already_used and "vocabulary in" in lowered:
            m = _re2.search(r"in\s+([a-z]+)", lowered)
            lang = m.group(1) if m else "japanese"
            intro = ("Here's your vocabulary lesson. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "vocab_lesson",
                                   "args": {"language": lang}}]}
            return
        if not tool_already_used and ("conversation practice" in lowered):
            m = _re2.search(r"in\s+([a-z]+)", lowered)
            lang = m.group(1) if m else "japanese"
            intro = ("Let's practice conversation. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "conversation_practice",
                                   "args": {"language": lang,
                                            "scenario": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("my language progress" in lowered
                                      or "language progress" in lowered):
            intro = ("Here's your language progress. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "language_report", "args": {}}]}
            return
        if not tool_already_used and ("studied japanese" in lowered
                                      or "studied french" in lowered
                                      or lowered.startswith("i studied ")):
            m = _re2.search(r"(\d+)\s*(?:min|minutes)", lowered)
            lang = "japanese"
            for l in ("french", "german", "spanish", "hindi", "tamil"):
                if l in lowered:
                    lang = l
                    break
            intro = ("Logging your study session. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "language_log",
                                   "args": {"language": lang,
                                            "minutes": int(m.group(1)) if m else 30}}]}
            return
        # ---- v4.9 writing + productivity (demo) ----
        _write_types = ("essay", "email", "blog", "story", "speech", "script",
                        "letter", "article", "message", "documentation",
                        "social media")
        if not tool_already_used and any(
                lowered.startswith(w) or "write a " + w in lowered
                or "write an " + w in lowered for w in ("essay", "email", "blog", "story", "speech", "script", "letter", "article", "message")):
            atype = "email"
            for w in ("essay", "email", "blog", "story", "speech", "script",
                      "letter", "article", "message", "documentation"):
                if w in lowered:
                    atype = {"blog": "blog_post", "letter": "email",
                             "story": "story", "message": "message"}.get(w, w)
                    break
            topic = user_text.strip(" ?")
            for lead in ("write an email about ", "write an email to ",
                         "write a blog post on ", "write a story about ",
                         "write a speech for ", "write an essay on ",
                         "write about "):
                if topic.lower().startswith(lead):
                    topic = topic[len(lead):]
                    break
            intro = ("Let me write that for you. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "write",
                                   "args": {"type": atype, "topic": topic,
                                            "tone": "professional",
                                            "length": "medium"}}]}
            return
        if not tool_already_used and ("add a task" in lowered or "add task" in lowered
                                      or lowered.startswith("todo ") or lowered.startswith("to-do")):
            text = user_text.strip(" ?")
            for lead in ("add a task: ", "add a task ", "add task: ",
                         "add task ", "todo: ", "todo ", "to-do: ", "to-do ",
                         "add to my to-do list ", "add to my todo list "):
                if text.lower().startswith(lead):
                    text = text[len(lead):]
                    break
            priority = "high" if any(w in lowered for w in ("urgent", "important")) else "medium"
            intro = ("Added to your to-do list. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "todo_add",
                                   "args": {"text": text, "priority": priority}}]}
            return
        if not tool_already_used and ("my tasks" in lowered or "task list" in lowered
                                      or lowered in ("todos", "todo list", "to-do list")):
            intro = ("Here's your list. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "todo_list", "args": {}}]}
            return
        if not tool_already_used and ("done task" in lowered or "task done" in lowered):
            m = _re2.search(r"\d+", lowered)
            intro = ("Nice work! ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "todo_done",
                                   "args": {"id": int(m.group(0)) if m else 1}}]}
            return
        if not tool_already_used and ("my goals" in lowered or "goal is to" in lowered
                                      or lowered.startswith("set a goal")):
            if "goal is to" in lowered or lowered.startswith("set a goal"):
                text = user_text.strip(" ?")
                for lead in ("my goal is to ", "set a goal "):
                    if text.lower().startswith(lead):
                        text = text[len(lead):]
                        break
                intro = ("Goal set! ")
                for w in intro.split(" "):
                    yield {"kind": "token", "text": w + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "goal_set", "args": {"goal": text}}]}
                return
            intro = ("Here are your goals. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "goal_track", "args": {}}]}
            return
        if not tool_already_used and ("add habit" in lowered or "track my" in lowered
                                      or "my habits" in lowered):
            if "my habits" in lowered:
                intro = ("Here's your habit report. ")
                for w in intro.split(" "):
                    yield {"kind": "token", "text": w + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "habit_track", "args": {}}]}
                return
            text = user_text.strip(" ?")
            for lead in ("add habit ", "add habit: ", "track my "):
                if text.lower().startswith(lead):
                    text = text[len(lead):]
                    break
            intro = ("Habit tracking started. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "habit_add", "args": {"habit": text}}]}
            return
        if not tool_already_used and ("pomodoro" in lowered or "focus timer" in lowered):
            action = "stop" if "stop" in lowered else ("status" if "status" in lowered else "start")
            m = _re2.search(r"(\d+)\s*min", lowered)
            intro = ("Let's focus. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "pomodoro",
                                   "args": {"action": action,
                                            "minutes": int(m.group(1)) if m else 25}}]}
            return
        if not tool_already_used and ("daily plan" in lowered or "plan my day" in lowered):
            intro = ("Here's your day plan. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "daily_plan",
                                   "args": {"context": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("weekly plan" in lowered or "plan my week" in lowered):
            intro = ("Here's your week plan. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "weekly_plan",
                                   "args": {"context": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("prioritize" in lowered or "prioritise" in lowered):
            tasks_text = user_text.strip(" ?")
            for lead in ("prioritize ", "prioritize: ", "prioritise ",
                         "prioritise: ", "prioritize these tasks ", "prioritize this list "):
                if tasks_text.lower().startswith(lead):
                    tasks_text = tasks_text[len(lead):]
                    break
            intro = ("Let me prioritize that list. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "task_prioritize",
                                   "args": {"tasks": tasks_text}}]}
            return
        # ---- v4.8 career assistant (demo) ----
        if not tool_already_used and ("check my resume" in lowered
                                      or "ats check" in lowered
                                      or _re2.search(r"\bats\b", lowered)):
            intro = ("Let me analyze your resume for ATS compatibility. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "ats_check",
                                   "args": {"resume": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("build my resume" in lowered
                                      or "make my resume" in lowered
                                      or "create a resume" in lowered):
            intro = ("Let me build that resume. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "resume_builder",
                                   "args": {"details": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "cover letter" in lowered:
            intro = ("Let me write that cover letter. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "cover_letter",
                                   "args": {"job": "the role",
                                            "details": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("skill gap" in lowered
                                      or "skills vs" in lowered):
            intro = ("Let me compare your skills against the requirements. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "skill_gap_analysis",
                                   "args": {"skills": "excel, communication",
                                            "requirements": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("mock interview" in lowered
                                      or "interview me" in lowered):
            intro = ("Let's do a mock interview. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "mock_interview",
                                   "args": {"role": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("interview prep" in lowered
                                      or "prepare for interview" in lowered):
            intro = ("Let me prepare you for the interview. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "interview_prep",
                                   "args": {"role": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("job search" in lowered or "find jobs" in lowered
                                      or "job openings" in lowered):
            intro = ("Let me search for openings. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "job_search",
                                   "args": {"role": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("salary of" in lowered or "salary research" in lowered
                                      or lowered.startswith("how much do ")):
            intro = ("Let me research the salary. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "salary_research",
                                   "args": {"role": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "job description" in lowered:
            intro = ("Let me analyze that job description. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "job_description_analysis",
                                   "args": {"jd": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "career roadmap" in lowered:
            intro = ("Let me map your career path. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "career_roadmap",
                                   "args": {"current": "your current situation",
                                            "target": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("linkedin" in lowered):
            intro = ("Let me improve your LinkedIn profile. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "linkedin_improve",
                                   "args": {"details": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "portfolio" in lowered:
            intro = ("Let me plan your portfolio. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "portfolio_builder",
                                   "args": {"field": user_text.strip(" ?")}}]}
            return
        # ---- v4.7 business tools (demo) ----
        if not tool_already_used and ("business idea" in lowered or "side business" in lowered
                                      or "side income" in lowered or "startup ideas" in lowered):
            intro = ("Let me brainstorm that with you. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "business_ideas",
                                   "args": {"context": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "business plan" in lowered:
            topic = user_text.strip(" ?")
            for lead in ("write a business plan for ", "make a business plan for ",
                         "business plan for "):
                if topic.lower().startswith(lead):
                    topic = topic[len(lead):]
                    break
            intro = ("Let me write that business plan. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "business_plan", "args": {"business": topic}}]}
            return
        if not tool_already_used and "swot" in lowered:
            intro = ("Let me analyze that. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "swot_analysis",
                                   "args": {"subject": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "market research" in lowered:
            topic = user_text.strip(" ?")
            for lead in ("market research on ", "market research for ",
                         "research the market for ", "research the "):
                if topic.lower().startswith(lead):
                    topic = topic[len(lead):]
                    break
            intro = ("Let me research that market. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "market_research", "args": {"market": topic}}]}
            return
        if not tool_already_used and ("competitor" in lowered or "competition" in lowered):
            intro = ("Let me analyze the competition. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "competitor_analysis",
                                   "args": {"business": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "marketing plan" in lowered:
            intro = ("Let me build your marketing plan. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "marketing_plan",
                                   "args": {"business": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("social media strategy" in lowered
                                      or "social media plan" in lowered):
            intro = ("Let me build your social strategy. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "social_media_strategy",
                                   "args": {"business": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("financial projection" in lowered
                                      or "project my" in lowered
                                      or "3 year projection" in lowered):
            nums = _re2.findall(r"\d+(?:\.\d+)?", user_text)
            nums = [float(n) for n in nums]
            intro = ("Let me run those projections. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "financial_projection",
                                   "args": {"monthly_revenue": nums[0] if nums else 50000,
                                            "monthly_costs": nums[1] if len(nums) > 1 else 35000,
                                            "growth": nums[2] if len(nums) > 2 else 30}}]}
            return
        if not tool_already_used and ("breakeven" in lowered or "break even" in lowered
                                      or "pricing strategy" in lowered or "pricing analysis" in lowered):
            nums = _re2.findall(r"\d+(?:\.\d+)?", user_text)
            nums = [float(n) for n in nums]
            intro = ("Let me analyze the pricing. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "pricing_analysis",
                                   "args": {"product": user_text.strip(" ?"),
                                            "price": nums[0] if nums else None,
                                            "variable_cost": nums[1] if len(nums) > 1 else None,
                                            "fixed_costs": nums[2] if len(nums) > 2 else None}}]}
            return
        if not tool_already_used and "pitch deck" in lowered:
            intro = ("Let me outline your pitch deck. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "pitch_deck",
                                   "args": {"business": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("startup" in lowered and
                                      ("plan" in lowered or "launch" in lowered)):
            intro = ("Let me plan your startup journey. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "startup_planning",
                                   "args": {"idea": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and "business report" in lowered:
            topic = user_text.strip(" ?")
            for lead in ("business report on ", "write a business report on "):
                if topic.lower().startswith(lead):
                    topic = topic[len(lead):]
                    break
            intro = ("Let me write that business report. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "business_report", "args": {"topic": topic}}]}
            return
        if not tool_already_used and "customer analysis" in lowered:
            intro = ("Let me profile your customers. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "customer_analysis",
                                   "args": {"business": user_text.strip(" ?")}}]}
            return
        # ---- v4.6 data analysis (demo) ----
        if not tool_already_used and ("clean my data" in lowered
                                      or "clean the data" in lowered
                                      or "clean my dataset" in lowered):
            intro = ("Let me clean that dataset. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_clean", "args": {"dataset": "1"}}]}
            return
        if not tool_already_used and ("analyze the data" in lowered
                                      or "analyze my data" in lowered
                                      or "data analysis" in lowered):
            intro = ("Let me analyze your data. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_analyze", "args": {"dataset": "1"}}]}
            return
        if not tool_already_used and ("statistics" in lowered or "stats for" in lowered):
            col = "1"
            m_col = _re2.search(r"(?:for|of)\s+(?:the\s+)?([a-zA-Z][a-zA-Z ]*?)(?:\s|$)", lowered)
            if m_col:
                col = m_col.group(1).strip()
            intro = ("Let me calculate those statistics. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_stats",
                                   "args": {"dataset": "1", "column": col}}]}
            return
        if not tool_already_used and ("trend" in lowered and
                                      ("in my" in lowered or "find trend" in lowered)):
            intro = ("Let me find the trends. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_trends",
                                   "args": {"dataset": "1", "column": "1"}}]}
            return
        if not tool_already_used and ("anomalies" in lowered or "outliers" in lowered):
            intro = ("Let me hunt for anomalies. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_anomalies",
                                   "args": {"dataset": "1", "column": "1"}}]}
            return
        if not tool_already_used and ("data report" in lowered or "report on my data" in lowered):
            intro = ("Let me write your data report. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_report", "args": {"dataset": "1"}}]}
            return
        if not tool_already_used and ("explain these results" in lowered
                                      or "explain the results" in lowered
                                      or "what does this trend mean" in lowered):
            intro = ("Let me explain those results. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_explain",
                                   "args": {"results": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("chart my data" in lowered
                                      or "chart the data" in lowered
                                      or "chart my sales" in lowered
                                      or "chart my expenses" in lowered
                                      or ("chart" in lowered and
                                          ("dataset" in lowered
                                           or "my data" in lowered))):
            intro = ("Let me chart your data. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "data_chart",
                                   "args": {"dataset": "1", "column": "1", "type": "bar"}}]}
            return
        # ---- v4.5 structured reports & charts (demo) ----
        _gen_verbs_45 = ("make", "create", "draw", "generate", "build", "plot",
                         "show me", "give me", "write", "prepare")
        _has_gen45 = any(v in lowered for v in _gen_verbs_45)
        if not tool_already_used and "chart" in lowered and _has_gen45:
            ctype = "bar"
            if "pie" in lowered: ctype = "pie"
            elif "line" in lowered: ctype = "line"
            m_lab = _re2.search(r"labels?:?\s*([a-z0-9, ]+?)(?=\s*values?:?\s*|$)", lowered)
            m_val = _re2.search(r"values?:?\s*([0-9., ]+)", lowered)
            labels, values = [], []
            if m_lab:
                labels = [l.strip() for l in m_lab.group(1).split(",") if l.strip()][:10]
            if m_val:
                values = [v.strip() for v in m_val.group(1).split(",") if v.strip()][:10]
            if not labels or not values:
                pairs = _re2.findall(r"([a-z]+)\s*[:=]\s*(\d+(?:\.\d+)?)", lowered)
                if pairs:
                    labels = [p[0] for p in pairs[:10]]
                    values = [p[1] for p in pairs[:10]]
            if not labels and not values:
                labels = ["A", "B", "C"]
                values = ["10", "25", "15"]
            title = user_text.strip(" ?")
            for lead in ("make a ", "make an ", "create a ", "draw a ",
                         "generate a ", "plot a ", "show me a ", "give me a "):
                if title.lower().startswith(lead):
                    title = title[len(lead):]
                    break
            if " of " in title:
                title = title.split(" of ")[0]
            else:
                title = title[:60]
            intro = ("Let me draw that chart — it will appear in a second. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "chart_create",
                                   "args": {"labels": ",".join(labels),
                                            "values": ",".join(values),
                                            "title": title, "type": ctype}}]}
            return
        if not tool_already_used and "report" in lowered and " on " in lowered and _has_gen45:
            topic = lowered.split(" on ", 1)[1].strip(" ?.!")
            intro = ("Let me research and write that report. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "report_generate",
                                   "args": {"topic": topic}}]}
            return
        if not tool_already_used and "executive summary" in lowered:
            intro = ("Here's the executive summary. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "executive_summary",
                                   "args": {"text": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("give me recommendations" in lowered
                                      or lowered.startswith("recommendations")):
            intro = ("Here are my recommendations. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "recommendations",
                                   "args": {"context": user_text.strip(" ?")}}]}
            return
        # ---- v4.4 research suite (demo) ----
        if not tool_already_used and ("fact check" in lowered or "is it true" in lowered
                                      or lowered.startswith("verify ")):
            claim = user_text.strip(" ?")
            for lead in ("fact check ", "verify ", "is it true that "):
                if claim.lower().startswith(lead):
                    claim = claim[len(lead):]
                    break
            intro = ("Let me check that against the web. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "fact_check", "args": {"claim": claim}}]}
            return
        if not tool_already_used and ("compare prices" in lowered or "price of" in lowered
                                      or "price comparison" in lowered or "cheapest" in lowered):
            intro = ("Let me check prices online. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "price_compare",
                                   "args": {"product": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("product research" in lowered or "buying guide" in lowered
                                      or lowered.startswith("what should i look for")):
            intro = ("Let me research that product. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "product_research",
                                   "args": {"product": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("travel research" in lowered or "best time to visit" in lowered
                                      or lowered.startswith("trip to ")):
            intro = ("Let me research that destination. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "travel_research",
                                   "args": {"destination": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("academic" in lowered or "research paper" in lowered
                                      or "find studies" in lowered or "scholar" in lowered):
            intro = ("Let me find academic sources. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "academic_research",
                                   "args": {"topic": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("current events" in lowered or "what's happening" in lowered
                                      or "what is happening" in lowered or "top stories" in lowered
                                      or "today's news" in lowered):
            topic = ""
            for lead in ("current events about ", "what's happening with ",
                         "news about ", "today's news on "):
                if lowered.startswith(lead):
                    topic = user_text[len(lead):].strip(" ?")
                    break
            intro = ("Here's the latest. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "current_events",
                                   "args": ({"topic": topic} if topic else {})}]}
            return
        if not tool_already_used and ("research" in lowered or "do research" in lowered):
            topic = user_text.strip(" ?")
            for lead in ("research ", "do research on ", "deep research on "):
                if topic.lower().startswith(lead):
                    topic = topic[len(lead):]
                    break
            intro = ("Let me research that for you. ")
            for w in intro.split(" "):
                yield {"kind": "token", "text": w + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "research", "args": {"topic": topic}}]}
            return
        # ---- v4.3 speech tools (demo) ----
        if not tool_already_used and ("pronounce" in lowered or "how do you say" in lowered):
            word = user_text.strip(" ?")
            for lead in ("pronounce ", "how do you say ", "how to pronounce "):
                if word.lower().startswith(lead):
                    word = word[len(lead):]
                    break
            intro = ("Let me help with that. ")
            for w2 in intro.split(" "):
                yield {"kind": "token", "text": w2 + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "pronunciation_help",
                                   "args": {"word": word}}]}
            return
        if not tool_already_used and ("speaking practice" in lowered
                                      or "practice my english" in lowered
                                      or "language practice" in lowered):
            lang = "English"
            for l in ("tamil", "hindi", "french", "spanish", "english"):
                if l in lowered:
                    lang = l.title()
                    break
            intro = ("Let's practice speaking. ")
            for w2 in intro.split(" "):
                yield {"kind": "token", "text": w2 + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "speaking_practice",
                                   "args": {"language": lang}}]}
            return
        if not tool_already_used and ("say it" in lowered or "say this" in lowered
                                      or lowered.startswith("say ") or "read it aloud" in lowered
                                      or "read this aloud" in lowered):
            text = user_text.strip(" ?")
            for lead in ("say it ", "say this ", "say ", "read aloud ", "read it aloud "):
                if text.lower().startswith(lead):
                    text = text[len(lead):]
                    break
            intro = ("Sure — here it is spoken. ")
            for w2 in intro.split(" "):
                yield {"kind": "token", "text": w2 + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "speech_say", "args": {"text": text}}]}
            return
        if not tool_already_used and ("take a note" in lowered or "voice note" in lowered
                                      or "save this as a note" in lowered
                                      or "save this note" in lowered
                                      or lowered.startswith("dictate")):
            text = user_text.strip(" ?")
            for lead in ("take a note ", "take a note: ", "voice note ",
                         "save this as a note ", "save this note ", "dictate "):
                if text.lower().startswith(lead):
                    text = text[len(lead):]
                    break
            intro = ("Saving that note. ")
            for w2 in intro.split(" "):
                yield {"kind": "token", "text": w2 + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "voice_note", "args": {"text": text}}]}
            return
        if not tool_already_used and ("my notes" in lowered or "list my notes" in lowered) \
                and "file" not in lowered:
            intro = ("Here are your notes. ")
            for w2 in intro.split(" "):
                yield {"kind": "token", "text": w2 + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "note_list", "args": {}}]}
            return
        if not tool_already_used and ("meeting notes" in lowered
                                      or "meeting minutes" in lowered
                                      or "summarize the meeting" in lowered):
            intro = ("Let me turn that into minutes. ")
            for w2 in intro.split(" "):
                yield {"kind": "token", "text": w2 + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "meeting_notes",
                                   "args": {"transcript": user_text}}]}
            return
        # ---- v4.2 creative image generation (demo) ----
        _gen_types = ("logo", "poster", "presentation", "flowchart",
                      "infographic", "diagram", "wallpaper", "concept art",
                      "illustration", "educational", "image", "picture",
                      "art", "banner")
        _gen_verbs = ("generate", "make me", "make a", "make an", "create",
                      "draw", "design", "illustrate")
        _has_gen_verb = (any(v in lowered for v in _gen_verbs)
                         or lowered.startswith(("concept art", "illustration of",
                                                "logo for", "poster for",
                                                "wallpaper of", "banner for")))
        _has_gen_type = any(t in lowered for t in _gen_types)
        if not tool_already_used and not _how_q and _has_gen_verb and _has_gen_type:
            _gen_map = [
                (("logo",), "logo_generate"),
                (("poster", "banner"), "poster_create"),
                (("presentation", "slide"), "presentation_graphic"),
                (("flowchart",), "flowchart_generate"),
                (("infographic",), "infographic_generate"),
                (("educational", "teaching"), "educational_diagram"),
                (("diagram",), "diagram_generate"),
                (("wallpaper",), "wallpaper_generate"),
                (("concept art",), "concept_art_generate"),
                (("illustration",), "illustration_generate"),
            ]
            matched = None
            for keys, tname in _gen_map:
                if any(k in lowered for k in keys):
                    matched = tname
                    break
            tname = matched or "image_generate"
            prompt = user_text.strip(" ?")
            for lead in ("generate ", "make me ", "make a ", "make an ",
                         "create ", "draw ", "design ", "illustrate ",
                         "a logo for ", "an image of ", "a poster for ",
                         "a wallpaper of ", "an infographic about ",
                         "a flowchart of ", "a diagram of "):
                if prompt.lower().startswith(lead):
                    prompt = prompt[len(lead):]
                    break
            intro = ("Let me create that for you — the image will appear in "
                     "a few seconds. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": tname, "args": {"prompt": prompt}}]}
            return
        # ---- v4.1 image intelligence (demo) ----
        _img_map = [
            (("ocr", "extract text from", "read the text"), "image_ocr"),
            (("handwrit",), "image_handwriting"),
            (("diagram", "flowchart"), "image_diagram"),
            (("chart", "pie chart", "bar chart"), "image_chart"),
            (("plot", "graph"), "image_graph"),
            (("screenshot",), "image_screenshot"),
            (("solve this question", "solve from the photo"), "image_solve"),
            (("ui screenshot", "review this ui"), "image_ui"),
            (("math diagram", "geometry figure"), "image_math"),
            (("describe this photo", "describe the image", "what's in this",
              "what is in this"), "image_describe"),
        ]
        if not tool_already_used and not (_has_gen_verb and _has_gen_type) \
                and not ("chart" in lowered and _has_gen45) and any(
                k in lowered for keys, _ in _img_map for k in keys):
            for keys, tname in _img_map:
                if any(k in lowered for k in keys):
                    intro = ("Let me look at that image. ")
                    for word in intro.split(" "):
                        yield {"kind": "token", "text": word + " "}
                    yield {"kind": "end", "content": intro.strip(),
                           "tool_calls": [{"name": tname, "args": {}}]}
                    return
        # ---- v4.0 document intelligence (demo) ----
        if not tool_already_used and ("my documents" in lowered or "what documents" in lowered
                                      or "uploaded" in lowered):
            intro = ("Here's what you've uploaded. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "document_list", "args": {}}]}
            return
        if not tool_already_used and ("summarize my" in lowered or "summarize the" in lowered
                                      or ("summarize" in lowered and ("document" in lowered or "pdf" in lowered
                                                                       or "file" in lowered or "docx" in lowered))):
            intro = ("Let me read that document. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "document_summarize", "args": {"doc": "1"}}]}
            return
        if not tool_already_used and ("tables in my" in lowered or "analyze the table" in lowered
                                      or "analyze my" in lowered or "excel" in lowered
                                      or "csv" in lowered):
            # prefer the spreadsheet-y document name if the user mentioned one
            doc_ref = "1"
            for kw in ("excel", "xlsx", "csv", "spreadsheet", "sheet"):
                if kw in lowered:
                    doc_ref = "xlsx" if kw in ("excel", "xlsx", "spreadsheet", "sheet") else "csv"
                    break
            intro = ("Let me analyze those tables. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "document_tables", "args": {"doc": doc_ref}}]}
            return
        if not tool_already_used and ("compare my" in lowered and "document" in lowered):
            intro = ("Let me compare those documents. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "document_compare",
                                   "args": {"doc1": "1", "doc2": "2"}}]}
            return
        if not tool_already_used and ("convert my" in lowered and ("document" in lowered or "file" in lowered)):
            fmt = "csv" if ("csv" in lowered) else ("md" if "markdown" in lowered else "txt")
            intro = ("Converting it now. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "document_convert",
                                   "args": {"doc": "1", "format": fmt}}]}
            return
        if not tool_already_used and ("flashcards from my" in lowered or "quiz from my" in lowered):
            tname = "document_flashcards" if "flashcard" in lowered else "document_quiz"
            intro = ("Building that from your document. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": tname, "args": {"doc": "1"}}]}
            return
        # ---- v3.9 coding assistant (demo) ----
        _code_block_re = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)
        if not tool_already_used and ("debug" in lowered or "fix my code" in lowered
                                      or "fix this code" in lowered
                                      or _re2.search(r"\bbug\b", lowered)):
            m = _code_block_re.search(user_text)
            code = m.group(1).strip() if m else user_text
            tool = "code_fix" if "fix" in lowered else "code_debug"
            intro = ("Let me run and inspect that code. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": tool, "args": {"code": code}}]}
            return
        if not tool_already_used and ("explain this code" in lowered
                                      or "what does this code do" in lowered):
            m = _code_block_re.search(user_text)
            code = m.group(1).strip() if m else user_text
            intro = ("Let me read that code. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "code_explain", "args": {"code": code}}]}
            return
        if not tool_already_used and ("generate code" in lowered
                                      or "write a python script" in lowered
                                      or "write code" in lowered):
            intro = ("Let me write that code. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "code_generate",
                                   "args": {"description": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("regex" in lowered):
            intro = ("Let me build that pattern. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "regex_gen",
                                   "args": {"description": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and (_re2.search(r"\bgit\b", lowered)
                                      or "github" in lowered):
            intro = ("Let me help with git. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "git_help",
                                   "args": {"question": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("sql" in lowered):
            intro = ("Let me help with SQL. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "sql_help",
                                   "args": {"question": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("error" in lowered and
                                      ("what does" in lowered or "explain" in lowered
                                       or "traceback" in lowered or "error:" in lowered)):
            intro = ("Let me explain that error. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "code_error_explain",
                                   "args": {"error": user_text.strip(" ?")}}]}
            return
        # ---- v3.8 study assistant (demo) ----
        if not tool_already_used and ("quiz" in lowered and "answer" not in lowered):
            topic = "maths"
            for kw in ("about", "on "):
                if kw in lowered:
                    topic = lowered.split(kw, 1)[1].strip(" ?.!,;")
                    break
            topic = _re2.sub(r",?\s*\d+\s*questions?", "", topic).strip()
            n = int((_re2.findall(r"\b(\d{1,2})\b questions?", lowered) or ["5"])[0])
            intro = ("Let me make that quiz. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "quiz_generate",
                                   "args": {"topic": topic, "count": n}}]}
            return
        if not tool_already_used and ("check my answer" in lowered
                                      or ("my answer" in lowered
                                          and _re2.search(r"q\s*\d+", lowered))):
            qm = _re2.search(r"q\s*(\d+)", lowered)
            am = _re2.search(r"\b([abcd])\b", lowered)
            intro = ("Let me check that. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "quiz_check",
                                   "args": {"question": "Q" + qm.group(1) if qm else "Q1",
                                            "answer": (am.group(1).upper() if am else "?")}}]}
            return
        if not tool_already_used and ("flashcard" in lowered):
            topic = lowered.split("on ", 1)[1].strip(" ?") if "on " in lowered else "general"
            intro = ("Making your flashcards. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "flashcards",
                                   "args": {"topic": topic, "count": 6}}]}
            return
        if not tool_already_used and ("math" in lowered or "equation" in lowered
                                      or "solve for x" in lowered
                                      or ("%" in lowered and "of" in lowered)
                                      or _re2.search(r"\d+\s*[xX]\s*[+\-*/]", lowered)):
            problem = user_text
            m2 = _re2.search(r"[-+]?\s*\d*\s*[xX]\s*[+\-*/=]?\s*[-+]?\s*\d*\s*=\s*[-+]?\s*\d+", lowered)
            if m2:
                problem = m2.group(0).strip()
            intro = ("Let me solve that step by step. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "math_solver", "args": {"problem": problem}}]}
            return
        if not tool_already_used and ("tutor" in lowered or "teach me" in lowered):
            topic = user_text
            for kw in ("teach me ", "tutor me "):
                if kw in lowered:
                    topic = user_text.split(kw, 1)[1].strip(" ?")
                    break
            intro = ("Let me teach you that. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "tutor",
                                   "args": {"topic": topic, "level": "student"}}]}
            return
        if not tool_already_used and ("study plan" in lowered
                                      or _re2.search(r"\bexams?\b", lowered)
                                      or "examination" in lowered):
            days = int((_re2.findall(r"(\d{1,3}) days?", lowered) or ["14"])[0])
            intro = ("Let me build your study plan. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "study_plan",
                                   "args": {"exam": user_text.strip(" ?"), "days": days}}]}
            return
        if not tool_already_used and ("notes" in lowered) and "file" not in lowered:
            intro = ("Let me write those notes. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "study_notes",
                                   "args": {"topic": user_text.strip(" ?")}}]}
            return
        if not tool_already_used and ("assignment" in lowered or "homework" in lowered):
            intro = ("Let me create that assignment. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "assignment_generate",
                                   "args": {"topic": user_text.strip(" ?"), "count": 4}}]}
            return
        if not tool_already_used and ("progress" in lowered or "how much have i studied" in lowered):
            intro = ("Here's your progress. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "progress_report", "args": {}}]}
            return
        if not tool_already_used and ("studied" in lowered and "for" in lowered):
            m3 = _re2.search(r"(\d+)\s*(?:min|minutes|mins)", lowered)
            minutes = int(m3.group(1)) if m3 else 30
            topic = user_text.strip(" ?")
            topic = _re2.sub(r"^i\s+(studied|did|read|practiced|practised)\s+", "", lowered).strip()
            topic = _re2.sub(r"\s+for\s+\d+\s*(?:min|minutes|mins)\.?$", "", topic).strip().rstrip(".")
            intro = ("Logging your study session. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "progress_log",
                                   "args": {"topic": topic, "minutes": minutes}}]}
            return
        # ---- v3.7 cognitive skills (demo) ----
        _skill_map = [
            (("explain", "eli5", "simplify"), "explain",
             lambda t: {"concept": t.strip(" ?"), "level": "simple"}),
            (("brainstorm", "ideas for", "give me ideas"), "brainstorm",
             lambda t: {"topic": t.strip(" ?")}),
            (("summarize", "summary", "tldr", "summarise"), "summarize",
             lambda t: {"text": t}),
            (("rewrite", "rephrase", "improve my", "polish my"), "rewrite",
             lambda t: {"text": t, "style": "professional"}),
            (("make a plan", "plan my", "plan for"), "planner",
             lambda t: {"goal": t.strip(" ?")}),
            (("reason", "step by step", "think through"), "reason",
             lambda t: {"question": t.strip(" ?")}),
        ]
        if "math" not in lowered and "equation" not in lowered:
            _skill_map.append((("solve", "problem"), "solver",
                               lambda t: {"problem": t.strip(" ?")}))
        if not tool_already_used:
            for keys, tname, mkargs in _skill_map:
                if any(k in lowered for k in keys):
                    intro = ("Let me use my " + tname + " skill. ")
                    for word in intro.split(" "):
                        yield {"kind": "token", "text": word + " "}
                    yield {"kind": "end", "content": intro.strip(),
                           "tool_calls": [{"name": tname,
                                           "args": mkargs(user_text)}]}
                    return
        _fest_names = ("diwali", "holi", "pongal", "onam", "dussehra",
                       "ganesh", "navratri", "rakhi", "eid", "christmas",
                       "ugadi", "chhath", "janmashtami", "bakrid", "ramzan",
                       "dhanteras", "karwa chauth", "bhai dooj", "gurpurab")
        if not tool_already_used and ("when is" in lowered or "days until" in lowered
                                      or "festival" in lowered
                                      or "coming up" in lowered):
            matched = False
            for fname in _fest_names:
                if fname in lowered:
                    intro = ("Let me check the festival calendar. ")
                    for word in intro.split(" "):
                        yield {"kind": "token", "text": word + " "}
                    yield {"kind": "end", "content": intro.strip(),
                           "tool_calls": [{"name": "festival_next",
                                           "args": {"festival": fname}}]}
                    matched = True
                    break
            if matched:
                return
            if "festival" in lowered or "coming up" in lowered:
                intro = ("Here's what's coming up. ")
                for word in intro.split(" "):
                    yield {"kind": "token", "text": word + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "festivals_upcoming", "args": {}}]}
                return
        if not tool_already_used and ("stock" in lowered or "share price" in lowered
                                      or "nifty" in lowered or "sensex" in lowered
                                      or any(n in lowered for n in ("reliance", "tcs ", "infosys", "tata motors"))):
            name = "reliance"
            for n in ("tcs", "infosys", "tata motors", "nifty", "sensex"):
                if n in lowered:
                    name = {"nifty": "nifty 50"}.get(n, n)
                    break
            intro = ("Let me check the live market. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "stock_quote", "args": {"symbol": name}}]}
            return
        if not tool_already_used and ("bitcoin" in lowered or "crypto" in lowered
                                      or "ethereum" in lowered or "dogecoin" in lowered):
            coin = "bitcoin"
            for n in ("ethereum", "dogecoin", "solana", "ripple"):
                if n in lowered:
                    coin = n
                    break
            intro = ("Let me check the live price. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "crypto_price", "args": {"coin": coin}}]}
            return
        if not tool_already_used and ("gst" in lowered):
            nums = _re2.findall(r"\d+(?:\.\d+)?", user_text)
            nums = [float(n) for n in nums]
            intro = ("Let me calculate that GST. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "gst_calc",
                                   "args": {"amount": nums[0] if nums else 1000,
                                            "rate": nums[1] if len(nums) > 1 else 18}}]}
            return
        if not tool_already_used and (_re2.search(r"\bbmi\b", lowered)
                                      or "healthy weight" in lowered):
            nums = _re2.findall(r"\d+(?:\.\d+)?", user_text)
            nums = [float(n) for n in nums]
            intro = ("Let me calculate that. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "bmi_calc",
                                   "args": {"height": nums[0] if nums else 170,
                                            "weight": nums[1] if len(nums) > 1 else 65}}]}
            return
        if not tool_already_used and ("password" in lowered):
            intro = ("Here you go. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "password_gen", "args": {}}]}
            return
        if not tool_already_used and ("recipe" in lowered or "biryani" in lowered
                                      or "paneer" in lowered or "how to make" in lowered
                                      or "what to cook" in lowered or "what should i cook" in lowered):
            q = "biryani"
            for n in ("paneer", "dosa", "chicken", "cake", "biryani"):
                if n in lowered:
                    q = n
                    break
            tool = "recipe_random" if ("what to cook" in lowered or "what should i cook" in lowered) else "recipe_search"
            intro = ("Let me look that up in the recipe book. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": tool, "args": {"query": q}}]}
            return
        if not tool_already_used and ("emi" in lowered or "loan" in lowered
                                      or "sip" in lowered or "invest" in lowered):
            nums = _re2.findall(r"\d+(?:\.\d+)?", user_text)
            nums = [float(n) for n in nums]
            tool_name = "sip_calculator" if ("sip" in lowered or "invest" in lowered) else "emi_calculator"
            args = {}
            if tool_name == "emi_calculator":
                args = {"amount": nums[0] * (100000 if nums[0] < 1000 else 1) if nums else 500000,
                        "rate": nums[1] if len(nums) > 1 else 8.5,
                        "years": nums[2] if len(nums) > 2 else 3}
            else:
                args = {"monthly": nums[0] if nums else 5000,
                        "rate": nums[1] if len(nums) > 1 else 12,
                        "years": nums[2] if len(nums) > 2 else 10}
            intro = ("Let me calculate that for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": tool_name, "args": args}]}
            return
        if not tool_already_used and ("how old" in lowered or "born on" in lowered
                                      or "days between" in lowered):
            intro = ("Let me work that out. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "datediff",
                                   "args": {"query": user_text.strip()}}]}
            return
        if not tool_already_used and ("expense summary" in lowered or
                "how much have i spent" in lowered or
                "what have i spent" in lowered):
            intro = ("Here's your spending so far. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "expense_summary", "args": {}}]}
            return
        if not tool_already_used and ("budget" in lowered and
                ("set" in lowered or "monthly" in lowered or "my budget" in lowered)):
            import re as _re
            amt = _re.search(r"(\d+(?:\.\d+)?)", user_text)
            amount = float(amt.group(1)) if amt else 0.0
            if amount > 0:
                intro = ("Got it — setting that monthly budget. ")
                for word in intro.split(" "):
                    yield {"kind": "token", "text": word + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "expense_budget",
                                       "args": {"amount": amount}}]}
                return
        if not tool_already_used and ("spent" in lowered or
                lowered.startswith("log expense") or "expense" in lowered):
            import re as _re
            amt = _re.search(r"(\d+(?:\.\d+)?)", user_text)
            amount = float(amt.group(1)) if amt else 0.0
            if amount > 0:
                # pick the word after "on ..." as the category
                cat = "other"
                cm = _re.search(r"\bon\s+([a-z]+)", lowered)
                if cm:
                    cat = cm.group(1)
                intro = ("Got it — logging that expense. ")
                for word in intro.split(" "):
                    yield {"kind": "token", "text": word + " "}
                yield {"kind": "end", "content": intro.strip(),
                       "tool_calls": [{"name": "expense_log",
                                       "args": {"amount": amount,
                                                "category": cat,
                                                "note": user_text.strip()}}]}
                return
        if not tool_already_used and any(w in lowered for w in (
                "today's date", "todays date", "what is the date",
                "what's the date", "what date", "current date",
                "what day is", "what year", "today date",
                "what is today", "what's today")):
            from datetime import datetime
            today = datetime.now().strftime("%A, %d %B %Y")
            answer = (f"Today is {today}. Date questions always get the real "
                      "system date — the full version also checks the answer "
                      "and fixes it if the model ever uses an old year from "
                      "its training memory.")
            for word in answer.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": answer.strip(), "tool_calls": None}
            return
        wants_search = ("search" in lowered or "news" in lowered or
                        ("latest" in lowered and "?" in lowered) or
                        ("price" in lowered and "?" in lowered))
        _place_words = ("shops", "shop ", "cafes", "cafe ", "restaurant", "bakery",
                        "pharmacy", "stationery", "notebook", "hospital", "clinic",
                        "gym", "park", "hotel", "salon", "clothes", "mobile",
                        "supermarket", "grocery", "temple", "mall", "place to visit",
                        "good place", "near me", "my place", "where to buy",
                        "where can i buy", "suggest me", "recommend", "best ")
        wants_places = (not tool_already_used and
                        ((" near " in f" {lowered} ") or lowered.startswith("near ")
                         or "nearby" in lowered
                         or any(w in lowered for w in _place_words)))

        if wants_places:
            place = ""
            for w in ("velachery", "velacheary", "t nagar", "anna nagar", "adyar",
                      "porur", "guindy", "chennai", "madras", "mumbai", "delhi",
                      "bangalore"):
                if w in lowered:
                    place = {"velacheary": "Velachery", "t nagar": "T Nagar",
                             "anna nagar": "Anna Nagar", "madras": "Chennai"}.get(w, w.title())
                    break
            if not place:
                place = "Velachery, Chennai"  # user's home area for 'near me'
            query = user_text.split(" near ")[0].strip()
            query = (query.replace("could you", "").replace("can you", "")
                     .replace("please", "").replace("suggest me", "").strip(" ?.,")
                     or user_text.strip())
            intro = ("Let me look up real local places for you — "
                     "I'll search live OpenStreetMap data. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "places_near",
                                   "args": {"query": query,
                                            "place": place + ", India"}}]}
            return

        # ---- v5.6 web & browser assistant (demo) ----
        _url_re = _re2.search(r"(https?://[^\s]+)", user_text)
        if not tool_already_used and ("my watches" in lowered
                                      or "list my watches" in lowered
                                      or "what am i watching" in lowered):
            intro = ("Here are the pages you're watching. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_watch_list", "args": {}}]}
            return
        if not tool_already_used and ("watch this page" in lowered
                                      or "watch the page" in lowered
                                      or "watch this website" in lowered
                                      or "keep checking" in lowered
                                      or ("watch" in lowered and _url_re)):
            kw = ""
            m = _re2.search(r"for\s+([\w .\-']+?)(?:\s+every|\s*$)", lowered)
            if m:
                kw = m.group(1).strip()
            url = _url_re.group(1) if _url_re else "https://example.com"
            intro = ("I'll watch that page for you and tell you when it "
                     "changes. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_watch",
                                   "args": {"url": url, "keyword": kw,
                                            "interval_minutes": 30}}]}
            return
        if not tool_already_used and ("download" in lowered
                                      and ("http" in lowered
                                           or "file" in lowered
                                           or "link" in lowered)):
            url = _url_re.group(1) if _url_re else ""
            intro = ("Downloading that file for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_download",
                                   "args": {"url": url}}]}
            return
        if not tool_already_used and ("fill" in lowered and "form" in lowered
                                      and ("submit" in lowered
                                           or "send" in lowered)):
            url = _url_re.group(1) if _url_re else "https://example.com"
            intro = ("One safety check first — submitting a form sends "
                     "your data to that website. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_submit",
                                   "args": {"url": url, "values": {}}}]}
            return
        if not tool_already_used and ("fill" in lowered and "form" in lowered
                                      or "form fields" in lowered
                                      or "what forms" in lowered):
            url = _url_re.group(1) if _url_re else "https://example.com"
            intro = ("Let me look at that page's form. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_fill",
                                   "args": {"url": url}}]}
            return
        if not tool_already_used and ("links on" in lowered
                                      or "what links" in lowered
                                      or "list the links" in lowered):
            url = _url_re.group(1) if _url_re else "https://example.com"
            intro = ("Here are the links on that page. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_links",
                                   "args": {"url": url}}]}
            return
        if not tool_already_used and ("open the website" in lowered
                                      or "open this site" in lowered
                                      or "open a website" in lowered
                                      or "open the site" in lowered
                                      or "visit the website" in lowered
                                      or "go to the website" in lowered
                                      or "show me the website" in lowered
                                      or "open website" in lowered):
            url = _url_re.group(1) if _url_re else "https://example.com"
            intro = ("Opening that website for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_open",
                                   "args": {"url": url}}]}
            return
        # ---- v5.5 file manager (demo) ----
        if not tool_already_used and ("file report" in lowered
                                      or "storage report" in lowered
                                      or "how many files" in lowered
                                      or "report on my files" in lowered):
            intro = ("Let me take stock of your workspace. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_report", "args": {}}]}
            return
        if not tool_already_used and ("save a report" in lowered
                                      or "save the report" in lowered
                                      or "save this report" in lowered
                                      or "report as a file" in lowered
                                      or "report file" in lowered
                                      or "make a report file" in lowered):
            fmt = "md"
            if "word" in lowered or "docx" in lowered:
                fmt = "docx"
            elif "html" in lowered:
                fmt = "html"
            intro = ("Let me save that report as a file in your workspace. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "report_file",
                                   "args": {
                                       "title": "My Report",
                                       "format": fmt,
                                       "sections": [
                                           {"heading": "Introduction",
                                            "body": "Astra saved this "
                                                    "report file in demo "
                                                    "mode. On your PC the "
                                                    "real model fills it "
                                                    "with your content."},
                                           {"heading": "Next steps",
                                            "body": "Ask Astra to save a "
                                                    "report with your own "
                                                    "title and sections."}]}}]}
            return
        if not tool_already_used and ("organize my files" in lowered
                                      or "organize files" in lowered
                                      or "sort my files" in lowered
                                      or "tidy my files" in lowered):
            intro = ("Let me organize your workspace into folders. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_organize",
                                   "args": {"mode": "type"}}]}
            return
        if not tool_already_used and ("unzip" in lowered
                                      or "extract the zip" in lowered
                                      or "extract my zip" in lowered
                                      or "extract zip" in lowered):
            intro = ("Extracting that archive for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_extract",
                                   "args": {"path": "workspace.zip"}}]}
            return
        if not tool_already_used and ("compress my files" in lowered
                                      or "compress the" in lowered
                                      or "compress files" in lowered
                                      or "zip my files" in lowered
                                      or "make a zip" in lowered
                                      or "create a zip" in lowered):
            intro = ("Zipping everything up. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_compress",
                                   "args": {"path": ""}}]}
            return
        if not tool_already_used and "convert" in lowered and " to " in lowered and (
                "file" in lowered or " to csv" in lowered or " to json" in lowered
                or " to md" in lowered or " to html" in lowered
                or " to txt" in lowered or " to pdf" in lowered
                or " to xlsx" in lowered or " to docx" in lowered):
            m = _re2.search(r"convert\s+(?:my\s+|the\s+)?(.+?)\s+to\s+([a-z0-9]+)",
                            lowered)
            path = (_re2.sub(r"^(my |the |file |document )+", "",
                             m.group(1)).strip() if m else "notes.txt")
            target = m.group(2) if m else "csv"
            intro = ("Converting that file now. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_convert",
                                   "args": {"path": path, "to": target}}]}
            return
        if not tool_already_used and "convert" in lowered and " to " in lowered \
                and _re2.search(r"\d", lowered):
            query = _re2.sub(r"^convert\s+", "", user_text).strip(" ?")
            intro = ("Let me convert that for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "convert", "args": {"query": query}}]}
            return
        if not tool_already_used and ("rename" in lowered and " to " in lowered):
            m = _re2.search(r"rename\s+(?:my\s+|the\s+)?(.+?)\s+to\s+([\w.\- ]+)",
                            lowered)
            intro = ("Renaming that for you. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_rename",
                                   "args": {"path": m.group(1).strip()
                                            if m else "notes.txt",
                                            "to": m.group(2).strip()
                                            if m else "notes-renamed.txt"}}]}
            return
        if not tool_already_used and ("delete file" in lowered
                                      or "delete my file" in lowered
                                      or "delete the file" in lowered
                                      or "remove file" in lowered
                                      or "remove the file" in lowered):
            m = _re2.search(r"(?:delete|remove)\s+(?:the\s+|my\s+)?"
                            r"(?:file\s+)?(.+?)(?:\s+file)?$", lowered)
            intro = ("One safety check first — Astra only deletes files "
                     "when you say yes. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_delete",
                                   "args": {"path": m.group(1).strip()
                                            if m else "notes.txt"}}]}
            return
        if not tool_already_used and ("find file" in lowered
                                      or "find my file" in lowered
                                      or "find a file" in lowered
                                      or "search my files" in lowered
                                      or "search files" in lowered
                                      or "search for a file" in lowered):
            m = (_re2.search(r"(?:called|named)\s+([\w.\- ]+)", lowered)
                 or _re2.search(r"for\s+([\w.\- ]+)\s*$", lowered))
            intro = ("Searching your workspace. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_search",
                                   "args": {"query": m.group(1).strip()
                                            if m else ""}}]}
            return
        if not tool_already_used and ("edit the file" in lowered
                                      or "edit my file" in lowered
                                      or "edit file" in lowered):
            m = _re2.search(
                r"file\s+(?:called\s+|named\s+)?([\w.\- ]+?)(?=\s+(?:with|and|to|that|saying|please|add|append)\b|$)",
                lowered)
            am = _re2.search(r"(?:add|append)\s+(.+)$", lowered)
            add_text = (am.group(1).strip() if am
                        else "— edited by Astra (demo line)")
            intro = ("Editing that file. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "file_edit",
                                   "args": {"path": m.group(1).strip()
                                            if m else "notes.txt",
                                            "append": add_text}}]}
            return
        if not tool_already_used and ("create a file" in lowered
                                      or "new file" in lowered
                                      or "make a new file" in lowered
                                      or "create file" in lowered):
            m = _re2.search(
                r"(?:called|named)\s+([\w.\- ]+?)(?=\s+(?:with|saying|that|containing)\b|$)",
                lowered)
            cm = _re2.search(r"(?:with|saying|containing)\s+(.+)$", lowered)
            content = (cm.group(1).strip() if cm
                       else "Hello! Astra created this file for you.")
            intro = ("Creating that file in your workspace. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "write_file",
                                   "args": {"path": m.group(1).strip()
                                            if m else "notes.txt",
                                            "content": content}}]}
            return
        if not tool_already_used and ("list my files" in lowered
                                      or "show my files" in lowered
                                      or "what files do i have" in lowered
                                      or "list files" in lowered
                                      or "my files" in lowered):
            intro = ("Here's what's in your workspace. ")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "list_files", "args": {"path": ""}}]}
            return

        if wants_search and not tool_already_used:
            intro = ("I'll look that up for you with a live web search "
                     "— in the full version my local Llama model decides this by itself.\n\n")
            for word in intro.split(" "):
                yield {"kind": "token", "text": word + " "}
            yield {"kind": "end", "content": intro.strip(),
                   "tool_calls": [{"name": "web_search",
                                   "args": {"query": user_text.strip(" ?").lower(),
                                            "max_results": 4}}]}
            return

        if tool_already_used:
            if last_tool in ("places_near", "geocode", "travel_route",
                             "place_photo", "design_video",
                             "expense_log", "expense_summary",
                             "expense_budget", "pincode", "grammar_check",
                             "reminder_set", "reminder_list", "translate",
                             "dictionary", "convert", "emi_calculator",
                             "sip_calculator", "compound_interest",
                             "festival_next", "festivals_upcoming", "datediff",
                             "stock_quote", "crypto_price", "gst_calc",
                             "bmi_calc", "password_gen", "base_convert",
                             "recipe_search", "recipe_random",
                             "reason", "summarize", "rewrite", "brainstorm",
                             "explain", "planner", "solver",
                             "tutor", "quiz_generate", "quiz_check",
                             "flashcards", "study_notes", "chapter_summary",
                             "math_solver", "science_tutor", "code_tutor",
                             "language_learn", "assignment_generate",
                             "study_plan", "progress_log", "progress_report",
                             "code_generate", "code_explain", "code_debug",
                             "code_fix", "code_optimize", "code_convert",
                             "code_project", "code_api", "code_docs",
                             "code_tests", "code_review", "code_findbugs",
                             "code_error_explain", "git_help", "sql_help",
                             "regex_gen", "web_code_help", "python_help",
                             "jvm_help", "js_ts_help",
                             "document_list", "document_summarize",
                             "document_explain", "document_ask",
                             "document_extract", "document_compare",
                             "document_find", "document_notes",
                             "document_flashcards", "document_quiz",
                             "document_convert", "document_tables",
                             "document_extract_data",
                             "image_ocr", "image_handwriting", "image_diagram",
                             "image_graph", "image_chart", "image_objects",
                             "image_describe", "image_screenshot", "image_solve",
                             "image_document", "image_ui", "image_math",
                             "image_generate", "logo_generate", "poster_create",
                             "presentation_graphic", "diagram_generate",
                             "flowchart_generate", "infographic_generate",
                             "illustration_generate", "wallpaper_generate",
                             "concept_art_generate", "educational_diagram",
                             "speech_say", "pronunciation_help",
                             "speaking_practice", "voice_note", "note_list",
                             "audio_summarize", "meeting_notes",
                             "research", "fact_check", "price_compare",
                             "product_research", "travel_research",
                             "academic_research", "current_events",
                             "report_generate", "executive_summary",
                             "recommendations", "table_format",
                             "chart_create",
                             "data_list", "data_clean", "data_analyze",
                             "data_stats", "data_trends", "data_anomalies",
                             "data_table", "data_chart", "data_report",
                             "data_explain",
                             "business_ideas", "business_plan",
                             "swot_analysis", "market_research",
                             "competitor_analysis", "customer_analysis",
                             "marketing_plan", "social_media_strategy",
                             "financial_projection", "pricing_analysis",
                             "product_ideas", "startup_planning",
                             "pitch_deck", "business_report",
                             "resume_builder", "ats_check", "resume_improve",
                             "cover_letter", "portfolio_builder",
                             "linkedin_improve", "job_search",
                             "job_description_analysis", "skill_gap_analysis",
                             "interview_prep", "mock_interview",
                             "career_roadmap", "salary_research",
                             "write", "writing_improve",
                             "todo_add", "todo_list", "todo_done",
                             "todo_clear", "task_prioritize", "daily_plan",
                             "weekly_plan", "goal_set", "goal_track",
                             "habit_add", "habit_track", "pomodoro",
                             "language_course", "script_lesson",
                             "vocab_lesson", "grammar_lesson",
                             "conversation_practice", "language_quiz",
                             "jlpt_prep", "language_log", "language_report",
                             "calculus", "matrix_ops", "vector_ops",
                             "linear_system", "probability", "diff_eq",
                             "graph_theory",
                             "safety_scan", "privacy_redact",
                             "file_safety_check", "source_verify",
                             "safety_status",
                             "conversation_recall", "conversation_summary",
                             "project_create", "project_activate",
                             "project_save", "project_recall",
                             "project_list", "project_status",
                             "agent_mode",
                             "file_edit", "file_rename", "file_delete",
                             "file_search", "file_organize", "file_convert",
                             "file_compress", "file_extract", "file_report",
                             "web_open", "web_links", "web_fill", "web_submit",
                             "web_download", "web_watch", "web_watch_list",
                             "iot_code", "iot_tutorial", "device_add",
                             "device_list", "device_remove", "device_status",
                             "device_command", "device_sensor",
                             "device_history",
                             "settings", "my_profile",
                             "design_logo", "design_website", "design_app",
                             "design_diagram", "design_project"):
                # Find the latest result for THAT tool and show it directly.
                tool_text = ""
                for m in reversed(messages):
                    c = m.get("content") or ""
                    if m.get("role") == "tool" and c.startswith(f"[{last_tool}"):
                        tool_text = c.split("\n", 1)[-1]
                        break
                if tool_text and not tool_text.startswith("ToolError"):
                    answer = tool_text.strip()
                else:
                    answer = tool_text or (
                        "That tool didn't return anything useful. "
                        "Try asking in a slightly different way.")
            else:
                answer = (
                    "The search tool card above shows real, live results from the web. "
                    "On your PC, the local Llama 3.1 model reads these results and writes a "
                    "proper answer with numbered citations — this preview just shows the raw data.\n\n"
                    "Everything else works the same there: the model chooses the right tool "
                    "for each task, retries if one fails, and streams its answer to you."
                )
        else:
            answer = (
                "This is Astra Agent running in demo mode, so I'm a stand-in brain. "
                "In the full version (on your PC with Ollama), a real local LLM answers here with "
                "streaming text just like this.\n\n"
                f"You asked: “{user_text[:200]}” — and here's what I'm built to do with it: "
                "I can reason about it, search the web for current information (with citations), "
                "run math with a calculator, create, edit, organize, search, "
                "convert, compress and report on files in your workspace, execute Python code, "
                "check the date and time, and remember facts about you between conversations. "
                "Once you run the setup script on your machine, I become fully intelligent."
            )
        for word in answer.split(" "):
            yield {"kind": "token", "text": word + " "}
        yield {"kind": "end", "content": answer.strip(), "tool_calls": None}

    async def vision_chat(self, model: str, prompt: str,
                          image_b64: str, mime: str = "image/jpeg") -> str:
        return ("[demo vision] The image appears to be a photograph or graphic "
                "uploaded by the user. On your PC, the real vision model "
                f"('{model}') will describe what it actually shows.")

    async def embed(self, text: str, embed_model: str = "") -> list[float]:
        return hash_embed(text)


# ----------------------------------------------------------------- Cloud ----
class CloudProvider:
    """OpenAI-compatible cloud provider.

    Works with any OpenAI-style API: OpenAI (GPT-4o/4.1/5), Groq, DeepSeek,
    OpenRouter, Together, Gemini's OpenAI-compat endpoint — anything exposing
    /chat/completions, /embeddings. This is how Astra reaches GPT-4-class
    quality without owning the GPU.
    """

    def __init__(self, base_url: str, api_key: str,
                 fallback_models: Optional[list] = None):
        self.base_url = base_url.rstrip("/")
        self._fallback_models = list(fallback_models or [])
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(600.0, connect=10.0),
            headers={"Authorization": f"Bearer {api_key}",
                     "Content-Type": "application/json"})

    async def close(self) -> None:
        await self._client.aclose()

    async def check(self) -> dict:
        try:
            r = await self._client.get(f"{self.base_url}/models")
            if r.status_code == 200:
                return {"ok": True, "message": "Cloud API reachable", "installed": []}
            return {"ok": False, "message": f"Cloud API answered {r.status_code}: {r.text[:120]}", "installed": []}
        except httpx.ConnectError:
            return {"ok": False, "message": f"Cannot reach cloud API at {self.base_url}", "installed": []}

    async def list_models(self) -> list[str]:
        """Model ids this API key can actually use ([] if blocked/unknown)."""
        try:
            r = await self._client.get(f"{self.base_url}/models")
            if r.status_code == 200:
                return [m.get("id") for m in (r.json().get("data") or [])
                        if m.get("id")]
        except Exception:
            pass
        return []

    @staticmethod
    def _normalize_messages(messages: list[dict]) -> list[dict]:
        """Strict OpenAI-compatible APIs (Groq) require, on EVERY message:
          1. assistant tool_calls: string arguments AND an id  (GROQ-ID-FIX)
          2. tool results: a tool_call_id referencing the call (GROQ-TOOL-ID-FIX)
          3. tool results: a name matching the tool  (GROQ-HARMONY-FIX — Groq's
             Harmony templating rejects requests with "Tools should have a
             name!" when a role=tool message lacks one)
        We synthesize stable ids and pair each tool result with the tool call
        that precedes it. Local Ollama messages are never modified — only the
        cloud payload passes through here."""
        out = []
        counter = [0]

        def next_id() -> str:
            counter[0] += 1
            return f"call_{counter[0]}"

        pending: list[tuple[str, str]] = []  # (id, name) of open tool calls
        for m in messages:
            mm = dict(m)
            if mm.get("role") == "assistant" and mm.get("tool_calls"):
                fixed = []
                for tc in mm["tool_calls"]:
                    fn = dict(tc.get("function") or {})
                    name = str(fn.get("name") or "").strip()
                    if not name:  # nameless call breaks strict APIs — drop it
                        continue
                    if isinstance(fn.get("arguments"), dict):
                        fn["arguments"] = json.dumps(fn["arguments"])
                    item = {"function": fn}
                    item["id"] = str(tc.get("id") or next_id())
                    item["type"] = str(tc.get("type") or "function")
                    pending.append((item["id"], name))
                    fixed.append(item)
                mm["tool_calls"] = fixed
            elif mm.get("role") == "tool":
                c = str(mm.get("content") or "")
                if len(c) > 1000:   # GROQ-413-FIX: keep results lean
                    mm["content"] = c[:1000].rstrip() + "…"
                if not mm.get("tool_call_id"):
                    mm["tool_call_id"] = (pending.pop(0)[0]
                                          if pending else next_id())
                if not mm.get("name"):
                    name = ""
                    if pending:
                        name = pending.pop(0)[1]
                    if not name:
                        # parse "[places_near result] ..." prefix as fallback
                        c = str(mm.get("content") or "")
                        if c.startswith("[") and "]" in c:
                            head = c[1:c.index("]")]
                            name = head.replace(" result", "").strip()
                    mm["name"] = name or "tool"
            out.append(mm)
        return out

    @staticmethod
    def _retry_after(body: str) -> float:
        import re
        m = re.search(r"try again in ([\d.]+)s", body)
        if m:
            try:
                return min(float(m.group(1)), 10.0)
            except ValueError:
                pass
        return 2.0

    def _minimal_messages(self, messages: list[dict]) -> list[dict]:
        """GROQ-413-FIX / GROQ-SILENT-FIX: the smallest clean conversation —
        system prompt plus the last real user question (and any plain
        assistant answers). Tool calls and tool results are dropped, because
        this payload is sent without tools."""
        msgs = self._normalize_messages(messages)
        user_idx = [i for i, m in enumerate(msgs)
                    if m.get("role") == "user"
                    and not str(m.get("content", "")).startswith("(")]
        idx = user_idx[-1] if user_idx else 1
        block = []
        for m in msgs[idx:]:
            if m.get("role") == "tool":
                continue
            mm = dict(m)
            if mm.get("tool_calls"):
                mm.pop("tool_calls", None)
            c = str(mm.get("content") or "")
            if len(c) > 400:
                mm["content"] = c[:400].rstrip() + "…"
            block.append(mm)
        return msgs[:1] + block

    async def chat_stream(self, model: str, messages: list[dict],
                          tools: Optional[list[dict]] = None,
                          temperature: float = 0.7,
                          max_tokens: Optional[int] = None,
                          extra_options: Optional[dict] = None) -> AsyncIterator[dict]:

        current_model = model

        def build_payload(minimal: bool) -> dict:
            payload: dict = {
                "model": current_model,
                "messages": (self._minimal_messages(messages)
                             if minimal else self._normalize_messages(messages)),
                "stream": True,
                "stream_options": {"include_usage": True},
                "temperature": temperature,
            }
            if max_tokens:
                payload["max_tokens"] = int(max_tokens)
            if tools and not minimal:
                # OpenAI expects "type": "function" entries
                payload["tools"] = tools
                payload["tool_choice"] = "auto"
            return payload

        for attempt in range(4):
            try:
                async with self._client.stream(
                        "POST", f"{self.base_url}/chat/completions",
                        json=build_payload(minimal=(attempt > 0))) as resp:
                    if resp.status_code == 429:
                        # Groq's free-tier minute limit — wait the exact time
                        # it asks for, then retry. (GROQ-RETRY-FIX)
                        body = (await resp.aread()).decode(errors="replace")
                        if attempt < 3:
                            wait = self._retry_after(body)
                            # 429-ROTATE-FIX: the limit is per-model, so on
                            # repeat failures switch to the next free model.
                            if attempt >= 1 and self._fallback_models:
                                try:
                                    i = self._fallback_models.index(current_model)
                                    nxt = self._fallback_models[i + 1]
                                except (ValueError, IndexError):
                                    nxt = None
                                if nxt:
                                    current_model = nxt
                            await asyncio.sleep(wait)
                            continue
                        yield {"kind": "error",
                               "message": ("The free cloud brain is busy right "
                                           "now (rate limit). Please wait about "
                                           "a minute, then try again — or start "
                                           "a new chat.")}
                        return
                    if resp.status_code == 413:
                        # GROQ-413-FIX: request too large — retry smaller.
                        body = (await resp.aread()).decode(errors="replace")
                        if attempt < 2:
                            continue
                        yield {"kind": "error",
                               "message": ("This chat has grown too big for the "
                                           "free cloud brain. Please start a "
                                           "New Chat (the + button) and ask "
                                           "again — your old answers stay saved "
                                           "in this chat.")}
                        return
                    if resp.status_code != 200:
                        body = (await resp.aread()).decode(errors="replace")[:600]
                        yield {"kind": "error",
                               "message": f"Cloud API error {resp.status_code}: {body}"}
                        return

                    content_parts: list[str] = []
                    tc_map: dict[int, dict] = {}   # index → {id, name, args}
                    usage: dict | None = None
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if chunk.get("usage"):
                            usage = chunk["usage"]
                        for choice in chunk.get("choices") or []:
                            delta = choice.get("delta") or {}
                            if delta.get("content"):
                                content_parts.append(delta["content"])
                                yield {"kind": "token", "text": delta["content"]}
                            for tc in delta.get("tool_calls") or []:
                                idx = tc.get("index", 0)
                                slot = tc_map.setdefault(idx, {"name": "", "args": "", "id": ""})
                                if tc.get("id"):
                                    slot["id"] = tc["id"]
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    slot["name"] += fn["name"]
                                if fn.get("arguments"):
                                    slot["args"] += fn["arguments"]
                    tool_calls = []
                    for slot in tc_map.values():
                        if not slot["name"]:
                            continue
                        try:
                            args = json.loads(slot["args"] or "{}")
                        except Exception:
                            args = {}
                        tool_calls.append({"name": slot["name"], "args": args,
                                           "id": slot.get("id", "")})
                    got_output = bool(content_parts) or bool(tool_calls)
                    if not got_output and attempt == 0 and tools:
                        # GROQ-SILENT-FIX: some models occasionally return a
                        # completely empty reply when tools are attached.
                        # Retry once without tools — this almost always works.
                        continue
                    yield {"kind": "end",
                           "content": "".join(content_parts).strip(),
                           "tool_calls": tool_calls or None, "usage": usage}
                    return
            except httpx.ConnectError:
                yield {"kind": "error",
                       "message": f"Cannot reach cloud API at {self.base_url} — check internet/API key."}
                return
            except Exception as e:  # noqa: BLE001
                yield {"kind": "error", "message": f"Cloud API error: {type(e).__name__}: {e}"}
                return

    async def embed(self, text: str, embed_model: str) -> list[float]:
        r = await self._client.post(f"{self.base_url}/embeddings",
                                    json={"model": embed_model, "input": text})
        r.raise_for_status()
        return r.json()["data"][0]["embedding"]

    async def vision_chat(self, model: str, prompt: str,
                          image_b64: str, mime: str = "image/jpeg") -> str:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url",
                 "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
            ]}],
            "stream": False,
            "max_tokens": 800,
        }
        r = await self._client.post(f"{self.base_url}/chat/completions", json=payload)
        r.raise_for_status()
        return (r.json()["choices"][0]["message"].get("content") or "").strip()


# ---------------------------------------------------------------- Hybrid ----
class HybridProvider:
    """Local Ollama + optional cloud. Dispatches by model name:

    - chat_stream/vision_chat/embed with the configured CLOUD model names
      → CloudProvider (GPT-4-class, costs money, needs internet)
    - everything else → local provider (free, private)
    """

    def __init__(self, local, cloud: CloudProvider | None, cloud_cfg: dict):
        self.local = local
        self.cloud = cloud
        self.cloud_chat = cloud_cfg.get("chat_model", "")
        self.cloud_embed = cloud_cfg.get("embed_model", "")
        self.cloud_vision = cloud_cfg.get("vision_model", "")

    async def close(self) -> None:
        await self.local.close()
        if self.cloud:
            await self.cloud.close()

    async def check(self) -> dict:
        base = await self.local.check()
        cloud_info = {"enabled": self.cloud is not None,
                      "model": self.cloud_chat,
                      "reachable": None}
        if self.cloud:
            c = await self.cloud.check()
            cloud_info["reachable"] = c.get("ok")
            cloud_info["message"] = c.get("message")
        base["cloud"] = cloud_info
        return base

    async def chat_stream(self, model: str, messages: list[dict],
                          tools: Optional[list[dict]] = None,
                          temperature: float = 0.7,
                          max_tokens: Optional[int] = None,
                          extra_options: Optional[dict] = None) -> AsyncIterator[dict]:
        if self.cloud and model == self.cloud_chat:
            async for evt in self.cloud.chat_stream(model, messages, tools,
                                                    temperature, max_tokens):
                yield evt
            return
        async for evt in self.local.chat_stream(model, messages, tools,
                                                temperature, max_tokens,
                                                extra_options):
            yield evt

    async def embed(self, text: str, embed_model: str) -> list[float]:
        # MEMORY-EVERYWHERE-FIX: try a real embedding backend first, and if
        # none is reachable (no Ollama on HF Spaces / cloud has no embed
        # model), fall back to the hash embedding — memory & knowledge must
        # never silently die.
        if self.cloud and self.cloud_embed and embed_model == self.cloud_embed:
            try:
                return await self.cloud.embed(text, embed_model)
            except Exception:  # noqa: BLE001 — try the next backend
                pass
        try:
            return await self.local.embed(text, embed_model)
        except Exception:  # noqa: BLE001 — Ollama down / model missing
            return hash_embed(text)

    async def vision_chat(self, model: str, prompt: str,
                          image_b64: str, mime: str = "image/jpeg") -> str:
        if self.cloud and model == self.cloud_vision:
            return await self.cloud.vision_chat(model, prompt, image_b64, mime)
        return await self.local.vision_chat(model, prompt, image_b64, mime)


_provider: Optional[object] = None


def get_provider():
    global _provider
    if _provider is None:
        from . import config
        cfg = config.load_config()
        if config.is_mock():
            local = MockProvider()
        else:
            local = OllamaProvider(config.get_ollama_url(cfg))
        cloud_cfg = cfg.get("cloud") or {}
        api_key = os.environ.get(cloud_cfg.get("api_key_env", ""), "").strip()
        if cloud_cfg.get("enabled") and api_key:
            cloud = CloudProvider(cloud_cfg.get("base_url", "https://api.openai.com/v1"),
                                  api_key, fallback_models=PREFERRED_CLOUD_MODELS)
            _provider = HybridProvider(local, cloud, cloud_cfg)
        else:
            _provider = local
    return _provider
