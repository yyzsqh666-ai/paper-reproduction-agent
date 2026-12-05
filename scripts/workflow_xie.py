"""Bounded local receiver for the registered Xie et al. Figure 1(b)."""

import os
from pathlib import Path
import shutil
import stat
import sys

from workflow_batra import AUTH, ROOT, SCHEMA, command, issue, sha
from workflow_process import read_json, utc, write_json


CASE = ROOT / "cases/xie2019-fig1b"
REGISTRY = CASE / "config.json"


def matches(task, config):
    pdf = task["paper"]["pdf"]
    return (task["paper"]["id"] == config["paper_id"] and task["paper"]["version"] == config["version"]
            and task["paper"]["title"] == config["title"] and pdf["sha256"] == config["sha256"]
            and pdf["path"] == "materials/paper.pdf" and pdf["source"]["reference"] == config["pdf_url"]
            and task["target"] == config["target"] and not task.get("supplements"))


def receive(root, source, numerical_python, poppler):
    from jsonschema import Draft202012Validator, FormatChecker
    from pypdf import PdfReader

    records = root / "records"
    records.mkdir()
    checks, issues = [], []
    state, science = "failed", "not_assessed"

    def mark(stage):
        write_json(root / "stage.json", {"stage": stage, "utc": utc()})
        return stage

    stage = mark("preflight")
    try:
        binding = read_json(root / "binding.json")
        formal_path, upstream_path = root / "task.json", source / "task.json"
        if sha(formal_path) != binding["task_sha256"] or sha(upstream_path) != binding["upstream_task_sha256"]:
            raise ValueError("task digests changed")
        config = read_json(REGISTRY)
        if sha(REGISTRY) != binding["registry_sha256"]:
            raise ValueError("registered plan configuration changed")
        formal, upstream = read_json(formal_path), read_json(upstream_path)
        schema = read_json(SCHEMA)
        checker = FormatChecker()
        if checker.conforms("https://[", "uri"):
            raise ValueError("URI checker unavailable")
        validator = Draft202012Validator(schema, format_checker=checker)
        validator.validate(formal)
        validator.validate(upstream)
        expected = {**upstream, "mode": "rerun", "case_id": config["case_id"], "job_id": root.parent.name}
        if (formal != expected or upstream["mode"] != "new_case" or formal["authorization"] != AUTH
                or "memory_bytes" in formal["limits"] or not matches(formal, config)):
            raise ValueError("request does not match the confirmed, registered figure")
        original = source / "materials/paper.pdf"
        for path in (original, *original.parents):
            if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(f"unexpected reparse point: {path}")
        payload = root / "payload"
        (payload / "materials").mkdir(parents=True)
        local_pdf = payload / "materials/paper.pdf"
        shutil.copyfile(original, local_pdf)
        shutil.copyfile(upstream_path, payload / "task.json")
        if sha(local_pdf) != config["sha256"] or sha(payload / "task.json") != binding["upstream_task_sha256"]:
            raise ValueError("isolated payload does not match the agreed digests")
        reader = PdfReader(local_pdf, strict=True)
        page = reader.pages[1].extract_text()
        if len(reader.pages) != 5 or "10.1038/s41534-019-0159-6" not in reader.pages[0].extract_text() or "Fig. 1 a" not in page:
            raise ValueError("publisher identity or target figure missing")
        write_json(records / "preflight.json", {"passed": True, "materials_sha256": sha(local_pdf),
                   "task_sha256": sha(upstream_path), "paper_id": config["paper_id"], "pdf_page": 2})
        snapshot = root / "case"
        snapshot.mkdir()
        for name in ("config.json", "plan.md", "compute.py"):
            shutil.copyfile(CASE / name, snapshot / name)
        write_json(records / "case-sha256.json", {file.name: sha(file) for file in snapshot.iterdir()})
        stage = mark("extraction")
        if command(root, "render", [poppler, "-r", "600", "-x", "560", "-y", "1090", "-W", "815", "-H", "620",
                                     "-png", "-f", "2", "-l", "2", local_pdf, records / "fig1b"]):
            raise ValueError("original figure rendering failed")
        stage = mark("computation")
        output = root / "calculation"
        for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[variable] = "1"
        exit_code = command(root, "calculation", [numerical_python, "-I", "-B", "-X", "utf8", snapshot / "compute.py",
                                                  output, snapshot / "config.json", records / "fig1b-2.png"])
        stage = mark("verification")
        result = read_json(output / "checks.json")
        checks = result["checks"]
        if not checks or any(check["status"] != ("pass" if check["value"] <= check["threshold"] else "fail")
                             for check in checks):
            raise ValueError("invalid verification record")
        passed = all(check["status"] == "pass" for check in checks)
        if result["passed"] != passed or exit_code != (0 if passed else 1):
            raise ValueError("computation exit status disagrees with verification")
        if passed:
            state, science = "completed", "pass"
        else:
            science = "fail"
            issues.append(issue("verification_failed", "预设科学判据未全部通过。", "calculation/checks.json",
                                "保留正文参数计算、原图逐点比较和差异诊断。"))
        stage = mark("delivery")
    except FileNotFoundError as error:
        original = source / "materials/paper.pdf"
        if stage == "preflight" and error.filename == str(original):
            state = "blocked"
            issues.append(issue("source_missing", "原刊印版 PDF 缺失。", "binding.json", "未启动计算。",
                                "请重新取得同一刊印版、同一摘要的 PDF。"))
        else:
            issues.append(issue("incomplete_evidence", str(error), "records/", "复现未形成完整证据。"))
    except Exception as error:
        import traceback
        traceback.print_exc()
        issues.append(issue("execution_failed", str(error), "records/；receiver/stderr.txt", "复现未形成完整证据。"))
    write_json(root / "assessment.json", {"run_status": state, "stage": stage, "scientific_status": science,
                                         "checks": checks, "issues": issues})
    return {"completed": 0, "blocked": 2, "failed": 1}[state]


if __name__ == "__main__":
    raise SystemExit(receive(*(Path(argument) for argument in sys.argv[1:])))
