# 论文复现 · 简单量子模型

从论文检索、人工确认到 v1 交接与数值验收的完整示例见 [双 Agent 科研工作流](https://github.com/yyzsqh666-ai/dual-agent-research-workflow)。复现侧的已登记案例入口见 [v1 接入说明](INTEGRATION_GUIDE.md)。

用 Python 复现论文中的一个小规模线性本征值结果。默认演示复算一维谐振子的能级。[原文] 目标数据见《四阶精度差分法解定态薛定谔方程》§2.1 表 1（PDF 页序 3／印刷 60 页）。[原文放置说明](cases/ho-fd4-section21/source/README.md)

[任务示例](templates/task-prompt.md#任务示例一维谐振子表-1) · [运行入口](#2-做计算) · [结果报告](cases/ho-fd4-section21/evidence/20261129T054205_071031Z/table1-report.md)

## 1. 定目标

[原文] 表 1 比较二阶、四阶差分在两个步长下的前十个能级。已有案例直接使用[条件提取](cases/ho-fd4-section21/extraction.md)、[预设验收标准](cases/ho-fd4-section21/plan.md#运行前验收标准)和[运行配置](cases/ho-fd4-section21/config.json)。新任务填写一张[任务卡](templates/task-prompt.md)，按[通用流程](workflows/reproduce.md)推进。

## 2. 做计算

以下命令均从项目根目录的 PowerShell 执行。已有依赖的 `.venv` 可直接使用。首次配置时，用已安装的 CPython 3.13 和参数 `-m venv .venv` 创建环境，再按[依赖锁](cases/ho-fd4-section21/requirements-lock.txt)安装依赖。

```powershell
.\.venv\Scripts\python.exe -m pip install -r cases/ho-fd4-section21/requirements-lock.txt
```

完整重跑前，按[原文放置说明](cases/ho-fd4-section21/source/README.md)准备 PDF。运行现有脚本后，在案例的 `outputs/<UTC时间戳>/` 查看数据、图和运行记录。

```powershell
.\.venv\Scripts\python.exe cases/ho-fd4-section21/src/run.py --config cases/ho-fd4-section21/config.json
```

## 3. 验结果

完整计算退出 0 后，回读最新成功运行的归档。

```powershell
.\.venv\Scripts\python.exe cases/ho-fd4-section21/src/audit_run.py
```

只查看已有结果时，可直接运行分享证据快检。它回读谐振子和历史 Lieu 案例的精选证据，无需原文 PDF。

```powershell
.\.venv\Scripts\python.exe scripts/check_shared_evidence.py
```

[推导] 2026-11-14 的谐振子复算中，表 1 的 40 个值在刊载六位小数上一致，19 项数值检查和 10 项归档回读均通过。查看[结果报告](cases/ho-fd4-section21/report.md)和[该轮复算记录](cases/ho-fd4-section21/README.md)。

## 按需查阅

- [新论文 Joglekar 图 1 复现](cases/joglekar2009-fig1/report.md) · [独立验收](_acceptance/20261129-joglekar2009-fig1/report.md)
- [普通 SSH 图 6 案例](cases/delplace2011-fig6/README.md) · [迁移测试任务单](templates/transfer-test.md)
- [第一阶段复现报告](PROGRESS.md) · [2026-11-22 历史验收报告](_acceptance/20261122-entry-audit/report.md) · [Lieu 历史案例](cases/lieu2018-fig4/README.md)
- [谐振子阅读指南](cases/ho-fd4-section21/reading-guide.md) · [材料来源与分享范围](SOURCES.md)
