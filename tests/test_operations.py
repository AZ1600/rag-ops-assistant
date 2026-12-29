"""Behaviour that matters when the service is running: responsiveness, limits and logs."""

import asyncio
import io
import json
import logging
import time

import pytest
from fastapi.testclient import TestClient

from src import api
from src.langgraph_agent import LangGraphAgentService
from src.logging_setup import JsonFormatter, request_id


def model_reply(content, stop_reason="end_turn"):
    return {
        "stopReason": stop_reason,
        "output": {"message": {"role": "assistant", "content": [content]}},
    }


def service_with(converse):
    service = LangGraphAgentService.__new__(LangGraphAgentService)
    service.bedrock_client = type("Bedrock", (), {"converse": staticmethod(converse)})()
    service.bedrock_tools = []
    service.known_tool_names = {"search_knowledge_base"}
    service.graph = service._build_graph()
    return service


def test_server_stays_responsive_during_a_slow_model_call():
    def slow(**_):
        time.sleep(0.5)
        return model_reply({"text": "done"})

    async def scenario():
        service = service_with(slow)
        question = asyncio.create_task(service.ask("dns"))
        longest_pause = 0
        while not question.done():
            started = time.perf_counter()
            await asyncio.sleep(0.01)
            longest_pause = max(longest_pause, time.perf_counter() - started)
        return await question, longest_pause

    result, longest_pause = asyncio.run(scenario())

    assert result["answer"] == "done"
    assert longest_pause < 0.3


def test_endless_tool_requests_are_stopped():
    calls = []

    def always_search(**_):
        calls.append(1)
        return model_reply(
            {"toolUse": {"toolUseId": "1", "name": "search_knowledge_base", "input": {"question": "dns"}}},
            "tool_use",
        )

    class Search:
        async def call_tool(self, *_):
            return type("Result", (), {
                "is_error": False,
                "structured_content": {"found": True, "sources": [], "evidence": []},
            })()

    service = service_with(always_search)
    service.mcp_client = Search()

    with pytest.raises(Exception, match="[Rr]ecursion limit"):
        asyncio.run(service.ask("dns"))
    assert len(calls) == 6


def test_search_process_receives_the_model_cache_settings(monkeypatch):
    monkeypatch.setattr("src.langgraph_agent.boto3.client", lambda *_, **__: None)
    monkeypatch.setenv("HF_HOME", "/models")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "do-not-share")

    environment = LangGraphAgentService().server_params.env

    assert environment["HF_HOME"] == "/models"
    assert "AWS_SECRET_ACCESS_KEY" not in environment


@pytest.fixture
def client(monkeypatch):
    class Agent:
        async def start(self):
            pass

        async def close(self):
            pass

        async def ask(self, question):
            if question == "fail":
                raise RuntimeError("boom")
            return {"answer": "ok", "sources": [], "evidence": []}

    monkeypatch.setattr(api, "LangGraphAgentService", Agent)
    with TestClient(api.app) as test_client:
        yield test_client


@pytest.fixture
def log_lines(client):
    output = io.StringIO()
    (handler,) = logging.getLogger("rag_ops").handlers
    handler.setStream(output)
    return lambda: [json.loads(line) for line in output.getvalue().splitlines()]


def test_long_questions_are_rejected(client):
    limit = api.MAX_QUESTION_LENGTH
    assert client.post("/ask", json={"question": "x" * limit}).status_code == 200
    assert client.post("/ask", json={"question": "x" * (limit + 1)}).status_code == 422


def test_logs_match_the_response_and_leave_out_the_question(client, log_lines):
    response = client.post("/ask", json={"question": "private details"})

    (entry,) = log_lines()
    assert entry["message"] == "question answered"
    assert entry["request_id"] == response.headers["X-Request-ID"]
    assert "private details" not in json.dumps(entry)


def test_failures_can_be_traced_from_the_response(client, log_lines):
    response = client.post("/ask", json={"question": "fail"})

    (entry,) = log_lines()
    assert response.status_code == 500
    assert "boom" not in response.text
    assert entry["level"] == "ERROR"
    assert "boom" in entry["exception"]
    assert entry["request_id"] == response.headers["X-Request-ID"]


def test_multiline_messages_stay_on_one_log_line():
    record = logging.LogRecord("rag_ops", logging.INFO, "", 0, "a\nb", (), None)
    assert request_id.get() is None
    assert "\n" not in JsonFormatter().format(record)
