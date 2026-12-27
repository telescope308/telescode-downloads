"""
로컬 Ollama 서버와 대화하기 위한 아주 작은 클라이언트.

Ollama가 로컬에서 켜져 있으면 (`ollama serve`, 보통 설치하면 자동으로 백그라운드 실행됨)
기본적으로 http://localhost:11434 에 API가 열려있습니다. 별도 라이브러리 없이
파이썬 표준 라이브러리(urllib)만으로 호출합니다.
"""

import json
import urllib.error
import urllib.request

OLLAMA_HOST = "http://localhost:11434"
CHAT_URL = f"{OLLAMA_HOST}/api/chat"

# 사용자가 가지고 있다고 한 모델. 다른 모델을 쓰고 싶으면 이 값만 바꾸면 됩니다.
DEFAULT_MODEL = "gemma4:12b"


class OllamaError(Exception):
    pass


def chat(messages, model=DEFAULT_MODEL, timeout=120):
    """messages: [{"role": "system"/"user"/"assistant", "content": "..."}] 형식의 리스트.
    성공하면 어시스턴트의 답변 문자열을 반환하고, 실패하면 OllamaError 를 던집니다."""

    payload = json.dumps(
        {"model": model, "messages": messages, "stream": False}
    ).encode("utf-8")
    req = urllib.request.Request(
        CHAT_URL, data=payload, headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise OllamaError(
            "Ollama에 연결할 수 없어요. 'ollama serve'가 실행 중인지 확인해주세요. "
            f"(원본 오류: {e})"
        ) from e
    except TimeoutError as e:
        raise OllamaError("Ollama 응답이 너무 오래 걸려요 (시간 초과).") from e
    except Exception as e:  # noqa: BLE001 - 사용자에게 그대로 보여주기 위해 넓게 잡음
        raise OllamaError(f"Ollama 호출 중 오류가 발생했어요: {e}") from e

    if "error" in data:
        raise OllamaError(
            f"Ollama가 오류를 반환했어요: {data['error']}\n"
            f"모델 '{model}'이 설치되어 있는지 'ollama list'로 확인해보세요. "
            f"없으면 'ollama pull {model}' 로 받을 수 있어요."
        )

    try:
        return data["message"]["content"]
    except (KeyError, TypeError) as e:
        raise OllamaError(f"Ollama 응답 형식을 이해하지 못했어요: {data}") from e
