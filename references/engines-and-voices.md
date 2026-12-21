# Public Engines and Voices

## Image and video

| Runtime name | Tool | Public provider | Purpose |
| --- | --- | --- | --- |
| `volcengine-seedream` | `VolcengineImageGeneratorTool` | official Volcengine Ark | Seedream 5.0 Pro text/single/multi-reference image generation |
| seedance2.0 | `Seedance20VideoGeneratorTool` | official Volcengine Ark | Seedance 2.0 text, first/last-frame, and multimodal video generation |
| `seedance2.5` (explicit only) | `Seedance25VideoGeneratorTool` | official Volcengine Ark | 4-30 s, multi-shot, up to 30 image / 10 video / 10 audio references; used only when a caller names it, never as an automatic fallback |
| `minimax-h3` | `MiniMaxH3VideoGeneratorTool` | official MiniMax | H3/Hailuo-03 text, first/last-frame, and multimodal 2K video generation |
| `bach-1.0-pro` | `Bach10VideoGeneratorTool` | official Bach | Bach 1.0 text, first/last-frame, and multimodal video generation at 480p, 1080p, or 4K |

The built-in official model defaults are `doubao-seedream-5-0-pro-260628` and
`doubao-seedance-2-0-260128`. `ARK_SEEDREAM_MODEL` and
`ARK_SEEDANCE_MODEL` are optional overrides for an enabled Model ID or Endpoint
ID. Seedream 5.0 Pro produces one non-streaming image per request. Seedance 2.0
supports 4-15 seconds or automatic duration `-1`, synchronized audio,
first/last frames, and image/video/audio references; audio cannot be the only
reference input.

Engine keys, aliases and every limit above live in `lib/config/video_engines.yaml`;
adapters read them from there. Reference videos must be public URLs or
`asset://` IDs, so local video files are uploaded through
`CAPSULE_MEDIA_UPLOADER` (Volcengine TOS) before the request is sent.

The complete-video default stays on `seedance2.0` at 720p. `minimax-h3` is
selected only for an explicit H3, Hailuo-03, 2K, or high-resolution request.
The H3 V2 API currently has one resolution value, `2K`; lower-resolution H3
requests are rejected instead of being silently rewritten. H3 supports 4-15
seconds, up to 9 reference images, 3 videos, and 3 audio clips. Reference audio
requires at least one reference image or video.

`bach-1.0-pro` runs 5-16 seconds for text and frame modes and 4-30 seconds for
multimodal references. It accepts up to 9 images (16 when the output is longer
than 16 seconds), 3 videos, and 3 audio clips. Prompts cite references as
`@Image1`, `@Video1`, and `@Audio1`, not 图片1 or 视频1. First/last-frame output
follows the input image ratio. `BACH_VIDEO_MODEL` or the `model` parameter
selects `Bach-1.0-Pro-Ads` (advertising and e-commerce) or
`Bach-1.0-Pro-Film` (film and narrative) instead of the general model. Audio is
off unless `generate_audio=true`.

## TTS

For languages MiniMax does not read (Uyghur, for example) and for ElevenLabs
cloned voices, `UniversalTTSTool` accepts `provider=elevenlabs` with a
`language` code; clone a speaker with `ElevenLabsVoiceCloneTool`.

`UniversalTTSTool` and `UniversalTTSBatchTool` accept `provider=minimax` or
`provider=doubao`. `DoubaoTTSTool` exposes the official API-Key-authenticated
bidirectional WebSocket route directly. Voices are selected from
`lib/config/voice_catalog.yaml`. Do not silently change provider or voice when
a capsule locks a voice identity.

## Local additions

Runtime names and tool classes for private adapters are loaded from the ignored
`local-channels/` overlay and are deliberately absent from this public file.
