"""Validate the original v1 handoff and its isolated local copy."""

import hashlib
import json
import math
from os.path import isreserved
from pathlib import Path
import re
import stat
import sys
from unicodedata import normalize
from importlib.metadata import version

from jsonschema import Draft202012Validator, FormatChecker
from pypdf import PdfReader


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


def reject_constant(token):
    raise ValueError(f"Invalid JSON constant: {token}")


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite JSON number: {token}")
    return value


def load(path):
    return json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=unique_keys,
                      parse_constant=reject_constant, parse_float=finite_float)


def contained_file(root, relative):
    candidate = root
    for part in relative.split("/"):
        if (part in ("", ".", "..") or part.endswith((".", " "))
                or isreserved(part) or re.search(r'[<>:"\\|?*\x00-\x1f]', part)):
            raise ValueError(f"Unsafe path component: {part!r}")
        candidate = candidate / part
        if candidate.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Reparse point rejected: {candidate}")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_file() or not resolved.is_relative_to(root):
        raise ValueError(f"Material is outside the payload or not a file: {resolved}")
    return resolved


def main(source, local, schema_path):
    if any(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
           for root in (source, local) for path in (root, *root.parents)):
        raise ValueError("Payload or its ancestor is a reparse point")
    source, local = source.resolve(strict=True), local.resolve(strict=True)
    task_path = contained_file(source, "task.json")
    task = load(task_path)
    schema = load(schema_path)
    Draft202012Validator.check_schema(schema)
    checker = FormatChecker()
    if "uri" not in checker.checkers or checker.conforms("https://[", "uri"):
        raise RuntimeError("URI format checker is unavailable or inactive")
    Draft202012Validator(schema, format_checker=checker).validate(task)
    if sha(task_path) != sha(contained_file(local, "task.json")):
        raise ValueError("Copied task differs from the original")
    materials = []
    for material in [task["paper"]["pdf"], *task.get("supplements", [])]:
        source_file = contained_file(source, material["path"])
        local_file = contained_file(local, material["path"])
        digest = sha(source_file)
        if digest != material["sha256"] or digest != sha(local_file):
            raise ValueError(f"Material hash mismatch: {source_file}")
        materials.append({"path": material["path"], "bytes": source_file.stat().st_size,
                          "sha256": digest, "source": material["source"]})
    pdf = contained_file(local, materials[0]["path"])
    with pdf.open("rb") as stream:
        if not stream.read(8).startswith(b"%PDF-"):
            raise ValueError("Wrong PDF signature")
    reader = PdfReader(pdf, strict=True)
    paper = task["paper"]
    target = task["target"]
    page_number = target["pdf_page"]
    if reader.is_encrypted or not 1 <= page_number <= len(reader.pages):
        raise ValueError("Encrypted PDF or target page outside file")
    first = " ".join(normalize("NFKC", reader.pages[0].extract_text()).split())
    page = reader.pages[page_number - 1].extract_text()
    text = " ".join(page.split())
    if any(value not in first for value in (paper["id"] + paper["version"], paper["title"],
                                             "Navketan Batra and Goutam Sheet")):
        raise ValueError("First-page paper identity mismatch")
    if (task["mode"] != "new_case" or target["kind"] != "figure" or "7(c)" not in target["scope"]
            or f"FIG. {target['label']}:" not in text or "(c) w = v" not in text
            or page.splitlines()[0].strip() != target["printed_page"]):
        raise ValueError("Target or printed page mismatch")
    print(json.dumps({
        "passed": True, "job_id": task["job_id"], "task_sha256": sha(task_path),
        "schema_sha256": sha(schema_path), "uri_checker_active": True,
        "source_payload": str(source), "local_payload": str(local), "materials": materials,
        "pdf_pages": len(reader.pages), "pdf_target_page": page_number,
        "printed_target_page": target["printed_page"], "target_found": "Fig. 7(c), w = v",
        "authorization": task["authorization"], "limits": task["limits"],
        "python": sys.version, "executable": sys.executable,
        "packages": {name: version(name) for name in ("jsonschema", "pypdf", "rfc3987-syntax")},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*(Path(argument) for argument in sys.argv[1:]))
