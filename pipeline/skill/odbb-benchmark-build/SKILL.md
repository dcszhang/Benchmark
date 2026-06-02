---
name: "odbb-benchmark-build"
description: "当用户在 ODBB_Benchmark 仓库中，需要从 NCCN 指南 PDF 出发新建或续跑 Step 01-10 的 benchmark 搭建流程时使用；新癌种默认应先完成 Step 06.5 的 cancer-specific slot discovery，再进入 Step 07-08 的出题主链；也适用于只执行 Step 09-10 的题库入库与 release 冻结。"
---

# ODBB Benchmark Build

## Overview

这是一个 **repo-specific workflow skill**。它只适用于当前 `ODBB_Benchmark` 仓库，用来驱动从 NCCN PDF 到 benchmark release 的全链路流程。

默认工作目录是仓库根目录，默认操作对象是 `workspaces/<workspace>/`。如果当前目录里看不到 `benchmark_build_workflow.md`、`scripts/` 和 `workspaces/`，先停止并说明这个 skill 只适用于该仓库。

仓库级默认依赖位置也固定：

- 模型密钥文件默认在 repo root 的 `.env`
- 检索索引默认在 repo root 的 `.byaldi/`

不要去别的目录猜测这两个位置；默认先在仓库根目录找。

## When To Use

在以下情况使用这个 skill：

- 需要从头新建一个癌种 workspace，并从 `Step 01` 跑到 `Step 10`
- 已有 workspace，需要根据 `meta/step_status.json` 续跑主链
- 只想做出题主链，重点执行 `Step 07-08`
- 只想把 formal questions 入库并冻结 release，重点执行 `Step 09-10`

不要在以下情况使用这个 skill：

- 需要通用医学 benchmark 方法学建议，但不在本仓内落地
- 只想讨论临床内容，不需要执行仓内脚本
- 仓库结构和当前 `ODBB_Benchmark` 不一致

## Workflow Routing

1. 先确认当前仓库是 `ODBB_Benchmark`，且命令从 repo root 运行。
2. 如果是新癌种，默认从 `Step 01` 开始。
3. 如果 workspace 已存在，先读 `workspaces/<workspace>/meta/step_status.json`，再决定续跑哪一步。
4. 如果只做题目生成，默认重点查看 `references/step07_08.md`。
5. 如果只做入库和冻结，默认重点查看 `references/step09_10.md`。

## Default Execution Order

默认全链路顺序：

1. `Step 01-04`：建 workspace、冻结 PDF、逐页扫描、建立 anchor-evidence link graph
2. `Step 05-06`：从 bundle 起局部图、合并全局图、落 registry layer
3. `Step 06.5`：做一次性 cancer-specific slot discovery，并完成人工确认
4. `Step 07-08`：定义出题策略与合同，生成 formal benchmark questions
5. `Step 09-10`：自动入库并冻结 release manifest

模型使用边界：

- 会调用模型：`Step 03`、`Step 04`、`Step 05`、`Step 06.5`、`Step 07`
- 默认不调用模型：`Step 01`、`Step 02`、`Step 06`、`Step 08`、`Step 09`、`Step 10`

## Step Selection Guide

- 需要新开癌种并绑定 PDF：看 `references/step01_04.md`
- 需要补图、合图、建 registry，或新癌种的 slot discovery：看 `references/step05_06.md`
- 需要把路径结构转成正式 benchmark questions：看 `references/step07_08.md`
- 需要产出最终题库文件并锁版：看 `references/step09_10.md`

默认不要一次性把 4 份 references 全部读入；只加载当前任务涉及的那一份或两份。

## Hard Rules

- 这是仓库内执行 skill，不是跨项目通用方法论 skill。
- 所有命令默认从 repo root 运行。
- 模型相关步骤默认从 repo root 的 `.env` 加载 `ARK_API_KEY`。
- Step 04 默认从 repo root 的 `.byaldi/` 读取检索索引。
- 对所有会调用豆包的仓内脚本，默认采用**高并发优先**策略，不再机械地从 `--max-workers 10` 或 `--model-max-workers 10` 起步。
- 更具体地说：
  - 若任务天然可并行，默认把并发度提到**接近任务数**或脚本支持的安全上限，而不是保守小并发。
  - 只有在明确观察到本机压力、网络拥塞或 provider 侧异常时，才回退并发度。
  - “高并发优先”不等于盲目无限开线程；优先使用脚本已有的 `--max-workers` / `--model-max-workers` 参数，把并发度设到对当前任务足够激进的水平。
- 对所有豆包调用失败的情况（包括但不限于 `invalid JSON`、空响应、截断输出、`remote end closed connection`、`read operation timed out`），默认视为**待清零失败项**，不要把一次失败直接当最终状态。
- 推荐执行口径：
  - 先跑整批高并发主任务。
  - 把失败项按 pair / anchor / unit 积攒出来。
  - 再做 failure-only mop-up retry，只重跑失败项。
  - 反复重试，直到：
    - 所有必需结果成功返回；或
    - 明确确认是非暂时性阻塞，并已向用户说明阻塞点。
- 对 `Step 04B`、`Step 05B`、`Step 06.5`、`Step 07` 这类下游依赖上游完整结果的模型步骤，默认**不要带着可重试失败项进入下一步**。
- 只有在失败项已经清零，或已确认失败项不影响下游且用户明确接受时，才允许继续往后续步骤推进。
- 新癌种首次进入 `Step 07` 前，默认必须先完成 `Step 06.5`，并确保 `registry/cancer_specific_slot_discovery.json` 是成功的 `model` 产物，且已标记 `human_review_completed = true`。
- `Step 06.5` 必须调用豆包模型；没有模型成功响应就默认失败，不接受 deterministic fallback 作为成功结果。
- `Step 06.5` 当前也支持 packet 级高并发；`--max-workers 0` 表示按待处理 discovery packet 数自动开满。
- `Step 07` 默认必须调用豆包模型；没有模型成功响应就默认失败，不接受 deterministic fallback 作为生产结果。
- 旧 workspace 如需跳过 `Step 06.5` 门槛，只能显式使用 legacy/backfill override；skill 默认不走该 override。
- `Step 07` 的 deterministic 路径只保留给显式 legacy/debug override；skill 默认不走该 override。
- `Step 07` 负责定义 strategy、case schema、answer/scoring contract 和正式题型。
- `Step 08` 只负责实例化 formal question item，不重新发明上游合同。
- 当前正式题型共有六类：
  - `single_path_decision`
  - `upstream_routing_decision`
  - `missing_information_request`
  - `parallel_option_disambiguation`
  - `in_guide_handoff_resolution`
  - `evidence_resolution_request`
- `external_guideline_handoff` 当前不是正式题型，而是 `accepted_residual` lane 的 triage family。
- `slot_resolution_only` 当前也不是正式题型，而是 `supplemental_missing_info` lane 的 triage family。
- `Step 09` 是自动入库，不做人审 gate；当前允许入库的是：
  - `primary_ready`
  - `structured_triage_ready`
  - `supplemental_missing_info`
  - `accepted_residual`
  - `not_ready` 不应作为正常 release lane 进入正式题库
- `Step 10` 是冻结 `release_manifest.json`；默认视为锁版，只有显式要求重冻同一版时才使用 `--overwrite`。
- 如需更细规则，以 repo 内的 `benchmark_build_workflow.md` 为母文档，但不要把整份母文档默认读入 skill 上下文。

## Formal vs Exploratory

- 正式线：
  - `Step 06.5` 之后仍要求真正的人工确认，只有 `human_review_completed = true` 才能在不跳 gate 的情况下进入 `Step 07`。
- 探索线：
  - 允许先做一版 AI pre-review，再显式用 `--skip-slot-discovery-gate` 继续跑 `Step 07-10`。
  - AI pre-review 只能作为探索性预审，不得把它伪装成 `human_review_completed = true`。
  - 探索线的目标是先发现题目层问题、再回补 slot / derivation / graph；不是替代正式的人审协议。

## Reference Map

- `references/step01_04.md`
  - `Step 01-04` 的输入、输出、最小命令、失败条件与硬规则
- `references/step05_06.md`
  - `Step 05-06` 的局部图、全局图、registry 构建规则
- `references/step07_08.md`
  - `Step 07-08` 的出题策略、题型、contract、item instantiation 与 scorer 边界
- `references/step09_10.md`
  - `Step 09-10` 的自动入库、release 文件和冻结规则
