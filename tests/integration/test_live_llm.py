"""One real LLM round trip (function calling included). Off by default so CI and normal
test runs never spend API quota: needs GEMINI_API_KEY and FFPROJ_LIVE_LLM=1.

    FFPROJ_LIVE_LLM=1 pytest tests/integration/test_live_llm.py
"""

import os

import pytest

from ffproj.advisor import chat, llm
from ffproj.config import get_settings
from tests.test_api import AdvisorFakeService

pytestmark = pytest.mark.integration


@pytest.fixture
def provider():
    if os.environ.get("FFPROJ_LIVE_LLM") != "1":
        pytest.skip("set FFPROJ_LIVE_LLM=1 to call the real LLM")
    st = get_settings()
    if not st.gemini_api_key:
        pytest.skip("no GEMINI_API_KEY")
    return llm.GeminiProvider(st.gemini_api_key, st.gemini_model)


def test_gemini_calls_a_tool_and_answers_from_its_result(provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "advisor_sims", 1500)
    tools = chat.AdvisorTools(AdvisorFakeService(), "T0")
    try:
        r = chat.answer(provider, tools, "Should I start a_rb3 or a_wr3 this week?")
    except llm.LLMBusy:
        pytest.skip("Gemini is rate limited right now")
    assert r["tools_used"], "expected the model to call a tool"
    assert r["reply"]
