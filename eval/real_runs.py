import json
import sys
import time
from pathlib import Path

from workbench.service import build_service

PAUSE_SECONDS = 4


def main(path: str = "eval/requests.json", output: str = "eval/runs.csv") -> None:
    service = build_service()
    for item in json.loads(Path(path).read_text(encoding="utf-8")):
        run = service.run_team(item["question"], item["answer"])
        state = run.result.state
        print(
            f"{item['id']}: {state.get('rubric_total', '-')}/12 ({state.get('level', '-')}), "
            f"calls {sum(run.result.llm_calls.values())}, tokens {run.result.tokens}, "
            f"{run.result.seconds} s, sources {len(run.sources)}, stop {state.get('stop_reason', 'rejected')}"
        )
        time.sleep(PAUSE_SECONDS)
    Path(output).write_text(service.history_csv(), encoding="utf-8")
    print(f"saved: {output}")


if __name__ == "__main__":
    main(*sys.argv[1:])
