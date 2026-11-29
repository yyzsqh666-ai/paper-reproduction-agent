# 材料获取记录

- [原文] 指定版本 [arXiv:0901.3155v2](https://arxiv.org/pdf/0901.3155v2)，共 7 页，136347 字节。本地文件 `source/paper.pdf` 的 SHA-256 为 `e8833b693c2b00e268a5c08c6aa18a12e249466b0fcdddb73457a238b603a8de`。先用 [arXiv 的 PDF 文本](https://arxiv.org/pdf/0901.3155) 获取带 v2 标记的文本，再核对指定版本下载件。
- 版本化链接的网页文本服务与未加版本后缀的页面截图服务均报告缓存未命中。默认沙箱内的下载尝试使用 30 秒超时，因域名解析失败退出 6。授权联网后改用 20 秒超时，下载退出 0。
- 在仓库根目录执行 `curl.exe --fail --location --silent --show-error --max-time 20 --output 'cases/joglekar2009-fig1/source/paper.pdf' 'https://arxiv.org/pdf/0901.3155v2'`。用 `Get-FileHash` 和 `pdfinfo.exe` 检查本地下载件，再用 `pdftoppm.exe` 渲染第 2–3 页（110 DPI）及第 6 页（140 DPI），目检公式、页脚、曲线和轴标。原 PDF 和页面渲染件按项目规则仅保留在本地。
