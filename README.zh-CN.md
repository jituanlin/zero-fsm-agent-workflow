# zero-fsm-agent-workflow

[![CI](https://github.com/jituanlin/zero-fsm-agent-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/jituanlin/zero-fsm-agent-workflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-Compatible-0f172a)](https://agentskills.io)

[English](README.md) | **简体中文**

> **外围严守计算型窄门与物理护栏，核心交还运行时语义调和。**  
> 面向事件驱动型 Coding Agent 研发工作流的开源架构 Skill、零依赖静态审计器与 `failClosed` 安全钩子参考实现（兼容 Claude Code · Cursor · Codex CLI）。

![Zero-FSM 架构分层图](assets/architecture.svg)

---

## 为什么需要这套架构模式

把 Coding Agent 从交互式问答窗口搬进持续运行的日常研发工作流（如 Issue 与讨论分诊、开放 PR 阻塞巡检、预览构建跟踪、已合入本地 Git Worktree 清理）时，工程实践很容易落入两个代价高昂的极端：

1. **状态机溢价（State-Machine Premium · 编译期穷举）**：沿用传统习惯编写上万行业务有限状态机、分支命名公式与单体 `state.json` 并发合并函数。开放协作中任何细微边角（例如修复 PR 打开次日，报告者在同一 Issue 补充新的区域复现条件）都会击穿预设规则，导致建造与打补丁的生命周期成本远超运行期节省的 Token。
2. **推理路由税（Inferential Routing Tax · 无门禁轮询）**：撤掉确定性门禁，将原始事件流直接喂给轻量判别模型做双跳路由（`Pure Reducer -> Actor`）。真实遥测显示，多源研发流中**往往有超过 95%–98% 的模型唤醒仅在充当昂贵的 `if` 过滤器**（判定“无需改码”），且弱相关噪音易诱发过度联想的伪待办。

**Zero-FSM（零业务状态机）** 在计算型控制与推理型控制之间划出了一条清晰的职责边界：

| 对比维度 | 传统重型业务状态机（FSM） | 双跳推理路由（`Reducer -> Actor`） | 持久化重放引擎（`Temporal` 等） | **Zero-FSM 窄门单跳模式** |
| :--- | :--- | :--- | :--- | :--- |
| **空闲与噪音成本** | 0 Token | 高（**95%+ 调用空转**） | 低–中 | **0 Token** |
| **开放边角适应力** | 脆弱（受限于编译期枚举） | 高，但易受弱信号干扰误触发 | 中（规则升级需维护重放兼容性） | **高（唤醒时对照 Git/PR 真实现场调和）** |
| **控制面维护负担** | 万行胶水代码与状态机测试夹具 | 中 | 中 + 独立运行时基础设施 | **薄确定性窄门 + `<160` 行意图 `SKILL.md`** |
| **超时 / 中断恢复** | 需手写复杂状态回滚分支 | 缺乏统一保证 | 函数级历史日志确定性重放 | **记录 `deferred`，下次唤醒核对外部事实源自愈** |
| **最佳适用区间** | 日均万次固定规则 / 百毫秒低延迟链路 | 早期概念验证 | 跨数周不可逆资金/供应链长事务 | **维护者值守台与小团队研发自动化** |

---

## 四项核心工程设计

1. **零 Token 计算型窄门（Computational Narrow Gate）**：用确定性代码执行严格硬信号白名单（未回复的显式 `@维护者`、负责人名下开放 PR 的合并冲突/失败 CI/未回实质评审、显式 `Watch` 指纹变化、人工手动派发），对称过滤机器人通知、`"+1 / 谢谢"` 附和、**维护者已在网页端回复的线程自动销账**，以及 PR 上的纯 `Approved / LGTM` 认可水评。
2. **前置上下文预装（Push Pre-hydration）优先于静态 `DATA.md`**：在后台无头唤醒前，由宿主确定性组装紧凑增量切片直接注入单跳会话，省去冷启动找文件开销并杜绝过期路径死链；仅在交互式按需查数场景下启用精简 `DATA.md` 并配静态审计。
3. **追加式态势账本（`ledger/actions.jsonl`）与 `stickyRefs` 保护**：废除领域业务状态枚举，仅保留极简容器生命周期标记（`dispatched`、`updated`、`deferred`、`snoozed`、`closed`），一切业务上下文与证据写入自由文本 `note`。任务超时（`SIGTERM`）仅追加 `deferred`，冷却后由新进程直接核查 Git 提交、远端分支与预览环境完成无损续跑；折叠视图自动保护 `watch_condition`、`advise_only` 等粘性约束字段不丢失。
4. **默认阻断的计算型安全护栏（Fail-Closed Guardrails）**：将外部 Issue、PR 评论与日志严格视为不可信数据，在独立 `runner-workspace` 挂载原生钩子（Claude Code `PreToolUse` 退出码 `2` / Cursor `failClosed: true`），在进程层物理阻断强推、直推保护分支、自动合入/批准、篡改代理配置以及绕过 `--action-id` 幂等 CLI 的直接对外发布。

---

## 明确的不适用边界

- **高频固定规则或百毫秒级实时链路**：每次冷启动 Coding Agent 存在秒级延迟与底座上下文开销，日均万次调用或毫秒级响应场景应继续使用确定性代码状态机。
- **缺乏幂等外部事实源的不可逆业务**：研发自动化之所以能靠 `deferred` 轻量自愈，是因为 Git 分支、提交哈希与 PR 本身提供了可随时核查的权威快照；涉及资金扣款或缺乏状态查询接口的遗留系统应采用具备 Saga 补偿机制的持久化执行框架。
- **多租户共享服务端**：扁平 `.jsonl` 账本面向单人维护台或信任边界一致的小型工程团队（运行态目录须置于业务代码仓之外的 `0700` 私有路径），多租户权限隔离仍需常规数据库与服务端承载。

---

## 安装方式

### 方式一：通过 `skills` CLI 安装

```bash
npx skills add jituanlin/zero-fsm-agent-workflow
```

### 方式二：克隆后软链至本地客户端目录

```bash
git clone https://github.com/jituanlin/zero-fsm-agent-workflow.git

# Cursor / Codex / 跨客户端共享目录
mkdir -p ~/.agents/skills
ln -s "$(pwd)/zero-fsm-agent-workflow/skills/zero-fsm-agent-workflow" ~/.agents/skills/zero-fsm-agent-workflow

# Claude Code
mkdir -p ~/.claude/skills
ln -s "$(pwd)/zero-fsm-agent-workflow/skills/zero-fsm-agent-workflow" ~/.claude/skills/zero-fsm-agent-workflow
```

---

## 静态契约审计与护栏红队测试

仓库内置零第三方依赖的 Python 3 静态审计脚本与 Node.js 原生护栏红队测试套件：

```bash
# 1. 审计无头 Push / Pre-hydration 控制面与状态目录
python3 skills/zero-fsm-agent-workflow/scripts/audit_workspace.py \
  --mode push --require-guard \
  examples/minimal-control-plane \
  examples/minimal-control-plane/state-example

# 2. 运行审计器单测与提示词注入拦截红队测试
python3 -m unittest discover -s skills/zero-fsm-agent-workflow/scripts -p "test_*.py" -v
node --test examples/minimal-control-plane/runner-guard/guard-hook.test.mjs
```

---

## 延伸阅读与设计长文

- **架构复盘长文**：[《事件驱动型 Coding Agent 的架构权衡：从有限状态机到运行时语义调和》](https://jituanlin.github.io/blog/zero-fsm-agent-workflow/)（详解三次架构迭代遥测账本与中断自愈链路；中文专栏首发于微信公众号「**波登**」·《AI 研发工程化实战》合集）
- **更多工程文章**：[jituanlin.github.io](https://jituanlin.github.io)

---

## 开源许可

基于 [MIT License](LICENSE) 开源发布。
