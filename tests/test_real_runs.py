import json

from eval import real_runs
from tests.fixtures import ANSWER, QUESTION


def test_batch_runs_every_request_and_exports_csv(service, tmp_path, monkeypatch):
    requests = tmp_path / "requests.json"
    requests.write_text(
        json.dumps([{"id": "T1", "question": QUESTION, "answer": ANSWER},
                    {"id": "T2", "question": QUESTION, "answer": ANSWER}], ensure_ascii=False),
        encoding="utf-8")
    monkeypatch.setattr(real_runs, "build_service", lambda: service)
    monkeypatch.setattr(real_runs, "PAUSE_SECONDS", 0)
    output = tmp_path / "runs.csv"
    real_runs.main(str(requests), str(output))
    lines = output.read_text(encoding="utf-8").splitlines()
    assert service.history.summary()["runs"] == 2
    assert lines[0].startswith("id,kind,created") and sum(",team," in line for line in lines) == 2
