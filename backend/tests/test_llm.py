"""Step 5.4 — LLM providers (app/rag/llm.py), against a fake HTTP server: no real model is called."""

import json

import httpx2 as httpx
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.rag.llm import FakeLLM, GeminiLLM, LLMError, OllamaLLM, get_llm

SYSTEM, MESSAGES = "Rules here.", [{"role": "user", "content": "Earlier question"}, {"role": "assistant", "content": "Earlier answer"},
                                   {"role": "user", "content": "QUESTION: notice?"}]


def settings(**changes):
    return get_settings().model_copy(update=changes)


def ollama(handler) -> OllamaLLM:
    s = settings(llm_model="llama3.2")
    return OllamaLLM(s, httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler)))


def gemini(handler, key="test-key-123") -> GeminiLLM:
    s = settings(gemini_api_key=SecretStr(key), gemini_model="gemini-test")
    return GeminiLLM(s, httpx.Client(base_url=GeminiLLM.BASE_URL, transport=httpx.MockTransport(handler),
                                     headers={"x-goog-api-key": key}))


# ---------- Ollama ----------


def test_ollama_generate_sends_rules_first_and_returns_the_answer():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(path=request.url.path, body=json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "Two (2) months [1]."}})

    assert ollama(handler).generate(SYSTEM, MESSAGES) == "Two (2) months [1]."
    body = seen["body"]
    assert seen["path"] == "/api/chat" and body["model"] == "llama3.2" and body["stream"] is False
    assert body["messages"][0] == {"role": "system", "content": SYSTEM} and body["messages"][1:] == MESSAGES
    assert body["options"] == {"temperature": 0.1, "num_predict": 600, "num_ctx": 4096}


def test_ollama_stream_yields_pieces():
    lines = [{"message": {"content": "Two "}}, {"message": {"content": "months"}}, {"message": {"content": " [1]."}, "done": True}]

    def handler(request):
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    assert list(ollama(handler).stream(SYSTEM, MESSAGES)) == ["Two ", "months", " [1]."]


@pytest.mark.parametrize(("response", "code", "words"), [
    (httpx.Response(404, json={"error": "model 'llama3.2' not found"}), "LLM_MODEL_MISSING", "ollama pull llama3.2"),
    (httpx.Response(500, text="boom"), "LLM_ERROR", "could not answer"),
])
def test_ollama_errors(response, code: str, words: str):
    llm = ollama(lambda request: response)
    with pytest.raises(LLMError) as err:
        llm.generate(SYSTEM, MESSAGES)
    assert err.value.code == code and words in err.value.message
    with pytest.raises(LLMError) as err:
        list(llm.stream(SYSTEM, MESSAGES))
    assert err.value.code == code


def test_ollama_not_running_and_too_slow():
    def refused(request):
        raise httpx.ConnectError("Connection refused")

    def slow(request):
        raise httpx.ReadTimeout("timed out")

    with pytest.raises(LLMError) as err:
        ollama(refused).generate(SYSTEM, MESSAGES)
    assert err.value.code == "LLM_UNAVAILABLE" and "ollama serve" in err.value.message
    with pytest.raises(LLMError) as err:
        list(ollama(slow).stream(SYSTEM, MESSAGES))
    assert err.value.code == "LLM_TIMEOUT"


def test_ollama_error_in_the_middle_of_a_stream():
    def handler(request):
        return httpx.Response(200, content=b'{"message": {"content": "Two"}}\n{"error": "out of memory"}\n')

    pieces, llm = [], ollama(handler)
    with pytest.raises(LLMError) as err:
        for p in llm.stream(SYSTEM, MESSAGES):
            pieces.append(p)
    assert pieces == ["Two"] and err.value.code == "LLM_ERROR" and "memory" not in err.value.message  # details stay in the log


# ---------- Gemini ----------


def test_gemini_key_goes_in_a_header_not_the_url():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(url=str(request.url), key=request.headers.get("x-goog-api-key"), body=json.loads(request.content))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Two months [1]."}]}}]})

    assert gemini(handler).generate(SYSTEM, MESSAGES) == "Two months [1]."
    assert seen["key"] == "test-key-123" and "test-key-123" not in seen["url"]
    assert seen["url"].endswith("/models/gemini-test:generateContent")
    body = seen["body"]
    assert body["systemInstruction"] == {"parts": [{"text": SYSTEM}]}
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]  # Gemini calls the assistant "model"


def test_gemini_stream_reads_server_sent_events():
    events = [{"candidates": [{"content": {"parts": [{"text": "Two "}]}}]}, {"candidates": [{"content": {"parts": [{"text": "months"}]}}]}]

    def handler(request):
        assert request.url.params["alt"] == "sse"
        return httpx.Response(200, content="".join(f"data: {json.dumps(e)}\r\n\r\n" for e in events).encode())

    assert list(gemini(handler).stream(SYSTEM, MESSAGES)) == ["Two ", "months"]


@pytest.mark.parametrize(("status", "code"), [(403, "LLM_NOT_CONFIGURED"), (429, "LLM_BUSY"), (500, "LLM_ERROR")])
def test_gemini_errors(status: int, code: str):
    with pytest.raises(LLMError) as err:
        gemini(lambda request: httpx.Response(status, text="details")).generate(SYSTEM, MESSAGES)
    assert err.value.code == code


def _refused(request):
    raise httpx.ConnectError("Connection refused")


def _slow(request):
    raise httpx.ReadTimeout("timed out")


@pytest.mark.parametrize("call", ["generate", "stream"])
def test_network_failures_give_a_clear_code_for_both_calls(call: str):
    """Step 8.2: every network failure becomes LLM_UNAVAILABLE / LLM_TIMEOUT, for both providers and both calls."""
    run = (lambda llm: llm.generate(SYSTEM, MESSAGES)) if call == "generate" else (lambda llm: list(llm.stream(SYSTEM, MESSAGES)))
    for make in (ollama, gemini):
        for handler, code in ((_refused, "LLM_UNAVAILABLE"), (_slow, "LLM_TIMEOUT")):
            with pytest.raises(LLMError) as err:
                run(make(handler))
            assert err.value.code == code, (make.__name__, handler.__name__)
    with pytest.raises(LLMError) as err:
        run(gemini(_refused))
    assert "ollama" not in err.value.message.lower()  # a Gemini user isn't told to start Ollama


@pytest.mark.parametrize(("status", "code"), [(403, "LLM_NOT_CONFIGURED"), (429, "LLM_BUSY"), (500, "LLM_ERROR")])
def test_gemini_stream_errors_are_read_before_streaming(status: int, code: str):
    pieces = []
    with pytest.raises(LLMError) as err:
        for p in gemini(lambda request: httpx.Response(status, text="details")).stream(SYSTEM, MESSAGES):
            pieces.append(p)
    assert err.value.code == code and pieces == []


def test_gemini_stream_skips_empty_and_non_data_lines():
    body = ': keep-alive\r\n\r\ndata: {"candidates": []}\r\n\r\ndata: {"candidates": [{"content": {"parts": [{"text": "Yes"}]}}]}\r\n\r\n'
    assert list(gemini(lambda request: httpx.Response(200, content=body.encode())).stream(SYSTEM, MESSAGES)) == ["Yes"]


def test_gemini_needs_a_key():
    with pytest.raises(LLMError) as err:
        GeminiLLM(settings(gemini_api_key=None))
    assert err.value.code == "LLM_NOT_CONFIGURED" and "GEMINI_API_KEY" in err.value.message


# ---------- choosing a provider ----------


def test_get_llm_by_provider():
    assert isinstance(get_llm(settings(llm_provider="ollama")), OllamaLLM)
    assert isinstance(get_llm(settings(llm_provider="fake")), FakeLLM)
    with pytest.raises(LLMError):
        get_llm(settings(llm_provider="gemini", gemini_api_key=None))
    with pytest.raises(LLMError) as err:
        get_llm(settings(llm_provider="openai"))  # model_copy skips validation; get_llm still refuses
    assert "Unknown LLM_PROVIDER" in err.value.message


def test_fake_llm_records_prompts_and_streams():
    fake = FakeLLM(["First [1].", "Second [2]."])
    assert fake.generate("s", [{"role": "user", "content": "q"}]) == "First [1]."
    assert "".join(fake.stream("s", [])) == "Second [2]."
    assert len(fake.calls) == 2 and fake.calls[0]["system"] == "s"


def test_json_schema_is_sent_to_both_providers():
    schema = {"type": "object", "properties": {"clause_type": {"type": "string", "enum": ["payment", "other"]}}}
    seen = {}

    def ollama_handler(request):
        seen["ollama"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"clause_type": "payment"}'}})

    def gemini_handler(request):
        seen["gemini"] = json.loads(request.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"clause_type": "payment"}'}]}}]})

    assert ollama(ollama_handler).generate(SYSTEM, MESSAGES, json_schema=schema) == '{"clause_type": "payment"}'
    assert seen["ollama"]["format"] == schema and seen["ollama"]["options"]["temperature"] == 0  # repeatable
    gemini(gemini_handler).generate(SYSTEM, MESSAGES, json_schema=schema)
    config = seen["gemini"]["generationConfig"]
    assert config["responseSchema"] == schema and config["responseMimeType"] == "application/json" and config["temperature"] == 0
    ollama(ollama_handler).generate(SYSTEM, MESSAGES)
    assert "format" not in seen["ollama"]  # normal answers are free text
