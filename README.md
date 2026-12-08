# YiYaYo

成人英语学习产品：考研英语二 / 职场 / 旅游 / 日常四条轨道，AI 语音陪练，订阅制（Free / Plus / Pro）。

当前是 **v1.3 Web 演示版 + v1.4 实时语音 + v1.5 学习闭环 + v1.6 商业化**：账号硬化、PostgreSQL、内容后台、LLM 陪练、语音对话都已接入；Free 每日 1 节课 + 180 秒 AI 由服务端强制，付费走 mock 结账，订阅可在 `/account` 取消或恢复。`/voice` 的 ASR 默认走 Groq `whisper-large-v3-turbo`，TTS 按 `VOICE_TTS_*` 配置、未配置时用浏览器朗读；按 ASR / 对话 / TTS 分段记录延迟。`services/voice-agent` 提供 LiveKit 实时管线（VAD → Groq ASR → 陪练 → TTS），`/voice` 可直接进入实时房间，未配置或连接失败时自动回到录音上传。

产品与架构规格在独立仓库 [`yiyayoooo/spec`](https://github.com/yiyayoooo/spec)，通过 git submodule 引用。v1.4–v1.6 的波次、合并记录与自动化规则见 [`docs/delivery-roadmap.md`](docs/delivery-roadmap.md)。

## 目录

```
apps/web                 Next.js 15 前端（App Router + Tailwind 4）
services/api             FastAPI 后端（SQLite / PostgreSQL）
services/api/tests       pytest 接口测试
services/voice-local     本地语音服务（faster-whisper + edge-tts）
services/voice-agent     LiveKit 实时语音 Agent（Silero VAD + Groq ASR + TTS）
scripts/dev.sh           一键启动前后端
scripts/migrate_sqlite_to_pg.py  SQLite → PostgreSQL 数据迁移
docker-compose.yml       Postgres + API + Web（可选 voice-agent profile）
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

### Supabase

Supabase 的直连域名 `db.<ref>.supabase.co` 只解析 IPv6，容器或 CI 里通常连不上。用 IPv4 的 session pooler，用户名是 `postgres.<ref>`：

```bash
export DATABASE_URL='postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/yiyayo?sslmode=require'
```

先在控制台或 psql 里建 `yiyayo`（演示）与 `yiyayo_test`（测试）两个库，应用启动时会自动建表并灌入 24 节课。

从本地 SQLite 迁移到空库（脚本会建表、复制数据并重置序列）：

```bash
python scripts/migrate_sqlite_to_pg.py \
  --source services/api/data/yiyayo.db \
  --target "$DATABASE_URL"
```

目标库已有用户时脚本会拒绝；确需合并再加 `--force`，并用 `--backup <file>` 先把目标数据导出为 SQLite。

前端通过 Next.js rewrite 把 `/api/*` 代理到 `http://127.0.0.1:12001`，浏览器只需访问 12000。

演示账号：

| 角色 | 邮箱 | 密码 |
|---|---|---|
| 管理员 | `admin@yiyayo.app` | `admin12345` |

学员直接点“游客”进入，或调用 `POST /api/auth/guest`；正式账号走注册接口（密码至少 8 位）。管理员需要 `YIYAYO_SEED_ADMIN=1`（上面的启动命令和 Compose 已默认开启）。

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
| 课程 | 4 条轨道 × 6 节，共 24 节；后台可增删改、草稿/发布 |
| 学习 | 选择 / 填空 / 排序 / 复述，服务端判分 |
| 每日循环 | 3 个每日任务、XP 奖励、连续天数、每周冻结卡、周榜 |
| 模考 | 按轨道组 8 题、15 分钟、交卷判分、逐题解析 |
| AI 陪练 | 3 个角色；配置 LLM 时走 OpenAI 兼容接口，失败自动降级脚本 |
| 订阅 | Free / Plus / Pro，演示环境不扣费 |
| 后台 | 运营看板（漏斗 / 留存）+ 课程内容管理（`/admin`、`/admin/content`） |
| 语音 POC | `/voice`：录音上传或 LiveKit 实时对话；Groq ASR（`whisper-large-v3-turbo`）→ 陪练 → TTS，分段延迟；未配置时用浏览器语音 |
| 学习周报 | `/report`：最近 7 天与上一个 7 天对比（课程 / 答题 / XP / 学习天数 / 连续天数 / 薄弱轨道），Canvas 生成 PNG 分享卡 |
| 免费额度 | Free 每日 1 节课 + 180 秒 AI；`/learn`、`/tutor`、`/voice`、`/pricing` 显示剩余额度，超限返回 402 与升级链接 |
| 订阅管理 | `/pricing` 创建 mock 结账，`/billing/checkout/[id]` 确认开通；`/account` 查看到期日、取消续订与恢复；webhook 签名与幂等 |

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
POST /api/lessons/{id}/complete     {score}（Free 每日 1 节，超限 402）
POST /api/tutor/sessions            {persona}
POST /api/tutor/turn                {text, persona, stage, duration_ms?} → source: llm|script
GET  /api/quota                     当前套餐与今日剩余课程 / AI 秒数
POST /api/subscribe                 {plan} → mock 结账 URL 或 Free 立即切换
GET  /api/billing/checkout/{id}     结账会话
POST /api/billing/checkout/{id}/confirm  确认开通（幂等）
GET  /api/billing/subscription      当前订阅、到期日与续订状态
POST /api/billing/cancel            取消续订（到期前保留权益）
POST /api/billing/resume            恢复续订
POST /api/billing/webhook           签名校验 + 事件幂等
GET  /api/voice/status               ASR / TTS 配置状态
POST /api/voice/transcribe          {audio_base64, mime, language?, duration_ms?}
POST /api/voice/tts                 {text, duration_ms?} → {audio_base64, mime, latency_ms}
POST /api/voice/sessions            语音会话记录（实时房间 / 延迟 / 转写摘要）
GET  /api/voice/sessions?limit=     当前用户的语音会话
GET  /api/realtime/status           LiveKit 配置状态
POST /api/realtime/token            → LiveKit token + room + api_token
GET  /api/growth/today
GET  /api/growth/weekly            最近 7 天 / 上一个 7 天周报
GET  /api/growth/leaderboard
POST /api/exams                     {track, count?}
GET  /api/exams/{id}
POST /api/exams/{id}/submit         {answers}
GET  /api/plans
POST /api/subscribe                 {plan}
GET  /api/admin/stats
GET  /api/admin/funnel?days=30        注册→定级→首课→陪练→付费
GET  /api/admin/retention?days=56     注册日 D1/D7 留存 cohort
POST /api/placement                 {cefr, goal?} 记录定级结果
GET/POST/PUT/DELETE /api/admin/lessons[/{id}]
POST /api/admin/lessons/{id}/publish {published}
```

鉴权：`Authorization: Bearer <token>`，30 天有效。

## 配置

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | 默认 SQLite；生产用 `postgresql://...`；Supabase 走 session pooler（见下） |
| `YIYAYO_EXPOSE_TOKENS` | 演示环境在响应里返回验证/重置 token |
| `YIYAYO_SEED_ADMIN` | 启动时创建/升级管理员账号 |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | 管理员种子凭据 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | OpenAI 兼容 LLM；留空走脚本 |
| `GROQ_API_KEY` | 设置后 ASR 默认用 Groq `whisper-large-v3-turbo` |
| `VOICE_ASR_URL` / `VOICE_ASR_KEY` / `VOICE_ASR_MODEL` | 覆盖默认 ASR，接任意 OpenAI 兼容转写；留空且无 `GROQ_API_KEY` 时用浏览器识别 |
| `VOICE_TTS_URL` / `VOICE_TTS_KEY` / `VOICE_TTS_MODEL` / `VOICE_TTS_VOICE` | OpenAI 兼容语音合成；留空用浏览器朗读 |
| `LIVEKIT_URL` / `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` | LiveKit 项目凭据；留空禁用 `/api/realtime/token` |
| `VOICE_TTS_BASE_URL` | 可选，LiveKit 语音 Agent 的 TTS API 根地址；也接受完整 `VOICE_TTS_URL` |
| `VOICE_LOCAL_ASR_MODEL` / `VOICE_LOCAL_COMPUTE` | 本地语音服务的 Whisper 模型（默认 `tiny.en`）与量化方式（默认 `int8`） |

## 语音（Groq ASR）

设置 `GROQ_API_KEY` 即启用 Groq `whisper-large-v3-turbo`，不需要其他语音变量：

```bash
export GROQ_API_KEY=...
```

`GET /api/voice/status` 会返回 `asr.model = whisper-large-v3-turbo`。想换其他 OpenAI 兼容转写服务，再设置 `VOICE_ASR_*` 覆盖。

## 本地语音（可选）

不接外部语音 API 时，可以跑仓库自带的本地服务（ASR + TTS）：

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

# Supabase
DATABASE_URL='postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/yiyayo_test?sslmode=require' python -m pytest tests -q

# LiveKit voice agent（纯单元测试，不需要 LiveKit 服务）
python -m pytest services/voice-agent/tests -q
```

覆盖：健康检查、注册/登录/重复邮箱、游客升级、验证/重置/改密/会话、限流、四类判分、结算与每日任务、模考、周榜、课程后台、LLM 成功与降级、语音 ASR/TTS 成功与降级、Free 每日课程 / AI 秒数额度与 402、mock 结账 / webhook 签名与幂等 / 取消与恢复订阅。

## 演示边界

- 邮件未接 SMTP：演示环境直接返回 token；生产替换 `mailer.py`。
- 限流为单实例内存；多副本需换 Redis。
- LLM 默认未配置；配置后仍保留脚本降级。
- Groq ASR 需要 `GROQ_API_KEY` 与外网；未配置时 `/voice` 退回浏览器识别。
- 本地语音默认 `tiny.en`，只覆盖英文；edge-tts 依赖外网。
- 服务端语音未配置时，`/voice` 自动退回浏览器识别与朗读。
- LiveKit 实时语音 Agent 需要 LiveKit、Groq、TTS 凭据；`docker compose --profile voice-agent up --build voice-agent` 启动，协议见 `docs/v1-contracts.md`。
- `/voice` 实时模式需要浏览器麦克风权限；自动播放被拦截时页面提供「恢复声音」按钮。LiveKit 未配置或连接失败时自动回到录音上传 / 浏览器语音。
- 实时会话结束时把房间、轮次、分段延迟和转写摘要写入 `voice_sessions`；管理员看板聚合平均与 p95 延迟。
- 免费额度按 UTC 日切，服务端在完成课程、陪练、ASR/TTS 时扣减；`admin` / Plus / Pro 不限量。
- 支付默认 `BILLING_PROVIDER=mock`：本地结账、不产生真实扣费；真实 provider 只留接口与文档，未接微信/支付宝/IAP/Stripe。
- Docker Compose 已提供，当前沙箱无 Docker 权限，未实跑。

## 下一步

1. 语音链路：ASR 已切 Groq，LiveKit 实时房间已接入；下一步接自建 SenseVoice / CosyVoice2，做流式首字延迟压测。
2. Flutter App 复用同一套 API，先做学习 + 陪练。
3. 支付与订阅对账，微信小程序只做推广与体验课。
4. 内容侧接 Duolingo / 新概念 / BBC / 影视素材的授权与改写流程。
