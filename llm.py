"""
선택 기능: 내 PC 에서 돌아가는 로컬 LLM 에게 물어보기 (기본 꺼짐).

- Ollama (http://localhost:11434, /api/chat) 와 LM Studio 같은 OpenAI 호환 서버 (주소가 /v1 로 끝남) 를 씀
- 대화가 PC 밖으로 나가지 않도록 내 PC 주소(localhost·127.0.0.1·::1)만 받음
- 규칙으로 알아듣지 못한 말만 보냄. 할 일·메모 같은 명령은 지금처럼 바로 처리
- Ollama 는 모델을 GPU 메모리에 처음 올릴 때가 가장 느림 (이 PC GTX 1660 Ti: 올리기 78초, 대답 1초 안팎).
  그래서 켤 때 미리 올려 두고(warm), 물어볼 때마다 KEEP_ALIVE 동안 내리지 말라고 함
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from net import NetError

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
TIMEOUT = 180                     # 처음 모델을 올릴 때는 CPU 에서 오래 걸림
KEEP_ALIVE = "30m"                # 마지막으로 물은 뒤 이만큼 GPU 메모리에 둠 (Ollama)
MAX_TURNS = 8                     # 앞의 대화를 이만큼까지 같이 보냄
SYSTEM = ("너는 사용자의 바탕화면에 사는 데스크톱 펫 '{name}'이야. 맡은 일: {role}. "
          "한국어로 친근하고 짧게(5문장 이내) 대답해. 모르는 건 모른다고 말해. "
          "사용자가 할 일 추가·메모·알림 같은 앱 기능을 부탁할 때만, 그건 '할 일 추가: …'처럼 다시 말하면 된다고 알려 줘.")
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 로컬이라 프록시를 거치지 않음


def check_url(url):
    """로컬 주소만 받음. 돌려줌: (정리한 주소, OpenAI 호환인가)."""
    url = (url or "").strip().rstrip("/")
    if not url:
        raise NetError("로컬 AI 주소가 비어 있어요.")
    if "://" not in url:
        url = "http://" + url
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or (u.hostname or "").lower() not in LOCAL_HOSTS:
        raise NetError("로컬 AI 는 내 PC 주소(localhost)만 쓸 수 있어요. 예: http://localhost:11434")
    return url, u.path.endswith("/v1")


def _call(url, data=None, timeout=TIMEOUT):
    req = urllib.request.Request(url, data=json.dumps(data).encode("utf-8") if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with _opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:200]
        raise NetError(f"로컬 AI 가 오류를 돌려줬어요 ({e.code}). {body}".strip())
    except TimeoutError:
        raise NetError(f"로컬 AI 가 {timeout}초 안에 대답하지 못했어요. 더 작은 모델을 쓰거나 잠시 뒤 다시 물어봐 주세요.")
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise NetError(f"로컬 AI 가 {timeout}초 안에 대답하지 못했어요. 더 작은 모델을 쓰거나 잠시 뒤 다시 물어봐 주세요.")
        raise NetError("로컬 AI 서버에 연결하지 못했어요. Ollama(또는 LM Studio)가 켜져 있는지 봐 주세요.")
    except OSError:
        raise NetError("로컬 AI 서버에 연결하지 못했어요. Ollama(또는 LM Studio)가 켜져 있는지 봐 주세요.")
    except ValueError:
        raise NetError("로컬 AI 대답을 읽지 못했어요.")


def models(url):
    base, openai = check_url(url)
    if openai:
        return [m.get("id", "") for m in _call(base + "/models", timeout=5).get("data", []) if m.get("id")]
    return [m.get("name", "") for m in _call(base + "/api/tags", timeout=5).get("models", []) if m.get("name")]


def pick_model(url, model):
    if model:
        return model
    names = models(url)
    if not names:
        raise NetError("로컬 AI 서버에 받아 둔 모델이 없어요. 예: 'ollama pull llama3.2'")
    return names[0]


def history(chat_log, me, limit=MAX_TURNS):
    """펫 대화 기록 [(말한 이 또는 None=사용자, 글)] -> LLM 메시지 (방금 한 질문 포함)."""
    out = []
    for who, text in chat_log[-limit:]:
        if text.startswith("🤖 "):                       # '물어보는 중' 같은 안내는 빼고
            continue
        out.append({"role": "user" if who is None else "assistant", "content": text})
    return out


def ask(url, model, messages, name="펫", role="친구", stop=None):
    """돌려줌: (대답, 쓴 모델)."""
    base, openai = check_url(url)
    model = pick_model(url, model)
    msgs = [{"role": "system", "content": SYSTEM.format(name=name, role=role)}] + messages
    if openai:
        data = _call(base + "/chat/completions", {"model": model, "messages": msgs, "stream": False})
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise NetError("로컬 AI 대답을 읽지 못했어요.")
    else:
        body = {"model": model, "messages": msgs, "stream": False, "think": False, "keep_alive": KEEP_ALIVE}   # 생각 과정은 건너뛰어 빨리
        try:
            data = _call(base + "/api/chat", body)
        except NetError as e:
            if "think" not in str(e).lower():
                raise
            body.pop("think")                               # 'think' 를 모르는 모델·서버
            data = _call(base + "/api/chat", body)
        text = (data.get("message") or {}).get("content", "")
    if stop is not None and stop.is_set():
        return None, model
    text = strip_think(text).strip()
    if not text:
        raise NetError("로컬 AI 가 빈 대답을 했어요.")
    return text, model


def warm(url, model):
    """모델을 미리 GPU 메모리에 올려 둠 (첫 질문이 느리지 않게). 돌려줌: (쓴 모델, 걸린 초)."""
    import time
    base, openai = check_url(url)
    model = pick_model(url, model)
    if openai:                                          # LM Studio 등은 서버가 알아서 올려 둠
        return model, 0.0
    t = time.time()
    _call(base + "/api/generate", {"model": model, "keep_alive": KEEP_ALIVE})
    return model, time.time() - t


def loaded(url):
    """지금 GPU·메모리에 올라가 있는 모델 이름들 (Ollama). 모르면 []."""
    try:
        base, openai = check_url(url)
        if openai:
            return []
        return [m.get("name", "") for m in _call(base + "/api/ps", timeout=3).get("models", [])]
    except NetError:
        return []


def strip_think(text):
    """생각 과정을 <think>...</think> 로 내보내는 모델은 그 부분을 뺌."""
    while "<think>" in text and "</think>" in text:
        a, b = text.index("<think>"), text.index("</think>") + len("</think>")
        text = text[:a] + text[b:]
    return text
