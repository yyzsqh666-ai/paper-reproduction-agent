"""Run a trusted command in a Windows Job Object with a bounded lifetime."""

import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
import sys
import time


def utc():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def read_json(path):
    def unique(pairs):
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError(f"Duplicate JSON key in {path.name}")
        return value

    def finite(token):
        number = float(token)
        if not math.isfinite(number):
            raise ValueError(f"Non-finite JSON number in {path.name}")
        return number

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=finite, parse_float=finite)


class Accounting(ctypes.Structure):
    _fields_ = [(name, ctypes.c_longlong) for name in (
        "user", "kernel", "period_user", "period_kernel")] + [(name, wintypes.DWORD) for name in (
        "page_faults", "processes", "active", "terminated")]


class BasicLimits(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
                ("flags", wintypes.DWORD), ("working_min", ctypes.c_size_t),
                ("working_max", ctypes.c_size_t), ("active_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD)]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [("basic", BasicLimits), ("io", ctypes.c_ulonglong * 6),
                ("process_limit", ctypes.c_size_t), ("job_limit", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


def run(argv, cwd, logs, seconds, env):
    """The gate waits for Job assignment before it can create any descendants."""
    logs.mkdir(parents=True, exist_ok=False)
    wrapper = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), *map(str, argv)]
    record = {"argv": list(map(str, argv)), "launcher_argv": wrapper, "cwd": str(cwd),
              "started_utc": utc(), "limit_seconds": seconds, "status": "running",
              "pid": None, "exit_code": None, "cpu_seconds_tree": None, "peak_job_commit_bytes": None}
    write_json(logs / "process.json", record)
    started = time.monotonic()
    process, job, api = None, None, None
    try:
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, result, arguments in (
            ("CreateJobObjectW", wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]),
            ("OpenProcess", wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
            ("AssignProcessToJobObject", wintypes.BOOL, [wintypes.HANDLE, wintypes.HANDLE]),
            ("TerminateJobObject", wintypes.BOOL, [wintypes.HANDLE, wintypes.UINT]),
            ("QueryInformationJobObject", wintypes.BOOL, [wintypes.HANDLE, ctypes.c_int,
              ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]),
            ("SetInformationJobObject", wintypes.BOOL, [wintypes.HANDLE, ctypes.c_int,
              ctypes.c_void_p, wintypes.DWORD]),
            ("CloseHandle", wintypes.BOOL, [wintypes.HANDLE]),
        ):
            method = getattr(api, name)
            method.argtypes, method.restype = arguments, result
        job = api.CreateJobObjectW(None, None)
        if not job:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not api.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        with (logs / "stdout.txt").open("wb") as stdout, (logs / "stderr.txt").open("wb") as stderr:
            process = subprocess.Popen(wrapper, cwd=cwd, env=env, stdin=subprocess.PIPE,
                                       stdout=stdout, stderr=stderr)
            handle = api.OpenProcess(0x0001 | 0x0100, False, process.pid)  # TERMINATE | SET_QUOTA
            if not handle:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not api.AssignProcessToJobObject(job, handle):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                api.CloseHandle(handle)
            remaining = seconds - (time.monotonic() - started)
            try:
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(wrapper, seconds)
                record["pid"] = process.pid
                write_json(logs / "process.json", record)
                remaining = seconds - (time.monotonic() - started)
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(wrapper, seconds)
                process.communicate(input=b"1", timeout=remaining)
                record.update(exit_code=process.returncode, status="exited")
            except subprocess.TimeoutExpired:
                record["status"] = "timed_out"
                if not api.TerminateJobObject(job, 124):
                    raise ctypes.WinError(ctypes.get_last_error())
                record["exit_code"] = process.wait(timeout=5)
    except (OSError, AttributeError, subprocess.SubprocessError) as error:
        record.update(status="host_error", error=str(error))
    finally:
        if job:
            # Also remove a descendant that outlived a normally exited launcher.
            api.TerminateJobObject(job, 124)
            stats = Accounting()
            if api.QueryInformationJobObject(job, 1, ctypes.byref(stats), ctypes.sizeof(stats), None):
                record["cpu_seconds_tree"] = (stats.user + stats.kernel) / 10_000_000
                record["process_count_tree"] = stats.processes
            limits = ExtendedLimits()
            if api.QueryInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits), None):
                record["peak_job_commit_bytes"] = limits.peak_job or None
            api.CloseHandle(job)
        if process and process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        if process:
            if process.stdin and not process.stdin.closed:
                process.stdin.close()
            record["exit_code"] = process.returncode
        record.update(ended_utc=utc(), wall_seconds=time.monotonic() - started)
        write_json(logs / "process.json", record)
    return record


if __name__ == "__main__":
    if sys.stdin.buffer.read(1) != b"1":
        sys.exit(125)
    sys.exit(subprocess.call(sys.argv[1:]))
