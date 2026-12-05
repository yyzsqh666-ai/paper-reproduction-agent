"""Local, registered receiver for Batra & Sheet arXiv:1906.08435v1 Fig. 7(c)."""

import csv
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

from workflow_process import read_json, utc, write_json


ROOT = Path(__file__).resolve().parents[1]
CASE_ID = "batra-sheet2019-fig7c"
CASE = ROOT / "cases" / CASE_ID
SCHEMA = ROOT / "reproduction_task.schema.json"
PAPER_HASH = "79f30d66f0632c1f7e970bb8a0075f21f25239850eaf9a230cc315f5989a4b7c"
TARGET = {
    "kind": "figure", "label": "7", "pdf_page": 5, "printed_page": "5",
    "quantity": "周期边界下体 SSH 链两条能带的无量纲色散 E(k)/v",
    "scope": "仅图 7(c)。胞内跃迁 v 与胞间跃迁 w 取相同正值，能量以 v 为单位，费米能量为零，采用原文晶胞长度 2a=1 的约定，在第一布里渊区 −π≤k≤π 上计算两条体能带。",
}
AUTH = {"execute_local": True, "network": False, "install_dependencies": False}
PLAN_HASHES = {
    "config.json": "7493c8d2c45d0be99f4b335d87dee0512bc6506a3006513d2b906962baec890f",
    "plan.md": "b407f432a342742827320d4a0bf9c2d45d2abe316fd316b4e6c2ee4b438a62cd",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def matches(task):
    paper = task["paper"]
    return (paper["id"] == "arXiv:1906.08435" and paper["version"] == "v1"
            and paper["pdf"]["sha256"] == PAPER_HASH and paper["pdf"]["path"] == "materials/paper.pdf"
            and task["target"] == TARGET and not task.get("supplements"))


def artifact_list(root):
    roles = {".md": "documentation", ".csv": "data", ".py": "source_code",
             ".json": "structured_evidence", ".png": "figure_or_source_render",
             ".pdf": "original_material", ".txt": "log"}
    return [{"path": path.relative_to(root).as_posix(), "sha256": sha(path),
             "bytes": path.stat().st_size, "role": roles.get(path.suffix, "evidence")}
            for path in sorted(root.rglob("*")) if path.is_file() and path.name != "result.json"]


def issue(code, message, evidence, impact, request=None):
    value = dict(code=code, message=message, evidence=evidence, impact=impact)
    if request:
        value["request"] = request
    return value


class StopAttempt(Exception):
    def __init__(self, status, item):
        self.status, self.item = status, item


def command(root, name, argv):
    evidence = root / "records"
    record = {"argv": list(map(str, argv)), "cwd": str(root), "started_utc": utc(), "exit_code": None}
    record_path = evidence / f"{name}-process.json"
    write_json(record_path, record)
    with (evidence / f"{name}-stdout.txt").open("wb") as out, (evidence / f"{name}-stderr.txt").open("wb") as err:
        try:
            record["exit_code"] = subprocess.run(argv, cwd=root, stdin=subprocess.DEVNULL,
                                                 stdout=out, stderr=err, check=False).returncode
        finally:
            record["ended_utc"] = utc()
            write_json(record_path, record)
    return record["exit_code"]


def verify(root):
    calculation = root / "calculation"
    run = read_json(calculation / "run.json")
    if run["pdf_sha256"] != PAPER_HASH or any(sha(calculation / "snapshot" / name) != expected
                                               for name, expected in run["snapshot_sha256"].items()):
        raise ValueError("运行快照或论文哈希不符")
    checks, science_failed = [], False
    for mode, rows, count in (("smoke", 33, 8), ("full", 801, 9)):
        output = calculation / mode
        evidence = read_json(output / "checks.json")
        with (output / "bands.csv").open(encoding="utf-8", newline="") as stream:
            row_count = sum(1 for _ in csv.reader(stream)) - 1
        if (row_count != rows or evidence["rows"] != rows or evidence["mode"] != mode
                or len(evidence["checks"]) != count):
            raise ValueError(f"{mode} 行数、模式或判据数不符")
        for check in evidence["checks"]:
            passed = check["value"] <= check["threshold"]
            if check["status"] != ("pass" if passed else "fail"):
                raise ValueError(f"判据状态及数值不一致：{check['name']}")
            science_failed |= not passed
            checks.append({**check, "name": f"{mode} · {check['name']}",
                           "evidence": f"calculation/{mode}/checks.json · {check['evidence']}"})
        if evidence["passed"] != all(check["status"] == "pass" for check in evidence["checks"]):
            raise ValueError("检查总状态与逐项状态不一致")
        if read_json(output / "process.json")["exit_code"] != (0 if evidence["passed"] else 1):
            raise ValueError("计算退出码与逐项状态不一致")
    for name in ("ring-spectrum.csv", "figure-samples.csv", "fig7c.png"):
        if not (calculation / "full" / name).stat().st_size:
            raise ValueError(f"产物为空：{name}")
    if run["exit_code"] != (1 if science_failed else 0):
        raise ValueError("启动器退出码与检查不一致")
    checks.extend([
        {"name": "本轮档案回读", "kind": "archive_integrity", "status": "pass",
         "evidence": "calculation/run.json；两组 CSV 行数、进程退出码和快照哈希"},
        {"name": "作者逐点数据", "kind": "published_values", "status": "not_assessed",
         "evidence": "case/extraction.md；PDF 页序 5，图 7(c) 和 §VI.A"},
        {"name": "本轮人工目视复核", "kind": "qualitative_figure", "status": "not_assessed",
         "evidence": "本轮用固定坐标的原图取样完成图像比对；历史目视见原案例报告"},
    ])
    return checks, science_failed


def run_receiver(root, source, numerical_python, poppler):
    stage, checks = "preflight", []
    state, science, issues = "failed", "not_assessed", []

    def mark(value):
        nonlocal stage
        stage = value
        write_json(root / "stage.json", {"stage": value, "utc": utc()})

    mark(stage)
    try:
        from jsonschema import Draft202012Validator, FormatChecker

        formal_path, upstream_path = root / "task.json", source / "task.json"
        binding = read_json(root / "binding.json")
        if sha(formal_path) != binding["task_sha256"] or sha(upstream_path) != binding["upstream_task_sha256"]:
            raise StopAttempt("failed", issue("job_conflict", "正式任务或上游载荷的字节摘要发生变化。",
                                               "binding.json", "未启动已登记案例。"))
        formal = read_json(formal_path)
        schema = read_json(SCHEMA)
        checker = FormatChecker()
        if checker.conforms("https://[", "uri"):
            raise ValueError("URI checker unavailable")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, format_checker=checker).validate(formal)
        if "memory_bytes" in formal["limits"]:
            raise StopAttempt("blocked", issue("limits_unenforceable", "当前宿主未启用内存硬上限。",
                                                "task.json", "本任务未执行。"))
        upstream = read_json(upstream_path)
        expected = {**upstream, "mode": "rerun", "case_id": CASE_ID, "job_id": formal["job_id"]}
        if (upstream["mode"] != "new_case" or formal != expected or not matches(formal)
                or formal["authorization"] != AUTH):
            raise StopAttempt("failed", issue("case_target_mismatch", "派发任务与已登记目标或原交接不一致。",
                                               "task.json", "未启动已登记案例。"))
        copied = root / "payload"
        (copied / "materials").mkdir(parents=True)
        for name in ("task.json", "materials/paper.pdf"):
            try:
                shutil.copyfile(source / name, copied / name)
            except FileNotFoundError as error:
                if name != "materials/paper.pdf" or error.filename != str(source / name):
                    raise
                raise StopAttempt("blocked", issue(
                    "source_missing", "发送前校验后原 PDF 已缺失。", "binding.json；payload/materials/paper.pdf",
                    "未启动已登记案例。", "请按原任务重新取得同一版本、同一 SHA-256 的 PDF。")) from error
        if sha(copied / "task.json") != binding["upstream_task_sha256"]:
            raise StopAttempt("failed", issue("job_conflict", "隔离副本与上游任务的字节摘要不一致。",
                                               "binding.json；payload/task.json", "未启动已登记案例。"))
        snapshot = root / "case"
        snapshot.mkdir()
        for name in ("preflight.py", "run.py", "compute.py", "config.json", "plan.md", "extraction.md", "task-card.md"):
            shutil.copyfile(CASE / name, snapshot / name)
        if any(sha(snapshot / name) != expected for name, expected in PLAN_HASHES.items()):
            raise ValueError("已登记配置或验收计划哈希变化")
        shutil.copyfile(SCHEMA, root / "schema.json")
        records = root / "records"
        records.mkdir()
        preflight = [sys.executable, "-B", "-s", "-X", "utf8", snapshot / "preflight.py",
                     source, copied, root / "schema.json"]
        if command(root, "preflight", preflight):
            raise StopAttempt("failed", issue("invalid_task", "复现侧材料、身份或目标预检失败。",
                                               "records/preflight-stderr.txt", "未进入计算。",
                                               "检查同版原 PDF、目标页、子图和哈希，再提交补充运行。"))
        shutil.copyfile(records / "preflight-stdout.txt", records / "preflight.json")
        mark("extraction")
        if command(root, "render", [poppler, "-r", "600", "-x", "1235", "-y", "1040", "-W", "460",
                                     "-H", "620", "-png", "-f", "5", "-l", "5", copied / "materials/paper.pdf",
                                     records / "fig7c"]):
            raise StopAttempt("failed", issue("execution_failed", "原图裁片生成失败。",
                                               "records/render-stderr.txt", "缺少图像参考。"))
        mark("computation")
        status = command(root, "calculation", [numerical_python, "-I", "-B", "-X", "utf8", snapshot / "run.py",
                                               "--attempt", root, "--out", root / "calculation"])
        if status and not (root / "calculation/full/checks.json").exists():
            evidence = root / "calculation/smoke/checks.json"
            if evidence.exists() and read_json(evidence)["passed"] is False:
                science = "fail"
                checks = [{**check, "evidence": "calculation/smoke/checks.json · " + check["evidence"]}
                          for check in read_json(evidence)["checks"]]
                raise StopAttempt("failed", issue("verification_failed", "smoke 科学判据未达标。",
                                                   "calculation/smoke/checks.json", "按案例入口停止 full。"))
            raise StopAttempt("failed", issue("execution_failed", "案例进程退出非零且缺少完整检查。",
                                               "records/calculation-stderr.txt；calculation/", "全量结论待评估。"))
        mark("verification")
        checks, science_failed = verify(root)
        if science_failed:
            science = "fail"
            raise StopAttempt("failed", issue("verification_failed", "预设科学判据未达标。",
                                               "calculation/full/checks.json", "本轮复现未达标。"))
        if status:
            raise ValueError("外层计算退出码与交付回读不一致")
        science, state = "pass", "completed"
        issues.append(issue("source_data_unavailable", "作者逐点作图数据待补充。", "case/extraction.md",
                            "刊载式、独立环谱及图像取样可评估；逐点核对待评估。"))
        mark("delivery")
    except StopAttempt as error:
        state, issues = error.status, [error.item]
    except (FileNotFoundError, ModuleNotFoundError) as error:
        if stage == "verification":
            issues = [issue("incomplete_evidence", str(error), "calculation/", "回读未通过。")]
        else:
            state = "blocked"
            issues = [issue("environment_unavailable", str(error), "records/；receiver/stderr.txt",
                            "已暂停本轮尝试。", "补齐本地解释器、Poppler 或已登记材料后重投。")]
    except Exception as error:
        import traceback
        traceback.print_exc()
        issues = [issue("incomplete_evidence" if stage == "verification" else "execution_failed",
                        str(error), "receiver/stderr.txt", "本轮交付未通过。")]
    write_json(root / "assessment.json", {"run_status": state, "stage": stage, "scientific_status": science,
                                         "checks": checks, "issues": issues})
    return 0 if state == "completed" else 2 if state == "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(run_receiver(*(Path(argument) for argument in sys.argv[1:])))
