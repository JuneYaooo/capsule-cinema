# Public Channel Policy

The public repository uses an explicit allowlist. Public media-generation
integrations are limited to:

- official Volcengine Ark for image and video generation;
- official Bach API for text, frame, and multimodal-reference video;
- official MiniMax for H3 2K video and TTS;
- official Doubao for TTS;
- RunningHub workflow adapters as public, inspectable examples.

Local ffmpeg/Pillow processing, user-provided media, and capsule-packaged assets
are not cloud channels and remain available.

## Selection table

| Need | Public route | Required env |
| --- | --- | --- |
| Image generation | `VolcengineImageGeneratorTool` (Seedream 5.0 Pro) | `ARK_API_KEY` |
| Video generation | `Seedance20VideoGeneratorTool` (Seedance 2.0) | `ARK_API_KEY` |
| Explicit high-resolution video | `MiniMaxH3VideoGeneratorTool` (MiniMax H3, 2K) | `MINIMAX_API_KEY` |
| Bach video, including 480p previews | `Bach10VideoGeneratorTool` (Bach 1.0 Pro) | `BACH_API_KEY` |
| MiniMax narration | `UniversalTTSTool` with `provider=minimax` | `MINIMAX_API_KEY` |
| Languages MiniMax lacks (e.g. Uyghur), ElevenLabs cloned voices | `UniversalTTSTool` with `provider=elevenlabs` | `ELEVENLABS_API_KEY` |
| Doubao narration | `DoubaoTTSTool` or `UniversalTTSTool` with `provider=doubao` | `DOUBAO_TTS_API_KEY` |
| Action transfer | RunningHub example tools | `RUNNINGHUB_API_KEY` and workflow-specific values when required |
| MiniMax H3 FL2VA first/last-frame video | `RunningHubMiniMaxH3VideoGeneratorTool` | `RUNNINGHUB_API_KEY` |
| MiniMax H3 FL2VA multi-image video | `RunningHubMiniMaxH3MultiReferenceVideoGeneratorTool` | `RUNNINGHUB_API_KEY` |
| MiniMax H3 FL2VA text-to-video | `RunningHubMiniMaxH3TextToVideoGeneratorTool` | `RUNNINGHUB_API_KEY` |
| Lip sync | RunningHub example tools | `RUNNINGHUB_API_KEY` and workflow-specific values when required |
| BGM | user-provided local file or capsule asset | none |
| Subtitles, concat, QA | local tools | none |

## Public/runtime boundary

Public registries are `lib/config/tool_registry.yaml`,
`lib/config/tool_capabilities.yaml`, and `lib/config/env_registry.json`. A clean
clone must work without importing any unlisted adapter.

Additional providers are local-only. Put their registry records in
`local-channels/tool_registry.yaml` and
`local-channels/tool_capabilities.yaml`. The directory is ignored by Git and is
merged only at runtime. Credentials stay in `.env`; never put secret values or
private endpoints in a registry, capsule, manifest, log, or document.

Fallbacks are allowlist-bound. Failure may fall back to another listed public
tool, a user-provided/local-media edit, an explicitly configured local overlay,
or an honest blocker. Never select an unlisted cloud route silently.

The official defaults are `doubao-seedream-5-0-pro-260628` and
`doubao-seedance-2-0-260128`. Model environment variables are optional
overrides. Seedance 2.0 must be enabled on the account before use; lack of
balance, resource package, or model permission is a blocker rather than a
reason to switch providers silently.

The default complete-video route remains `seedance2.0` at `720p`. MiniMax H3
is an opt-in high-resolution route selected when the user explicitly requests
H3, Hailuo-03, 2K, or high resolution, or passes
`video_engine=minimax-h3`. The H3 V2 contract currently accepts only `2K`; it
does not expose a low-resolution H3 mode. An H3 run must fail honestly instead
of silently falling back to 720p or a static preview. The adapter supports
text-to-video, first-frame and first/last-frame image-to-video, and multimodal
image/video/audio references. It downloads expiring result URLs immediately
and keeps only the local path. Optional non-secret configuration variables are
`MINIMAX_VIDEO_BASE_URL`, `MINIMAX_VIDEO_MODEL`, and
`MINIMAX_VIDEO_TIMEOUT_SECONDS`. Official references:
[video guide](https://platform.minimaxi.com/docs/guides/video-generation.md),
[create](https://platform.minimaxi.com/docs/api-reference/video-generation-v2-create.md),
[query](https://platform.minimaxi.com/docs/api-reference/video-generation-v2-query.md),
[list](https://platform.minimaxi.com/docs/api-reference/video-generation-v2-list.md), and
[cancel/delete](https://platform.minimaxi.com/docs/api-reference/video-generation-v2-delete.md).

Bach is selected by naming `bach-1.0-pro`, and it may also serve a role or an
engine fallback when `BACH_API_KEY` is configured. Each user supplies their own
key. Billing is per second: $0.03 at 480p, $0.12 at 1080p, and $0.24 at 4K
(checked 2026-12-17). Reference video seconds are billed on top of output
seconds; reference images and audio are free. State the estimated cost before
generating. Bach has no image endpoint, so image roles stay on Seedream.
Local reference media is uploaded through Bach's own endpoint. Optional
non-secret variables are `BACH_BASE_URL`, `BACH_VIDEO_MODEL`, and
`BACH_TIMEOUT_SECONDS`. Official references:
[overview](https://bach.art/docs),
[authentication](https://bach.art/api/docs/authentication),
[create](https://bach.art/api/docs/create_task),
[query](https://bach.art/api/docs/query_task),
[upload](https://bach.art/api/docs/upload_references), and
[pricing](https://bach.art/api/docs/pricing).

## RunningHub example rules

The MiniMax H3 FL2VA adapter defaults to `https://www.runninghub.cn`; local
development may override the non-secret endpoint with `RUNNINGHUB_BASE_URL`
and request timeout with `RUNNINGHUB_TIMEOUT_SECONDS`.

- Workflow IDs may be committed when the workflow itself is intended as a
  public example.
- API keys, cookies, signed URLs, upload URLs, and result URLs must not be
  committed or logged.
- Download results to a local artifact path and keep only task status, task ID,
  dimensions, duration, and local paths in manifests.
- Verify face framing for lip sync, input size limits for uploads, and the
  actual duration/dimensions of every returned video.
