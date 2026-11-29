# Joglekar（2009）图 1 独立验收

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 原文提取 | **通过** | [原文] v2 的 PDF 页序 / 页脚均为第 2 页式 (1)、第 3 页式 (3) 及相邻正文、第 6 页图 1。横轴 $p=x_0/a$，纵轴 $v=\kappa a$，两者均无量纲。三组无量纲耦合 $\Lambda=\lambda/(E_0a)=-10,-4.5,-4.1$，$E_0=\hbar^2/(2ma^2)$。[推导] 连续、箱外为零给出两端 Dirichlet 条件，跨 δ 势积分给出 $\psi'(x_0^+)-\psi'(x_0^-)=2m\lambda\psi(x_0)/\hbar^2$。程序的式 (3) 残差、打靶跳跃、横纵轴及配置一致。CSV 的 `lambda` 列存储 $\Lambda$。[原文](https://arxiv.org/pdf/0901.3155v2) · [原有代码](../../cases/joglekar2009-fig1/run.py#L40) · [原有配置](../../cases/joglekar2009-fig1/config.json) |
| 数值正确性 | **通过** | [推导] 三组全部 6009 条采样的状态符合理论区间。零能临界点和阈值外点返回 `no_negative_state`，强制不收敛与异常返回零均返回 `solver_failed` 并保留原因。有效根均满足 $v>0$、$E/E_0=-v^2<0$。[本次独立核验](audit.json) |
| 可重跑性 | **通过** | 在独立副本使用原解释器、代码和参数，唯一替换的程序参数是输出目录。退出码 0，6009 行，CSV、检查 JSON、PNG 和两份日志逐文件 SHA-256 一致。无需改代码、配置或手工修路径，原案例文件前后哈希一致。[本次运行](evidence/replay-run.json) · [原目录保护核验](original-file-hashes.json) |
| 轻量流程完整性 | **通过** | 原有证据包括[原文提取](../../cases/joglekar2009-fig1/extraction.md)、[实际计算](../../cases/joglekar2009-fig1/evidence/20261129-full/curves.csv)、[独立变分推导](../../cases/joglekar2009-fig1/verification.md)与[打靶结果](../../cases/joglekar2009-fig1/evidence/20261129-full/checks.json)，以及[运行记录](../../cases/joglekar2009-fig1/evidence/20261129-full/run.json)。原[容差及哈希](../../cases/joglekar2009-fig1/records/pre-run.json)登记时间为 13:58:32，早于存档首次计算 13:58:42（北京时间）。本轮新增[独立判据](criteria.md)、[计算与哈希核对](audit.json)和[隔离重跑](evidence/replay-run.json)。 |

## 端点与独立正根

[推导] 对 $v>0$，式 (3) 化为 $v[\coth(pv)+\coth((1-p)v)]=g$，$g=|\Lambda|$。左侧严格递增，因为 $d(z\coth z)/dz=(\sinh z\cosh z-z)/\sinh^2 z>0$。左侧从 $1/[p(1-p)]$ 增至无穷，故负能态区间为开区间 $p_\pm=(1\pm\sqrt{1-4/g})/2$。用 CSV 相邻异态点的中点估计端点，步长 $0.0005$ 给出半格上界 $0.00025$。归档细二分的 $7.28\times10^{-12}$ 括号来自额外的状态求值。以下偏差均为每组左右端最大绝对值。[完整计算](audit.json)

| $\Lambda$ | 理论端点 $p_-,p_+$ | CSV 网格中点 $p_-,p_+$ | 网格偏差 | 细二分偏差 |
| ---: | --- | --- | ---: | ---: |
| −10 | 0.112701665379, 0.887298334621 | 0.11275, 0.88725 | $4.83\times10^{-5}$ | $1.62\times10^{-12}$ |
| −4.5 | 0.333333333333, 0.666666666667 | 0.33325, 0.66675 | $8.33\times10^{-5}$ | $1.21\times10^{-12}$ |
| −4.1 | 0.421913119056, 0.578086880944 | 0.42175, 0.57825 | $1.63\times10^{-4}$ | $2.75\times10^{-12}$ |

[推导] 各组在 $p=0.275,\ 0.375,\ 0.475$ 分别独立求得 $\kappa a=4.595257658411336,\ 0.8424621241976102,\ 0.5207219348920799$。与归档值的绝对差依次为 $1.71\times10^{-15},\,7.28\times10^{-16},\,1.90\times10^{-15}$，均低于本轮 $10^{-10}$ 的阈值。原案例的 $10^{-13}$ 求根容差用于 $q=(\kappa a)^2$。[本次求根代码](audit.py#L53)

**① 图 1 复现到什么程度？** [推导] 三组负能分支通过方程的定量检验。目检重现了对称性、峰高和宽度次序以及最强耦合的中心近平台。输出在无负能态的位置留空。[未知] 作者逐点数据缺失，原图一致性限于趋势。[复现图](../../cases/joglekar2009-fig1/evidence/20261129-full/figure1.png) · [arXiv 图 1](https://arxiv.org/pdf/0901.3155v2#page=6)

**② 轻量版 Agent 验证了哪些核心功能？** 在本案例验证了从论文提取计算条件、预设容差、执行和区分状态、独立核验、归档与同环境重跑。跨环境重跑、更多论文的迁移及盲测仍证据不足。原流程快照前已返回 v2 页首，且无法排除先前接触论文。[原有流程快照](../../cases/joglekar2009-fig1/records/baseline/record.json)

本次命令在[隔离工作目录的运行记录](evidence/replay-run.json)中的目录运行。命令中的 \`<PROJECT_ROOT>\` 表示本次运行所在项目的根目录。再次执行时使用新的输出目录名。

```powershell
& '<PROJECT_ROOT>\.venv\Scripts\python.exe' cases/joglekar2009-fig1/run.py --mode full --out rerun
```

[分享副本清单](../../cases/joglekar2009-fig1/evidence/share-manifest.json)
