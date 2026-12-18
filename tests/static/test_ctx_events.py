"""
The runtime-log events of the update pipeline, one test each.
"""
import pytest

from owrap.ctx import dispatch, manual, state
from owrap.utils import config_keys


@pytest.fixture
def logged(monkeypatch):
    events = []
    monkeypatch.setattr(
        dispatch.rtlog, "log", lambda event, **fields: events.append((event, fields)),
    )
    return events


def fields(events, name: str) -> dict:
    return next(f for event, f in events if event == name)


def test_mark_move_is_logged_and_ctx_leaves_the_pctx_mark(logged):
    window = {"transcript_cursor_ns": 5, "pctx_cursor_ns": 2}

    state.advance_marks(window, "ctx", 9, by="worker")

    assert fields(logged, "ctx.mark") == {
        "mode": "ctx", "by": "worker", "ctx": [5, 9], "pctx": [2, 2],
    }


def dispatch_setup(monkeypatch, tmp_path, window=None, texts=("short",)):
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("{}\n")
    monkeypatch.setattr(dispatch, "session_file", lambda sid: tmp_path / "missing")
    monkeypatch.setattr(dispatch.state, "read_window_state", lambda *a: window or {})
    monkeypatch.setattr(dispatch.state, "load_touched_entries", lambda *a: [])
    monkeypatch.setattr(dispatch.state, "write_window_state", lambda *a, **kw: None)
    monkeypatch.setattr(dispatch.state, "clear_touched_entries", lambda *a: None)
    monkeypatch.setattr(dispatch, "last_attach_ts_ns", lambda *a: 0)
    monkeypatch.setattr(dispatch, "latest_event_ns", lambda *a: 1000)
    monkeypatch.setattr(dispatch, "extract_excerpt_lines", lambda *a: list(texts))
    monkeypatch.setattr(dispatch, "get_model_chain", lambda *a, **kw: ["m1"])
    monkeypatch.setattr(dispatch, "read_opencode_status", lambda: "up")
    monkeypatch.setattr(dispatch, "_write_opencode_status", lambda *a, **kw: None)
    return transcript


def run_dispatch(transcript):
    return dispatch._dispatch(
        "sid", "ccsid", str(transcript), {}, do_context=True, do_protocol=False,
    )


def test_skip_for_too_small_is_logged(monkeypatch, tmp_path, logged):
    transcript = dispatch_setup(monkeypatch, tmp_path)

    run_dispatch(transcript)

    assert fields(logged, "ctx.skip")["reason"] == "too_small"


def test_truncation_and_a_good_merge_are_logged(monkeypatch, tmp_path, logged):
    long_text = "x" * (dispatch.MAX_EXCERPT_CHARS + 10)
    transcript = dispatch_setup(monkeypatch, tmp_path, texts=(long_text,))
    monkeypatch.setattr(
        dispatch, "_run_dispatch_attempt",
        lambda *a, **kw: (0, "output", {"idled_out": False, "stdout": "output"}),
    )
    monkeypatch.setattr(dispatch, "validate_output", lambda *a, **kw: True)
    monkeypatch.setattr(dispatch, "apply_record_output", lambda *a, **kw: None)

    run_dispatch(transcript)

    assert fields(logged, "ctx.truncated")["dropped"] == 10
    merged = fields(logged, "ctx.merge")
    assert merged["ok"] is True and merged["mode"] == "ctx"


def test_a_rejected_output_is_logged_as_a_failed_merge(monkeypatch, tmp_path, logged):
    transcript = dispatch_setup(
        monkeypatch, tmp_path, texts=("x" * dispatch.CTX_MIN_CHARS,),
    )
    meta = {"idled_out": True, "wrote_output": False, "stdout": "", "model": "m1"}
    monkeypatch.setattr(
        dispatch, "_run_dispatch_attempt", lambda *a, **kw: (1, None, meta),
    )

    run_dispatch(transcript)

    merged = fields(logged, "ctx.merge")
    assert merged["ok"] is False and merged["reason"]


def test_every_finished_update_is_logged(monkeypatch, logged):
    monkeypatch.setattr(dispatch, "_dispatch", lambda *a, **kw: (0, None, "m1"))
    monkeypatch.setattr(dispatch.state, "set_ctx_dispatch_result", lambda *a, **kw: None)
    monkeypatch.setattr(dispatch, "_record_auto_ctx_outcome", lambda **kw: None)

    dispatch._dispatch_tracked(
        "sid", "ccsid", "path", {}, do_context=True, do_protocol=True, is_auto=True,
    )

    update = fields(logged, "ctx.update")
    assert update["mode"] == "pctx" and update["trigger"] == "auto" and update["ok"]


def test_a_transcript_fetch_and_its_truncation_are_logged(monkeypatch, tmp_path, logged):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("{}\n")
    monkeypatch.setattr(manual, "claude_transcript_path", lambda *a: transcript)
    monkeypatch.setattr(manual, "get_workspace_path", lambda: tmp_path)
    monkeypatch.setattr(manual, "context_path", lambda sid: tmp_path / "context.md")
    monkeypatch.setattr(manual.state, "read_window_state", lambda *a: {})
    monkeypatch.setattr(manual.state, "load_touched_entries", lambda *a: [])
    monkeypatch.setattr(manual, "last_attach_ts_ns", lambda *a: 0)
    monkeypatch.setattr(manual, "latest_event_ns", lambda *a: 7)
    monkeypatch.setattr(
        manual, "extract_excerpt_lines",
        lambda *a: ["x" * (config_keys.ctx_limit() + 5)],
    )

    info = manual.write_transcript("ccsid", "claude", "sid", "pctx")

    assert info["dropped"] == 5
    assert fields(logged, "ctx.transcript")["mode"] == "pctx"
    assert fields(logged, "ctx.truncated")["dropped"] == 5


def test_hook_skip_for_a_high_risk_window_is_logged(monkeypatch, logged):
    import io
    import json
    monkeypatch.setattr(
        dispatch.sys, "stdin", io.StringIO(json.dumps({"session_id": "cc"})),
    )
    monkeypatch.setattr(dispatch, "_read_config", lambda: {})
    monkeypatch.setattr(dispatch, "owrap_sid_for_ccsid", lambda ccsid: "sid")
    monkeypatch.setattr(dispatch, "_is_high_risk_sid", lambda sid: True)

    dispatch.hook_run()

    skipped = fields(logged, "ctx.skip")
    assert skipped["reason"] == "high_risk" and skipped["trigger"] == "hook"


def test_a_refused_request_is_logged_with_its_reason(monkeypatch, logged):
    from owrap.kind.dispatch import request
    monkeypatch.setattr(request.rtlog, "log", lambda e, **f: logged.append((e, f)))
    monkeypatch.setattr(request.Request, "_unavailable", lambda self: "opencode is down")

    with pytest.raises(SystemExit):
        request.Request().start("pctx")

    refused = fields(logged, "ctx.request")
    assert refused["ok"] is False and "down" in refused["reason"]
