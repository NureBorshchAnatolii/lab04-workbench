import re

from google.adk import Context, Event
from google.adk.events import RequestInput

from .schemas import HumanDecision

MAX_DRAFTS = 3
MIN_QUESTION_CHARS = 10
MAX_QUESTION_CHARS = 500
MIN_ANSWER_CHARS = 40
MAX_ANSWER_CHARS = 3000
MAX_SCORE = 12
CONFIRM_ID = "confirm_publish"

TECHNICAL = ("accuracy", "depth", "examples")
COMMUNICATION = ("structure", "clarity", "relevance")
CRITERIA = TECHNICAL + COMMUNICATION
CRITERION_LABELS = {
    "accuracy": "Точність",
    "depth": "Глибина",
    "examples": "Приклади",
    "structure": "Структура",
    "clarity": "Ясність",
    "relevance": "Відповідність питанню",
}

REQUEST = re.compile(r"Питання\s*:\s*(?P<question>.+?)\s*Відповідь\s*:\s*(?P<answer>.+)", re.IGNORECASE | re.DOTALL)


def as_text(node_input) -> str:
    if hasattr(node_input, "parts"):
        return "".join(p.text or "" for p in node_input.parts or [])
    return str(node_input or "")


def parse_request(text: str) -> tuple[str, str, str | None]:
    match = REQUEST.search(text.strip())
    if not match:
        return "", "", "Запит має містити рядки «Питання:» і «Відповідь:»."
    question, answer = match["question"].strip(), match["answer"].strip()
    if not MIN_QUESTION_CHARS <= len(question) <= MAX_QUESTION_CHARS:
        return "", "", f"Питання має містити від {MIN_QUESTION_CHARS} до {MAX_QUESTION_CHARS} символів."
    if len(answer) < MIN_ANSWER_CHARS:
        return "", "", f"Відповідь закоротка: потрібно щонайменше {MIN_ANSWER_CHARS} символів."
    if len(answer) > MAX_ANSWER_CHARS:
        return "", "", f"Відповідь довша за {MAX_ANSWER_CHARS} символів; скоротіть її."
    return question, answer, None


def intake(ctx: Context, node_input) -> Event:
    ctx.state["drafts"] = 0
    ctx.state["feedback"] = ""
    ctx.state["format_issues"] = []
    ctx.state["unverified_evidence"] = []
    question, answer, error = parse_request(as_text(node_input))
    if error:
        return Event(route="reject", output=error)
    ctx.state["question"] = question
    ctx.state["answer"] = answer
    return Event(route="ok", output="Оціни відповідь кандидата за інструкцією.")


def reject(ctx: Context, node_input) -> Event:
    return Event(message=f"Запит відхилено: {node_input}", output=None)


def normalize(text: str) -> str:
    text = re.sub(r"[\"'«»“”„‘’`…]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def evidence_ok(evidence: str, answer: str) -> bool:
    parts = [normalize(p) for p in re.split(r"…|\.\.\.", evidence)]
    parts = [p for p in parts if p]
    text = normalize(answer)
    return bool(parts) and all(p in text for p in parts)


def level_for(total: int) -> str:
    if total >= 10:
        return "сильна"
    if total >= 6:
        return "достатня"
    return "слабка"


def compute_scores(technical: dict, communication: dict, answer: str) -> dict:
    rows, unverified, total = {}, [], 0
    for name in CRITERIA:
        source = technical if name in TECHNICAL else communication
        item = source.get(name) or {}
        score = int(item.get("score", 0))
        evidence = item.get("evidence", "") or ""
        verified = evidence_ok(evidence, answer)
        if evidence and not verified:
            unverified.append(name)
        capped = score == 2 and not verified
        if capped:
            score = 1
        rows[name] = {
            "score": score,
            "evidence": evidence if verified else "",
            "comment": item.get("comment", ""),
            "capped": capped,
        }
        total += score
    return {"rows": rows, "total": total, "level": level_for(total), "unverified": unverified}


def score_update(technical: dict, communication: dict, answer: str) -> dict:
    result = compute_scores(technical, communication, answer)
    weak = [n for n, r in result["rows"].items() if r["score"] < 2]
    table = "; ".join(f"{n} {r['score']}/2" for n, r in result["rows"].items())
    return {
        "scores": result["rows"],
        "rubric_total": result["total"],
        "level": result["level"],
        "unverified_evidence": result["unverified"],
        "weak_criteria": ", ".join(weak) if weak else "none",
        "score_table": f"{table}; total {result['total']}/{MAX_SCORE} ({result['level']})",
    }


def score_check(ctx: Context, node_input) -> Event:
    update = score_update(
        ctx.state.get("tech_review") or {},
        ctx.state.get("comm_review") or {},
        ctx.state.get("answer", ""),
    )
    for key, value in update.items():
        ctx.state[key] = value
    return Event(output=update["score_table"])


def feedback_issues(feedback: dict, weak: list[str]) -> list[str]:
    issues = []
    strengths = feedback.get("strengths") or []
    improvements = feedback.get("improvements") or []
    outline = feedback.get("model_answer_outline") or []
    if not str(feedback.get("summary", "")).strip():
        issues.append("Порожній summary.")
    if not 2 <= len(strengths) <= 4:
        issues.append(f"Потрібно 2-4 сильні сторони, отримано {len(strengths)}.")
    if weak and not 1 <= len(improvements) <= 4:
        issues.append(f"Потрібно 1-4 поради, отримано {len(improvements)}.")
    for i, item in enumerate(improvements, 1):
        if item.get("criterion") not in weak:
            issues.append(f"Порада {i} стосується критерію {item.get('criterion')}, який уже має 2 з 2.")
        if not str(item.get("advice", "")).strip():
            issues.append(f"Порада {i} порожня.")
    if not 3 <= len(outline) <= 6:
        issues.append(f"Потрібно 3-6 пунктів зразкової відповіді, отримано {len(outline)}.")
    return issues


def format_check(ctx: Context, node_input) -> Event:
    ctx.state["drafts"] = ctx.state.get("drafts", 0) + 1
    weak = [n for n, r in (ctx.state.get("scores") or {}).items() if r["score"] < 2]
    issues = feedback_issues(ctx.state.get("draft") or node_input or {}, weak)
    if issues and ctx.state["drafts"] < MAX_DRAFTS:
        ctx.state["feedback"] = "Fix the format: " + " ".join(issues)
        return Event(route="fix", output=issues)
    ctx.state["format_issues"] = issues
    return Event(route="ok", output=node_input)


def gate(ctx: Context, node_input) -> Event:
    verdict = node_input or {}
    if verdict.get("decision") == "APPROVE":
        ctx.state["stop_reason"] = "approved"
        return Event(route="publish", output=verdict)
    if ctx.state.get("drafts", 0) >= MAX_DRAFTS:
        ctx.state["stop_reason"] = "max_drafts"
        return Event(route="publish", output=verdict)
    ctx.state["feedback"] = "; ".join(verdict.get("comments", []))
    return Event(route="revise", output=verdict)


def risk_reasons(state: dict) -> list[str]:
    reasons = []
    if state.get("level") == "слабка":
        reasons.append("рівень «слабка»")
    if (state.get("tech_review") or {}).get("factual_errors"):
        reasons.append("знайдено фактичні помилки")
    if state.get("unverified_evidence"):
        reasons.append("цитати, яких немає у відповіді кандидата")
    if state.get("stop_reason") == "max_drafts":
        reasons.append("критик не схвалив відгук за максимальну кількість чернеток")
    return reasons


def confirm(ctx: Context, node_input):
    reasons = risk_reasons(ctx.state.to_dict())
    if not reasons:
        ctx.state["human_review"] = {"required": False, "reasons": [], "decision": "not_required", "comment": ""}
        return Event(route="publish", output=node_input)
    answer = ctx.resume_inputs.get(CONFIRM_ID)
    if answer is None:
        return RequestInput(
            interrupt_id=CONFIRM_ID,
            message="Ризиковий результат: " + "; ".join(reasons) + ". Підтвердьте публікацію відгуку.",
            payload={
                "reasons": reasons,
                "rubric_total": ctx.state.get("rubric_total"),
                "level": ctx.state.get("level"),
            },
            response_schema=HumanDecision,
        )
    decision = HumanDecision.model_validate(answer)
    ctx.state["human_review"] = {
        "required": True,
        "reasons": reasons,
        "decision": decision.decision,
        "comment": decision.comment,
    }
    return Event(route="publish" if decision.decision == "approve" else "withdraw", output=node_input)


def withdraw(ctx: Context, node_input) -> Event:
    comment = (ctx.state.get("human_review") or {}).get("comment", "")
    message = "Відгук не опубліковано: рецензент відхилив результат." + (f" Коментар: {comment}" if comment else "")
    ctx.state["stop_reason"] = "rejected_by_human"
    ctx.state["report"] = message
    return Event(message=message, output=message)


def human_lines(state: dict) -> list[str]:
    review = state.get("human_review") or {}
    if not review.get("required"):
        return []
    lines = [
        "## Підтвердження людини",
        f"Причини перевірки: {'; '.join(review['reasons'])}.",
        f"Рішення рецензента: {review['decision']}.",
    ]
    if review.get("comment"):
        lines.append(f"Коментар рецензента: {review['comment']}")
    return [*lines, ""]


def label(criterion: str) -> str:
    return CRITERION_LABELS.get(criterion, criterion)


def drafts_text(count: int) -> str:
    noun = "чернетки" if count % 10 == 1 and count % 100 != 11 else "чернеток"
    return f"{count} {noun}"


def render_report(state: dict) -> str:
    scores = state.get("scores") or {}
    feedback = state.get("draft") or {}
    tech = state.get("tech_review") or {}
    verdict = state.get("verdict") or {}
    lines = [
        "# Оцінка відповіді на співбесіді",
        "",
        f"**Питання:** {state.get('question', '')}",
        "",
        f"## Оцінка за рубрикою: {state.get('rubric_total', '?')}/{MAX_SCORE} ({state.get('level', '?')})",
        "",
        "| Критерій | Бал | Цитата з відповіді | Коментар |",
        "|---|---|---|---|",
        *[
            f"| {label(n)} | {r['score']}/2{' (знижено: немає підтвердженої цитати)' if r.get('capped') else ''} | {r['evidence'] or '—'} | {r['comment']} |"
            for n, r in scores.items()
        ],
        "",
    ]
    if tech.get("factual_errors"):
        lines += ["## Фактичні помилки", *[f"- {e}" for e in tech["factual_errors"]], ""]
    lines += [
        "## Підсумок",
        feedback.get("summary", ""),
        "",
        "## Сильні сторони",
        *[f"- {s}" for s in feedback.get("strengths", [])],
        "",
        "## Що покращити",
        *[f"- **{label(i['criterion'])}**: {i['advice']}" for i in feedback.get("improvements", [])],
        "",
        "## Каркас зразкової відповіді",
        *[f"- {p}" for p in feedback.get("model_answer_outline", [])],
        "",
        *human_lines(state),
        "## Рішення",
        f"{verdict.get('decision', '?')} після {drafts_text(state.get('drafts', 0))} "
        f"(причина зупинки: {state.get('stop_reason', '?')}).",
    ]
    if verdict.get("decision") != "APPROVE" and verdict.get("comments"):
        lines += ["", "Невиконані зауваження:", *[f"- {c}" for c in verdict["comments"]]]
    if state.get("format_issues"):
        lines += ["", "Порушення формату:", *[f"- {i}" for i in state["format_issues"]]]
    if state.get("unverified_evidence"):
        lines += ["", "Цитати, яких немає у відповіді кандидата: " + ", ".join(state["unverified_evidence"]) + "."]
    return "\n".join(lines)


def publish(ctx: Context, node_input) -> Event:
    report = render_report(ctx.state.to_dict())
    ctx.state["report"] = report
    return Event(message=report, output=report)
