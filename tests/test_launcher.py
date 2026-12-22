from pathlib import Path

from lab04_workbench import ROOT, command


def test_command_points_to_existing_streamlit_script():
    cmd = command(["--server.port", "8600"])
    script = Path(cmd[4])
    assert cmd[1:4] == ["-m", "streamlit", "run"]
    assert script.name == "streamlit_app.py"
    assert script.is_file()
    assert cmd[-2:] == ["--server.port", "8600"]


def test_root_contains_project_layout():
    for name in ("app", "kb", "workbench", "eval", "tests"):
        assert (ROOT / name).is_dir()
