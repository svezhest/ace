"""Runs a script under sandbox-exec: a time limit, a cap on what is read of its output, no process left behind."""
import os
import selectors
import signal
import subprocess
import time
from dataclasses import dataclass


@dataclass
class Finished:
    stdout: str
    stderr: str
    exit_code: int
    capped: bool        # stopped because stdout went over the cap
    timed_out: bool


def run(script, profile, directory, environment, seconds, stdout_bytes, stderr_bytes):
    """bash runs `script` in `directory` under the sandbox `profile`. RUNS_STDOUT names the pipe the output goes to,
    so that a program can tell whether its output is read as it is or passes through another program first."""
    read_end, write_end = os.pipe()
    pipe = os.fstat(write_end)
    environment = {**environment, "RUNS_STDOUT": f"{pipe.st_dev}:{pipe.st_ino}"}
    try:
        process = subprocess.Popen(
            ["sandbox-exec", "-f", profile, "/bin/bash", "--noprofile", "--norc", "-c", script],
            cwd=directory, stdin=subprocess.DEVNULL, stdout=write_end, stderr=subprocess.PIPE,
            start_new_session=True, env=environment)
    except BaseException:
        os.close(read_end)
        raise
    finally:
        os.close(write_end)
    process.stdout = os.fdopen(read_end, "rb", buffering=0)
    deadline = time.monotonic() + seconds
    try:
        stdout, stderr, capped, timed_out = collect(process, deadline, stdout_bytes, stderr_bytes)
        if not (capped or timed_out) and not exited(process.pid, max(0.5, deadline - time.monotonic())):
            timed_out = True
    finally:
        kill_group(process.pid)
        exit_code = process.wait()
        process.stdout.close()
        process.stderr.close()
    return Finished(stdout.decode("utf-8", "replace"), stderr.decode("utf-8", "replace"), exit_code, capped, timed_out)


def collect(process, deadline, stdout_bytes, stderr_bytes):
    """Reads stdout and stderr until both close, the deadline comes, or stdout goes over its cap."""
    selector = selectors.DefaultSelector()
    buffers = {process.stdout: bytearray(), process.stderr: bytearray()}
    caps = {process.stdout: stdout_bytes, process.stderr: stderr_bytes}
    for stream in buffers:
        selector.register(stream, selectors.EVENT_READ)
    capped = timed_out = False
    while selector.get_map() and not capped:
        left = deadline - time.monotonic()
        if left <= 0:
            timed_out = True
            break
        for key, _ in selector.select(timeout=left):
            stream = key.fileobj
            chunk = os.read(stream.fileno(), 65536)
            if not chunk:
                selector.unregister(stream)
                continue
            room = caps[stream] - len(buffers[stream])
            buffers[stream] += chunk[:max(0, room)]
            if stream is process.stdout and len(chunk) > room:
                capped = True
    selector.close()
    return bytes(buffers[process.stdout]), bytes(buffers[process.stderr]), capped, timed_out


def exited(pid, timeout):
    """Waits for the leader of the group without reaping it: its pid stays taken until the group is killed."""
    end, pause = time.monotonic() + timeout, 0.001
    while True:
        try:
            if os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None:
                return True
        except ChildProcessError:
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(pause)
        pause = min(pause * 2, 0.02)


def kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
