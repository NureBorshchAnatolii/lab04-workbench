import os
import tempfile
import time
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
import pandas as pd

from workbench.service import TeamRun, WorkbenchService, build_service

MAX_TEAM_RUNS = 10
ANSWER_LIMIT_SECONDS = 180


def ask_handler(service: WorkbenchService, history: list[dict], question: str):
    if not question.strip():
        return history, ""
    answer = service.ask(question)
    sources = "\n".join(f"- [{s['label']}]({s['url']})" for s in answer.sources)
    content = answer.linked_text + (f"\n\n**Фрагменти, знайдені агентом:**\n{sources}" if sources else "")
    if answer.invalid_citations:
        content += "\n\nПосилання без підтвердження: " + ", ".join(answer.invalid_citations)
    return history + [{"role": "user", "content": question}, {"role": "assistant", "content": content}], ""


def start_timer_handler():
    return time.time(), gr.Timer(active=True), gr.Button(interactive=False)


def tick_handler(started: float | None) -> str:
    return "—" if started is None else f"{time.time() - started:.0f}"


def metrics_text(run: TeamRun) -> str:
    result = run.result
    state = result.state
    return (
        f"**Бали за рубрикою:** {state.get('rubric_total')}/12 · **Рівень:** {state.get('level')} · "
        f"**Чернеток:** {state.get('drafts', '—')} · **Викликів LLM:** {sum(result.llm_calls.values())} · "
        f"**Токенів:** {result.tokens}"
    )


def team_handler(service: WorkbenchService, runs: int, started: float | None, question: str, answer: str):
    if not question.strip() or not answer.strip():
        return None, runs, "Введіть питання і відповідь.", "", "", gr.DownloadButton(visible=False), "", None, started
    if runs >= MAX_TEAM_RUNS:
        return None, runs, f"Ліміт {MAX_TEAM_RUNS} запусків за сеанс вичерпано.", "", "", gr.DownloadButton(visible=False), "", None, started
    seconds = None if started is None else time.time() - started
    run = service.run_team(question.strip(), answer.strip(), answer_seconds=seconds)
    if not run.ok:
        return None, runs + 1, run.report, "", "", gr.DownloadButton(visible=False), "", None, None
    warnings = []
    if run.risks:
        warnings.append("Потребує уважної перевірки: " + "; ".join(run.risks))
    if run.invalid_citations:
        warnings.append("Посилання без підтвердження: " + ", ".join(run.invalid_citations))
    if seconds is not None and seconds > ANSWER_LIMIT_SECONDS:
        warnings.append(f"Відповідь довша за {ANSWER_LIMIT_SECONDS} с.")
    path = Path(tempfile.mkdtemp()) / "interview_report.md"
    path.write_text(run.file_text, encoding="utf-8")
    return (run, runs + 1, metrics_text(run), "\n\n".join(warnings), run.linked_report,
            gr.DownloadButton(value=str(path), visible=True), "", None, None)


def can_save_handler(reviewer: str, confirmed: bool):
    return gr.Button(interactive=bool(confirmed and reviewer.strip()))


def save_handler(service: WorkbenchService, run: TeamRun | None, reviewer: str, confirmed: bool) -> str:
    if run is None:
        return "Спочатку оцініть відповідь."
    if not (confirmed and reviewer.strip()):
        return "Потрібні ім'я і підтвердження перевірки."
    path = service.save_report(run, reviewer)
    return f"Збережено: {path.name}. Нотатка лежить в Inbox і потрапить в індекс після перенесення й повторної індексації."


def rate_handler(service: WorkbenchService, run: TeamRun | None, rating: str | None) -> None:
    if run is not None and rating:
        service.rate(run.run_id, positive=rating == "👍")


def history_handler(service: WorkbenchService):
    summary = service.history.summary()
    share = summary["positive_share"]
    text = (
        f"**Запусків:** {summary['runs'] or 0} · **Сер. викликів LLM:** {round(summary['avg_calls'] or 0, 1)} · "
        f"**Сер. час, с:** {round(summary['avg_seconds'] or 0, 1)} · "
        f"**Позитивних оцінок:** {'—' if share is None else f'{share:.0%}'} · "
        f"**Збережено в базу знань:** {summary['saved'] or 0}"
    )
    return text, pd.DataFrame(service.history.list())


def csv_handler(service: WorkbenchService) -> str:
    path = Path(tempfile.mkdtemp()) / "runs.csv"
    path.write_text(service.history_csv(), encoding="utf-8")
    return str(path)


def build_ui(service: WorkbenchService) -> gr.Blocks:
    with gr.Blocks(title="Робоче місце кандидата") as ui:
        gr.Markdown("# Робоче місце кандидата\nЕтап ЖЦ ПЗ: 4 Конструювання. Тренажер технічної співбесіди.")
        run_state = gr.State(None)
        runs_state = gr.State(0)
        started_state = gr.State(None)
        with gr.Tab("Питання до бази знань"):
            chat = gr.Chatbot(height=420)
            question = gr.Textbox(placeholder="Запитайте про рубрику, каркаси відповідей або типи питань", show_label=False)
            question.submit(lambda h, q: ask_handler(service, h, q), [chat, question], [chat, question])
        with gr.Tab("Команда агентів"):
            with gr.Row():
                start = gr.Button("Почати відповідь")
                clock = gr.Textbox("—", label="Час відповіді, с", interactive=False)
            timer = gr.Timer(1, active=False)
            interview_question = gr.Textbox(label="Питання співбесіди", placeholder="Що таке REST API?")
            candidate_answer = gr.Textbox(label="Ваша відповідь", lines=6)
            submit = gr.Button("Оцінити відповідь", variant="primary")
            metrics = gr.Markdown()
            warnings = gr.Markdown()
            report = gr.Markdown()
            download = gr.DownloadButton("Завантажити звіт .md", visible=False)
            gr.Markdown("### Перевірка людиною")
            reviewer = gr.Textbox(label="Ваше ім'я")
            confirmed = gr.Checkbox(label="Я перевірив оцінки, цитати і поради")
            save = gr.Button("Зберегти в Obsidian (Inbox)", interactive=False)
            saved = gr.Markdown()
            rating = gr.Radio(["👍", "👎"], label="Оцінка результату")
            start.click(start_timer_handler, None, [started_state, timer, start])
            timer.tick(tick_handler, started_state, clock)
            submit.click(
                lambda runs, started, q, a: team_handler(service, runs, started, q, a),
                [runs_state, started_state, interview_question, candidate_answer],
                [run_state, runs_state, metrics, warnings, report, download, saved, rating, started_state],
            ).then(lambda: (gr.Timer(active=False), gr.Button(interactive=True)), None, [timer, start])
            reviewer.change(can_save_handler, [reviewer, confirmed], save)
            confirmed.change(can_save_handler, [reviewer, confirmed], save)
            save.click(lambda r, n, c: save_handler(service, r, n, c), [run_state, reviewer, confirmed], saved)
            rating.change(lambda r, v: rate_handler(service, r, v), [run_state, rating], None)
        with gr.Tab("Історія і метрики"):
            refresh = gr.Button("Оновити")
            summary = gr.Markdown()
            table = gr.Dataframe(interactive=False)
            export = gr.DownloadButton("Експорт CSV")
            refresh.click(lambda: history_handler(service), None, [summary, table])
            export.click(lambda: csv_handler(service), None, export)
    return ui


if __name__ == "__main__":
    build_ui(build_service()).launch(server_name="localhost")
