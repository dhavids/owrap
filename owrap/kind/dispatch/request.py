from . import Dispatch
from ...ctx.dispatch import (
    _read_config, read_opencode_status, run_manual, wait_for_job,
)
from ...utils.log import rtlog
from ...utils.paths import get_model_chain


class Request(Dispatch):
    """
    Asks the background worker (opencode) to run a `ctx` or `pctx`
    update for this window.
    """

    kind = "request"

    usage = {
        "start": {
            "usage": "<ctx|pctx> [--wait]",
            "args": [
                ("ctx|pctx", "which update to hand to the worker"),
                ("wait", "block until the update finishes and report its "
                         "outcome"),
            ],
            "examples": ["ctx", "pctx --wait"],
            "purpose": "Ask the worker to run a ctx or pctx update",
            "group": "record",
        },
    }

    messages = {"start": "{message}"}


    # Public Methods

    def start(self, mode: str = None, wait: bool = False) -> None:
        """
        Queue a `ctx` or `pctx` update on the worker. Refuses when
        opencode is not configured or is known down -- do the update by
        hand (`owrap <mode> template`, then `done`) in that case.
        """
        if mode not in ("ctx", "pctx"):
            self._usage("start")
        problem = self._unavailable()
        if problem:
            rtlog.log("ctx.request", mode=mode, ok=False, reason=problem)
            self._fail(
                f"{problem}; run `owrap {mode} template`, write output.md, "
                f"then `owrap {mode} done`",
            )
        job_id = self._edit(run_manual, mode=mode)
        rtlog.log("ctx.request", mode=mode, ok=True, job=job_id)
        if not wait:
            self._ok("start", message=f"{mode} requested as job {job_id}")
            return
        job = self._edit(wait_for_job, job_id)
        ok = job.get("rc") == 0
        rtlog.log("ctx.request", mode=mode, ok=ok, job=job_id, done=True)
        if not ok:
            self._fail(f"{mode} job {job_id} {job.get('status')} (rc={job.get('rc')})")
        self._ok("start", message=f"{mode} job {job_id} finished (rc=0)")


    # Private Methods

    def _unavailable(self) -> str:
        """
        Why the worker cannot take a request, or "" when it can.
        """
        if not get_model_chain(_read_config()):
            return "opencode is not configured"
        if read_opencode_status() == "down":
            return "opencode is down"
        return ""
