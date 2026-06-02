## Benchmark And Paper Base

这个目录是为后续 benchmark 测试与论文写作整理出的统一底板。

### 目录结构

- `nccn_benchmark/`
  当前 NCCN benchmark 主链的代码、workflow、prompt、dashboard、69 个 workspace 结果，以及源 PDF。
- `skill_snapshot/smtb-benchmark-build/`
  当前可运行的 benchmark skill 快照。
  说明：这里是快照，不是 Codex 的实际安装位置；这样不会破坏现有可运行环境。
- `case_pipeline/case_colorectal_pipeline/`
  归档里的 case-based 结直肠癌病例抽取全套内容。
- `reports/`
  当前阶段关键聚合报告与审计结果。

### 当前用途

- 作为 benchmark 测试的统一底板
- 作为论文写作时的方法、结果、case 互补分析的统一材料入口

### 关键说明

- 当前 NCCN benchmark 的代码真相以 `nccn_benchmark/scripts/` 为准。
- 当前 skill 语义快照在 `skill_snapshot/smtb-benchmark-build/`。
- case 线与 NCCN 线角色不同：
  - NCCN 线：guideline-grounded benchmark
  - case 线：real-world case corpus / extraction pipeline

