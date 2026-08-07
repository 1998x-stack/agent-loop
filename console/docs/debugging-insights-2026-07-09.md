# Agent Loop Console — 调试洞察与架构教训

> 2026-07-09 实战调试会话沉淀。涵盖从"页面无响应"到"完整执行循环"全过程的根因分析、设计缺陷和可观测性改进。

---

## 目录

1. [Bug 1: opencode provider 静默失败](#bug-1-opencode-provider-静默失败)
2. [Bug 2: AI 模型文件系统漫游](#bug-2-ai-模型文件系统漫游)
3. [Bug 3: prompt 传递方式决定模型行为](#bug-3-prompt-传递方式决定模型行为)
4. [Bug 4: SSE 管道完整但 UI 默认值掩盖真相](#bug-4-sse-管道完整但-ui-默认值掩盖真相)
5. [架构风险: Dirty State 恢复协议](#架构风险-dirty-state-恢复协议)
6. [架构风险: Invisible Dead Zone](#架构风险-invisible-dead-zone)
7. [设计原则总结](#设计原则总结)

---

## Bug 1: opencode provider 静默失败

### 现象

`http://192.168.146.137:8003/task/demo-app-20260709-020350-e97b` 页面始终无变化。任务状态从 `chatting` → `init` → `execute` 流转正常，但 `feature_list.json` / `init.sh` / `.claude-progress.txt` / `.git/` 四个产出物全为空。

### 根因

`backend/app/main.py:42-55` 中 `_ensure_opencode_config()` 写入 opencode 配置时携带了 `"npm": "@ai-sdk/openai-compatible"` 字段：

```json
"agent-loop": {
    "npm": "@ai-sdk/openai-compatible",  // ← 罪魁祸首
    "baseURL": "{env:IAUTO_BASE_URL}",
    ...
}
```

`@ai-sdk/openai-compatible` 是 Vercel AI SDK 的外部 npm provider。opencode 在运行时尝试加载该包后 **在 ~400ms 内静默失败**：API stream 启动即终止，exit code = 0，无任何错误输出。

而 opencode 原生的 OpenAI-compatible 集成（`deepseek` provider，无 `npm` 字段）使用相同的 API endpoint 和凭证，**完全正常工作**。

### 修复

```diff
  existing["provider"]["agent-loop"] = {
-     "npm": "@ai-sdk/openai-compatible",
      "name": "Agent Loop (IAgent)",
      "options": {
-         "baseURL": "{env:IAUTO_BASE_URL}",
+         "baseURL": "{env:IAUTO_BASE_URL}/v1",
          "apiKey": "{env:IAUTO_API_KEY}",
      },
      ...
  }
```

### 教训

**exit code 对 AI agent 子进程不可信。** 传统 Unix 约定下 exit 0 = 成功，但 AI agent 调用可能：

- API 静默失败 (exit 0)
- 模型生成空响应 (exit 0)
- 模型理解错误但仍正常退出 (exit 0)

**防御策略：** 子进程结束后校验产出物是否实际存在，而非仅检查 exit code。

```python
# loop_runner.py: run_init() 中已有的校验
if exit_code == 0:
    # 还需要检查 feature_list.json 是否实际生成
    # 当前只依赖 exit code —— 不够
```

---

## Bug 2: AI 模型文件系统漫游

### 现象

修复 Bug 1 后，执行 `opencode run` 仍不产出文件。通过 `--print-logs` 调试发现，模型的第一条 `Read` 指令不是读取任务目录，而是 `/workspace/data/xieming/iauto-codes/agent-loop-console/backend` —— 它找到了另一个 git 仓库并在那里分析项目。

### 根因

`create_subprocess_exec(cwd=str(task_dir))` 正确设置了进程工作目录，但 **AI 模型不受进程 cwd 约束**。模型收到 init prompt 后，面对空荡荡的任务目录（只有 prompts/ 和 .agent-loop/），主动探索文件系统寻找上下文，发现了 `agent-loop-console` 项目（有 .git/、有代码），于是假设那才是目标项目。

### 修复

在 prompt 开头锚定工作目录：

```python
anchored_prompt = (
    f"Working directory (you MUST create all files here): {task_dir}\n"
    f"Project to build: {task['name']}\n"
    f"Do NOT navigate to other directories. "
    f"This directory is the project root.\n\n"
    f"{prompt_text}"
)
```

### 教训

**AI agent 的"工作目录"概念与进程不同。** 进程 cwd 只是文件系统默认路径，AI 模型在任何目录都可能调用 `Read /arbitrary/path`。沙箱约束不能仅靠 cwd，需要：

1. prompt 级别显式锚定
2. 长期考虑文件系统沙箱/容器隔离

---

## Bug 3: prompt 传递方式决定模型行为

### 现象

修复 Bug 1 + Bug 2 后，手动 `opencode run "$PROMPT"` 成功创建了所有文件（16 features 的 TODO website），但 `loop_runner.py` 的 `_run_opencode` 调用同一命令仍无产出。

### 根因

原始代码将 prompt 写入临时文件再传路径：

```python
temp_prompt.write_text(prompt_text)
proc = await create_subprocess_exec("opencode", "run", "--model", model, str(temp_prompt), ...)
```

opencode 接收到文件路径参数时，将其解释为 **"Read this file"**（读取操作），模型于是**分析**文件内容而非**执行**其中指令。

改为直接传递 prompt 内容后：

```python
proc = await create_subprocess_exec("opencode", "run", "--model", model, prompt_text, ...)
```

opencode 将其解释为**直接指令**，模型**执行** prompt 中的要求。

### 教训

**CLI 工具的隐式语义约定可能是致命的。** 同一个 prompt 内容，文件路径 vs 直接字符串的传递方式导致模型行为从"分析模式"切换到"执行模式"。这是 opencode 的设计选择，但不在任何文档中，只能通过实验发现。

**防御策略：** 封装 prompt 传递为稳定接口，避免调用方接触这种隐式约定。

---

## Bug 4: SSE 管道完整但 UI 默认值掩盖真相

### 现象

用户报告 "一个一个 execute 还是没有感知" —— 连续触发 execute 迭代，但看不到任何进展。

### 真相

整条实时数据管道正常运行：

| 环节 | 状态 |
|------|------|
| `loop_runner._emit_log()` | ✅ broadcast via SSE |
| `useSSE` hook | ✅ 接收 log event |
| `DashboardView.handleSSEEvent` | ✅ 追加到 logLines |
| `LogSection` 渲染 | ✅ 渲染 `<pre>` 元素 |
| **LogSection 默认展开** | **❌ `useState(false)`** |

`DashboardView.tsx` 中一行代码：

```tsx
const [expanded, setExpanded] = useState(false);
```

加上 execute agent 的"全有或全无"提交策略（所有工作结束后才 commit + 标记 passing），用户在 5-15 分钟内看到：

- `running: true` — 但没有工作动画
- `passing: 0/16` — 持续不变
- 日志面板折叠 — 看不到实时输出

等 agent 完成后，瞬间变成 `passing: 1/16` —— 用户刚才等的几分钟里没有任何中间信号。

### 修复

```diff
- const [expanded, setExpanded] = useState(false);
+ const [expanded, setExpanded] = useState(autoExpand ?? false);
+ // autoExpand=true when agent is running or has log lines

  <div className="stat-card-value">
    <span className={`badge status-${state.status}`}>{state.status}</span>
+   {state.running && <span>⏳ working...</span>}
  </div>
```

### 教训

**开发视角 ≠ 用户视角。** 开发时看 console / network tab 能看到 SSE 数据流 = "功能正常"，但用户看到的是 GUI —— 一个折叠的 panel 等于不存在。

**防御策略：** UI 组件的"默认折叠"设计必须有条件逻辑——agent 运行时强制展开。

---

## 架构风险: Dirty State 恢复协议

### 现状

execute.md 的 session 协议要求**所有工作在结束后一次性 commit**：

```
实现 → 验证 → commit 实现 → 改 feature_list.json → commit 标记 
→ 写 progress log → commit 日志
```

若 agent 在中途崩溃（API 超时 / token 耗尽 / OOM / SIGKILL），留下：

- 未跟踪的文件 (`git status --porcelain` 非空)
- feature_list.json 未更新
- progress log 未追加

### 风险链

```
Agent #1: 实现 F0001 (5 min) → API 超时崩溃
  → 遗留: ?? src/, ?? pyproject.toml (未提交)
Agent #2: startup step 6 → git status 非空
  → execute.md: "commit or stash"
  → AI 判断: "stash accidental artifacts"
  → Agent #1 的 5 分钟工作被 stash → 永久丢失
```

### 建议

| 策略 | 描述 |
|------|------|
| **增量提交** | 文件创建后立即 commit，不要等到 session 结束 |
| **非 AI 恢复** | dirty state 的处理不应依赖 AI 判断，应由确定性脚本处理 |
| **快照** | 每次 agent 启动前 `git stash` + tagged backup |
| **checkpoint** | 轻量级的"我做到这里了"标记，减少恢复时的歧义 |

---

## 架构风险: Invisible Dead Zone

### 定义

从 agent 开始工作到任何可观测状态变化之间的时间窗口。

```
agent start
    │
    ├─ 读 context 文件 (10s)         ← 不可观测
    ├─ 选 feature (5s)              ← 不可观测
    ├─ 写代码 (3-10 min)            ← 不可观测（文件未 commit）
    ├─ E2E 验证 (1-2 min)           ← 不可观测
    ├─ commit 实现 (1s)             ← 🟢 git log 可见
    ├─ 标记 passing (1s)            ← 🟢 feature_list 可见
    └─ 写 progress log (1s)         ← 🟢 progress 文件可见
                                agent end
```

**当前 Dead Zone: 5-15 分钟**

### 影响

- 用户无法判断 agent 是"在工作"还是"卡住了"
- API 轮询 (`GET /api/tasks/{id}/state`) 在 dead zone 内无任何变化
- 传统健康检查（exit code / process alive）无法区分正常工作和死锁

### 建议

| 策略 | 描述 |
|------|------|
| **中间 SSE event** | 文件创建即发 `file_created` event，不等到 commit |
| **进度估算** | 基于历史 session 时长估算当前 feature 剩余时间 |
| **心跳** | agent 每 N 秒静默完成一个步骤时发 ping |
| **步骤级 SSE** | agent 执行 startup sequence 每一步时发 `step_check` event |

---

## 设计原则总结

| # | 原则 | 反例 |
|---|------|------|
| 1 | **不要信任 AI agent 的 exit code** | Bug 1: exit 0 但什么都没做 |
| 2 | **AI 不受文件系统约束，需要 prompt 锚定** | Bug 2: cwd 正确但模型漫游 |
| 3 | **接口隐式语义是 bug 的温床** | Bug 3: 文件路径 vs 直接字符串 |
| 4 | **UI 默认值必须考虑用户视角，而非开发视角** | Bug 4: SSE 数据在流但面板折叠 |
| 5 | **AI agent 会崩溃，恢复不能依赖 AI** | Dirty state: agent 判断 agent 的残留 |
| 6 | **降低不可观测窗口，否则用户无法信任系统** | Dead zone: 5-15 min 无反馈 |
| 7 | **产出物校验 > exit code 校验** | 所有 4 个 Bug 的共同教训 |

---

## 相关文件

| 文件 | 关联问题 |
|------|---------|
| `backend/app/main.py` | Bug 1: `_ensure_opencode_config()` — npm 字段 |
| `backend/app/loop_runner.py` | Bug 2: anchored prompt; Bug 3: prompt 传递方式 |
| `~/.config/opencode/opencode.jsonc` | Bug 1: agent-loop provider 配置 |
| `frontend/src/components/DashboardView.tsx` | Bug 4: LogSection expanded 默认值 |
| `frontend/src/App.tsx` | SSE 事件路由 |
| `backend/app/prompts/init.md` | Bug 2: 缺少项目描述注入 |
| `backend/app/prompts/execute.md` | Dity state: 恢复协议依赖 AI 判断 |
