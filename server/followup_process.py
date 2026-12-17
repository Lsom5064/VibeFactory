"""Bounded, cancellable analysis processes with owned process-group cleanup."""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
import os
import signal
import subprocess
import time


@dataclass(frozen=True)
class FollowupProcessResult:
    exit_code: Optional[int]
    timed_out: bool = False
    cancelled: bool = False


def terminate_process_group(process: subprocess.Popen) -> None:
    # Every process passed here must have been created with start_new_session.
    # Its group ID stays valid even if a launcher has exited before its children.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def run_followup_process(
    args: list[str], *, cwd: Path, env: dict[str, str], stdout_path: Path,
    stderr_path: Path, timeout_seconds: float,
    is_cancelled: Callable[[], bool] = lambda: False,
    register: Callable[[subprocess.Popen], None] = lambda process: None,
    unregister: Callable[[subprocess.Popen], None] = lambda process: None,
    on_slow: Callable[[], None] = lambda: None,
    slow_notice_seconds: float = 45,
) -> FollowupProcessResult:
    started = time.monotonic()
    deadline = started + timeout_seconds
    slow_notice_sent = False
    with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
        process = subprocess.Popen(args, cwd=cwd, env=env, stdout=stdout_file,
                                   stderr=stderr_file, start_new_session=True)
        try:
            register(process)
            while True:
                if is_cancelled():
                    return FollowupProcessResult(process.poll(), cancelled=True)
                if process.poll() is not None:
                    return FollowupProcessResult(process.returncode)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return FollowupProcessResult(process.poll(), timed_out=True)
                if not slow_notice_sent and time.monotonic() - started >= slow_notice_seconds:
                    slow_notice_sent = True
                    on_slow()
                try:
                    process.wait(timeout=min(0.2, remaining))
                except subprocess.TimeoutExpired:
                    continue
        finally:
            # Also clean up children after a launcher exits. Never let them write
            # a result after timeout/cancellation or during the next request.
            try:
                terminate_process_group(process)
            finally:
                unregister(process)
