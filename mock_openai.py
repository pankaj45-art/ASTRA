"""Minimal OpenAI-compatible mock API for testing Astra's cloud bridge.
Run:  python /tmp/mock_openai.py   (port 9999)
Emulates: streaming SSE chat/completions (incl. split tool-call deltas + usage),
non-stream chat (vision), /models, /embeddings.
"""
import json
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()

MODEL = "mock-gpt4"


@app.get("/v1/models")
async def models():
    return {"object": "list", "data": [{"id": MODEL}, {"id": "mock-embed"}]}


def _sse(chunk: dict) -> str:
    return f"data: {json.dumps(chunk)}\n\n"


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    messages = body.get("messages") or []
    tools = body.get("tools") or []
    streaming = body.get("stream", False)

    user_text = ""
    is_vision = False
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            user_text += " " + c
        elif isinstance(c, list):
            is_vision = True
            for part in c:
                if part.get("type") == "text":
                    user_text += " " + part.get("text", "")

    if is_vision:
        # non-stream vision reply
        return JSONResponse({
            "id": "mock-vision", "object": "chat.completion",
            "choices": [{"index": 0, "message": {
                "role": "assistant",
                "content": "[mock cloud vision] I can see the image. It shows a red vintage car in front of a cafe with a BEACH CAFE sign."},
                "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 30, "total_tokens": 930},
        })

    # like a real model: call the tool once; once a tool result is present,
    # produce the final answer instead of calling again.
    tool_result_seen = any(m.get("role") == "tool" for m in messages)
    wants_tool = (not tool_result_seen) and \
        any(t.get("function", {}).get("name") == "calculator" for t in tools) and \
        any(w in user_text.lower() for w in ("calculate", "multiply", "times", "math", "12"))

    if not streaming:
        return JSONResponse({
            "id": "mock-c", "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "non-stream reply"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
        })

    async def gen():
        call_id = f"call_{uuid.uuid4().hex[:8]}"
        yield _sse({"id": "mock-1", "object": "chat.completion.chunk",
                    "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]})
        if wants_tool:
            # tool call with arguments deliberately split across chunks
            yield _sse({"choices": [{"index": 0, "delta": {"tool_calls": [
                {"index": 0, "id": call_id, "type": "function",
                 "function": {"name": "calculator", "arguments": ""}}]}, "finish_reason": None}]})
            for frag in ['{"expr', 'ession": "12 * 15"', "}"]:
                yield _sse({"choices": [{"index": 0, "delta": {"tool_calls": [
                    {"index": 0, "function": {"arguments": frag}}]}, "finish_reason": None}]})
                await _sleep(0.05)
        else:
            for token in ["Hello from the ", "mock GPT-4 cloud! ", "This reply came ", "through the cloud bridge."]:
                yield _sse({"choices": [{"index": 0, "delta": {"content": token}, "finish_reason": None}]})
                await _sleep(0.03)
        yield _sse({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 42, "completion_tokens": 17, "total_tokens": 59}})
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/v1/embeddings")
async def embeddings(request: Request):
    body = await request.json()
    text = str(body.get("input", ""))
    # deterministic pseudo-embedding
    vec = [0.0] * 64
    for i, ch in enumerate(text[:200]):
        vec[(ord(ch) + i) % 64] += 1.0
    norm = (sum(v * v for v in vec) ** 0.5) or 1.0
    return {"object": "list", "data": [{"index": 0, "object": "embedding",
                                        "embedding": [v / norm for v in vec]}]}


async def _sleep(t):
    import asyncio
    await asyncio.sleep(t)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=9999)
