import re
from datetime import date
from pathlib import Path

INBOX = "Inbox"
MAX_TITLE_CHARS = 80


def to_report_file(report: str, answer: str, run_id: str, answer_seconds: float | None = None) -> str:
    lines = [report.rstrip(), "", "## Відповідь кандидата", ""]
    lines += [f"> {line}" if line.strip() else ">" for line in answer.splitlines()]
    lines.append("")
    if answer_seconds is not None:
        lines += ["## Час відповіді", f"{answer_seconds:.0f} с", ""]
    lines.append(f"Запуск робочого місця: {run_id}")
    return "\n".join(lines) + "\n"


def slugify(title: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", title, flags=re.UNICODE).strip()
    return re.sub(r"\s+", " ", cleaned)[:MAX_TITLE_CHARS] or "interview-report"


def note_title(question: str) -> str:
    return slugify(f"Звіт {question}")


def to_vault_note(report_file: str, run_id: str, reviewer: str, level: str = "", total: int | None = None) -> str:
    approver = reviewer.replace('"', "'")
    header = [
        "---",
        "tags: [interview-report, generated, approved]",
        f'source: "workbench run {run_id}"',
        f'approved_by: "{approver}"',
    ]
    if total is not None:
        header.append(f"rubric_total: {total}")
    if level:
        header.append(f'level: "{level}"')
    header += [f"updated: {date.today().isoformat()}", "---", ""]
    return "\n".join(header) + report_file


def save_to_vault(vault: Path, note_text: str, title: str, folder: str = INBOX) -> Path:
    target_dir = (vault / folder).resolve()
    if not target_dir.is_relative_to(vault.resolve()):
        raise ValueError("folder outside the vault")
    target_dir.mkdir(parents=True, exist_ok=True)
    base = slugify(title)
    path, n = target_dir / f"{base}.md", 2
    while path.exists():
        path, n = target_dir / f"{base} ({n}).md", n + 1
    path.write_text(note_text, encoding="utf-8")
    return path
