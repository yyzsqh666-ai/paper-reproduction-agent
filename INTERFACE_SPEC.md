# 双 Agent 通信接口 · v1

本文规定文献搜索 Agent 向现有论文复现流程交付材料和任务的方式。仓库已有案例脚本和 Codex 任务卡。本文件中的 JSON 协议、调度器和宿主适配器是待实现接口。现有脚本仍使用自己的命令行参数和输出文件。

## 1. 职责与交付顺序

| 参与方 | 工作与交付 |
|---|---|
| 文献搜索 Agent | 负责主题检索、去重、筛选、锁定论文版本和获取授权范围内的材料。交付一个可复现目标、原文 PDF、来源与文件摘要。可附候选理由、补充材料和定位线索。 |
| 调度器 | 按用户授权和预先约定的选择规则确定目标。生成任务身份、校验材料与权限、选择可信案例入口或复现宿主、执行限时并汇总产物。调度器是确定性程序。 |
| 论文复现 Agent | 复核版本与目标，提取模型、公式、参数、单位和边界条件，判断可行性，先登记参考量及验收条件，再计算、独立核验、归档。发现关键缺项时返回结构化请求。 |

首版每次交接一篇论文的一个目标。原文阅读由复现侧负责。上游标注的页码用于定位，候选摘要和可行性线索须在复现侧重新核对。上游保留查询与候选日志，交接只传送已选目标及所需材料。人工提供的论文也可通过同一协议交接。阶段范围以现行项目规则和任务授权为准。 [项目规则](AGENTS.md) · [复现流程](workflows/reproduce.md)

## 2. 请求格式

最终请求为 UTF-8 JSON，由 [任务 Schema](reproduction_task.schema.json) 校验。JSON 和本地原文字节通过同一个载荷目录交接。调度器从可信配置获得载荷根目录，按其解析材料路径。由文件路径交接时，约定请求文件与载荷根目录位于同一层。正式计算输出另存到调度器分配的尝试目录。

| 字段 | 必需性和提供方 | 语义 |
|---|---|---|
| `schema_version`、`type` | 必需，调度器 | 固定为 `1`、`reproduction_task`。 |
| `job_id` | 必需，调度器 | 不可变请求的标识。 |
| `mode`、`case_id` | 调度器 | `mode` 必需。复算已登记的案例用 `rerun`，并提供注册表中的 `case_id`。新论文或新目标用 `new_case`，省略 `case_id`，由调度器产生实际案例目录名。 |
| `paper.id`、`title`、`version` | 必需，搜索侧 | 稳定标识、题名、明确版本。标识可为 DOI、arXiv ID 或组织内的稳定文档 ID。版本可为 arXiv 版本号或明确的刊印版。 |
| `paper.pdf` | 必需，搜索侧 | 载荷目录下的原文 PDF 相对路径、原字节的 64 位小写十六进制 SHA-256、材料来源。来源类型 `https` 的 `reference` 为原始 HTTPS 地址。类型 `provided` 的 `reference` 为可核对的材料交付记录标识。 |
| `target.kind`、`label`、`pdf_page`、`quantity` | 必需，搜索侧 | 图、表、公式或章节的类型、编号、起始 PDF 页序和要复现的量。PDF 页序从 1 开始。目标跨页时用 `scope` 说明其余页及范围。 |
| `target.printed_page`、`target.scope` | 可选，搜索侧 | 刊印页码保留为字符串。子图、参数组、曲线、列或态的范围可在 `scope` 说明。存在多个可选子项时，派发前须把范围定清。 |
| `supplements`、`selection_note` | 可选，搜索侧 | 补充材料每项沿用 `path`、`sha256`、`source` 格式。选题依据和已知缺口作为文本保存。模型推导、数值阈值与验收计划由复现侧核实并保存。 |
| `limits.wall_seconds`、`limits.memory_bytes` | 墙钟上限必需，内存上限可选，调度器 | 对一次复现尝试生效，从开始预检计时，包含复现任务中的阅读、计划、计算和验证，不计上游检索及等待补充的时间。若宿主无法执行任务指定的上限，返回受阻。 |
| `authorization` | 必需，调度器 | 从可信用户授权生成，并与宿主权限交叉核对。v1 明确允许隔离目录内的本地计算，并禁用复现侧联网和安装依赖。搜索侧的取材授权独立管理。 |

Schema 校验负责结构和基本格式。接收方启用 URI 格式检查，并在解析时拒绝重复键和非 JSON 数值。接收方还须验证目录边界、文件可读性、哈希一致性、实际 PDF 页数、可识别的版本和目标。路径用 `/` 分隔，接收方需拒绝逃逸载荷根目录的路径和链接，并处理平台保留名称。读取原文前先确认文件是可解析的 PDF。版本或图表无法确认时返回缺项或冲突。已经从合法来源取得的 PDF 保持原字节，提取文本和渲染图另存。

调度器将原始请求字节的 SHA-256 绑定到 `job_id`。同一 ID 携带不同请求字节时返回冲突。补充了材料或变更了目标时，用新 ID 提交，并在调度日志关联前一任务。相同请求重复投递时返回已有状态。由调度策略或操作者选择重试时增加 `attempt_id`，旧证据保留。未知协议版本或字段在派发前被拒绝。

## 3. 状态和异常

调度器记录 `queued`、`running` 及下列终态。阶段使用 `preflight`、`extraction`、`planning`、`computation`、`verification`、`delivery`，阶段值表示终止或报告所处的位置。已准备好的案例可从预检直接进入计算。

| 终态 | 判定 | 常见问题代码 |
|---|---|---|
| `completed` | 受信入口正常完成，而且回读所需产物成功。科学结论另见结果字段。 | 比较范围有限可通过检查判据和报告说明。 |
| `blocked` | 执行依赖的材料、权限或条件尚未满足，补齐后可继续。 | `source_missing`、`source_hash_mismatch`、`target_unclear`、`conditions_missing`、`environment_unavailable`、`authorization_missing`、`limits_unenforceable`、`host_unavailable` |
| `failed` | 请求冲突或不合法，或执行、检查、交付失败。根据证据另行判定科学状态。 | `invalid_task`、`job_conflict`、`case_target_mismatch`、`execution_failed`、`verification_failed`、`incomplete_evidence` |
| `timed_out` | 达到墙钟上限，由调度器终止尝试并记录真实退出结果和已有产物。 | `deadline_exceeded` |

如果请求缺少可解析的任务 ID，校验错误记录在提交层，由提交层返回 `invalid_task`。有效任务遇到关键缺项时，返回 `blocked` 并按实际阶段记录 `issues[]`。每项填 `code`、`message`、`evidence`、`impact`。需要上游补充时再填 `request`，说明需补的材料、已核对位置及可接受替代。例如，请提供同一版本的附录页来核对边界条件，同时指出缺失条件影响的计算。无法取得作者逐点数据主要限制原图比较的精度。模型条件足够且有独立判据时，仍可进行计算。

重试限于调度策略认可的短暂故障。版本和哈希冲突、条件缺失、验证未达标均保留原始记录。改变科学假设或验收标准需要新的任务记录。替代假设下的计算按探索性结果登记，并记录理由、影响和检查方法。

## 4. 结果格式

终态回执为 UTF-8 JSON，类型 `reproduction_result`。它由未来的调度器或适配层生成。原始日志与案例 JSON 原样保留。所有回执包含以下字段。

| 字段 | 约定 |
|---|---|
| `schema_version`、`type`、`job_id`、`attempt_id`、`task_sha256` | 协议版本、结果类型、请求身份、独立尝试身份和原请求 SHA-256。 |
| `run_status`、`stage` | 上节的终态与阶段。 |
| `scientific_status` | `pass` 表示预设必需判据全部达标。 `partial` 表示已有可核验证据，但部分目标未评估或未达要求。 `fail` 表示证据表明目标的决定性判据失败。 `not_assessed` 用于尚无可判断证据。运行状态和科学状态可独立取值。 |
| `assessment_scope`、`checks` | 说明科学判定覆盖范围。每项检查包含 `name`、`kind`、`status`（`pass`、`fail` 或 `not_assessed`）及 `evidence`。`kind` 使用 `internal_numerical`、`independent_physics`、`published_values`、`digitized_figure`、`qualitative_figure` 或 `archive_integrity`。数值判据另外保留实测量、单位、阈值和参考来源。未执行检查时用空数组。 |
| `execution` | 未启动进程时为 `null`。已启动时记录 `argv`、`cwd`、UTC 起止时间、真实 `exit_code`（无从取得时为 `null`）、解释器及环境，以及参数和随机种子的值或证据路径。有多层启动器时，外层命令与案例子进程记录都保留。 |
| `artifacts` | 数组。每项有 `role`、`path`、`bytes`、`sha256`。路径相对本次尝试目录。可包含报告、条件提取、验收计划、运行日志、检查文件、数据或图。失败场景也登记已保存的证据。 |
| `issues` | 上节规定的问题数组。没有问题时为空数组。 |

归档和科学判定分别处理。例如，Roy 的计算进程退出 0，独立解析检查达标，但刊载八位小数的判据未达标。Joglekar 的定量检验基于解析和独立打靶，刊载图一致性范围限于趋势。汇总的 `assessment_scope` 和逐项状态需要保留这些区别。 [Roy 报告](cases/roy2013-h2-table2/report.md) · [Joglekar 报告](cases/joglekar2009-fig1/report.md)

## 5. 现有接口如何接入

已登记案例可由外部程序直接启动各自脚本。案例命令、依赖、路径、预检和输出读取方式由可信的本地注册表配置。新论文的入口为 [任务卡](templates/task-prompt.md) 和 [复现流程](workflows/reproduce.md)。把 JSON 转成任务卡、启动非交互复现宿主和生成结果回执均需新增适配。接入实现可复用现有案例的代码与验证，具体调用示例见 [对接指南](INTEGRATION_GUIDE.md)。本阶段以请求 Schema 为机器可校验契约，结果字段按本说明实现并测试。
