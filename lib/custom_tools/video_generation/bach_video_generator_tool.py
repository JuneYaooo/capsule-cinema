"""Official Bach 1.0 video-generation adapter (https://bach.art/docs).

Create ``POST /video/v2`` -> poll ``GET /video/v2/{task_id}`` -> download ``video_url``.
Local reference media goes through Bach's own ``/batch-upload`` endpoint, so no
separate object store is needed.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, Type

import requests
from pydantic import BaseModel, Field

from custom_tools.audio_generation.base_tool_compat import BaseTool
from .output_dir_utils import default_video_output_dir, resolve_video_output_dir
from .transient_http import retry_transient


DEFAULT_BACH_BASE_URL = "https://api-gen-na.bach.art/api/vdr"
DEFAULT_BACH_MODEL = "Bach-1.0-Pro"
DEFAULT_OUTPUT_DIR = default_video_output_dir("bach")
BACH_MODELS = {name.lower(): name for name in ("Bach-1.0-Pro", "Bach-1.0-Pro-Ads", "Bach-1.0-Pro-Film")}
BACH_RATIOS = {"4:3", "3:4", "16:9", "9:16", "21:9", "1:1", "auto"}
BACH_RESOLUTIONS = {"480p", "1080p", "4k"}
_TASKS = {"text_to_video": "t2v", "image_to_video": "i2v", "first_last_frame": "i2v", "multimodal": "r2v"}
_MB = 1024 * 1024
_MEDIA_LIMITS = {"image": 10 * _MB, "video": 30 * _MB, "audio": 15 * _MB}
_MEDIA_SUFFIXES = {
    "image": {".jpg", ".jpeg", ".png", ".webp"},
    "video": {".mp4", ".mov"},
    "audio": {".wav", ".mp3"},
}


class BachVideoSchema(BaseModel):
    prompt: str = Field(
        ..., description="Video prompt, maximum 6500 characters; multimodal cites media as @Image1, @Video1, @Audio1"
    )
    generation_type: str = Field(
        "text_to_video", description="text_to_video, image_to_video, first_last_frame, or multimodal"
    )
    output_dir: str = Field(DEFAULT_OUTPUT_DIR, description="Local output directory")
    output_path: Optional[str] = Field(None, description="Exact local output path")
    image_path: Optional[str] = Field(None, description="First frame for image_to_video")
    start_image_path: Optional[str] = Field(None, description="First frame for first_last_frame")
    end_image_path: Optional[str] = Field(None, description="Last frame for first_last_frame")
    images: Optional[list[str]] = Field(None, description="[first, last] frames for first_last_frame")
    image_paths: Optional[list[str]] = Field(None, description="Multimodal reference images, in @ImageN order")
    video_paths: Optional[list[str]] = Field(None, description="Multimodal reference videos; their seconds are billed")
    audio_paths: Optional[list[str]] = Field(None, description="Multimodal reference audio, in @AudioN order")
    aspect_ratio: str = Field("9:16", description="4:3, 3:4, 16:9, 9:16, 21:9, 1:1, or auto; frame modes are always auto")
    resolution: str = Field("1080p", description="480p, 1080p, or 4k")
    duration: float = Field(5, description="5-16 seconds, 4-30 for multimodal; billed rounded up")
    generate_audio: bool = Field(False, description="Keep the provider audio track")
    seed: Optional[int] = Field(None, description="1-100000")
    model: Optional[str] = Field(None, description="Bach-1.0-Pro, Bach-1.0-Pro-Ads, or Bach-1.0-Pro-Film")
    poll_interval: int = Field(10, description="Task polling interval in seconds")
    max_wait: int = Field(1800, description="Maximum task wait in seconds")
    resume_task_id: Optional[str] = Field(None, description="Continue a submitted task instead of paying for a new one")


def build_bach_payload(
    *,
    prompt: str,
    generation_type: str = "text_to_video",
    model: str = DEFAULT_BACH_MODEL,
    first_frame: Optional[str] = None,
    last_frame: Optional[str] = None,
    image_paths: Optional[Sequence[str]] = None,
    video_paths: Optional[Sequence[str]] = None,
    audio_paths: Optional[Sequence[str]] = None,
    aspect_ratio: str = "9:16",
    resolution: str = "1080p",
    duration: float | str = 5,
    generate_audio: bool = False,
    seed: Optional[int] = None,
) -> dict[str, Any]:
    """Validate a request against the documented limits. Media values are kept as given."""

    prompt = str(prompt or "").strip()
    if not prompt or len(prompt) > 6500:
        raise ValueError("prompt must be 1 to 6500 characters")
    if generation_type not in _TASKS:
        raise ValueError(f"Unsupported generation_type: {generation_type}")
    if str(model).lower() not in BACH_MODELS:
        raise ValueError(f"Unsupported Bach model: {model}; choose from {', '.join(BACH_MODELS.values())}")
    if aspect_ratio not in BACH_RATIOS:
        raise ValueError(f"Unsupported Bach aspect_ratio: {aspect_ratio}")
    resolution = str(resolution).strip().lower()
    if resolution not in BACH_RESOLUTIONS:
        raise ValueError(f"Unsupported Bach resolution: {resolution}")
    if seed is not None and not 1 <= int(seed) <= 100000:
        raise ValueError("seed must be from 1 to 100000")

    multimodal = generation_type == "multimodal"
    seconds = float(str(duration).strip().lower().removesuffix("s"))
    low, high = (4, 30) if multimodal else (5, 16)
    if not low <= seconds <= high:
        raise ValueError(f"{generation_type} duration must be from {low} to {high} seconds")

    references = [("image", value) for value in image_paths or []]
    references += [("video", value) for value in video_paths or []]
    references += [("audio", value) for value in audio_paths or []]
    frames = bool(first_frame or last_frame)
    if references and not multimodal:
        raise ValueError("Reference media requires generation_type=multimodal")
    if frames and generation_type in {"text_to_video", "multimodal"}:
        raise ValueError(f"{generation_type} does not accept first or last frames")
    if generation_type == "image_to_video" and (not first_frame or last_frame):
        raise ValueError("image_to_video requires exactly one first-frame image")
    if generation_type == "first_last_frame" and not (first_frame and last_frame):
        raise ValueError("first_last_frame requires both first and last frame images")

    body: dict[str, Any] = {
        "task": _TASKS[generation_type],
        "prompt": prompt,
        "duration": int(seconds) if seconds.is_integer() else seconds,
        "resolution": resolution,
        "generate_audio": bool(generate_audio),
    }
    if seed is not None:
        body["seed"] = int(seed)
    if frames:
        body["image_url"] = first_frame
        if last_frame:
            body["end_image_url"] = last_frame
    else:
        body["aspect_ratio"] = aspect_ratio
    if multimodal:
        counts = {kind: sum(1 for item, _ in references if item == kind) for kind in _MEDIA_LIMITS}
        max_items, max_images = (18, 16) if seconds > 16 else (12, 9)
        if not counts["image"] and not counts["video"]:
            raise ValueError("multimodal requires at least one reference image or video")
        if counts["image"] > max_images or counts["video"] > 3 or counts["audio"] > 3 or len(references) > max_items:
            raise ValueError(f"multimodal accepts at most {max_images} images, 3 videos, 3 audio clips, {max_items} in total")
        body["reference_inputs"] = [{"type": kind, "url": value} for kind, value in references]
    return {"model_name": BACH_MODELS[str(model).lower()], "input": body}


def _is_url(value: str) -> bool:
    return value.startswith(("https://", "http://"))


def _media_slots(body: dict[str, Any]) -> list[tuple[dict[str, Any], str, str]]:
    """Every (container, key, kind) in the request that holds a media location."""
    slots = [(body, key, "image") for key in ("image_url", "end_image_url") if body.get(key)]
    return slots + [(item, "url", item["type"]) for item in body.get("reference_inputs", [])]


def _check_local_media(value: str, kind: str) -> Path:
    source = Path(value).expanduser()
    if not source.is_file():
        raise ValueError(f"Reference media does not exist: {source}")
    if source.suffix.lower() not in _MEDIA_SUFFIXES[kind]:
        raise ValueError(f"Unsupported Bach {kind} format: {source.suffix or '<none>'}")
    if source.stat().st_size > _MEDIA_LIMITS[kind]:
        raise ValueError(f"Bach {kind} reference exceeds {_MEDIA_LIMITS[kind] // _MB} MB: {source.name}")
    return source


def _response_data(response: requests.Response, step: str) -> dict[str, Any]:
    """Return ``data`` or raise ValueError with the provider's code and message."""
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    if response.status_code >= 400 or payload.get("code") != 200:
        raise ValueError(
            f"{step} failed: HTTP {response.status_code}, code {payload.get('code')}: {_redact(payload.get('message'))}"
        )
    data = payload.get("data")
    return data if isinstance(data, dict) else {}


def _redact(message: Any) -> str:
    return re.sub(r"https?://\S+", "[redacted-url]", str(message or ""))[:300]


def _upload(paths: list[Path], *, base_url: str, headers: dict[str, str], timeout: int, max_wait: int = 300) -> list[str]:
    """Upload local files in one batch and return their CDN URLs in the same order."""
    files = [("files", (path.name, path.read_bytes())) for path in paths]
    created = requests.post(f"{base_url}/batch-upload/commit", headers=headers, files=files, timeout=timeout)
    batch_id = _response_data(created, "reference upload").get("batch_id")
    started = time.monotonic()
    while time.monotonic() - started <= max_wait:
        queried = retry_transient(
            lambda: requests.get(f"{base_url}/batch-upload/status/{batch_id}", headers=headers, timeout=timeout)
        )
        data = _response_data(queried, "reference upload status")
        # A finished batch can still hold failed items, so each result is checked.
        if data.get("status") in {"TASK_SUCCEEDED", "TASK_FAILED"}:
            results = {item.get("index"): item for item in data.get("results") or []}
            urls = [(results.get(index) or {}).get("image_url") for index in range(len(paths))]
            failed = [path.name for path, url in zip(paths, urls) if not url]
            if failed:
                raise ValueError("Bach rejected reference media: " + ", ".join(failed))
            return urls
        time.sleep(3)
    raise ValueError("reference upload timed out")


def _download(url: str, destination: Path, *, timeout: int) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(url, stream=True, timeout=timeout)
    response.raise_for_status()
    with destination.open("wb") as handle:
        for chunk in response.iter_content(chunk_size=_MB):
            if chunk:
                handle.write(chunk)


class Bach10VideoGeneratorTool(BaseTool):
    name: str = "Bach 1.0 video generator"
    description: str = "Generate official Bach 1.0 videos from text, frames, or image/video/audio references."
    args_schema: Type[BaseModel] = BachVideoSchema

    @staticmethod
    def _payload(params: dict[str, Any]) -> dict[str, Any]:
        generation_type = params.get("generation_type") or "text_to_video"
        images = list(params.get("images") or [])
        image_paths = list(params.get("image_paths") or [])
        first = params.get("image_path") or params.get("start_image_path")
        last = params.get("end_image_path")
        if generation_type == "multimodal":
            image_paths = ([first] if first else []) + image_paths + images
            first = None
        elif images:
            first = first or images[0]
            last = last or (images[1] if len(images) > 1 else None)
        return build_bach_payload(
            prompt=params.get("prompt") or "",
            generation_type=generation_type,
            model=params.get("model") or os.getenv("BACH_VIDEO_MODEL") or DEFAULT_BACH_MODEL,
            first_frame=first,
            last_frame=last,
            image_paths=image_paths,
            video_paths=params.get("video_paths"),
            audio_paths=params.get("audio_paths"),
            aspect_ratio=params.get("aspect_ratio") or "9:16",
            resolution=params.get("resolution") or "1080p",
            duration=params.get("duration") or 5,
            generate_audio=bool(params.get("generate_audio")),
            seed=params.get("seed"),
        )

    def preflight(self, params: dict[str, Any]) -> dict[str, Any]:
        """What this tool would send for a job, without sending it."""
        return {"resolution": self._payload(params)["input"]["resolution"]}

    def _run(
        self,
        prompt: str = "",
        generation_type: str = "text_to_video",
        output_dir: str = DEFAULT_OUTPUT_DIR,
        output_path: Optional[str] = None,
        image_path: Optional[str] = None,
        start_image_path: Optional[str] = None,
        end_image_path: Optional[str] = None,
        images: Optional[list[str]] = None,
        image_paths: Optional[list[str]] = None,
        video_paths: Optional[list[str]] = None,
        audio_paths: Optional[list[str]] = None,
        aspect_ratio: str = "9:16",
        resolution: str = "1080p",
        duration: float | str = 5,
        generate_audio: bool = False,
        seed: Optional[int] = None,
        model: Optional[str] = None,
        poll_interval: int = 10,
        max_wait: int = 1800,
        resume_task_id: Optional[str] = None,
        on_task_id: Optional[Callable[[str], None]] = None,
        **extra: Any,
    ) -> dict[str, Any]:
        api_key = os.getenv("BACH_API_KEY", "").strip()
        if not api_key:
            return {"success": False, "error": "Missing required env var: BACH_API_KEY"}
        unsupported = sorted(name for name, value in extra.items() if value is not None)
        if unsupported:
            return {"success": False, "error": "Bach does not support: " + ", ".join(unsupported)}

        base_url = (os.getenv("BACH_BASE_URL") or DEFAULT_BACH_BASE_URL).rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}"}
        task_id = str(resume_task_id or "")
        stage = "query" if task_id else "validate"
        payload: dict[str, Any] = {}
        try:
            timeout = max(1, int(os.getenv("BACH_TIMEOUT_SECONDS", "300")))
            if not task_id:
                payload = self._payload({
                    "prompt": prompt, "generation_type": generation_type, "image_path": image_path,
                    "start_image_path": start_image_path, "end_image_path": end_image_path, "images": images,
                    "image_paths": image_paths, "video_paths": video_paths, "audio_paths": audio_paths,
                    "aspect_ratio": aspect_ratio, "resolution": resolution, "duration": duration,
                    "generate_audio": generate_audio, "seed": seed, "model": model,
                })
                local = [slot for slot in _media_slots(payload["input"]) if not _is_url(slot[0][slot[1]])]
                if local:
                    paths = [_check_local_media(holder[key], kind) for holder, key, kind in local]
                    stage = "upload"
                    urls = _upload(paths, base_url=base_url, headers=headers, timeout=timeout)
                    for (holder, key, _), url in zip(local, urls):
                        holder[key] = url
                stage = "submit"  # billed on success, so never retried automatically
                created = requests.post(f"{base_url}/video/v2", headers=headers, json=payload, timeout=timeout)
                task_id = str(_response_data(created, "create").get("task_id") or "")
                if not task_id:
                    return {"success": False, "error": "Bach response did not contain task_id"}
                if on_task_id:
                    on_task_id(task_id)
                stage = "query"

            started = time.monotonic()
            task: dict[str, Any] = {}
            status = ""
            while time.monotonic() - started <= max(1, int(max_wait)):
                queried = retry_transient(
                    lambda: requests.get(f"{base_url}/video/v2/{task_id}", headers=headers, timeout=timeout)
                )
                task = _response_data(queried, "query")
                status = str(task.get("status") or "")
                if status in {"TASK_SUCCEEDED", "TASK_FAILED"}:
                    break
                time.sleep(max(1, int(poll_interval)))
            if status == "TASK_FAILED":
                return {
                    "success": False,
                    "error": f"Bach task failed: {_redact(task.get('message'))}",
                    "task_id": task_id,
                }
            if status != "TASK_SUCCEEDED" or not task.get("video_url"):
                return {
                    "success": False,
                    "error": f"Bach task not finished (status={status or 'unknown'}); continue with resume_task_id",
                    "task_id": task_id,
                    "resumable": True,
                }

            resolved_dir = resolve_video_output_dir(output_dir, output_path, DEFAULT_OUTPUT_DIR, ())
            destination = Path(output_path).expanduser() if output_path else Path(resolved_dir) / f"bach_{task_id}.mp4"
            stage = "download"
            retry_transient(lambda: _download(task["video_url"], destination, timeout=timeout))
            result = {
                "success": True,
                "provider": "bach_official",
                "task_id": task_id,
                "output_path": str(destination),
                "usage": task.get("usage") or {},
            }
            if payload:
                result.update(
                    model=payload["model_name"],
                    generation_type=generation_type,
                    resolution=payload["input"]["resolution"],
                    duration=payload["input"]["duration"],
                )
            return result
        except (ValueError, requests.RequestException, OSError) as exc:
            detail = str(exc) if isinstance(exc, ValueError) else exc.__class__.__name__
            return {
                "success": False,
                "error": f"Bach video error at {stage}: {detail}",
                "stage": stage,
                "task_id": task_id or None,
                "resumable": bool(task_id),
            }


__all__ = ["Bach10VideoGeneratorTool", "BachVideoSchema", "build_bach_payload"]
