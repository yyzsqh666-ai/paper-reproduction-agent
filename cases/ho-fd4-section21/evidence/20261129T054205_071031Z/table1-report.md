# §2.1 一维谐振子表 1 复现短报告

[推导] 2026-11-29 本地重跑 `20261129T054205_071031Z` 的 **40/40** 项能级与刊载值在六位小数上一致。相对刊载值的最大绝对差为 **$4.8606374\times10^{-7}\hbar\omega$**，出现在二阶差分 $h=0.1,n=7$，低于预设的 $5.0001\times10^{-7}\hbar\omega$。本轮复用原脚本与配置，参数未变。两条命令均退出 0，19 项数值检查、10 项归档回读全部通过。[任务卡](task-card.md) · [状态](status.json) · [逐格结果](table1_comparison.csv) · [数值检查](checks.json) · [归档回读](archive_audit.json)

[推导] 从本轮未舍入的数值能级逐个减去全实轴解析值 $E_n=(n+1/2)\hbar\omega$。解析值由升降算符公式直接给出。误差均以 $\hbar\omega$ 为单位。[逐态误差](metrics.csv)

| 差分阶数 | 步长 $h$ | 刊载六位小数一致 | 对刊载值的最大绝对差 | 对解析值的最大绝对差 |
| --- | ---: | ---: | ---: | ---: |
| 二阶 | 0.1 | 10/10 | $4.861\times10^{-7}$ | $5.691\times10^{-2}$ |
| 二阶 | 0.01 | 10/10 | $3.748\times10^{-7}$ | $5.657\times10^{-4}$ |
| 四阶 | 0.1 | 10/10 | $4.635\times10^{-7}$ | $1.190\times10^{-3}$ |
| 四阶 | 0.01 | 10/10 | $1.207\times10^{-7}$ | $1.207\times10^{-7}$ |

[推导] 同一步长的 20 项逐态对照中，四阶均更接近解析谱。$h=0.01$ 两组分别低于二阶 $6\times10^{-4}$ 和四阶 $1.3\times10^{-7}$ 的预设上限。

[未知] 作者未舍入能级和实际求解器设置待补充。论文一致性的结论限于表 1 的刊载六位小数、两档步长和最低十态。全实轴解析谱提供精度基准，表中误差包含有限区间和离散误差。

## 重跑

在 PowerShell 中从项目根目录运行，使用案例目录中的原文与转录。回读命令选择本次重跑的最新成功归档。

```powershell
.\.venv\Scripts\python.exe cases/ho-fd4-section21/src/run.py --config cases/ho-fd4-section21/config.json
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe cases/ho-fd4-section21/src/audit_run.py --write
}
```

本轮归档回读显式传入 `--run cases/ho-fd4-section21/outputs/20261129T054205_071031Z`。计算和绘图约 4.7 秒。环境为 Windows x64、Python 3.13.14、NumPy 2.5.4、SciPy 1.18.1，单个 BLAS 线程，无随机数，峰值内存未测。[运行环境和完整命令](environment.json) · [输入快照和哈希](inputs.json) · [依赖版本](requirements-lock.txt) · [运行日志](run-log.txt)

[分享副本清单](share-manifest.json)
