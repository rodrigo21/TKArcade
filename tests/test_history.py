"""Global log parsing and per-game aggregation."""

from tkarcade import history as H


def test_parse_new_and_old_lines(tmp_path):
    log = tmp_path / "launcher.log"
    log.write_text(
        "2026-09-25T10:00:00 appid=1 exit=0 dur=125 cmd=/bin/true\n"
        "2026-09-25T11:00:00 appid=1 exit=1 cmd=/bin/false\n"
        "garbage line\n"
        "2026-09-25T12:00:00 appid=2 exit=0 dur=3661 cmd=/bin/true\n"
    )
    sessions = H.parse_log(log)
    assert [(s.appid, s.exit, s.duration) for s in sessions] == [
        ("1", 0, 125),
        ("1", 1, None),
        ("2", 0, 3661),
    ]
    stats = H.summarize(sessions)
    assert stats["1"].runs == 2 and stats["1"].fails == 1
    assert stats["1"].last_exit == 1
    assert stats["1"].total_dur == 125
    assert stats["2"].total_dur == 3661
    assert stats["2"].last == "2026-09-25T12:00:00"


def test_parse_canonical_and_sanitized_ids(tmp_path):
    log = tmp_path / "launcher.log"
    log.write_text(
        "2026-09-25T10:00:00 appid=steam-77 exit=0 cmd=/bin/true\n"
        "2026-09-25T10:01:00 appid=local-doom exit=0 cmd=/bin/true\n"
        "2026-09-25T10:02:00 appid=evil exit=0 cmd=/bin/true\n"
    )
    assert [s.appid for s in H.parse_log(log)] == ["steam-77", "local-doom", "evil"]


def test_parse_missing_file(tmp_path):
    assert H.parse_log(tmp_path / "nope.log") == []
    assert H.summarize([]) == {}


def test_summarize_last_is_max_not_file_order(tmp_path):
    log = tmp_path / "launcher.log"
    log.write_text(
        "2026-09-25T12:00:00 appid=1 exit=0 dur=10 cmd=/bin/true\n"
        "2026-09-25T10:00:00 appid=1 exit=0 dur=10 cmd=/bin/true\n"
    )
    stats = H.summarize(H.parse_log(log))
    assert stats["1"].last == "2026-09-25T12:00:00"


def test_clear_appid_exact_token(tmp_path):
    from tkarcade import history as H

    log = tmp_path / "launcher.log"
    log.write_text(
        "2026-10-04T10:00:00 appid=8 exit=0 dur=60 cmd=/a\n"
        "2026-10-04T10:01:00 appid=80 exit=0 dur=60 cmd=/b\n"
        "2026-10-04T10:02:00 appid=8 exit=1 dur=5 cmd=/c\n"
        "junk line without appid\n"
    )
    assert H.clear_appid(log, "8") == 2
    rest = log.read_text()
    assert "appid=80" in rest and "junk line" in rest
    assert "appid=8 " not in rest
    assert H.clear_appid(log, "8") == 0
    assert H.clear_appid(tmp_path / "missing.log", "8") == 0
