# YiYaYo

成人英语学习产品：考研英语二 / 职场 / 旅游 / 日常四条轨道，AI 语音陪练，订阅制（Free / Plus / Pro）。

当前是 **v1.2 Web 演示版**：账号硬化、PostgreSQL、内容后台、LLM 陪练、语音对话都已接入。`/voice` 默认走本地语音服务（faster-whisper + edge-tts），按 ASR / 对话 / TTS 分段记录延迟；LiveKit 实时流尚未接入。

产品与架构规格在独立仓库 [`yiyayoooo/spec`](https://github.com/yiyayoooo/spec)，通过 git submodule 引用。

## 目录

```
apps/web                 Next.js 15 前端（App Router + Tailwind 4）
services/api             FastAPI 后端（SQLite / PostgreSQL）
services/api/tests       pytest 接口测试
services/voice-local     本地语音服务（faster-whisper + edge-tts）
scripts/dev.sh           一键启动前后端
scripts/migrate_sqlite_to_pg.py  SQLite → PostgreSQL 数据迁移
docker-compose.yml       Postgres + API + Web
```

## 本地运行

```bash
# 1. 后端（默认 SQLite；设置 DATABASE_URL 切到 PostgreSQL）
cd services/api
pip install -r requirements.txt
cp .env.example .env      # 按需修改
export YIYAYO_SEED_ADMIN=1 YIYAYO_EXPOSE_TOKENS=1
python -m uvicorn app.main:app --host 127.0.0.1 --port 12001

# 2. 前端（另开终端）
cd apps/web
npm install
npm run dev            # http://localhost:12000
```

或：

```bash
./scripts/dev.sh
```

前端通过 Next.js rewrite 把 `/api/*` 代理到 `http://127.0.0.1:12001`，浏览器只需访问 12000。

演示账号：

| 角色 | 邮箱 | 密码 |
|---|---|---|
| 学员 | `lin.demo@yiyayo.app` | `yiyayo2026` |
| 管理员 | `admin@yiyayo.app` | `admin12345` |

## 容器

```bash
docker compose up --build   # db + web: 12000 + api: 12001
```

Compose 内置 Postgres 17、API 健康检查、管理员种子账号。

## 已实现

| 模块 | 内容 |
|---|---|
| 账号 | 邮箱注册/登录、游客模式、游客绑定、邮箱验证、忘记/重置密码、改密、退出其他设备 |
| 风控 | 登录/验证接口内存滑动窗口限流；30 天不透明 token |
| 定级 | 5 题测试，输出 CEFR 与推荐轨道 |
| 课程 | 4 条轨道 × 3 节，共 12 节；后台可增删改、草稿/发布 |
| 学习 | 选择 / 填空 / 排序 / 复述，服务端判分 |
| 每日循环 | 3 个每日任务、XP 奖励、连续天数、每周冻结卡、周榜 |
| 模考 | 按轨道组 8 题、15 分钟、交卷判分、逐题解析 |
| AI 陪练 | 3 个角色；配置 LLM 时走 OpenAI 兼容接口，失败自动降级脚本 |
| 订阅 | Free / Plus / Pro，演示环境不扣费 |
| 后台 | 运营看板 + 课程内容管理（`/admin`、`/admin/content`） |
| 语音 POC | `/voice`：录音 → 本地 ASR → 陪练 → 本地 TTS，分段延迟；未配置时用浏览器语音 |

## API

```
GET  /api/health
POST /api/auth/register /login /guest /upgrade /logout
POST /api/auth/verify/request       发送验证 token
POST /api/auth/verify               {token}
POST /api/auth/forgot               {email}
POST /api/auth/reset                {token, password}
POST /api/auth/change-password      {current_password, new_password}
GET  /api/auth/sessions
DELETE /api/auth/sessions?keep_current=1
GET  /api/me
GET  /api/catalog/tracks
GET  /api/catalog/lessons?track=    只返回已发布课程
GET  /api/lessons/{id}
POST /api/lessons/{id}/answer       {activity_index, answer}
POST /api/lessons/{id}/complete     {score}
POST /api/tutor/sessions            {persona}
POST /api/tutor/turn                {text, persona, stage} → source: llm|script
GET  /api/voice/status               ASR / TTS 配置状态
POST /api/voice/transcribe          {audio_base64, mime, language?}
POST /api/voice/tts                 {text} → {audio_base64, mime, latency_ms}
GET  /api/growth/today
GET  /api/growth/leaderboard
POST /api/exams                     {track, count?}
GET  /api/exams/{id}
POST /api/exams/{id}/submit         {answers}
GET  /api/plans
POST /api/subscribe                 {plan}
GET  /api/admin/stats
GET/POST/PUT/DELETE /api/admin/lessons[/{id}]
POST /api/admin/lessons/{id}/publish {published}
```

鉴权：`Authorization: Bearer <token>`，30 天有效。

## 配置

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | 默认 SQLite；生产用 `postgresql://...` |
| `YIYAYO_EXPOSE_TOKENS` | 演示环境在响应里返回验证/重置 token |
| `YIYAYO_SEED_ADMIN` | 启动时创建/升级管理员账号 |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | 管理员种子凭据 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | OpenAI 兼容 LLM；留空走脚本 |
| `VOICE_ASR_URL` / `VOICE_ASR_KEY` / `VOICE_ASR_MODEL` | OpenAI 兼容转写；留空用浏览器识别 |
| `VOICE_TTS_URL` / `VOICE_TTS_KEY` / `VOICE_TTS_MODEL` / `VOICE_TTS_VOICE` | OpenAI 兼容语音合成；留空用浏览器朗读 |
| `VOICE_LOCAL_ASR_MODEL` / `VOICE_LOCAL_COMPUTE` | 本地语音服务的 Whisper 模型（默认 `tiny.en`）与量化方式（默认 `int8`） |

## 本地语音（可选）

不接外部语音 API 时，可以跑仓库自带的本地服务：

```bash
pip install -r services/voice-local/requirements.txt
./scripts/voice-local.sh          # 127.0.0.1:12002

export VOICE_ASR_URL=http://127.0.0.1:12002/v1/audio/transcriptions
export VOICE_ASR_KEY=local
export VOICE_ASR_MODEL=whisper-tiny.en
export VOICE_TTS_URL=http://127.0.0.1:12002/v1/audio/speech
export VOICE_TTS_KEY=local
export VOICE_TTS_MODEL=edge-tts
export VOICE_TTS_VOICE=alloy
```

首次转写会下载 Whisper 模型（`tiny.en` 约 75 MB）；edge-tts 需要访问微软在线语音服务。生产环境替换成自建 SenseVoice / CosyVoice2，接口不变。

## 测试

```bash
cd services/api
pip install -r requirements-dev.txt
python -m pytest tests -q

# PostgreSQL
DATABASE_URL=postgresql://yiyayo:yiyayo@127.0.0.1:5432/yiyayo_test python -m pytest tests -q
```

覆盖：健康检查、注册/登录/重复邮箱、游客升级、验证/重置/改密/会话、限流、四类判分、结算与每日任务、模考、周榜、课程后台、LLM 成功与降级、语音 ASR/TTS 成功与降级。

## 演示边界

- 邮件未接 SMTP：演示环境直接返回 token；生产替换 `mailer.py`。
- 限流为单实例内存；多副本需换 Redis。
- LLM 默认未配置；配置后仍保留脚本降级。
- 本地语音默认 `tiny.en`，只覆盖英文；edge-tts 依赖外网；LiveKit 实时流尚未接入。
- 服务端语音未配置时，`/voice` 自动退回浏览器识别与朗读。
- 语音走浏览器 Web Speech API（Chrome/Edge），App 内计划接 LiveKit + 自建 ASR/TTS。
- 支付为模拟切换，未接微信/支付宝/IAP/Stripe。
- Docker Compose 已提供，当前沙箱无 Docker 权限，未实跑。

## 下一步

1. 语音链路：把本地服务换成 LiveKit + SenseVoice + CosyVoice2，做流式首字延迟压测。
2. Flutter App 复用同一套 API，先做学习 + 陪练。
3. 支付与订阅对账，微信小程序只做推广与体验课。
4. 内容侧接 Duolingo / 新概念 / BBC / 影视素材的授权与改写流程。
