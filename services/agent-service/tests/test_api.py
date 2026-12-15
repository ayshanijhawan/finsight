import pytest
from httpx import ASGITransport, AsyncClient

from agent.api import app, get_agent
from agent.service import ResearchAgent
from tests.conftest import FakeTools


@pytest.fixture
def client():
    agent = ResearchAgent(tools=FakeTools(), answer_mode="deterministic", planner_mode="heuristic")
    app.dependency_overrides[get_agent] = lambda: agent
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_chat_endpoint(client):
    async with client as http:
        response = await http.post("/chat", json={"message": "What risks does Apple disclose?"})
    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is True
    assert body["citations"]


@pytest.mark.asyncio
async def test_stream_endpoint_is_event_stream(client):
    async with client as http:
        response = await http.post("/chat/stream", json={"message": "What risks does Apple disclose?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: citation" in response.text
    assert "event: done" in response.text
