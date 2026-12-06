# YiYaYo

成人英语学习产品：考研英语二 / 职场 / 旅游 / 日常四条轨道，AI 语音陪练，订阅制（Free / Plus / Pro）。

当前是 **v0.2 Web 演示版**：账号、每日任务、连续天数、周榜、模考、语音输入都能走通。语音仍用浏览器 Web Speech API，正式版会换成自建 ASR/TTS。

产品与架构规格在独立仓库 [`yiyayoooo/spec`](https://github.com/yiyayoooo/spec)，通过 git submodule 引用。

## 目录

```
apps/web                 Next.js 15 前端（App Router + Tailwind 4）
services/api             FastAPI 后端（SQLite）
services/api/tests       pytest 接口测试
scripts/dev.sh           一键启动前后端
docker-compose.yml       API + Web 容器编排
```

## 本地运行

```bash
# 1. 后端
cd services/api
pip install -r requirements.txt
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

## 容器

```bash
docker compose up --build   # web: 12000, api: 12001
```

## 已实现

| 模块 | 内容 |
|---|---|
| 账号 | 邮箱注册/登录、游客模式、游客绑定邮箱（进度保留）、退出登录 |
| 定级 | 5 题测试，输出 CEFR 与推荐轨道 |
| 课程 | 4 条轨道 × 3 节课，共 12 节 |
| 学习 | 选择 / 填空 / 排序 / 复述，服务端判分 |
| 每日循环 | 3 个每日任务、任务奖励 XP、连续天数、冻结卡（每周 1 张）、周榜 |
| 模考 | 按轨道组 8 题、15 分钟计时、交卷判分、逐题回顾 |
| AI 陪练 | 3 个角色，脚本对话 + 纠错；浏览器语音输入 + 自动朗读 |
| 订阅 | Free / Plus / Pro，演示环境不扣费 |
| 后台 | 用户、注册、今日活跃、完成课时、模考、平均分、计划分布 |

## API

```
GET  /api/health
POST /api/auth/register        {email, password, name?}
POST /api/auth/login           {email, password}
POST /api/auth/guest           {name?, goal?, cefr?}
POST /api/auth/upgrade         {email, password, name?}
POST /api/auth/logout
GET  /api/me
GET  /api/catalog/tracks
GET  /api/catalog/lessons?track=
GET  /api/lessons/{id}
POST /api/lessons/{id}/answer  {activity_index, answer}
POST /api/lessons/{id}/complete{score}
POST /api/tutor/sessions       {persona}
POST /api/tutor/turn           {text, persona, stage}
GET  /api/growth/today
GET  /api/growth/leaderboard
POST /api/exams                {track, count?}
GET  /api/exams/{id}
POST /api/exams/{id}/submit    {answers}
GET  /api/plans
POST /api/subscribe            {plan}
GET  /api/admin/stats
```

鉴权：`Authorization: Bearer <token>`。token 30 天有效，存 SQLite。

## 测试

```bash
cd services/api
pip install -r requirements-dev.txt
python -m pytest tests -q
```

覆盖：健康检查、游客、注册/登录/重复邮箱、游客升级、四类判分、结算与每日任务、模考全流程、周榜、后台统计。

## 演示边界

- 邮箱登录未做验证邮件、找回密码、限流。
- 密码用 scrypt 加盐哈希；生产建议加登录风控与设备管理。
- 数据存 SQLite，生产用 PostgreSQL。
- AI 对话是脚本状态机，未接 LLM；接口按 `ai-orchestrator` 形态预留。
- 语音走浏览器 Web Speech API（Chrome/Edge），不支持时自动隐藏麦克风；App 内接 LiveKit + 自建 ASR/TTS。
- 支付为模拟切换，未接微信/支付宝/IAP/Stripe。
- Docker Compose 已提供，当前沙箱无 Docker 权限，未实跑。

## 下一步

1. Postgres + 迁移脚本 + 真实登录风控（验证邮件、找回密码、限流）。
2. 接 LLM（Qwen2.5 via vLLM）替换脚本对话，保留降级。
3. 语音链路：LiveKit + SenseVoice + CosyVoice2，先跑通一个场景并压测首字延迟。
4. Flutter App 复用同一套 API，先做学习 + 陪练。
5. 支付与订阅对账，微信小程序只做推广与体验课。
