"""Reading the HyperFrames check report."""

from render.hyperframes_backend import QUIET, parse_check


def test_findings_name_the_scene_file_they_came_from() -> None:
    report = parse_check(
        {
            "layout": {
                "findings": [
                    {
                        "severity": "error",
                        "code": "text_overflow",
                        "message": "Text escapes its box",
                        "sourceFile": "compositions/s03.html",
                    },
                    {"severity": "info", "code": "note", "message": "fine"},
                ]
            },
            "contrast": {"findings": [{"severity": "warning", "code": "low", "message": "2.9:1"}]},
            "audio": None,
        }
    )

    assert [(f.severity, f.code, f.scene) for f in report.findings] == [
        ("error", "text_overflow", "s03"),
        ("warning", "low", None),
    ]
    assert not report.ok and len(report.errors) == 1


def test_an_empty_report_is_ok() -> None:
    assert parse_check({}).ok


def test_nothing_about_a_video_leaves_the_machine() -> None:
    assert QUIET == {
        "HYPERFRAMES_NO_TELEMETRY": "1",
        "DO_NOT_TRACK": "1",
        "HYPERFRAMES_NO_UPDATE_CHECK": "1",
    }
