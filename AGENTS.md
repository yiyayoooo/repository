# AGENTS.md

YiYaYo 成人英语学习产品。前端中文界面，英文学习内容。

## 运行

```bash
cd services/api && pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 12001

cd apps/web && npm install && npm run dev   # 12000
```

`./scripts/dev.sh` 同时起两个服务。前端用 Next rewrite 把 `/api/*` 代理到 12001，公开端口只需要 12000。

## 测试与构建

```bash
cd services/api && pip install -r requirements-dev.txt && python -m pytest tests -q
cd apps/web && npm run build
```

## 结构

- `services/api/app/main.py`：所有路由（auth / catalog / learning / tutor / growth / exams / billing / admin）。
- `services/api/app/db.py`：SQLite schema、迁移、每日活动、连续天数。新列要同时改 `SCHEMA` 和 `MIGRATIONS`。
- `services/api/app/seed_data.py`：12 节课，课程是数据，不是代码。
- `apps/web/lib/api.ts`：类型化 API 客户端；新增接口先在这里加类型。
- `apps/web/app/*/page.tsx`：App Router 页面，全部 client component。
- `apps/web/lib/useSpeech.ts`：Web Speech API 封装，能力检测失败时隐藏入口。

## 约定

- 鉴权：`Authorization: Bearer <token>`，token 存 SQLite `tokens` 表，30 天有效。
- 判分只在服务端（`grade()`），前端不保存答案。
- 文案用中文，英语学习内容用英文；不出现广告位。
- 免费层靠限量（每日 1 课 + 3 分钟 AI），不做广告。
- 微信只做推广/体验课，不作为核心登录。

## 注意

- SQLite 文件默认在 `services/api/data/yiyayo.db`，可用 `YIYAYO_DB` 覆盖；已被 gitignore。
- 现有数据库升级靠 `init_db()` 里的 `ALTER TABLE`，索引要在迁移之后创建。
- 演示数据里的排行榜用户是种子数据，不是真实用户。
- Docker Compose 已提供，但当前沙箱无 Docker 权限，未验证。
