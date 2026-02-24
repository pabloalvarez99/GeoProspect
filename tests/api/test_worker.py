from geoprospect.api import progress as prog


def test_push_and_get():
    prog.push("job1", "spectral", "running")
    prog.push("job1", "spectral", "complete")
    events = prog.get_events("job1")
    assert len(events) == 2
    assert events[0]["stage"] == "spectral"
    assert events[1]["status"] == "complete"
    prog.clear("job1")


def test_clear():
    prog.push("job2", "ranking", "running")
    prog.clear("job2")
    assert prog.get_events("job2") == []
