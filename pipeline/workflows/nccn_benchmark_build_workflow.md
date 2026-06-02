# Benchmark搭建总流程

这份文档就是新路线的总说明书。  
它不是用来代替脚本干活的，而是用来把“我们到底按什么顺序做、每一步该交什么东西”写清楚。
## 模型接入配置
现在已经定下来的东西是：

- 豆包通用调用脚本在：`doubao_code.py`
- 现在走的是 OpenAI 兼容接口方式
- 当前默认接口地址是：`https://ark.cn-beijing.volces.com/api/v3`
- 当前默认模型是：`doubao-seed-2-0-pro-260215`
- API key 从环境变量里拿：`ARK_API_KEY`
- `.env` 只负责放密钥，不负责定义业务流程

另外，后面只要调用模型，脚本层必须把这些东西一起记下来：

- 接口地址，也就是 `base_url`
- 用的模型名
- 采样参数
- 用的是哪份 prompt
- 这次喂给模型的输入是什么
- 模型原样返回了什么
- 最终输出写到了哪个文件

## 模型调用并发与重试总原则

后面凡是会调用豆包的步骤，统一按下面这套口径执行：

- 默认采用**高并发优先**，不再机械地从小并发起步。
- 只要任务天然可并行，就优先把 `--max-workers` / `--model-max-workers` 提到接近当前待处理单元数或脚本支持的安全上限。
- 只有在明确观察到 provider 限流、本机压力、网络拥塞时，才下调并发。
- 这不等于盲目无限开线程；优先使用脚本已有的并发参数，不要为了追求并发去改业务逻辑。
- 对所有模型失败，默认都先视为**待清零失败项**，包括但不限于：
  - `invalid JSON`
  - 空响应
  - 截断输出
  - `remote end closed connection`
  - `read operation timed out`
- 标准处理顺序：
  1. 先跑整批高并发主任务
  2. 把失败项按 page / pair / anchor / bundle / batch 积攒出来
  3. 再做 failure-only retry，只重跑失败项
  4. 反复补跑，直到失败项清零，或明确确认是非暂时性阻塞
- 对依赖上游完整结果的模型步骤，默认**不要带着可重试失败项进入下一步**。
- 只有在失败项已经清零，或已明确确认失败项不影响下游且你显式接受时，才允许继续往后推进。

## 真正一步一步怎么做

## Step 01

**步骤名称**  
挑出这次要做的癌种，并创建这轮工作的文件夹

**这一步到底在干嘛**  
先从 `NCCN_English_Latest/manifest.csv` 里挑出一个这条新路线里还没开始处理的癌种 PDF。  
挑出来以后，马上在 `workspaces/` 下面给它创建这轮工作的独立文件夹。

**用哪个脚本**  
`scripts/start_next_cancer.py`

**开始前要准备什么**  
- `NCCN_English_Latest/manifest.csv`
- `NCCN_English_Latest/` 里的 PDF 文件
- 当前的 `workspaces/` 目录
- 显式指定的癌种 key
- 如果想自动挑下一个癌种，必须显式允许自动模式

**做完会得到什么**  
- 一个新的工作文件夹
- `meta/workspace_meta.json`
  - 这是这轮工作的登记表
- `meta/step_status.json`
  - 这是这轮流程走到哪一步的状态表
- 一套空的基础目录

**会不会调用模型**  
不会

**做到什么程度才算过关**  
- 成功从 manifest 里选出一个这条新路线还没开始的癌种
- 成功找到对应的 PDF
- 成功创建这轮工作的文件夹
- 能一眼看出这轮处理的是哪个癌种、哪一年、哪一版
- 默认不重复给同一个癌种新开第二个工作区

**什么情况算失败**  
- manifest 里有记录，但找不到对应 PDF
- 已经没有可选的未开始癌种
- 同名工作文件夹已经存在
- 选中的癌种信息和实际文件对不上
- 当前癌种已经有工作区，但你还想再重复开一个
- 自动模式扫到一个“已经开工但还没完成 Step 02”的癌种，却继续往后跳

**skill 调度时的最小运行方式**  
正式 skill 口径：默认显式指定癌种。

`python3 scripts/start_next_cancer.py --cancer-key 结肠癌`

仅在明确允许自动模式时使用：
`python3 scripts/start_next_cancer.py --auto-next`

skill 里的硬规则：
- 默认优先显式传 `--cancer-key`
- `--auto-next` 只能算受控模式，不应作为默认模式
- 如果某个癌种已经有工作区，Step 01 默认不再重复开新工作区
- 如果自动模式遇到“已有工作区但 Step 02 还没完成”的癌种，应该直接停下，而不是悄悄跳过
---

## Step 02

**步骤名称**  
给这份 PDF 补身份证信息

**这一步到底在干嘛**  
把当前 PDF 的身份信息冻结到 source_manifest.json。

**用哪个脚本**  
`scripts/freeze_source.py`

**开始前要准备什么**  
- Step 01 生成的 `meta/workspace_meta.json`
- 这轮选中的 PDF 文件

**做完会得到什么**  
- `source/source_manifest.json`
  - 里面会记下这份 PDF 的路径、文件指纹、大小、页数、癌种和版本信息
  - 现在还会额外记下：
    - `workspace_meta.json` 的路径和哈希
    - 当前 `manifest.csv` 的路径和哈希

**会不会调用模型**  
不会

**做到什么程度才算过关**  
- 文件路径写清楚了
- 文件指纹写清楚了
- 页数写清楚了
- 当前 `workspace_meta.json` 和 `manifest.csv` 能互相对上
- 默认不会悄悄覆盖已有的 `source_manifest.json`

**什么情况算失败**  
- 找不到 PDF
- PDF 页数读不出来
- 文件信息没记全
- `workspace_meta.json` 里的记录和当前 `manifest.csv` 对不上
- 已有 `source_manifest.json`，但你没有明确说要覆盖，却还是被重写了

**skill 调度时的最小运行方式**  
正式 skill 口径：
`python3 scripts/freeze_source.py --workspace 你的工作文件夹名`

仅核对时使用：
`python3 scripts/freeze_source.py --workspace 你的工作文件夹名 --dry-run`

仅在明确重冻时使用：
`python3 scripts/freeze_source.py --workspace 你的工作文件夹名 --overwrite`

skill 里的硬规则：
- Step 02 默认不覆盖已有 `source_manifest.json`
- 如果已有 `source_manifest.json` 且内容一致，可以直接视为 already frozen
- 如果已有 `source_manifest.json` 但内容不同，必须显式传 `--overwrite`
- Step 02 在写入前，必须回头核对当前 `manifest.csv`

---

## Step 03

**步骤名称**  
先让模型逐页扫描这本指南的结构

**这一步到底在干嘛**  
把 PDF 每一页渲染成图片，并让模型返回页级结构化扫描结果：

- 这一页大概是什么类型
- 这一页是不是主干流程页
- 这一页是不是原则页、脚注页、更新页、目录页之类的配套页面
- 这一页大概在讲什么
- 这一页里有没有明显的条件词、模块编号、交叉引用

这一步支持高并发；正式运行默认走“整批高并发 + failure-only retry”。

**用哪个脚本**  
`scripts/scan_pages_with_model.py`

**开始前要准备什么**  
- `source/source_manifest.json`
- 这轮选中的 NCCN PDF
- 写死的逐页扫描 prompt：`prompts/page_scan.system.txt`
- 模型调用脚本 `doubao_code.py`

**做完会得到什么**  
- `inventory/page_scan_draft.jsonl`
  - 逐页扫描草稿
- `inventory/page_scan_manifest.json`
  - Step 03 正式运行清单
  - 至少记录：
    - `source_manifest.json` 哈希
    - prompt 哈希
    - 模型名和采样参数
    - PDF 页数和 PDF 指纹
- `inventory/page_images/`
  - 单页渲染图像
- `inventory/page_scan_raw/`
  - 单页原始模型返回
- `inventory/page_scan_status.json`
  - 逐页状态表

**会不会调用模型**  
会

**做到什么程度才算过关**  
- 每一页都有一条结构化扫描记录
- 只有“当前这一版 `page_scan_manifest.json` 对应的整本 PDF 都扫完了”，Step 03 才能算正式完成
- 如果只是抽样试跑、按页重扫或局部补扫，不算 Step 03 正式完成
- 至少能区分出这些页面类型：
  - cover
  - panel
  - toc
  - updates
  - flowchart
  - principles
  - footnote
  - references
  - staging
  - abbreviations
  - discussion
  - other
- `is_tree_seed` 字段可用
- 条件词、模块编号、交叉引用字段可用
- 每条记录里至少要能保留这些信息：
  - `source_pdf_page`
  - `page_title_guess`
  - `page_kind`
  - `is_tree_seed`
  - `seed_strength`
  - `primary_topic_guess`
  - `page_summary`
  - `direct_clues`
  - `nccn_page_id_candidates`
  - `cross_reference_mentions`
  - `node_constraint_clues`
  - `needs_manual_review`

**什么情况算失败**  
- 只留下很空的摘要，后面根本没法接 Step 04
- 逐页记录缺失太多，导致很多页没有扫描结果
- 模型输出没有结构化保存
- 某一页失败以后，整轮直接崩掉，导致后面页数根本没机会继续扫
- 改了 `source_manifest`、prompt 或模型参数，却还在继续复用旧的逐页结果
- 还没逐页扫清楚，就想直接去归组、抽证据或长路径树

**最小运行方式**  
调试口径：可用 `--start-page / --end-page / --pages`。

`python3 scripts/scan_pages_with_model.py --workspace 你的工作文件夹名 --start-page 1 --end-page 3`

正式口径：整本运行使用固定覆盖和重试参数。

`python3 scripts/scan_pages_with_model.py --workspace 你的工作文件夹名 --overwrite`

上面这条命令只是参数形式示例，不再代表默认并发策略。

正式口径：
- 默认把 `--max-workers` 提到接近当前任务量或脚本/本机可承受上限，而不是保守小并发
- 整批跑完后，必须把失败页收集出来做 failure-only retry
- 只有失败页清零，Step 03 才能算正式完成

skill 里的硬规则：
- 抽样试跑只算调试，不算正式完成
- `--extract-only` 只算准备页图，不算正式完成
- 只要 `source_manifest.json`、prompt 或模型参数变了，旧的 Step 03 结果就视为过期
- 结果过期后，必须对整本书重新执行一次 `--overwrite`，不能只补几页

---

## Step 04

**步骤名称**  
先给锚点建立证据链接，再从链接里长出树种子包

**这一步到底在干嘛**  
Step 04 先建立 `anchor-evidence link graph`，再从 graph 物化 `tree seed bundle`。

逻辑动作：
1. `anchor refinement`
2. `candidate recall`
3. `local link judgement`
4. `anchor-level coherence`
5. `bundle materialization`

当前版本的 anchor refinement 规则：
- 只把 `page_kind = flowchart` 且 `seed_strength = high / medium` 的页升格成 page-level anchor
- `principles` 等误判 tree seed 页不能直接升格成 anchor

**用哪个脚本**  
这一步建议拆成 4A、4B、4B2、4C 四小段：

- `scripts/build_anchor_candidate_pool.py`
  - 先给锚点准备候选支持页池
- `scripts/judge_anchor_links_with_model.py`
  - 再让模型判断每一条候选关系到底成不成立
- `scripts/run_anchor_link_coherence_pass.py`
  - 再对单个 anchor 下已经判过的 link 集合做一次一致性复核
- `scripts/materialize_tree_seed_bundles.py`
  - 最后再从关系表里整理出树种子包草稿

正式 skill 口径：按固定顺序执行 `4A -> 4B -> 4B2 -> 4C`。

硬规则：
- `4A` 没完成，不能进 `4B`
- `4B` 没完成，或仍有可重试失败项没清零，不能进 `4B2`
- `4B2` 没完成，不能进 `4C`
- `4C` 现在默认把 `4B2` 当正式输入，不应把 coherence pass 当可选项

**开始前要准备什么**  
- `inventory/page_scan_draft.jsonl`
- `source/source_manifest.json`
- 根目录 `.byaldi/` 里与当前 PDF 对应的索引
  - 当前版本默认把它当正式依赖
  - 当前 PDF 没有对应索引时，`4A` 直接失败

Step 04 与当前 `page_scan_draft.jsonl` 和 `source_manifest.json` 强绑定；上游变动即视为过期。

候选召回 = 规则主干 + 相似度扩召回；模型只做局部 link judgement。

候选层现在明确分成三层：
- `hard`
  - 显式页号 / 显式交叉引用 / 明确 see-also 指向
- `structural`
  - 同 family、相邻 flow、相邻 support、同 section 这类结构强相关
- `soft`
  - 相似度检索召回

当前候选层允许值：
- `hard`
- `structural`
- `soft`

**做完会得到什么**  
- `evidence/anchor_registry_draft.jsonl`
  - refinement 之后的锚点清单草稿

- `evidence/anchor_frame_draft.jsonl`
  - 记录 anchor 的轻量 scope signature，作为 Step 04 的连接语义底盘

- `evidence/anchor_candidate_links.jsonl`
  - 候选关系表
  - 每条记录为一个 `anchor -> page` 候选关系

- `evidence/retrieval_manifest.json`
  - Step 04A 检索冻结信息

- `evidence/anchor_evidence_links_draft.jsonl`
  - 锚点和页面之间的关系草稿
  - 每条记录至少包含：
    - 锚点
    - 页面
    - `edge_semantics`
    - `bundle_role`
    - `scope_delta`
    - 判定原因

`edge_semantics` 当前允许值：
- `flow_continuation`
- `eligibility_constraint`
- `definition_or_staging`
- `testing_or_biomarker_constraint`
- `testing_or_workup_prerequisite`
- `treatment_action_detail`
- `footnote_expansion`
- `exception_or_caveat`
- `rationale_or_background`
- `unrelated`

`bundle_role` 当前允许值：
- `core`
- `support`
- `context`
- `reject`

- `evidence/anchor_link_coherence_draft.jsonl`
  - 记录 anchor 级 coherence：缺 slot、split 信号、人工复核优先级

- `evidence/tree_seed_bundle_draft.jsonl`
  - 从 link graph 物化出的树种子包草稿

- `evidence/step4_link_graph_report.json`
  - Step 04 汇总报告

**会不会调用模型**  
- `4A`：不调用模型
- `4B`：调用模型做 pairwise link judgement
- `4B2`：调用模型做 anchor-level coherence
- `4C`：不调用模型

**skill 调度时的最小运行方式**  
按以下顺序执行。

1. `4A`

`python3 scripts/build_anchor_candidate_pool.py --workspace 你的工作文件夹名 --overwrite`

默认口径：
- 正式运行时，不建议加 `--skip-similarity`
- 除非明确允许，不要加 `--allow-rule-only-fallback`

2. `4B`

`python3 scripts/judge_anchor_links_with_model.py --workspace 你的工作文件夹名 --overwrite`

默认口径：
- 上面这条命令只是参数形式示例，不再代表默认并发策略
- 默认把 `--max-workers` 提到接近当前待判 pair 数或脚本/本机可承受上限
- 整批跑完后，必须把失败 pair 积攒出来做 failure-only retry
- `4B` 的失败 pair 没清零前，不允许进入 `4B2`

3. `4B2`

`python3 scripts/run_anchor_link_coherence_pass.py --workspace 你的工作文件夹名 --overwrite`

默认口径：
- `4B2` 为正式链路的一部分，不可跳过
- 只有 `4B` 失败项清零后，才允许正式进入 `4B2`

4. `4C`

`python3 scripts/materialize_tree_seed_bundles.py --workspace 你的工作文件夹名 --overwrite`

默认口径：
- 正式运行默认禁用 `--allow-partial`

**失效重建矩阵**  
- 如果 `Step 03` 变了：
  - `4A / 4B / 4B2 / 4C` 全部重建
- 如果 `4A` 变了：
  - `4B / 4B2 / 4C` 全部重建
- 如果 `4B` 变了：
  - `4B2 / 4C` 重建
- 如果 `4B2` 变了：
  - `4C` 重建

**做到什么程度才算过关**  
- 每个锚点都至少有一条候选关系
- 候选层需满足宽召回
- 关系层需区分 `core / support / context / reject`
- 每条关系必须可追溯到：
  - Step 03 逐页扫描记录
  - 当前 PDF 页图
  - 候选 reason codes
  - 当前模型版本和 prompt 版本
  - 当前 Step 03 / Step 04 输入文件哈希
- 不能只看 pairwise 成立，还要看 anchor 级别是否大致一致
- 不能只留下自由文本解释，最好要有 reason codes，例如：
  - `EXP_REF`
  - `SAME_FAMILY`
  - `ADJACENT_SECTION`
  - `NEAR_REFERENCED_PAGE`
  - `SIMILARITY_RECALL`
  - `MODEL_SEMANTIC_CONFIRM`
  - `BG_ONLY`

**什么情况算失败**  
- 还是在把 Step 04 当“分包”，没有先把关系说清楚
- 候选池抓得太死，导致明显相关的页大量漏掉
- 候选池抓得太宽，但后面又没有 `core / support / context / reject` 的分层
- 候选层没有区分 `hard / structural / soft`
- 只知道某页“进来了”，却说不清它到底支持哪个锚点、支持哪一部分
- pairwise 看起来都成立，但 anchor 级别整体上并不自洽
- 关系判定没有留下 provenance，后面没法 diff、没法复核、没法追责

---

## Step 05

**步骤名称**  
先按 bundle 起局部决策图，再合并成全局图并导出树视图

**这一步到底在干嘛**  
Step 05 开始把 Step 04 的证据关系翻译成决策结构。

这一步不再重新检索整本指南，也不让模型直接面对整本 NCCN。  
单次模型调用只处理单个 bundle，并回答：

- 这个 bundle 里有哪些局部决策点
- 这些决策点之间怎么连
- 哪些前提是共享的
- 哪些地方需要 continuation connector
- 这个 page-level anchor 是否需要拆成多个 sub-anchor

Step 05 的 canonical 产物先是 `local decision graph`，不是 tree。  
tree 只作为后面的视图层输出。

**用哪个脚本**  
这一步建议拆成 5A、5B、5B2、5C、5D 五小段：

- `scripts/build_subtree_packets.py`
  - 先把每个 bundle 整理成局部图起草包
- `scripts/draft_anchor_subgraphs.py`
  - 再基于单个 bundle 起草局部决策图
- `scripts/normalize_subgraphs_to_ledgers.py`
  - 再把局部图规范化成 node-edge ledger / connector ledger，并做结构校验
- `scripts/merge_subgraphs_deterministically.py`
  - 最后把局部图确定性合并成全局图草稿
- `scripts/render_pathway_tree_view.py`
  - 可选；把全局图投影成树视图草稿

正式 skill 口径：按固定顺序执行 `5A -> 5B -> 5B2 -> 5C -> 5D`。

硬规则：
- `5A` 没完成，不能进 `5B`
- `5B` 没完成，不能进 `5B2`
- `5B2` 没完成，不能进 `5C`
- `5C` 没完成，不能进 `5D`
- `5B` 的单次模型调用只处理一个 bundle；脚本可以并行调度多个 bundle
- `5B` 允许读取 frontier metadata，但不允许引用 bundle 外证据页
- `5C` 只做 deterministic merge，不重新让模型自由长整棵树
- `5C` 只把真正的 graph continuation connector 接入全局图；明显指向 principles / footnote / staging / support 页的 connector 进入 ignored，不算 unresolved graph merge
- `5D` 只生成视图，不新增事实

**开始前要准备什么**  
- `evidence/anchor_registry_draft.jsonl`
- `evidence/anchor_frame_draft.jsonl`
- `evidence/anchor_evidence_links_draft.jsonl`
- `evidence/anchor_link_coherence_draft.jsonl`
- `evidence/tree_seed_bundle_draft.jsonl`
- 固定好的局部决策图 prompt：`prompts/anchor_subgraph_draft.system.txt`
- 固定好的模型配置

Step 05 与当前 `Step 04` 产物强绑定；上游变动即视为过期。

**做完会得到什么**  
- `pathway/subtree_packet_draft.jsonl`
  - 局部图起草包
  - 每条记录至少包含：
    - `bundle_id`
    - `anchor_id`
    - `anchor_page`
    - `anchor_scope_signature_draft`
    - `core_pages`
    - `support_pages`
    - `context_pages`
    - `core_links`
    - `support_links`
    - `context_links`
    - `open_connectors_out`
    - `allowed_evidence_link_ids`
    - `outside_bundle_forbidden`
    - `coherence_flags`
- `pathway/subtree_packet_report.json`
  - `5A` 的打包汇总
  - 记录 bundle 数、allowed evidence link 总数、open connector 总数、split signal 数量
- `pathway/anchor_subgraph_draft.jsonl`
  - 局部决策图草稿
  - 每条记录至少包含：
    - `bundle_id`
    - `anchor_id`
    - `subanchors`
    - `nodes`
    - `edges`
    - `connectors`
    - `unresolved_items`
- `pathway/subanchor_registry_draft.jsonl`
  - sub-anchor 清单草稿
- `pathway/local_node_edge_ledger_draft.jsonl`
  - 规范化后的局部 node-edge ledger
- `pathway/local_connector_registry_draft.jsonl`
  - 规范化后的 connector ledger
- `pathway/local_decision_table_draft.jsonl`
  - 可选；局部 decision table 草稿
- `pathway/pathway_graph_draft.json`
  - 全局决策图草稿
  - 包含 `ignored_connectors`
- `pathway/pathway_graph_merge_report.json`
  - 合图报告
  - 记录 merged / ignored / unresolved connector 统计
- `pathway/pathway_tree_view_draft.json`
  - 可选；从 graph 投影出的树视图草稿
  - 顶层是 `forest` 视图，不保证只有一棵树
- `pathway/subgraph_raw/*.raw.json`
  - `5B` 的模型原始返回
- `pathway/anchor_subgraph_report.json`
  - `5B` 的运行汇总
  - 记录成功/失败、parser salvage 计数、以及需要人工复核的 bundle 数量
- `pathway/subgraph_ledger_report.json`
  - `5B2` 的规范化汇总
  - 记录 validation issue 分布、需要人工复核的 bundle 数量、以及每个 bundle 的质控摘要
  - 其中 core evidence coverage 会继续区分：
    - `UNUSED_CORE_STRUCTURAL_EVIDENCE`
    - `UNUSED_CORE_DETAIL_EVIDENCE`
  - `bundles_requiring_manual_review_count` 只统计 review 级 issue，不等于所有 warning 的数量
- `pathway/pathway_tree_view_report.json`
  - `5D` 的视图渲染汇总

**会不会调用模型**  
- `5A`：不调用模型
- `5B`：调用模型，按单个 bundle 起草局部决策图
- `5B2`：不调用模型
- `5C`：不调用模型
- `5D`：不调用模型

**做到什么程度才算过关**  
- 每个 bundle 都能落成一个局部图起草包
- 局部决策图草稿里已经出现：
  - `subanchors`
  - 节点
  - 边
  - connectors
  - `evidence_link_ids`
- 规范化层已经把局部图落成 ledger / registry
- `5B2` 已完成局部图质控：
  - entry / terminal / branch 结构检查
  - directed cycle 检查
  - core evidence coverage 检查
  - 区分结构性未使用 core evidence 与细节型未使用 core evidence
  - synthetic_router 配额检查
  - split-anchor 一致性检查
  - 重复节点聚类检查
- 全局图草稿是合法 JSON
- 合不上的地方不会硬猜，而是进入：
  - `connectors`
  - `unresolved_items`
  - `pathway_graph_merge_report.json`
- 明显不是 graph 目标的 connector 会进入 `ignored_connectors`，不硬塞进全局图
- 输出只进入草稿区，不进正式区

**什么情况算失败**  
- 又回到直接对整本指南长总树
- `5B` 的单次模型调用处理多个 bundle，导致局部边界被打穿
- 局部图没有 `evidence_link_ids`
- 模型发明没有证据绑定的临床节点或边
- `5B2` 发现明显局部结构异常，但没有进入人工复核或报告
- 合图时把接不上的地方硬拼起来
- 模型返回的东西不是合法 JSON
- 草稿被直接当成正式产物

**skill 调度时的最小运行方式**  
按以下顺序执行。

1. `5A`

`python3 scripts/build_subtree_packets.py --workspace 你的工作文件夹名 --overwrite`

2. `5B`

`python3 scripts/draft_anchor_subgraphs.py --workspace 你的工作文件夹名 --overwrite --max-evidence-images 2 --max-output-tokens 12000`

默认口径：
- `5B` 的单次模型调用只处理一个 bundle；脚本可并行调度多个 bundle
- 上面这条命令只是参数形式示例，不再代表默认并发策略
- 默认把 `--max-workers` 提到接近当前 bundle 数或脚本/本机可承受上限
- 整批跑完后，必须把失败 bundle 积攒出来做 failure-only retry
- `5B` 失败项没清零前，不允许正式进入 `5B2`
- 默认 `--max-evidence-images 2`
- 默认 `--max-output-tokens 12000`
- 如果为了调试只用 `--bundle-id` 局部重跑，当前脚本会重写聚合主文件 `pathway/anchor_subgraph_draft.jsonl` 和 `pathway/anchor_subgraph_report.json`
- 所以 `--bundle-id` 只应用于局部验证；局部验证结束后，正式结果要再做一次全量 `5B` 重建，才能恢复完整聚合状态

3. `5B2`

`python3 scripts/normalize_subgraphs_to_ledgers.py --workspace 你的工作文件夹名 --overwrite`

4. `5C`

`python3 scripts/merge_subgraphs_deterministically.py --workspace 你的工作文件夹名 --overwrite`

5. `5D`

`python3 scripts/render_pathway_tree_view.py --workspace 你的工作文件夹名 --overwrite`

**失效重建矩阵**  
- 如果 `Step 04` 变了：
  - `5A / 5B / 5B2 / 5C / 5D` 全部重建
- 如果 `5A` 变了：
  - `5B / 5B2 / 5C / 5D` 重建
- 如果 `5B` 变了：
  - `5B2 / 5C / 5D` 重建
- 如果 `5B2` 变了：
  - `5C / 5D` 重建
- 如果 `5C` 变了：
  - `5D` 重建

---

## Step 06

**步骤名称**  
把 pathway graph draft 规范化成节点、边、约束、证据包登记层

**这一步到底在干嘛**  
Step 06 不再长图，也不再修图。  
它只把 Step 05 已经形成的 graph / ledger / connector 结果，投影并拆成正式登记表。

这里要区分三层：

- `Step 05 merged pathway graph`
  - 这是结构事实源
- `Step 05 tree view`
  - 这是消费视图
- `Step 06 registries`
  - 这是后面 benchmark authoring 要依赖的正式台账层

这样后面你才真正知道：

- 这个节点是谁
- 这个节点从哪些上游边进入
- 这条边的条件是什么
- 哪些条件属于节点自身，哪些条件属于边的进入条件
- 这个节点或这条边靠哪些证据页支撑

Step 06 是“内容结构层”的正式中间层。  
它还不是最终 release，但已经是后面出题、审计、追溯时真正要依赖的主输入层。
更准确地说：

- `graph` 仍然是结构真相
- `registry layer` 是下游 authoring canonical
- `tree view` 只是展示层

**用哪个脚本**  
这一步建议拆成 6A、6B、6C、6D 四小段：

- `scripts/build_node_registry.py`
  - 把 graph 里的节点整理成 node registry
- `scripts/build_edge_registry.py`
  - 把 graph 里的边和 merge 结果整理成 edge registry
- `scripts/build_constraint_registry.py`
  - 把 node state / edge predicate 拆成 constraint registry
- `scripts/build_evidence_package_registry.py`
  - 把 node / edge 用到的证据整理成 evidence package registry

这四段是核心主干。  
当前 v1 实现里，除了 4 张主 registry，还会同时落下这些辅助表：

- `registry/owner_evidence_map_draft.jsonl`
  - 记录 node / edge 和 evidence package 的绑定关系
- `registry/review_issue_registry_draft.jsonl`
  - 记录从 Step 05 继承下来的 warning / review / hard-error

其中：

- `registry/constraint_group_registry_draft.jsonl`
- `registry/constraint_atom_registry_draft.jsonl`
- `registry/evidence_package_member_registry_draft.jsonl`

已经是当前 v1 的正式输出，不再只是“以后可选”。

正式 skill 口径：按固定顺序执行 `6A -> 6B -> 6C -> 6D`。

硬规则：
- `6A` 没完成，不能进 `6B`
- `6B` 没完成，不能进 `6C`
- `6C` 没完成，不能进 `6D`
- Step 06 默认不新增 graph 事实，不得在这里偷偷改 node / edge / connector
- 如果发现 graph 硬伤，只能标 review，不在 Step 06 内偷偷修图

**开始前要准备什么**  
- `pathway/subanchor_registry_draft.jsonl`
- `pathway/local_node_edge_ledger_draft.jsonl`
- `pathway/local_connector_registry_draft.jsonl`
- `pathway/local_decision_table_draft.jsonl`
  - 可选；如果存在，`6C` 会把它当成 edge predicate 的补充来源
- `pathway/pathway_graph_draft.json`
- `pathway/pathway_tree_view_draft.json`
- `pathway/pathway_graph_merge_report.json`
- `evidence/anchor_evidence_links_draft.jsonl`
- `pathway/subtree_packet_draft.jsonl`

Step 06 与当前 `Step 05` 产物强绑定；上游变动即视为过期。

**做完会得到什么**  
- `registry/node_registry_draft.jsonl`
  - 节点登记表草稿
  - 每条记录至少包含：
    - `node_id`
    - `graph_node_id`
    - `subanchor_id`
    - `bundle_id`
    - `node_kind`
    - `label`
    - `synthetic_flag`
    - `state_signature_draft`
    - `action_signature_draft`
    - `source_status`
    - `review_status`
    - `source_warning_ids`
    - `local_review_status`
    - `linked_issue_ids`
    - `linked_issue_count`
    - `blocking_issue_count`
  - 说明：`incoming_edge_ids / outgoing_edge_ids` 如果保留，只能算 convenience snapshot；真正的连接关系以 edge registry 为权威
  - 说明：到 `6D` 结束时，node registry 会回填 issue linkage；`review_status` 应按最终 issue-aware 状态理解，`local_review_status` 只表示本地结构状态
- `registry/node_registry_report.json`
  - node registry 汇总报告
- `registry/edge_registry_draft.jsonl`
  - 边登记表草稿
  - 每条记录至少包含：
    - `edge_id`
    - `src_node_id`
    - `dst_node_id`
    - `edge_kind`
    - `edge_basis_type`
    - `constraint_group_id`
     - `merge_basis_codes`
     - `merge_source_connector_ids`
     - `review_status`
     - `local_review_status`
     - `linked_issue_ids`
     - `linked_issue_count`
     - `blocking_issue_count`
- `registry/edge_registry_report.json`
  - edge registry 汇总报告
- `registry/constraint_group_registry_draft.jsonl`
  - 约束组草稿
  - 当前 v1 默认表达 `AND` 组
  - 如果上游以后显式提供组合逻辑，再扩展到 `OR / NOT`
  - 每条记录至少包含：
    - `constraint_group_id`
    - `owner_type`
    - `owner_id`
    - `group_operator`
    - `logic_form`
    - `logic_expressivity`
    - `payload_source`
    - `review_status`
- `registry/constraint_atom_registry_draft.jsonl`
  - 原子约束草稿
  - 每条记录至少包含：
    - `constraint_id`
    - `owner_type`
    - `owner_id`
    - `constraint_group_id`
    - `feature_key`
    - `operator`
    - `normalized_value_draft`
    - `text_span_or_text_draft`
    - `polarity`
    - `evidence_binding_basis`
    - `evidence_link_ids_snapshot`
    - `needs_manual_review`
- `registry/constraint_registry_report.json`
  - constraint registry 汇总报告
  - 至少会说明：
    - `decision_table_present`
    - `edge_predicate_backfill_count`
    - `logic_expressivity`
    - 当前有多少唯一 owner 真正产出了 constraint group / atom
- `registry/evidence_package_registry_draft.jsonl`
  - 证据包登记表草稿
  - package 本体按 evidence signature 聚合，可以被多个 node / edge 共享
  - 每条记录至少包含：
    - `evidence_package_id`
    - `package_kind`
    - `source_bundle_id`
    - `source_anchor_id`
    - `owner_count`
    - `review_status`
- `registry/evidence_package_member_registry_draft.jsonl`
  - 证据包成员草稿
  - 每条记录至少包含：
    - `evidence_package_id`
    - `evidence_link_id`
    - `member_role`
    - `supporting_page_id`
    - `selection_basis`
    - `review_status`
- `registry/owner_evidence_map_draft.jsonl`
  - node / edge 与 evidence package 的映射草稿
  - 这是 owner 与 package 绑定关系的权威表
  - 每条记录至少包含：
    - `owner_type`
    - `owner_id`
    - `evidence_package_id`
    - `binding_role`
- `registry/review_issue_registry_draft.jsonl`
  - review / warning / hard-error 台账
  - 除了继承 Step 05 的 issue，也记录 Step 06 自身的 formalization issue
  - 每条记录至少包含：
    - `issue_id`
    - `issue_level`
    - `issue_type`
    - `owner_type`
    - `owner_id`
    - `source_step`
    - `source_artifact`
    - `message`
    - `recommended_action`
    - `blocking_for_step07`
- `registry/registry_build_report.json`
  - Step 06 汇总报告
  - 至少会说明：
    - `multi_owner_package_count`
    - `max_owner_count_per_package`
    - `step06_issue_count`
    - `constraint_evidence_snapshot_mismatch_count`
    - `missing_owner_evidence_binding_count`

**会不会调用模型**  
默认不会  
如果以后要让模型帮忙，也只能把输出当草稿助手，不能把模型输出直接当正式登记表。

**做到什么程度才算过关**  
- 每个 graph node 都能落成 node registry
- 每个 graph edge 都能落成 edge registry
- 每个关键 state / predicate 都能拆成 constraint group / atom
- 每个 node / edge 都能通过 owner-evidence map 绑定 evidence package
- 当前 v1 的约束表达能力边界会被显式标出，而不是假装已经完整支持 OR / NOT / nested logic
- Step 05 的 warning / review 信息不会在 Step 06 被洗掉，而会进入 review issue registry
- 各个 registry 之间能互相引用
- 不新增 graph 外事实
- 输出只进入草稿区，不进正式区

**什么情况算失败**  
- Step 06 偷偷修图，或新增 graph 里没有的 node / edge
- node / edge 没有 evidence package 绑定
- constraint 无法追溯回 node / edge
- current v1 的受限表达能力没有被显式写明，导致下游误把 flat-AND 当完整逻辑
- registry 之间引用断裂
- Step 05 的 warning / review 在 Step 06 消失不见
- 草稿被直接当成正式 release

**skill 调度时的最小运行方式**  
按以下顺序执行。

1. `6A`

`python3 scripts/build_node_registry.py --workspace 你的工作文件夹名 --overwrite`

2. `6B`

`python3 scripts/build_edge_registry.py --workspace 你的工作文件夹名 --overwrite`

3. `6C`

`python3 scripts/build_constraint_registry.py --workspace 你的工作文件夹名 --overwrite`

4. `6D`

`python3 scripts/build_evidence_package_registry.py --workspace 你的工作文件夹名 --overwrite`

**失效重建矩阵**  
- 如果 `Step 05` 变了：
  - `6A / 6B / 6C / 6D` 全部重建
- 如果 `6A` 变了：
  - `6B / 6C / 6D` 重建
- 如果 `6B` 变了：
  - `6C / 6D` 重建
- 如果 `6C` 变了：
  - `6D` 重建

---

## Step 06.5

**步骤名称**  
新癌种特异 slot discovery（一次性前置步骤）

**这一步到底在干嘛**  
这一步不进入日常生产推理，而是在新癌种第一次进入 `Step 07` 之前，先做一次“癌种特异分支条件发现”。

它的目标不是直接改 `Step 07` 的生产 schema，也不是让模型自由发明题目输入；它的目标是：

- 基于当前癌种已经冻结的：
  - `constraint_atom_registry`
  - `pathway_graph`
  - `review_issue_registry`
- 让模型和 deterministic inventory 一起回答：
  - 哪些条件可能是这个癌种真正重要的 branch-discriminating 条件
  - 哪些问题其实不是新 slot，而是上游 graph / registry / evidence 的残留问题

所以 `Step 06.5` 的角色是：

- **一次性的 discovery / 审阅步骤**
- 不是生产步骤

发现结果必须先经过人工确认，之后才允许进入 `Step 07`。

**用哪个脚本**  
`scripts/discover_cancer_specific_slots.py`

**开始前要准备什么**
- `meta/workspace_meta.json`
- `registry/constraint_atom_registry_draft.jsonl`
- `registry/review_issue_registry_draft.jsonl`
- `pathway/pathway_graph_draft.json`
- `prompts/cancer_slot_discovery.system.txt`

**做完会得到什么**
- `registry/cancer_specific_slot_discovery.json`
  - 机器可读主产物
  - 至少包含：
    - `workspace_id`
    - `cancer_type`
    - `closed_slot_pool_snapshot`
    - `human_review_completed`
    - `reviewed_at`
    - `review_summary`
    - `inventory`
    - `proposals`
    - `non_slot_findings`
- `registry/cancer_specific_slot_discovery_report.md`
  - 人工审阅报告
  - 把：
    - 当前闭集 slot 覆盖摘要
    - slot proposal
    - 非 slot 型残留问题
  分开展示

**会不会调用模型**
必须调用模型。`Step 06.5` 不接受 deterministic inventory 作为成功产物；如果模型调用失败，这一步就直接失败，不能继续进入 `Step 07`。

**做到什么程度才算过关**
- discovery 产物已经生成
- `proposals` 和 `non_slot_findings` 已分开
- 人工已在 JSON 里确认 proposal 的 `review_status`
- 顶层 `human_review_completed = true`

**什么情况算失败**
- 把 `Step 06.5` 产物直接当作生产 schema
- 把 graph 漏边、connector、evidence gap 这类问题强行包装成新 slot
- 未完成人工确认，就直接进入 `Step 07`

**skill 调度时的最小运行方式**
正式 skill 口径：

`python3 scripts/discover_cancer_specific_slots.py --workspace 你的工作文件夹名 --overwrite --max-workers 0`

硬规则：
- `Step 06.5` 是新癌种默认必跑的前置步骤
- discovery 的输出是 proposal，不是直接可用 schema
- `Step 06.5` 必须成功调用模型；没有模型成功响应就默认失败
- `Step 06.5` 当前按 discovery packet 并行执行；`--max-workers 0` 表示按当前待处理 packet 数自动开满
- 如果模型调用里出现可重试失败项，必须先做 failure-only retry，把失败项清零后才算完成
- `Step 07` 默认会检查 discovery 产物是否为 `model` 成功产物，且 `human_review_completed = true`；否则就直接阻断
- 人工确认后，批准的新 slot 仍需通过正常代码修改固化进闭集和 derivation 逻辑

探索线补充口径：
- 如果当前目的是先把新癌种跑通、先看题目层问题，允许先做一版 AI pre-review
- AI pre-review 不等于 human review，不能把 `human_review_completed` 直接改成 `true`
- 走探索线时，应显式使用 `--skip-slot-discovery-gate` 继续 `Step 07-10`
- 之后再根据跑出的题目质量，回头决定哪些 proposal 需要真正固化进闭集 / derivation / graph

---

## Step 07

**步骤名称**  
先定义癌种级出题策略与题目合同

**这一步到底在干嘛**  
这一步开始进入真正的 benchmark design。  
和 Step 03 ~ Step 06 相比，这一步的复杂度会明显上升，因为不同癌种、不同临床场景，决定路径所需的输入字段并不相同。

例如：

- 结肠癌可能更强调：
  - `MMR/MSI`
  - 是否转移
  - 可切除性
  - 既往治疗史
- 直肠癌可能还必须写清：
  - 距肛缘距离
  - `T/N` 分期
  - `CRM`
  - `EMVI`
  - 是否需要放疗 / `TNT`

所以 Step 07 不再假设存在一个“全癌种通用出题模板”。  
这一步默认按两小段来做：

- `7A cancer_item_strategy`
  - 先定义这个癌种、这个临床场景簇，适合考哪些路径任务
- `7B case_schema_design`
  - 再定义这个癌种/场景簇的 case feature slot schema
  - 内部再分成：
    - `7B1 case input schema`
      - 定义题干最少要交代哪些病人输入字段
    - `7B2 answer / scoring contract`
      - 定义开放式路径题的答案合同和评分合同

这一步的重点不是“先写题面”，而是：

**先把癌种级 item strategy、case schema 和 item contract 定死。**

当前默认口径：

- 题目对外形式先统一成：
  - **填空式 / 简答式路径题**
- 不做：
  - 判断题
  - 选择题
  - 多项选择
- 题干要交代病人当前基本情况
- 作答目标是：
  - 写出此时应进入的治疗路径 / 治疗策略
- 对外题型虽然统一成“填空式路径题”，但对内 benchmark unit 当前 v1 优先级是：
  - `edge`
  - `short subpath`
  - `node`
- `evidence_package` 当前默认主要作为：
  - `gold justification basis`
  - 不作为 v1 的主要答题 target unit
- `input` 先用半结构化 schema
- `gold` 先用结构化对象，不要求一开始就写成长段自然语言答案
- `answer / scoring contract` 必须在 Step 07 就定下来，不允许拖到 Step 08 再临时发明评分规则
- `Step 07` 不承担癌种特异 slot discovery；这一步必须在 `Step 06.5` 里先做，并经人工确认后再进入生产链

**用哪个脚本**  
`scripts/build_benchmark_item_plan.py`

`7A` 固定使用的 prompt：

- `prompts/cancer_item_cluster_rerank.system.txt`
- `prompts/cancer_item_strategy.system.txt`
- `prompts/cancer_case_schema.system.txt`
- `prompts/cancer_answer_contract.system.txt`

**开始前要准备什么**  
- `registry/cancer_specific_slot_discovery.json`
  - 必须已存在，且 `discovery_mode = model`、`human_review_completed = true`
- `registry/node_registry_draft.jsonl`
- `registry/edge_registry_draft.jsonl`
- `registry/constraint_group_registry_draft.jsonl`
- `registry/constraint_atom_registry_draft.jsonl`
- `registry/evidence_package_registry_draft.jsonl`
- `registry/owner_evidence_map_draft.jsonl`
- `registry/review_issue_registry_draft.jsonl`
- `pathway/pathway_graph_draft.json`
- `pathway/pathway_tree_view_draft.json`
- `prompts/cancer_item_cluster_rerank.system.txt`
- `prompts/cancer_item_strategy.system.txt`

**做完会得到什么**  
- `benchmark/cancer_item_strategy_brief.json`
  - 给 `7A` 模型步吃的受限摘要
  - 至少会说明：
    - `cancer_type`
    - `root_summary`
    - `major_branch_summary`
    - `feature_inventory`
    - `review_issue_summary`
    - `candidate_scenario_clusters`
- `benchmark/all_candidate_scenario_clusters.jsonl`
  - `7A` 从 graph / registry 全量扫出的候选临床场景簇清单
  - 这是事实层全量候选，不应因为 `prompt` token 控制而被截断消失
- `benchmark/candidate_cluster_ranking_draft.json`
  - `7A` 的候选场景重排序结果
  - 至少会说明：
    - `ranked_clusters`
    - `selected_top_cluster_ids`
    - `deferred_cluster_ids`
- `benchmark/cancer_item_strategy_draft.json`
  - 癌种级出题策略草稿
  - 至少会说明：
    - `cancer_type`
    - `scenario_clusters`
    - `supported_task_forms`
    - `disallowed_task_forms`
    - `preferred_target_unit_types`
    - `pilot_scope`
- `benchmark/case_schema_draft.json`
  - 癌种/场景簇级 case schema 草稿
  - 至少会说明：
    - `schema_id`
    - `cancer_type`
    - `scenario_cluster`
    - `strategy_status`
    - `schema_status`
    - `core_case_feature_slots`
    - `optional_case_feature_slots`
    - `doctor_facing_required_slots`
    - `doctor_facing_optional_slots`
    - `authoring_context_slots`
    - `branch_discriminating_slots`
    - `slot_definitions`
    - `input_contract`
  - 当前 `7B1` 不再只是机械复制 `7A` 的 slot 列表
    - 会结合 `scope_signature_draft`、场景标签和 issue/gating 线索补齐最小必填字段
    - 不允许再落出 `required_slots = []` 的空 schema
    - `required_slots` 当前默认指 doctor-facing 最小输入集
    - `entry_context / current_clinical_goal` 这类 authoring context slot 不应进入 doctor-facing required input
    - `required_slots` 必须以“能唯一区分指南分支”为准；若当前场景做不到这一点，就不应继续进入可出题池
    - `scenario_cluster` 只是场景容器，不等于它天然已经细化到可直接生成 `single_path` item
    - `branch_discriminating_slots` 必须被视为“是否能唯一路径”的硬门槛；如果这些字段在当前场景下只能写成“未明确 / 待补充 / 当前局部证据未显式给出”，则该场景至多只能进入上游分流题候选，不应被视为 single-path-ready
- `benchmark/answer_contract_draft.json`
  - 开放式路径题的答案合同 / 评分合同草稿
  - 至少会说明：
    - `contract_id`
    - `cancer_type`
    - `scenario_cluster`
    - `strategy_status`
    - `contract_status`
    - `response_unit_type`
    - `minimum_required_fields`
    - `allowed_surface_forms`
    - `must_not_omit_fields`
    - `abstain_contract`
    - `partial_credit_policy`
    - `normalization_rule`
    - `basis_slot_priority`
    - `gold_path_policy`
    - `scoring_contract`
  - 当前 `7B2` 会显式带出场景级 issue 敏感性
    - `warning_sensitive` 场景会把相关 issue 类型写进 `abstain_contract.issue_triggers`
    - `scoring_contract` 会显式标记是否需要 issue-aware review
  - 当前 `7B2` 不应把所有场景都强压成单一路径 gold
    - 对指南允许多条合理 downstream 路径的场景，应允许：
      - `upstream branch gold`
      - 或 `multi-concordant gold`
    - 不能因为后续 item instantiation 方便，就把 gold 进一步收窄成一个过早定死的唯一下游路径
  - 当前正式 benchmark question 不应再被狭义理解成“具体病例 + 唯一最终治疗路径”
    - 当前共享实现已经允许 6 类正式题型：
      - `single_path_decision`
      - `upstream_routing_decision`
      - `missing_information_request`
      - `parallel_option_disambiguation`
      - `in_guide_handoff_resolution`
      - `evidence_resolution_request`
    - `multi-concordant` 当前仍作为 `upstream_routing_decision` 的 gold policy 语义，而不必强行拆成一个更复杂的新题型
    - `external_guideline_handoff` 当前不是正式题型，而是通过 `triage_resolution_family` 进入 `accepted_residual`
    - `slot_resolution_only` 当前也不是正式题型，而是 `missing_information_request` 的细分归因，进入 `supplemental_missing_info`
  - `7B2` 当前还应明确：
    - `single_path` 只适用于 branch-discriminating slots 已明确、且当前输入足以唯一决定指南分支的场景
    - 只要关键 branch-discriminating slots 仍未明确，`gold_path_policy` 就不得继续维持 `single_path`
    - 此时应优先降成 `upstream_branch_or_multi_concordant`，或直接转成 `missing_information_request`
    - `normalization_rule.map_answer_to` 在当前 v1 里只能声明实际 scorer 能落地的外显目标
      - `canonical_answer_text`
      - `recommended_path`
      - `ordered_step_aliases`
      - `target_state`（仅 node 型题）
    - 当前 v1 不应把 `subpath_id`、`edge_sequence` 这类内部对象写成被测模型需要直接输出的评分目标
- `benchmark/item_plan_report.json`
  - 当前实现沿用的 Step 07 汇总报告
  - 至少会说明：
    - `candidate_ranking_mode`
    - `strategy_mode`
    - `case_schema_mode`
    - `answer_contract_mode`
    - `in_scope_cluster_count`
    - `deferred_cluster_count`
    - `schema_status_distribution`
    - `contract_status_distribution`
- `meta/model_runs/*.raw.json`
  - `7A / 7B` 模型原样返回内容
- `meta/model_runs/*.record.json`
  - `7A / 7B` 运行记录

**会不会调用模型**  
会  
当前默认口径：

- `7A`：默认必须调用豆包模型，先做 `candidate cluster rerank`，再起草癌种级 item strategy；如果模型调用失败，就直接失败
- `7B`：默认必须调用豆包模型，先起草 `case schema`，再起草 `answer / scoring contract`；如果模型调用失败，就直接失败
- `deterministic` 只保留为显式 legacy/debug override，不再作为默认成功路径

**做到什么程度才算过关**  
- `Step 06.5` 已经跑过，且 discovery 为成功的 `model` 产物、`human_review_completed = true`
- 已经先定义出当前癌种的 item strategy
- 已经先定义出当前癌种 / 场景簇的 case schema
- 已经先定义出当前癌种 / 场景簇的 answer contract / scoring contract
- 对外题型已经明确限定为“填空式路径题”
- `input` 已经按癌种/场景特异性 slot schema 组织，而不是偷回一个全癌种通用模板
- 开放式路径题已经明确：
  - 至少答到什么结构才算“答到了”
  - 什么算部分正确
  - 什么算信息不足时的正确拒答 / 补充信息请求
- 正式 benchmark question 已不再等同于“最终治疗路径题”
  - 可以是标准路径题
  - 可以是上游分流题
  - 也可以是缺失信息识别题
- `review_issue_registry` 已经参与 gating，而不是只做旁路记录

**什么情况算失败**  
- 试图用一个全癌种通用模板覆盖所有癌种和场景，导致关键特异性输入字段丢失
- 还没定义癌种级 strategy 和 case schema，就直接开始写题
- 还没定义 answer contract / scoring contract，就直接进入写题阶段
- 开放式路径题没有最少回答字段和评分规则，导致后面根本没法稳定评测
- 题型漂成选择题或判断题，而不是你当前确定的填空式路径题
- gating 没读 `review_issue_registry`

**skill 调度时的最小运行方式**  
正式 skill 口径：

`python3 scripts/build_benchmark_item_plan.py --workspace 你的工作文件夹名 --overwrite --pilot-count 5 --case-schema-model-batch-size 1 --answer-contract-model-batch-size 1 --model-max-workers 0`

硬规则：
- 新癌种首次进入 `Step 07` 前，默认必须已有 `registry/cancer_specific_slot_discovery.json`，且该产物必须是成功的 `model` 结果并已标记 `human_review_completed = true`
- `Step 07` 默认必须成功调用豆包模型；没有模型成功响应就默认失败，不接受 deterministic fallback 作为生产结果
- 旧 workspace 仅在 legacy/backfill 情况下，才允许显式加 `--skip-slot-discovery-gate`
- 只有 legacy/debug 情况下，才允许显式加 `--allow-deterministic-fallback`
- `Step 07` 负责冻结交接到 `Step 08` 的：
  - `item_plan_draft.jsonl`
  - `pilot_5_items_draft.jsonl`
- `Step 07` 产出的主对象是 `strategy / case schema / answer contract`，不是自然语言题面
- `Step 07` 默认只做“填空式 / 简答式路径题”
- `Step 07` 必须允许癌种 / 场景特异性的 case schema，不能强行压成全癌种统一模板
- `Step 07` 必须先显式定义 `answer_contract / scoring_contract`，再进入 item drafting
- `Step 07` 会冻结并交接：
  - `item_plan_draft.jsonl`
  - `pilot_5_items_draft.jsonl`
- `7A` 应先做：
  - 脚本全量扫描 candidate scenario clusters
  - 再做 candidate cluster rerank
  - 最后只把 top-N 重点场景送进 strategy prompt
- `7A` 的模型步只能基于当前 workspace 的 graph / registry / issue 摘要起草 strategy，不允许自由引用 bundle 外或 workspace 外内容
- 上面这条命令只是参数形式示例，不再代表默认并发策略
- `7A / 7B1 / 7B2` 默认都采用高并发优先；并发度应尽量提到接近当前待处理 cluster / batch 数或脚本/本机可承受上限
- `Step 07` 的模型失败项必须先做 failure-only retry；可重试失败项没清零前，不允许把 `item_plan_draft` 当正式完成产物
- `Step 07` 不允许因为 `prompt` 控 token 而静默丢掉候选场景
  - 可以限制模型只看前 `N` 个重点场景
  - 但全量候选必须完整落盘，且未进入 `prompt` 的场景也要保留为 `deferred` 或显式说明
- `Step 07` 的 v1 选题优先级默认是：
  - `edge`
  - `short subpath`
  - `node`
- `evidence_package` 默认主要作为 gold justification basis，不作为 v1 的主要答题 target
- `Step 07` 必须把 `answer_contract_draft` 和 `scoring_contract_draft` 一起定下来
- `Step 07` 的 schema / contract 设计必须显式感知 `review_issue_registry`
- `7B1` 必须同时区分：
  - doctor-facing required input
  - doctor-facing optional input
  - authoring context
  - branch-discriminating slots
- `7B2` 必须明确：
  - 哪些 basis slot 真正参与 gold 判定
  - 当前场景是 `single-path gold`、`upstream branch gold` 还是 `multi-concordant gold`
- `Step 07` 必须给每条 item plan 显式定出正式题型
  - `single_path_decision`
  - `upstream_routing_decision`
  - `missing_information_request`
  - `parallel_option_disambiguation`
  - `in_guide_handoff_resolution`
  - `evidence_resolution_request`
- `Step 07` 还必须显式写出 triage 归因：
  - `external_guideline_handoff`
  - `in_guide_target_ambiguous`
  - `evidence_resolution_request`
  - `coarse_branch_predicate`
  - `slot_resolution_only`
- `pilot_5_items_draft.jsonl` 当前应理解为“代表性 review sample”，不是“唯一正式题子集”
  - `single_path` 题仍然优先作为 `benchmark_ready` 子集
  - 但 `upstream_routing_decision / missing_information_request / parallel_option_disambiguation / in_guide_handoff_resolution / evidence_resolution_request` 这类正式题，也可以进入 pilot sample 供审阅
  - `Step 07` 不应再把非 `single_path` 题一律视为“不能成题”

---

## Step 08

**步骤名称**  
按 plan 生成 benchmark item 草稿

**这一步到底在干嘛**  
基于 `Step 07` 的 strategy / case schema / answer contract，真正进入出题环节。  
这一步不再定义“怎么考”，而是开始回答：

- 这轮到底出哪些题
- 每道题对应哪个 target unit
- 每道题的结构化 `input` / `gold` 怎么落盘
- 每道题怎样变成可评测的 JSON item

这一步建议按三小段来理解：

- `8A load_frozen_item_plan`
  - 先读取 `Step 07` 已冻结的 `item_plan_draft.jsonl / pilot_5_items_draft.jsonl`
  - `Step 08` 只消费已批准的 item，不再重新做选题逻辑
- `8B build_structured_item_json`
  - 再把结构化 item plan 落成结构化 item JSON
  - 当前主链不要求自然语言题干，只要求 `input` / `gold` / contract / evidence 全部结构化落盘
- `8C validate_item_drafts`
  - 最后校验 item draft 是否完整、是否覆盖 required slots、是否和 gold / contract 对齐

当前 v1 默认不追求一步到位写成长 vignette，而是先稳定产出结构化 JSON：

- `input`
- `gold`
- target unit
- evidence basis
- 评测对齐信息

也就是说：

- `8A`、`8B` 和 `8C` 当前都应由脚本主导
- 如果以后要加自然语言病例题改写，可以把它放成 `Step 08` 的可选表述层扩展
- 但模型不应决定 target unit，不应自由改 gold，也不应绕开 `Step 07` 的 contract
- `8B` 就是**结构化 item JSON 生成**；自然语言病例化不属于主链。

**用哪个脚本**  
`scripts/build_benchmark_item_drafts.py`

**开始前要准备什么**  
- `benchmark/item_plan_draft.jsonl`
- `benchmark/pilot_5_items_draft.jsonl`
- `registry/node_registry_draft.jsonl`
- `registry/edge_registry_draft.jsonl`
- `registry/constraint_group_registry_draft.jsonl`
- `registry/constraint_atom_registry_draft.jsonl`
- `registry/evidence_package_registry_draft.jsonl`
- `registry/owner_evidence_map_draft.jsonl`
- `registry/review_issue_registry_draft.jsonl`
- `pathway/pathway_graph_draft.json`

**做完会得到什么**  
- `benchmark/item_draft.jsonl`
  - benchmark item 草稿
  - 这是 `8B` 的主产物
  - 当前默认是结构化 JSON item，而不是自然语言病例题
  - 每条记录至少包含：
    - `item_id`
    - `task_type`
    - `target_unit_type`
    - `target_unit_id`
    - `input_draft`
      - 当前应显式区分：
        - `doctor_facing_input`
      - `doctor_facing_input` 当前只允许包含：
        - `patient_facts`
        - `known_unknowns`
    - `authoring_trace`
      - 这是作者侧追溯元数据
      - 不属于 `input`
      - 不应直接暴露到医生审阅输入或最终 benchmark input
    - `input_slot_values`
      - 每个 slot value 当前至少包含：
        - `slot_role`
        - `status`
        - `value`
        - `authoring_note`
        - `source_fragments`
        - `derivation_method`
        - `confidence`
    - `answer_contract_snapshot`
    - `scoring_contract_snapshot`
    - `gold_answer_draft`
    - `gold_scoring_keys`
      - 当前至少应显式带出：
        - `gold_path_policy`
        - `basis_slot_priority`
    - `gold_evidence_package_ids`
    - `linked_issue_ids`
    - `validation`
    - `ready_for_review`
- `benchmark/item_draft_report.json`
  - 这是 `8C` 的主产物
  - item draft 汇总报告
  - 至少会说明：
    - `item_plan_count`
    - `pilot_item_count`
    - `draft_item_count`
    - `ready_for_review_count`
    - `validation_status_distribution`
    - `missing_required_slot_item_count`
    - `missing_gold_field_item_count`
    - `contract_target_mismatch_count`
    - `task_type_distribution`
    - `target_unit_type_distribution`
    - `question_type_distribution`
    - `benchmark_readiness_distribution`

**会不会调用模型**  
当前 v1 默认不会  

更准确地说：

- `8A load_frozen_item_plan`：不应调用模型
- `8B build_structured_item_json`：当前不应调用模型
- `8C validate_item_drafts`：不应调用模型

如果以后要把结构化 item 改写成自然语言病例题，那一层可以作为可选扩展调用豆包；但当前主链里没有这个必要。

**做到什么程度才算过关**  
- 这轮 item 已经来自 `Step 07` 已冻结的 item plan / pilot pool，而不是在 `Step 08` 里重新选题
- item 草稿已经是结构化文件
- 每条 item 都已经同时有：
  - `input_draft`
  - `doctor_facing_input`
  - `authoring_trace`
  - `input_slot_values`
  - `answer_contract_snapshot`
  - `scoring_contract_snapshot`
  - `gold_answer_draft`
  - `gold_scoring_keys`
  - `question_type`
  - `benchmark_readiness`
  - `validation`
  - target unit
  - evidence 依据
- 输出只进入草稿区
- pilot item 应先经过脚本校验，再决定哪些进入人工 review
- `--source plan` 应被理解为“生成全量正式 benchmark question draft”
  - 不再只是生成最终 `single_path` 子集
  - 而是把 `Step 07` 已冻结的全部正式 item plan 落成题型明确的 benchmark questions

**什么情况算失败**  
- JSONL 不合法
- `Step 08` 重新选题，覆盖了 `Step 07` 已冻结的 item plan / pilot pool
- item 只有自由文本题面，没有结构化 `input` / `gold`
- item 没有 target unit 或 evidence basis
- item 与 `Step 07` 的 case schema / answer contract 脱节
- 把豆包放进事实层，让它自由决定 target unit 或 gold
- 草稿被直接当成正式题库

**skill 调度时的最小运行方式**  
正式 skill 口径：

- 代表性 review sample：
  - `python3 scripts/build_benchmark_item_drafts.py --workspace 你的工作文件夹名 --overwrite --source pilot`
- 全量正式题池：
  - `python3 scripts/build_benchmark_item_drafts.py --workspace 你的工作文件夹名 --overwrite --source plan`

硬规则：
- `Step 08` 默认先做 `8A`：只读取 `Step 07` 已冻结的 item plan / pilot items
- `Step 08` 主链先生成结构化 JSON item，不强制自然语言病例化
- target unit、gold schema、evidence basis 必须由脚本定，不能交给模型自由发挥
- `input` 只等于 `doctor_facing_input`
- `doctor_facing_input` 只应暴露：
  - `patient_facts`
  - `known_unknowns`
- `authoring_trace` 不属于 `input`
- `authoring_trace` 只能作为作者侧追溯元数据单独保留，不应直接暴露到医生审阅输入或最终 benchmark input
- `input_slot_values` 必须显式区分：
  - `observed`
  - `derived`
  - `missing_required`
  - `unknown_but_allowed`
- `input_slot_values` 还必须显式区分：
  - `patient_fact`
  - `authoring_context`
- `gold_answer_draft` 负责答案对象
- `gold_scoring_keys` 负责评分辅助键
- `gold_answer_draft` 只能实例化 `Step 07` 已批准的答案合同，不应在 `Step 08` 里进一步收窄成更激进的单一路径 gold
- `Step 08` 必须根据当前 item 的 doctor-facing input 再做一次 item 级题型判定：
  - 如果 branch-discriminating slots 已明确，且当前输入足以唯一决定路径，可落成 `single_path_decision`
  - 如果当前输入只能支持上游分流或下一步 routing，可落成 `upstream_routing_decision`
  - 如果当前输入的关键信息还未明确，应落成 `missing_information_request`
  - 如果当前输入不足以定唯一路径，但 linked issue 已明确指出并列方案判别条件，应优先 remap 为 `parallel_option_disambiguation`
  - 如果当前输入不足以落唯一目标，但 linked issue 指向当前指南内的 handoff 落点不清，应优先 remap 为 `in_guide_handoff_resolution`
  - 如果当前输入的主路径已成立，只是 detail evidence 还未回绑，应优先 remap 为 `evidence_resolution_request`
  - 不应再把“非 `single_path`”自动等同于“不能成为正式题”
- `Step 08` 的 slot derivation 必须坚持 constraint-first
  - 能从 `constraint_atom_registry` 正向绑定的 slot，不应先走关键词猜值
  - 关键词匹配当前只允许作为显式 fallback，并且必须带 `fallback_used = true`
- branch-discriminating slot 只要来自 fallback、低置信推导、或一个值里并列混入多个互斥分期 / 状态，就不能继续当成已落实的 doctor-facing patient fact
  - 这类值只能进入 `known_unknowns`
  - 不能继续支撑 `single_path`
  - 但可以支撑 `missing_information_request`
- v1 scorer 的真实能力范围必须诚实限定为：
  - 结构化答案：按 `required_fields_for_correct` 做 exact / partial
  - 自由文本答案：
    - 对 `single_path_decision / upstream_routing_decision`，支持 `canonical_answer_text / recommended_path / ordered_step_aliases` 的 alias / ordered-step 匹配
    - 对 `missing_information_request`，支持缺失字段名 / 缺失字段中文标签的匹配
    - 对 `parallel_option_disambiguation`，支持 selector / discriminator set 匹配
    - 对 `in_guide_handoff_resolution`，支持 canonical page / anchor target 匹配
    - 对 `evidence_resolution_request`，支持缺失证据类别与最小证据集匹配
  - v1 还不是完整的开放式自由文本 normalization 引擎
- `answer_contract_snapshot / scoring_contract_snapshot` 不能缺失，否则开放式路径题后面无法稳定评测
- `Step 08` 当前还会做 post-downgrade triage remap
  - 如果 `Step 07` 仍是 `review_draft / benchmark_ready`，但 `Step 08` 因 `unresolved_decisive_slots` 降成 `missing_information_request`，不能一律回落成 generic `coverage_extension`
  - 带 issue 的 downgrade 行应优先 remap 到 triage 正式题型
  - 无 linked issue 的 downgrade 行可保留为 `missing_information_request`，但应显式标记 `triage_resolution_family = slot_resolution_only`

## Step 09

**步骤名称**  
自动入库，组装这一版正式题库

**这一步到底在干嘛**  
把 `Step 08` 产出的 formal questions 自动组装成这一版正式题库。  
这一步不是再做人审 gate，而是把已经成型的 formal question item 统一转成正式入库文件。  
这是：

- `input_draft -> eval_inputs`
- `gold_answer_draft / gold_scoring_keys -> eval_gold`

的唯一自动入库入口。

**用哪个脚本**  
`scripts/promote_benchmark_release.py`

**开始前要准备什么**
- `benchmark/item_draft.jsonl`
  - 这是 Step 09 的唯一依赖输入
  - 由 Step 08 产出

**做完会得到什么**
- `release/eval_inputs.jsonl`
  - 正式题库输入
  - 每条记录至少包含：
    - `item_id`
    - `task_type`
    - `scenario_label`
    - `question_type`
    - `benchmark_readiness`
    - `validation_status`
    - `ready_for_review`
    - `input`（来自 item draft 的 `input_draft`）
- `release/eval_gold.jsonl`
  - 正式题库标准答案
  - 每条记录至少包含：
    - `item_id`
    - `scenario_label`
    - `question_type`
    - `benchmark_readiness`
    - `validation_status`
    - `target_unit_type`
    - `target_unit_id`
    - `gold_answer`（来自 item draft 的 `gold_answer_draft`）
    - `gold_scoring_keys`
    - `gold_evidence_package_ids`
    - `scoring_contract`（来自 item draft 的 `scoring_contract_snapshot`）
- `release/dicts/`
  - 正式题库字典
  - 包含：
    - `task_types.json`
    - `target_unit_types.json`
    - `question_types.json`
    - `benchmark_readiness.json`
- `release/promotion_log.csv`
  - formal question 入库记录
  - 每行字段：`item_id`, `question_type`, `benchmark_readiness`, `validation_status`, `ready_for_review`, `promoted`, `reason`
- `release/promotion_report.json`
  - 这一版题库的自动入库统计
  - 至少包含：
    - `bank_item_count`
    - `formal_question_count`
    - `strict_in_scope_formal_question_count`
    - `coverage_extension_question_count`
    - `benchmark_ready_count`
    - `ready_for_review_count`
    - `question_type_distribution`
    - `release_lane_distribution`
    - `triage_resolution_family_distribution`
    - `benchmark_readiness_distribution`
    - `validation_status_distribution`

**会不会调用模型**
不会

**做到什么程度才算过关**
- 题库区里只放正式入库产物
- 每个入库 item 都能追溯到：
  - 对应 item draft
  - target unit
  - gold evidence package
- 每道题保留题型和状态分层，例如：
  - `question_type`
  - `benchmark_readiness`
  - `release_queue_tier`
  - `triage_resolution_family`
  - `validation_status`
- 当前允许以下 release lane 共同进入题库：
  - `primary_ready`
  - `structured_triage_ready`
  - `supplemental_missing_info`
  - `accepted_residual`
- `not_ready` 不是正常 release lane，只应保留真正的 invalid / duplicate / semantic mismatch / hard-blocked
- `benchmark_readiness` 仍然要保留，但当前正式 release 分层以 `release_queue_tier` 为主

**什么情况算失败**
- item draft 里没有结构化 gold
- 题库产物里丢失题型/状态分层
- item draft 和入库文件之间没有可追溯记录
- `benchmark/item_draft.jsonl` 不存在

**skill 调度时的最小运行方式**
正式 skill 口径：

`python3 scripts/promote_benchmark_release.py --workspace 你的工作文件夹名 --overwrite`

硬规则：
- Step 09 的唯一输入是 `benchmark/item_draft.jsonl`，不直接读 pathway 或 registry 文件
- Step 09 只做格式转换和拆分，不做二次筛选逻辑
- 当前允许进入题库的是 4 个 release lane：
  - `primary_ready`
  - `structured_triage_ready`
  - `supplemental_missing_info`
  - `accepted_residual`
- `not_ready` 不允许进入题库
- 状态分层必须原样保留到 `eval_inputs.jsonl` 和 `eval_gold.jsonl`，不能被抹平
- `eval_inputs` 只包含题面信息（`input`），不包含 gold
- `eval_gold` 只包含标准答案和评分信息，不包含题面
- `promotion_log.csv` 必须逐条记录每个被入库的 item
- Step 09 不调用模型

---

## Step 10

**步骤名称**  
把这一版题库正式锁住

**这一步到底在干嘛**  
把这一轮自动入库后的题库锁成一个以后不会和别的版本搞混的正式版本。  
这样后面再去评测或再筛子集时，大家就知道到底是在用哪一版题库。

**用哪个脚本**  
`scripts/freeze_benchmark_release.py`

**开始前要准备什么**
- `source/source_manifest.json`
  - Step 02 产出的 PDF 身份信息
- `release/eval_inputs.jsonl`
  - Step 09 产出
- `release/eval_gold.jsonl`
  - Step 09 产出
- `release/dicts/`
  - Step 09 产出的字典目录
  - 默认应至少包含：
    - `task_types.json`
    - `target_unit_types.json`
    - `question_types.json`
    - `benchmark_readiness.json`
- `release/promotion_report.json`
  - Step 09 产出
- `release/promotion_log.csv`
  - Step 09 产出

**做完会得到什么**
- `release/release_manifest.json`
  - 这是这一版正式产物的总登记表
  - 至少包含：
    - `workspace_id`
    - `manifest_key`
    - `cancer_name`
    - `year`
    - `version`
    - `release_paths`（所有正式产物的路径）
    - `release_hashes`（所有正式产物的 sha256）
    - `source_pdf`（原始 PDF 路径、sha256、页数）
    - `release_summary`（题量、题型分布、readiness 分布）
    - `promotion_summary`（完整的 promotion_report 快照）
    - `script_versions`（`promote_benchmark_release.py` 和 `freeze_benchmark_release.py` 的路径及 sha256）
    - `source_inputs`（所有依赖文件的哈希）
    - `frozen_at`（冻结时间戳）

**会不会调用模型**
不会

**做到什么程度才算过关**
- 总登记表里写清了：
  - 原始 PDF 的文件指纹（sha256、页数）
  - 正式题库输入和标准答案路径
  - 字典路径与哈希
  - 用了哪些脚本版本（路径 + sha256）
  - 当前题库的总题量
  - 各 `question_type` 的分布
  - 各 `release_lane` 的分布
  - 各 `triage_resolution_family` 的分布
  - 各 `benchmark_readiness` 的分布
  - `strict_in_scope` 与 `coverage_extension` 的数量
  - `benchmark_ready` 子集的数量
- 所有正式产物的 sha256 已记录，后续可校验完整性

> **注意**：v1 只记录 `promote_benchmark_release.py` 和 `freeze_benchmark_release.py` 两个脚本自身的版本信息，不记录 `prompts/` 目录下的 prompt 文件或模型配置。如果以后需要在 release manifest 里追溯 "这轮用了哪些 prompt 版本"，需要扩展脚本来扫描 prompt 文件并记录它们的 sha256。

**什么情况算失败**
- 正式题库产物还没齐，就想锁版本
- 总登记表该写的东西没写全
- 任何一个依赖文件不存在

**skill 调度时的最小运行方式**
正式 skill 口径：

`python3 scripts/freeze_benchmark_release.py --workspace 你的工作文件夹名`

硬规则：
- Step 10 必须在 Step 09 完成之后才能运行
- Step 10 不调用模型，纯粹做冻结登记
- Step 10 会校验所有依赖文件是否存在，任何一个缺失就直接报错退出
- `release_manifest.json` 一旦写入，默认视为这一版题库已经锁定
- 只有在确认要重冻同一版题库时，才允许显式加 `--overwrite`
- 所有正式产物的 sha256 必须写入 manifest，后续用于校验是否被篡改
- v1 只记录脚本版本，不记录 prompt 快照（留作以后扩展）
