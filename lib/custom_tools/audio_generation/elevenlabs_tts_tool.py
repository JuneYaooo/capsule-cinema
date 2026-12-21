"""ElevenLabs v4 配音和音色克隆，官方接口，自带 key。

语言比 MiniMax 多（90 多种，含维吾尔语）。台词用目标语言自己的文字写。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Type

import requests
from pydantic import BaseModel, Field

from .base_tool_compat import BaseTool

_BASE_URL = "https://api.elevenlabs.io"
_MODEL = "eleven_v4"
_MAX_CHARACTERS = 2000
_DEFAULT_VOICE = "EXAVITQu4vr4xnSDxMaL"  # Sarah
_ALIASES = {
    "male_narrator": "onwK4e9ZLuTAKqWW03F9",  # Daniel
    "science_female": _DEFAULT_VOICE,
}


def _failure(error: str) -> dict:
    return {"success": False, "provider": "elevenlabs", "error": error}


def _request(path: str, **kwargs) -> requests.Response:
    base = (os.getenv("ELEVENLABS_BASE_URL") or _BASE_URL).strip().rstrip("/")
    return requests.post(f"{base}{path}", headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, timeout=180, **kwargs)


def _reason(response: requests.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    said = detail.get("message") or detail.get("status") if isinstance(detail, dict) else detail
    return f"ElevenLabs HTTP {response.status_code}: {str(said or '')[:300]}"


def synthesize_with_elevenlabs(text: str, output_path: str, voice_type: str = "", language: str = "") -> dict:
    """念一段 TEXT，写成 mp3。voice_type 是 ElevenLabs 音色 ID，language 是语言代码（如 ug）。"""

    if not os.getenv("ELEVENLABS_API_KEY"):
        return _failure("ELEVENLABS_API_KEY 未设置")
    if not text.strip() or len(text) > _MAX_CHARACTERS:
        return _failure(f"台词需要 1 到 {_MAX_CHARACTERS} 个字符")
    voice = str(voice_type or "").strip()
    body = {
        "model_id": _MODEL,
        "inputs": [{"text": text, "voice_id": _ALIASES.get(voice, voice) or _DEFAULT_VOICE}],
        **({"language_code": language} if language else {}),
    }
    try:
        response = _request("/v1/text-to-dialogue", params={"output_format": "mp3_44100_128"}, json=body)
    except requests.ConnectionError as exc:
        return _failure(f"网络异常: {exc}")
    except requests.RequestException:
        # The paid request may have arrived: never sent twice, never replaced by another provider.
        return _failure("ambiguous_provider_result")
    if response.status_code != 200:
        return _failure(_reason(response))
    if not response.content:
        return _failure("返回中没有音频")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(response.content)
    return {"success": True, "provider": "elevenlabs", "model": _MODEL, "output_path": str(out)}


def clone_voice(audio_path: str, name: str) -> str:
    """用一段只有人声的录音克隆音色，返回音色 ID。占用账号的一个音色位。"""

    path = Path(audio_path)
    with path.open("rb") as handle:
        response = _request("/v1/voices/add", data={"name": name}, files={"files": (path.name, handle)})
    if response.status_code != 200:
        raise RuntimeError(_reason(response))
    made = response.json()
    if made.get("requires_verification"):
        raise RuntimeError(f"这个音色要本人确认后才能用：{made.get('voice_id')}")
    return str(made["voice_id"])


class ElevenLabsVoiceCloneSchema(BaseModel):
    audio_path: str = Field(..., description="只有说话人声的录音，10 秒以上，最好 1 分钟左右")
    name: str = Field(..., description="音色名称，显示在 ElevenLabs 后台")


class ElevenLabsVoiceCloneTool(BaseTool):
    name: str = "ElevenLabs Voice Clone"
    description: str = "克隆一个说话人的音色，返回音色 ID，交给 UniversalTTSTool（provider=elevenlabs）的 voice_type 使用。"
    args_schema: Type[BaseModel] = ElevenLabsVoiceCloneSchema

    def _run(self, audio_path: str, name: str) -> Any:
        if not os.getenv("ELEVENLABS_API_KEY"):
            return _failure("ELEVENLABS_API_KEY 未设置")
        try:
            return {"success": True, "provider": "elevenlabs", "voice_id": clone_voice(audio_path, name)}
        except (OSError, RuntimeError, requests.RequestException) as exc:
            return _failure(str(exc))
