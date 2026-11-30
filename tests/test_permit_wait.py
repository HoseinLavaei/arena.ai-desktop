"""A permission request nobody answered is never recorded as the user saying no."""
import arena.web.app as web


def _drain(gen):
    events = []
    try:
        while True:
            events.append(next(gen))
    except StopIteration as done:
        return events, done.value


def test_unanswered_request_reports_expired_not_declined(monkeypatch):
    monkeypatch.setattr(web, "_PERMIT_WAIT_SECONDS", 0)
    web.BROKER.reset_always()
    events, answer = _drain(web._permit("default", "run_cmd", {"summary": "Run: x", "command": "node -v"}))
    assert answer == "deny"
    assert '"decision": "expired"' in events[-1]
    assert not web.BROKER.pending()


def test_bypass_runs_chained_commands_without_asking():
    events, answer = _drain(web._permit("bypassPermissions", "run_cmd",
                                        {"summary": "Run", "command": "node --version && dir /b", "inside": True}))
    assert answer == "allow" and not events
