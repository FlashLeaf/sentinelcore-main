"""The OpenAI-compatible client path, checked against a fake server.

The rest of the suite runs on the mock model, so without this test an `openai`
library upgrade could break real model calls unnoticed.
"""
import json
import os
import sys

import httpx
import openai

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def fake_openai(captured):
    def handler(request):
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={
            "id": "chatcmpl-test", "object": "chat.completion", "created": 0, "model": "test-model",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "answer from fake server"}}],
        })
    return openai.OpenAI(api_key="test", base_url="http://fake/v1",
                         http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_generate_sends_chat_completion_and_returns_answer():
    from backend.llm.service import OpenAIService
    captured = {}
    service = OpenAIService(api_key="test")
    service.client = fake_openai(captured)

    answer = service.generate("what is TLS?", context="earlier conversation")

    assert answer == "answer from fake server"
    assert captured["path"] == "/v1/chat/completions"
    assert [m["role"] for m in captured["body"]["messages"]] == ["system", "user"]
    assert captured["body"]["messages"][1]["content"] == "what is TLS?"


def test_server_error_falls_back_instead_of_crashing():
    from backend.llm.service import OpenAIService
    service = OpenAIService(api_key="test")
    service.client = openai.OpenAI(
        api_key="test", base_url="http://fake/v1", max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))

    assert "unavailable" in service.generate("hello")
