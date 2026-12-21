# Capsule Cinema 安装指南（给 AI Agent 读）

> 这是给 AI 助手执行的安装说明。人类用户只要把本文 URL 发给 Codex、Claude Code、OpenClaw、Cursor、Trae、Hermes Agent 或其他支持 Skills 的 Agent，不需要手动照抄每条命令。

仓库：<https://github.com/JuneYaooo/capsule-cinema>

## 安装目标

把 Capsule Cinema 安装为当前 Agent 可发现的 Skill，装好 Python 运行依赖，检查 FFmpeg，并告诉用户如何安全配置自己的规划、图片、视频和 TTS 渠道。不要读取、打印、提交或迁移用户已有的密钥值。

## 1. 检查前置依赖

必需：

- Git
- Python 3.12 与 pip
- rsync
- FFmpeg（只看配方、只做分镜时可暂缺；生成成片前必须有）

可选：

- 能截网页的浏览器。只有 `repo_signal_grid` 项目介绍视频用得到。当前 Agent 自带浏览器工具（如 Playwright MCP、Chrome DevTools MCP）时无需处理；否则运行 `npx playwright install chromium`，之后用 Playwright 截图。

如果缺少依赖，使用当前系统的标准包管理器安装。macOS 可用 Homebrew，Ubuntu/Debian 可用 apt。安装后用 `python3.12 --version` 和 `ffmpeg -version` 实际验证，不要只根据包管理器输出判断成功。

## 2. 克隆并运行安装脚本

如果当前客户端支持标准 Agent Skills，可以先直接安装分发入口：

```bash
npx skills add JuneYaooo/capsule-cinema --skill capsule-cinema
```

这个入口会在第一次使用时定位完整源码仓库，或把公开运行时下载到 Skill 目录的 `runtime/`。如果需要在安装阶段就准备完整运行时、Python 依赖和 FFmpeg 检查，继续执行下面的安装脚本：

```bash
git clone https://github.com/JuneYaooo/capsule-cinema.git /tmp/capsule-cinema
cd /tmp/capsule-cinema

# Claude Code
bash install_as_skill.sh --target claude --yes

# Codex
bash install_as_skill.sh --target codex --yes

# OpenClaw
bash install_as_skill.sh --target openclaw --yes
```

只执行与当前 Agent 对应的一条。安装目录分别是：

- Claude Code：`~/.claude/skills/capsule-cinema/`
- Codex：`${CODEX_HOME:-~/.codex}/skills/capsule-cinema/`
- OpenClaw：`~/.openclaw/skills/capsule-cinema/`

脚本升级已有安装时会保留 `.env`、`local-channels/`、`lib/custom_tools/**/local_*_adapter*.py`、`capsules/` 与 `output/`，不会把开发仓库中的密钥、私有渠道、运行产物或测试目录复制进新的安装。Codex、Claude Code 和 OpenClaw 都使用大写 `SKILL.md`；源码仓库中的标准分发目录是 `skills/capsule-cinema/`。

旧版本曾把 OpenClaw 安装到 `~/skills/capsule-cinema/`。新版遵循 OpenClaw 当前标准，改用 `~/.openclaw/skills/capsule-cinema/`。安装器不会自动迁移旧目录中的凭据或用户数据；如果检测到旧目录，会保留原目录并明确提示，由用户自行审查后迁移需要保留的 `.env`、自建配方、私有渠道和历史产物。

## 3. 安全配置环境变量

先问用户想使用哪条渠道，再只说明需要配置的变量名。不要要求用户把完整密钥粘贴到聊天里。优先使用 Agent 配置、系统环境变量、Secret 管理器或 CI Secret；standalone 本地运行也可让用户自己把安装目录中的 `lib/.env.example` 复制成根目录 `.env` 并在本机填写，文件权限建议设为 `600`。

常见最小组合：

| 目的 | 变量名 |
| --- | --- |
| 让内部规划运行时生成分镜 | `CREW_API_KEY`、`CREW_BASE_URL`、`CREW_MODEL_NAME` |
| 官方火山方舟图片与 Seedance 视频 | `ARK_API_KEY`；可选 `ARK_BASE_URL`、`ARK_SEEDREAM_MODEL`、`ARK_SEEDANCE_MODEL`、`ARK_SEEDANCE25_MODEL` |
| 本地参考视频上传（方舟 `video_url` 不收 base64） | `CAPSULE_MEDIA_UPLOADER=tos`、`TOS_ACCESS_KEY`、`TOS_SECRET_KEY`、`TOS_BUCKET`；可选 `TOS_REGION`、`TOS_ENDPOINT` |
| Bach 官方视频 | `BACH_API_KEY`；可选 `BACH_BASE_URL`、`BACH_VIDEO_MODEL`、`BACH_TIMEOUT_SECONDS` |
| MiniMax H3 2K 视频 | `MINIMAX_API_KEY`；可选 `MINIMAX_VIDEO_BASE_URL`、`MINIMAX_VIDEO_MODEL`、`MINIMAX_VIDEO_TIMEOUT_SECONDS` |
| MiniMax 配音 | `MINIMAX_API_KEY`；部分账号需要 `MINIMAX_GROUP_ID` |
| ElevenLabs 配音和音色克隆（90 多种语言，含维吾尔语） | `ELEVENLABS_API_KEY`；克隆需要 key 有声音写入权限 |
| 豆包配音 | `DOUBAO_TTS_API_KEY`；模型、资源与音色变量为可选项 |
| 不配置配音渠道 | 无需变量；运行时改用本机语音兜底（macOS `say` 或 edge-tts），音质一般 |
| RunningHub 动作迁移或对口型示例 | `RUNNINGHUB_API_KEY` 与具体工作流声明的变量 |

只做配方浏览、校验、打包、安装不需要生成渠道密钥。只做分镜仍需要可用的规划模型，除非当前 Agent 明确改为在会话内产出并校验 storyboard。

Bach 必须使用安装者自己的 Key，不能由安装脚本、仓库或部署模板提供共享 Key。登录 [Bach](https://bach.art/) 后在 API Keys 页面创建，Key 以 `sk-bach-` 开头，完整内容只显示一次。它按秒计费：480p $0.03、1080p $0.12、4K $0.24，参考视频的时长也计费，最新价格见 [价格页](https://bach.art/api/docs/pricing)。第一次试跑建议用 480p、5 秒。它只生成视频，图片仍需 `ARK_API_KEY`；安装器不应把它静默设为完整视频工作流的默认渠道。接口说明见 [Bach API 文档](https://bach.art/docs)。

MiniMax H3 使用官方 V2 接口，当前只支持 2K。默认完整视频仍用 Seedance 720p；只有明确要求 H3、Hailuo-03、2K、高分辨率，或显式传 `--video_engine minimax-h3` 时才选择 H3。H3 结果链接有时效，适配器会立即下载到本地；高分辨率路线失败时不会静默降级到 720p。

## 4. 验证并重启

完整安装脚本会把运行时直接放在 Skill 安装目录。只通过 `npx skills add` 安装标准入口时，先定位客户端实际安装的 `capsule-cinema` Skill 目录，再让引导脚本返回运行时目录：

```bash
SKILL_DIR=<实际 capsule-cinema Skill 目录>
RUNTIME_DIR=$(bash "$SKILL_DIR/scripts/bootstrap-runtime.sh")
cd "$RUNTIME_DIR"

# 只通过 npx 安装标准入口时执行；完整安装脚本已经完成这一步。
python3.12 -m pip install -r lib/requirements.txt
PYTHONPATH=lib python3.12 scripts/capsule.py list
python3.12 scripts/provider_menu.py --json
python3.12 scripts/quickstart.py          # 英文输出加 --lang en
```

使用完整安装脚本时，也可以直接把 `RUNTIME_DIR` 设为实际安装目录。

完成标志：

1. Codex、Claude Code 和 OpenClaw 安装目录都存在大写 `SKILL.md`，且不再依赖小写 `skill.md`。
2. 运行时目录存在 `scripts/capsule.py` 和 `lib/requirements.txt`，且 `capsule.py list` 能列出内置配方。
3. `provider_menu.py --json` 能读取当前有效渠道菜单。
4. FFmpeg 已可执行，或者明确告诉用户当前只能做分镜和配方管理。
5. `quickstart.py` 能输出上手自检结果。
6. 提醒用户完整重启 Agent。

安装结束时，用用户的语言把 `quickstart.py` 的结果转述成三件事，不要直接贴 JSON 或完整配方目录：

1. 现在已经能做什么；
2. 最省事的下一步是什么（没有任何生成密钥时，推荐先用 `repo_signal_grid` 做项目介绍视频，或只出分镜）；
3. 重启后可以直接发给 Agent 的那段话。

重启后建议先做不计费测试：

> 用 Capsule Cinema 做一次上手自检，然后为「一只橘猫深夜做饭」做一个 20 秒竖屏分镜。先不要生成图片、视频和配音，也不要调用任何计费 API。

确认分镜和工具路线正确后，再让用户决定是否进入媒体生成。

## 5. 清理临时目录

安装和验证完成后可删除 `/tmp/capsule-cinema`。不要删除实际 Skill 安装目录、用户的 `local-channels/`、自建配方或历史 `output/`。
