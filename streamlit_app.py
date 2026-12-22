import time

import pandas as pd
import streamlit as st

from workbench.service import WorkbenchService, build_service

MAX_TEAM_RUNS = 10
ANSWER_LIMIT_SECONDS = 180
NODE_LABELS = {
    "intake": "Перевірка запиту",
    "retrieve_context": "Пошук нотаток у базі знань",
    "technical_evaluator": "Технічний оцінювач",
    "communication_evaluator": "Оцінювач комунікації",
    "reviews": "Збирання оцінок",
    "score_check": "Підрахунок балів і перевірка цитат",
    "feedback_writer": "Автор відгуку",
    "format_check": "Перевірка формату",
    "feedback_critic": "Критик",
    "gate": "Рішення",
    "publish": "Формування звіту",
    "reject": "Запит відхилено",
}

st.set_page_config(page_title="Робоче місце кандидата", page_icon="🎯", layout="wide")


@st.cache_resource
def cached_service() -> WorkbenchService:
    return build_service()


def get_service() -> WorkbenchService | None:
    if "service" in st.session_state:
        return st.session_state["service"]
    try:
        return cached_service()
    except Exception as exc:
        st.error(f"Не вдалося запустити сервіс: {exc}")
        st.info("Перевірте .env (GEMINI_API_KEY, OBSIDIAN_VAULT, CHROMA_PATH) "
                "і виконайте індексацію: uv run python -m kb.indexer")
        return None


def timer_running() -> bool:
    return st.session_state.get("timer_started") is not None


def timer_seconds() -> float | None:
    if timer_running():
        return time.time() - st.session_state["timer_started"]
    return st.session_state.get("timer_result")


def stop_timer() -> float | None:
    if timer_running():
        st.session_state["timer_result"] = time.time() - st.session_state["timer_started"]
        st.session_state["timer_started"] = None
    return st.session_state.get("timer_result")


service = get_service()
if service is None:
    st.stop()

state = st.session_state
state.setdefault("messages", [])
state.setdefault("team_runs", 0)
state.setdefault("saved", {})

tab_ask, tab_team, tab_history = st.tabs(["Питання до бази знань", "Команда агентів", "Історія і метрики"])

with tab_ask:
    for message in state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Запитайте про рубрику, каркаси відповідей або типи питань")
    if question:
        state.messages.append({"role": "user", "content": question})
        with st.status("Агент шукає в базі знань…", expanded=False) as status:
            def log(event: dict) -> None:
                if event["author"] != "user" and event["text"]:
                    status.write(f"{event['author']}: {event['text'][:80]}")

            answer = service.ask(question, on_event=log)
            status.update(label="Відповідь готова", state="complete")
        sources = "\n".join(f"- [{s['label']}]({s['url']})" for s in answer.sources)
        content = answer.linked_text + (f"\n\n**Фрагменти, знайдені агентом:**\n{sources}" if sources else "")
        if answer.invalid_citations:
            content += "\n\n:warning: Посилання без підтвердження: " + ", ".join(answer.invalid_citations)
        state.messages.append({"role": "assistant", "content": content})
        st.rerun()

with tab_team:
    st.subheader("Таймер відповіді")
    start_col, stop_col, view_col = st.columns([1, 1, 2])
    if start_col.button("Почати відповідь", disabled=timer_running()):
        state["timer_started"] = time.time()
        state["timer_result"] = None
        st.rerun()
    if stop_col.button("Зупинити таймер", disabled=not timer_running()):
        stop_timer()
        st.rerun()

    @st.fragment(run_every=1 if timer_running() else None)
    def timer_view() -> None:
        seconds = timer_seconds()
        st.metric("Час відповіді, с", "—" if seconds is None else f"{seconds:.0f}")
        if seconds is not None and seconds > ANSWER_LIMIT_SECONDS:
            st.warning(f"Відповідь довша за {ANSWER_LIMIT_SECONDS} с: на співбесіді її можуть перервати.")

    with view_col:
        timer_view()

    with st.form("team_form"):
        interview_question = st.text_input("Питання співбесіди", placeholder="Що таке REST API?")
        candidate_answer = st.text_area("Ваша відповідь", height=160)
        submitted = st.form_submit_button("Оцінити відповідь", disabled=state.team_runs >= MAX_TEAM_RUNS)

    if submitted and interview_question.strip() and candidate_answer.strip():
        seconds = stop_timer()
        state.team_runs += 1
        with st.status("Команда працює…", expanded=True) as status:
            def show(event: dict) -> None:
                base = event["node"].split("@")[0]
                if base in NODE_LABELS:
                    route = f" → {event['route']}" if event["route"] else ""
                    status.write(f"{NODE_LABELS[base]}{route}")

            state.last_run = service.run_team(
                interview_question.strip(), candidate_answer.strip(), on_event=show, answer_seconds=seconds)
            status.update(label="Готово", state="complete", expanded=False)
        st.rerun()

    run = state.get("last_run")
    if run and not run.ok:
        st.error(run.report)
    elif run:
        result = run.result
        cols = st.columns(5)
        cols[0].metric("Бали за рубрикою", f"{result.state.get('rubric_total')}/12")
        cols[1].metric("Рівень", result.state.get("level"))
        cols[2].metric("Чернеток", result.state.get("drafts", "—"))
        cols[3].metric("Викликів LLM", sum(result.llm_calls.values()))
        cols[4].metric("Токенів", result.tokens)
        if run.risks:
            st.warning("Потребує уважної перевірки: " + "; ".join(run.risks))
        if run.sources:
            st.markdown("**Нотатки бази знань, передані агентам:**\n" +
                        "\n".join(f"- [{s['label']}]({s['url']})" for s in run.sources))
        if run.invalid_citations:
            st.warning("Посилання без підтвердження: " + ", ".join(run.invalid_citations))
        st.markdown(run.linked_report)
        st.download_button("Завантажити звіт .md", run.file_text, file_name="interview_report.md")

        st.subheader("Перевірка людиною")
        saved_path = state.saved.get(run.run_id)
        reviewer = st.text_input("Ваше ім'я", key=f"reviewer_{run.run_id}")
        confirmed = st.checkbox("Я перевірив оцінки, цитати і поради", key=f"confirm_{run.run_id}")
        can_save = confirmed and bool(reviewer.strip()) and saved_path is None
        if st.button("Зберегти в Obsidian (Inbox)", disabled=not can_save, key=f"save_{run.run_id}"):
            state.saved[run.run_id] = service.save_report(run, reviewer)
            st.rerun()
        if saved_path is not None:
            st.success(f"Збережено: {saved_path.name}. Нотатка лежить в Inbox і потрапить в індекс "
                       "після того, як ви перенесете її з Inbox у тематичну папку і повторите індексацію.")
        rating = st.feedback("thumbs", key=f"rate_{run.run_id}")
        if rating is not None:
            service.rate(run.run_id, positive=bool(rating))

with tab_history:
    summary = service.history.summary()
    cols = st.columns(5)
    cols[0].metric("Запусків", summary["runs"] or 0)
    cols[1].metric("Сер. викликів LLM", round(summary["avg_calls"] or 0, 1))
    cols[2].metric("Сер. час, с", round(summary["avg_seconds"] or 0, 1))
    share = summary["positive_share"]
    cols[3].metric("Позитивних оцінок", "—" if share is None else f"{share:.0%}")
    cols[4].metric("Збережено в базу знань", summary["saved"] or 0)
    rows = service.history.list()
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True)
        st.download_button("Експорт CSV", service.history_csv(), file_name="runs.csv")
    else:
        st.caption("Запусків ще немає.")

with st.sidebar:
    st.header("Робоче місце кандидата")
    st.caption("Етап ЖЦ ПЗ: 4 Конструювання. Тренажер технічної співбесіди.")
    st.metric("Запусків команди в сесії", f"{state.team_runs} / {MAX_TEAM_RUNS}")
    st.caption(f"Сховище Obsidian: {service.vault_name or 'не налаштовано'}")
