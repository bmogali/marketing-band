from __future__ import annotations

import pytest

from marketing_band.config import Settings
from marketing_band.llm.base import extract_json
from marketing_band.llm.factory import build_llm
from marketing_band.llm.ollama_client import OllamaLLM
from marketing_band.llm.stub import StubLLM


def test_extract_json_from_fenced_block():
    text = "Here you go:\n```json\n{\"a\": 1, \"b\": [1,2]}\n```\nthanks"
    assert extract_json(text) == {"a": 1, "b": [1, 2]}


def test_extract_json_from_prose():
    assert extract_json('preamble {"x": "y"} trailing')["x"] == "y"


def test_extract_json_raises_when_absent():
    with pytest.raises(ValueError):
        extract_json("no json here")


@pytest.mark.asyncio
async def test_stub_legal_blocks_then_passes():
    llm = StubLLM()
    blocked = await llm.complete_json(system="", user="INTENT: review_legal\nREVISION: 0")
    assert blocked["status"] == "changes_requested"
    assert any(i["severity"] == "high" for i in blocked["issues"])
    passed = await llm.complete_json(system="", user="INTENT: review_legal\nREVISION: 1")
    assert passed["status"] == "approved"


@pytest.mark.asyncio
async def test_stub_claims_emits_disclosure():
    llm = StubLLM()
    data = await llm.complete_json(system="", user="INTENT: review_claims\nREVISION: 1")
    assert any(i.get("required_disclosure") for i in data["issues"])


def test_stub_provider_builds_stub():
    llm = build_llm(Settings(MB_LLM_PROVIDER="stub"))
    assert isinstance(llm, StubLLM)


def test_ollama_falls_back_to_stub_when_unreachable():
    # Point at a dead port so the reachability probe fails fast.
    llm = build_llm(Settings(MB_LLM_PROVIDER="ollama",
                             MB_OLLAMA_BASE_URL="http://localhost:1"))
    assert isinstance(llm, StubLLM)


def test_anthropic_without_key_falls_back_to_stub():
    llm = build_llm(Settings(MB_LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY=""))
    assert isinstance(llm, StubLLM)


def test_ollama_builds_when_available(monkeypatch):
    monkeypatch.setattr(OllamaLLM, "is_available", staticmethod(lambda *a, **k: True))
    llm = build_llm(Settings(MB_LLM_PROVIDER="ollama"))
    assert isinstance(llm, OllamaLLM)
