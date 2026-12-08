# AGENTS.md

YiYaYo 成人英语学习产品。前端中文界面，英文学习内容。

## 运行

```bash
cd services/api && pip install -r requirements.txt
DATABASE_URL=postgresql://yiyayo:yiyayo@127.0.0.1:5432/yiyayo \
  YIYAYO_SEED_ADMIN=1 YIYAYO_EXPOSE_TOKENS=1 \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 12001

cd apps/web && npm install && npm run dev   # 12000
```

`./scripts/dev.sh` 同时起两个服务。不设 `DATABASE_URL` 时用 SQLite，演示环境用本地 Postgres。

## 测试与构建

```bash
cd services/api && python -m pytest tests -q
DATABASE_URL=postgresql://yiyayo:yiyayo@127.0.0.1:5432/yiyayo_test python -m pytest tests -q
cd apps/web && npm run build
cd apps/web && npm run e2e        # Playwright；临时 SQLite，不碰真实数据
python -m pytest services/voice-agent/tests -q   # LiveKit Agent 纯单元测试
```

新增列必须同时改 `SCHEMA` 和 `MIGRATIONS`，两种 dialect 都要跑测试。

## 结构

- `services/api/app/main.py`：路由（auth / catalog / learning / tutor / growth / exams / billing / admin）。
- `services/api/app/database.py`：`DATABASE_URL` 解析、dialect 判断、`connect()`、`add_column()`。
- `services/api/app/db.py`：schema、迁移、每日活动、连续天数；DDL 按 dialect 生成。
- `services/api/app/ratelimit.py`：单实例内存滑动窗口，`allow(key, limit, window)`。
- `services/api/app/llm.py`：OpenAI 兼容陪练，未配置/失败返回 `None`，路由降级脚本。
- `services/api/app/voice.py`：OpenAI 兼容 ASR/TTS；ASR 默认 Groq `whisper-large-v3-turbo`（`GROQ_API_KEY`），未配置/失败返回 `None`，前端退回浏览器语音。
- `services/api/app/voice_sessions.py`：语音会话持久化与延迟聚合；字段裁剪/上限与 p95 计算在服务端。
- `services/api/app/reports.py`：最近 7 天 / 上一个 7 天周报，UTC 日切；按轨道平均分找薄弱项，无数据返回零值与空状态文案。
- `services/api/app/quota.py`：Free 每日 1 节课 + 180 秒 AI 的服务端额度；原子扣减、402 payload 与 `/api/quota` 状态。
- `services/api/app/billing.py`：Provider 接口 + mock 结账；`billing_checkouts`/`billing_events`/`subscriptions` 的确认、取消、恢复、到期降级与 webhook 幂等。
- `services/api/app/analytics.py`：管理员漏斗与注册日 cohort 留存聚合；SQLite/PostgreSQL 共用 Python 侧日期处理。
- `services/voice-local/server.py`：本地语音服务，faster-whisper + edge-tts，暴露 OpenAI 兼容接口。
- `services/voice-agent/agent.py`：LiveKit Agents 实时语音 worker；Silero VAD → Groq Whisper → `/api/tutor/turn` → TTS；通过 data channel 接收 `api_token`，发布 `transcript`/`latency`。
- `services/api/app/mailer.py`：演示返回 token；生产替换 SMTP。
- `services/api/app/seed_data.py`：24 节课，课程是数据。
- `apps/web/lib/api.ts`：主 API 客户端；`auth-api.ts`、`content-api.ts` 分别管账号与课程后台。
- `apps/web/app/*/page.tsx`：App Router 页面，全部 client component。
- `apps/web/app/admin/content/page.tsx`：课程编辑器，活动用 JSON 数组。
- `apps/web/app/voice/page.tsx`：语音页，录音上传 + LiveKit 实时对话；连接/重连/断开状态、静音、挂断、自动播放恢复、转写与分段延迟；`lib/voice-api.ts` 是 REST 客户端，`lib/livekit.ts` 封装房间/音频/data channel。
- `apps/web/app/report/page.tsx`：学习周报，展示本周/上周对比与薄弱轨道；分享卡用 Canvas 2D 绘制 1080×1350 PNG 并本地下载。
- `apps/web/components/quota.tsx`：额度条与 402 升级提示；`/learn`、`/tutor`、`/voice`、`/pricing` 共用。
- `apps/web/app/account/page.tsx`：账号与安全；`BillingPanel` 展示订阅、到期日、取消/恢复续订。
- `apps/web/app/billing/checkout/[checkoutId]/page.tsx`：mock 结账确认页。
- `apps/web/e2e/`：Playwright 关键链路（游客学习、账号、语音回退与实时未配置回退、周报空状态与分享卡下载、免费额度展示、mock 结账与取消续订）；`playwright.config.ts` 同时启动 API 与 Web。

## 约定

- 鉴权：`Authorization: Bearer <token>`；token 30 天，可撤销。
- 管理员：`users.role='admin'`；`/api/admin/*` 统一校验。
- 判分只在服务端（`grade()`），前端不保存答案。
- 课程发布状态：公开目录只返回 `published`。
- 文案用中文，英语学习内容用英文；不出现广告位。
- 免费层靠限量（每日 1 课 + 3 分钟 AI），不做广告。

## 注意

- 演示 token：`YIYAYO_EXPOSE_TOKENS=1` 时验证/重置接口返回 `dev_token`。
- 管理员种子：`YIYAYO_SEED_ADMIN=1`，默认 `admin@yiyayo.app / admin12345`。
- 迁移：`python scripts/migrate_sqlite_to_pg.py --source ... --target postgresql://...`，会重置序列；合并用 `--force`，加 `--backup <file>` 先导出目标数据。
- Supabase：直连 `db.<ref>.supabase.co` 只有 IPv6；用 `aws-0-<region>.pooler.supabase.com:5432`（session pooler），用户名 `postgres.<ref>`，库 `yiyayo` / `yiyayo_test`。
- 限流是进程内内存，多副本不共享。
- 语音：设置 `GROQ_API_KEY` 即启用 Groq ASR；`VOICE_ASR_*` / `VOICE_TTS_*` 可覆盖；ASR 未配置时 `/voice` 用浏览器 Web Speech。
- Groq 的 Cloudflare 会拦 Python-urllib 默认 UA；`voice.py` 请求统一带 `User-Agent: yiyayo-api/1.3`。
- 本地语音：`./scripts/voice-local.sh`（12002），首次 ASR 会下载 Whisper 模型；edge-tts 需要外网。
- 实时语音 Agent：`docker compose --profile voice-agent up --build voice-agent`；需 LiveKit、Groq、TTS 配置。客户端连房后（以及重连后）发送 `{"type":"auth","api_token":"..."}`，见 `docs/v1-contracts.md`。
- 实时语音前端：`/voice` 先取 `/api/realtime/token`；503 或连接失败不阻塞录音上传。Agent 音频通过隐藏 `<audio>` 播放，浏览器拦截时显示「恢复声音」。
- 语音会话：`POST /api/voice/sessions` 由前端在挂断/断开时写入，`GET /api/voice/sessions` 仅返回当前用户；`/api/admin/stats` 的 `voice` 字段含 avg/p95 分段延迟。
- 周报：`/api/growth/weekly` 用滚动 7 天窗口（今天往前 7 天 / 再往前 7 天），`streak` 是窗口内最长连续活跃天数，`current_streak` 是用户全局连续天数；`weakest_track` 取窗口内 attempts 平均分最低的轨道。
- 运营分析：`GET /api/admin/funnel?days=30` 与 `GET /api/admin/retention?days=56` 仅管理员可访问；留存按注册日 cohort，活跃需 `daily_activity` 计数非零；定级结果由 `POST /api/placement` 写入 `users.placement_completed_at`。
- 免费额度：`daily_activity.ai_seconds` 记录 AI 秒数；`complete` 扣 1 节课，`tutor/turn`、`voice/transcribe`、`voice/tts` 按 `duration_ms` 向上取整扣秒，超限返回 402 `{code:"quota"}`；`admin` / Plus / Pro 不限量，UTC 日切。
- 订阅：`BILLING_PROVIDER=mock`（默认）创建 `/billing/checkout/{id}` 本地结账，确认后写 30 天 `subscriptions` 并更新 `users.plan`；`BILLING_WEBHOOK_SECRET` 用于 HMAC-SHA256 校验，事件 ID 存 `billing_events` 保证幂等；取消续订保留到期前权益，过期后下次鉴权自动降级 Free。
- Docker Compose 已提供，但当前沙箱无 Docker 权限，未验证。
