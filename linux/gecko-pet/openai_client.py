"""
온라인 LLM(OpenAI) 클라이언트 (기획서 9단계 확장: 로컬/온라인 선택 가능하게).

ollama_client.py 와 동일한 형태의 인터페이스(chat(messages, model, timeout))를 제공해서,
chat_window.py 에서 로컬(Ollama)과 온라인(OpenAI) 중 상황에 따라 골라 쓸 수 있게 합니다.

API 키는 환경변수 OPENAI_API_KEY 에서 읽습니다. (코드에 직접 키를 적지 않기 위함)
    Windows: setx OPENAI_API_KEY "sk-..." (설정 후 터미널 재시작)
    리눅스:  ~/.profile 에 export OPENAI_API_KEY="sk-..." 추가 후 다시 로그인
키가 없으면 대화를 시도하는 시점에 안내 메시지와 함께 OpenAIError 를 던집니다.
"""

import json
import os
import urllib.error
import urllib.request

API_URL = "https://api.openai.com/v1/chat/completions"

# 기본 모델. 다른 모델을 쓰고 싶으면 이 값만 바꾸면 됩니다.
DEFAULT_MODEL = "gpt-4o-mini"


class OpenAIError(Exception):
    pass


def has_api_key():
    return bool(os.environ.get("OPENAI_API_KEY"))


def chat(messages, model=DEFAULT_MODEL, timeout=60):
    """messages: [{"role": "system"/"user"/"assistant", "content": "..."}] 형식의 리스트.
    성공하면 어시스턴트의 답변 문자열을 반환하고, 실패하면 OpenAIError 를 던집니다."""

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise OpenAIError(
            "OpenAI API 키가 설정되어 있지 않아요. 환경변수 OPENAI_API_KEY를 설정한 뒤 "
            "게코 펫을 다시 실행해주세요."
        )

    payload = json.dumps(
        {"model": model, "messages": messages, "temperature": 0.8}
    ).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8")
        except Exception:
            pass
        raise OpenAIError(
            f"OpenAI 호출이 실패했어요 (HTTP {e.code}). API 키나 사용량 한도를 확인해주세요. {body}"
        ) from e
    except urllib.error.URLError as e:
        raise OpenAIError(f"인터넷 연결을 확인해주세요. (원본 오류: {e})") from e
    except TimeoutError as e:
        raise OpenAIError("OpenAI 응답이 너무 오래 걸려요 (시간 초과).") from e
    except Exception as e:  # noqa: BLE001
        raise OpenAIError(f"OpenAI 호출 중 오류가 발생했어요: {e}") from e

    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise OpenAIError(f"OpenAI 응답 형식을 이해하지 못했어요: {data}") from e
