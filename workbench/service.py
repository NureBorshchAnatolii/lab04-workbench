import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

from app.nodes import risk_reasons

from .exporters import note_title, save_to_vault, to_report_file, to_vault_note
from .runner import OnEvent, RunResult, run_agent
from .storage import HistoryStore

SOURCE = re.compile(r'source="\[\[([^\]]+)\]\]" path="([^"]+)"')
CITATION = re.compile(r"\[\[([^\]]+)\]\]")


def request_text(question: str, answer: str) -> str:
    return f"Питання: {question.strip()}\nВідповідь: {answer.strip()}"


def link_citations(text: str, sources: list[dict]) -> str:
    urls = {s["label"]: s["url"] for s in sources}
    return CITATION.sub(lambda m: f"[{m.group(1)}]({urls[m.group(1)]})" if m.group(1) in urls else m.group(0), text)


def invalid_citations(text: str, labels: list[str]) -> list[str]:
    known_notes = {label.split("#")[0] for label in labels}
    cited = CITATION.findall(text)
    return sorted({c for c in cited if c not in labels and c.split("#")[0] not in known_notes})


@dataclass
class Answer:
    run_id: str
    text: str
    sources: list[dict]
    invalid_citations: list[str]
    result: RunResult

    @property
    def linked_text(self) -> str:
        return link_citations(self.text, self.sources)


@dataclass
class TeamRun:
    run_id: str
    question: str
    answer: str
    report: str
    sources: list[dict]
    invalid_citations: list[str]
    risks: list[str]
    answer_seconds: float | None
    result: RunResult

    @property
    def ok(self) -> bool:
        return bool(self.result.state.get("scores"))

    @property
    def linked_report(self) -> str:
        return link_citations(self.report, self.sources)

    @property
    def file_text(self) -> str:
        return to_report_file(self.report, self.answer, self.run_id, self.answer_seconds)


class WorkbenchService:
    def __init__(self, team_agent, kb_agent, history: HistoryStore, vault: Path | None = None, vault_name: str = ""):
        self.team_agent, self.kb_agent = team_agent, kb_agent
        self.history, self.vault, self.vault_name = history, vault, vault_name

    def obsidian_url(self, path: str) -> str:
        return f"obsidian://open?vault={quote(self.vault_name)}&file={quote(path)}"

    def sources_from(self, outputs: list[str]) -> list[dict]:
        found = {}
        for output in outputs:
            for label, path in SOURCE.findall(output):
                found[label] = path
        return [{"label": label, "path": path, "url": self.obsidian_url(path)} for label, path in found.items()]

    def ask(self, question: str, on_event: OnEvent | None = None) -> Answer:
        result = run_agent(self.kb_agent, question, on_event)
        sources = self.sources_from(result.tool_outputs)
        invalid = invalid_citations(result.final_text, [s["label"] for s in sources])
        run_id = self.history.add(
            "ask", question, result.final_text, sum(result.llm_calls.values()), result.tokens, result.seconds,
            details={"sources": [s["label"] for s in sources], "invalid": invalid})
        return Answer(run_id, result.final_text, sources, invalid, result)

    def run_team(self, question: str, answer: str, on_event: OnEvent | None = None,
                 answer_seconds: float | None = None) -> TeamRun:
        result = run_agent(self.team_agent, request_text(question, answer), on_event)
        state = result.state
        report = state.get("report") or result.final_text
        sources = self.sources_from([state.get("kb_context") or ""])
        invalid = invalid_citations(report, [s["label"] for s in sources])
        accepted = bool(state.get("scores"))
        risks = risk_reasons(state) if accepted else []
        run_id = self.history.add(
            "team", request_text(question, answer), report, sum(result.llm_calls.values()), result.tokens,
            result.seconds, state.get("stop_reason") or ("approved" if accepted else "rejected"),
            details={
                "drafts": state.get("drafts"),
                "llm_calls": result.llm_calls,
                "rubric_total": state.get("rubric_total"),
                "level": state.get("level"),
                "answer_seconds": answer_seconds,
                "sources": [s["label"] for s in sources],
                "risks": risks,
            })
        return TeamRun(run_id, question, answer, report, sources, invalid, risks, answer_seconds, result)

    def save_report(self, run: TeamRun, reviewer: str) -> Path:
        if not self.vault:
            raise RuntimeError("vault is not configured")
        if not run.ok:
            raise ValueError("a rejected request has no report to save")
        if not reviewer.strip():
            raise ValueError("reviewer name is required")
        state = run.result.state
        note = to_vault_note(run.file_text, run.run_id, reviewer.strip(), state.get("level", ""), state.get("rubric_total"))
        path = save_to_vault(self.vault, note, note_title(run.question))
        self.history.mark_saved(run.run_id, str(path))
        return path

    def rate(self, run_id: str, positive: bool) -> None:
        self.history.rate(run_id, int(positive))

    def history_csv(self) -> str:
        return self.history.export_csv()


def build_service() -> WorkbenchService:
    load_dotenv()
    from app.agent import build_workflow, gemini
    from app.kb_assistant import build_kb_assistant
    from kb.tools import build_tools

    tools = build_tools()
    team = build_workflow(gemini(), kb_search=tools.search_knowledge)
    assistant = build_kb_assistant(gemini(), tools)
    history = HistoryStore(os.getenv("WORKBENCH_DB", "workbench.db"))
    return WorkbenchService(team, assistant, history, tools.vault, os.getenv("OBSIDIAN_VAULT_NAME", tools.vault.name))
