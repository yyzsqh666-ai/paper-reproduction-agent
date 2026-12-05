# v1 复现适配器

双 Agent 入口按论文标识、版本、PDF SHA-256 和图号等字段绑定已登记案例。Windows Job 负责进程树计时。复现端先校验载荷，再从原文生成局部渲染进行图像读数，运行后回报计算与刊图的逐项科学状态。 [协议](INTERFACE_SPEC.md) · [总入口与 Windows 运行命令](https://github.com/yyzsqh666-ai/dual-agent-research-workflow)

| 已登记目标 | 接收入口 | 冻结验收 |
| --- | --- | --- |
| Batra 与 Sheet 的 SSH 图 7(c) | [适配器](scripts/workflow_batra.py) | [判据](cases/batra-sheet2019-fig7c/plan.md) |
| Xie 等人的 SSH4 图 1(b) | [适配器](scripts/workflow_xie.py) | [判据](cases/xie2019-fig1b/plan.md) |

启动与 v1 回执由总工作流负责。复现数值进程需要 NumPy 和 Pillow，PDF 预检使用 jsonschema 与 pypdf，原图渲染使用 Poppler 的 `pdftoppm`。 [依赖锁及证据](https://github.com/yyzsqh666-ai/dual-agent-research-workflow)
