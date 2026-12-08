# v1.4–v1.6 交付与自动化规则

本文件记录 v1.4–v1.6 的波次计划、最终交付状态，以及后续用 Issue + 自动化继续推进时的运行规则。

## 里程碑

| 里程碑 | Issue | 状态 |
|---|---|---|
| v1.4 实时语音 | #4 #9 #12 #13 #14 | 已关闭 |
| v1.5 学习闭环 | #5 #8 #10 #11 #15 | 已关闭 |
| v1.6 商业化 | #16 #17 #18 | 已关闭 |
| Platform | #6 #7 #19 | 已关闭 |

## 波次与最终 PR

| 波次 | Issue | 合并 PR | 结果 |
|---|---|---|---|
| wave:1 | #4 服务端 TTS、#5 课程扩容、#6 PG CI、#7 E2E、#8 错题复习 | #21 #24 #22 #25 #23 | 5/5 完成 |
| wave:2 | #9 LiveKit 令牌、#10 每日计划、#11 听力跟读、#19 可观测性 | #26 #28 #29 #27 | 4/4 完成 |
| wave:3 | #12 语音 Agent、#13 实时客户端、#14 语音会话、#15 周报 | #30 #31 #31 #32 | 4/4 完成 |
| wave:4 | #16 免费额度、#17 支付订阅、#18 运营漏斗 | #33 #34 #35 | 3/3 完成 |

所有 PR 均满足：CI 全绿（api、api-postgres、web、e2e、voice-agent）、PR 描述包含变更/验证/未覆盖项，并以 squash merge 进入 `main`。

## 自动化规则

- 触发器：Issue 上的 `openhands` 标签。
- 轮询：每 10 分钟一次；单轮最多启动 5 个会话。
- 分支：每个 Issue 独立分支 `openhands/issue-<编号>`。
- PR：直接开成 ready for review，描述中写 `Closes #<Issue>`。
- 并发：同一波次内文件尽量不重叠；共享文件（`main.py`、`db.py`、`lib/api.ts`）的改动由后续 PR rebase 解决。
- 合并门槛：CI 全绿 + 至少一次人工 review；不直接推 `main`。
- 重跑：移除再重新添加 `openhands` 标签。
- 暂停：额度不足时移除标签，避免每 10 分钟重复失败；额度恢复后按波次重新添加。

### 当前自动化状态

wave:1 完成后，OpenHands 返回 “Usage limit reached”，wave:2 的标签被移除。wave:2–wave:4 随后以独立功能分支手工交付完成。后续新增 Issue 时，确认额度充足后再添加 `openhands` 标签。

## 验证命令

```bash
# API（SQLite）
python -m pytest services/api/tests -q

# API（PostgreSQL，设置 DATABASE_URL 后）
DATABASE_URL=postgresql://... python -m pytest services/api/tests -q

# Web 构建
cd apps/web && npm run build

# 关键链路 E2E
cd apps/web && npm run e2e
```

## 回滚

每个波次以独立 squash commit 进入 `main`，可整体回滚：

```bash
git revert <squash-commit>
```

数据库变更为增量列/新表，回滚代码不会删除已有数据；如需回滚 schema，请先备份并手工执行对应 `DROP COLUMN` / `DROP TABLE`。
