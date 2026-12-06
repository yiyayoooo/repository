# YiYaYo

成人英语学习产品：考研英语二 / 职场 / 旅游 / 日常四条轨道，AI 语音陪练，订阅制（Free / Plus / Pro）。

当前仓库是 **v0.1 Web 演示版**：可完整走通「定级 → 学习 → 判分 → 结算 → AI 对话 → 订阅 → 后台看数据」。语音（ASR/TTS）与 Flutter App 在下一迭代接入。

产品与架构规格在独立仓库 [`yiyayoooo/spec`](https://github.com/yiyayoooo/spec)，通过 git submodule 引用。

## 目录

```
apps/web                 Next.js 15 前端（App Router + Tailwind 4）
services/api             FastAPI 后端（SQLite，演示用）
scripts/dev.sh           一键启动前后端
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

## 已实现

| 模块 | 内容 |
|---|---|
| 定级 | 5 题测试，输出 CEFR 与推荐轨道 |
| 课程 | 4 条轨道 × 3 节课，共 12 节 |
| 学习 | 选择 / 填空 / 排序 / 复述四类活动，服务端判分 |
| 结算 | 平均分、XP、连续天数 |
| AI 陪练 | 3 个角色（考官 / 同事 / 旅伴），脚本对话 + 常见错误提示 |
| 订阅 | Free / Plus / Pro，演示环境不扣费 |
| 后台 | 用户数、完成数、平均分、计划分布、最近完成 |

## API

```
GET  /api/health
POST /api/auth/demo            {name?, goal?, cefr?}
GET  /api/me
GET  /api/catalog/tracks
GET  /api/catalog/lessons?track=
GET  /api/lessons/{id}
POST /api/lessons/{id}/answer  {activity_index, answer}
POST /api/lessons/{id}/complete{score}
POST /api/tutor/sessions       {persona}
POST /api/tutor/turn           {text, persona, stage}
GET  /api/plans
POST /api/subscribe            {plan}
GET  /api/admin/stats
```

鉴权：`Authorization: Bearer <token>`，token 由 `/api/auth/demo` 返回。

## 演示边界

- 登录是匿名 demo 账号，未接手机号/微信/Apple/Google。
- 数据存 SQLite，生产用 PostgreSQL（见 spec 架构文档）。
- AI 对话是脚本状态机，未接 LLM；接口已按 `ai-orchestrator` 形态预留。
- 语音未接入：活动用文字复述替代跟读；App 内接 LiveKit + 自建 ASR/TTS。
- 支付为模拟切换，未接微信/支付宝/IAP/Stripe。
- 无多区域部署；CN/Global 双区域在 spec 中定义。

## 下一步

1. 接 Postgres + 真实账号（手机号 / 微信 / Apple / Google）。
2. 接 LLM（Qwen2.5 via vLLM）替换脚本对话，保留降级。
3. 接 LiveKit + SenseVoice + CosyVoice2，做语音版课时与陪练。
4. Flutter App 复用同一套 API。
5. 支付与订阅对账。
