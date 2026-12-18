"""
Dev daemon is sandboxed, expires and never updates context
"""
import os
import signal
import time

LIFETIME_S = 8


def run(env) -> None:
    env.configure(daemon_lifetime_s=LIFETIME_S, ctx_check_interval_s=1,
                  daemon_interval_s=1)
    window, sid = env.start()
    env.add_turn(window, env.source_files("busy.py"), "Leave work pending.")
    result = env.owrap("restart", "daemon")
    env.require("daemon restarts", result.returncode == 0, result.out)
    pid_file = env.state / "runtime" / "daemon.pid"
    pid = int(pid_file.read_text())
    started = time.time()
    env.require("daemon is running", alive(pid))
    env.check(
        "daemon runs in its own mount namespace",
        os.readlink(f"/proc/{pid}/ns/mnt") != os.readlink("/proc/self/ns/mnt"),
    )

    # No owrap command runs here, since any command would start a new daemon
    while alive(pid) and time.time() - started < LIFETIME_S + 15:
        time.sleep(0.5)
    env.check(f"daemon exits within about {LIFETIME_S}s", not alive(pid))
    env.check("pid file is removed", not pid_file.exists())
    log = (env.state / "runtime" / "runtime.log").read_text()
    env.check("expiry is logged", "daemon.expired" in log, log)
    jobs = list((env.state / "sessions" / sid / "ctx").glob("jobs/*"))
    env.check("no automatic context update was queued", not jobs, jobs)

    env.owrap("start", "daemon")
    pid = int(pid_file.read_text())
    env.owrap("stop", "daemon")
    env.check("daemon stops on request", not alive(pid))

    # A signal is logged with its name and the exit gives the same reason
    env.owrap("start", "daemon")
    pid = int(pid_file.read_text())
    time.sleep(2.5)
    os.kill(pid, signal.SIGHUP)
    wait_gone(pid)
    log = (env.state / "runtime" / "runtime.log").read_text()
    env.check("a signal is logged", '"daemon.signal"' in log and "SIGHUP" in log, log)
    env.check("the exit names the signal", "signal SIGHUP" in log, log)

    # A kill is logged by the next daemon, with when it last ticked
    env.owrap("start", "daemon")
    pid = int(pid_file.read_text())
    time.sleep(2.5)
    os.kill(pid, signal.SIGKILL)
    wait_gone(pid)
    env.owrap("start", "daemon")
    log = (env.state / "runtime" / "runtime.log").read_text()
    died = [line for line in log.splitlines() if '"daemon.died"' in line]
    env.check("a killed daemon is logged as died", bool(died), log[-600:])
    env.check(
        "death says when it last ticked",
        bool(died) and '"tick": true' in died[-1] and "gone_for_s" in died[-1],
        died[-1] if died else "",
    )
    env.owrap("stop", "daemon")


def alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as handle:
            return handle.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def wait_gone(pid: int) -> None:
    deadline = time.time() + 10
    while alive(pid) and time.time() < deadline:
        time.sleep(0.2)
