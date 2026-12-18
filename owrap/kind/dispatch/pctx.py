from .updr import Updr
from ...ctx import manual
from ...ctx.dispatch import run_manual


class Pctx(Updr):
    """
    Updates the session's context.md, project/subproject record and
    repository records together, from the transcript since the last
    `pctx` (which also moves the `ctx` mark).
    """

    kind = "pctx"

    usage = {
        **{
            name: spec for name, spec in Updr.usage.items()
            if name not in ("start", "get")
        },
        "start": {
            "usage": "[<subproject>]",
            "args": [
                ("subproject", "subproject to update; defaults to this "
                               "session's target"),
            ],
            "examples": ["", "docs"],
            "purpose": "Queue a context, project and repository update",
            "group": "record",
        },
        "template": {
            "usage": "[subproject]",
            "args": [
                ("subproject", "report this subproject's files instead of "
                               "the session's current target"),
            ],
            "examples": ["", "docs"],
        },
        "get": {
            "usage": "[memory|transcript]",
            "args": [
                ("memory", "print every repository record linked to this "
                           "session's project"),
                ("transcript", "write transcript.txt (since the pctx mark) "
                               "next to context.md and print its path"),
            ],
            "examples": ["", "memory", "transcript"],
        },
    }


    # Public Methods

    def start(self, subproject: str = None) -> None:
        """
        Queue a background context, project and repository update.
        """
        run_manual(mode="pctx", subproject=subproject)

    def template(self, subproject: str = None) -> None:
        """
        Write transcript.txt and print the pctx instructions: the
        planner writes output.md, then runs `done`.
        """
        manual.template(subproject, "pctx")

    def get(self, what: str = None) -> None:
        """
        `transcript` writes transcript.txt; anything else is `Updr.get`.
        """
        if what == "transcript":
            manual.get_transcript("pctx")
            return
        super().get(what)
