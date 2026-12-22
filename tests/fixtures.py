QUESTION = "Чим відрізняється процес від потоку виконання?"
ANSWER = (
    "Процес має власний адресний простір, а потоки одного процесу ділять пам’ять і мають власні стеки. "
    "Тому створення потоку дешевше, але потрібна синхронізація, інакше виникають гонки даних. "
    "У браузері кожна вкладка зазвичай є окремим процесом, щоб збій сайту не закрив усе."
)
REQUEST = f"Питання: {QUESTION}\nВідповідь: {ANSWER}"


def criterion(score, evidence="", comment="ок"):
    return {"score": score, "evidence": evidence, "comment": comment}


TECH = {
    "accuracy": criterion(2, "потоки одного процесу ділять пам’ять"),
    "depth": criterion(2, "потрібна синхронізація, інакше виникають гонки даних"),
    "examples": criterion(1, "У браузері кожна вкладка"),
    "factual_errors": [],
}
COMM = {
    "structure": criterion(2, "Тому створення потоку дешевше"),
    "clarity": criterion(2, "Процес має власний адресний простір"),
    "relevance": criterion(2, "кожна вкладка зазвичай є окремим процесом"),
}
COMM_NO_QUOTE = {**COMM, "relevance": criterion(2, "цієї фрази немає у відповіді")}

GOOD = {
    "summary": "Відповідь точна й структурована. Додайте ще один приклад.",
    "strengths": ["точне порівняння адресних просторів", "згадано гонки даних"],
    "improvements": [{"criterion": "examples", "advice": "додайте приклад із потоками у вашому проєкті"}],
    "model_answer_outline": ["адресний простір", "стек і регістри потоку", "синхронізація"],
}
BAD = {**GOOD, "strengths": ["лише одна"], "model_answer_outline": ["один пункт"]}
APPROVE = {"decision": "APPROVE", "comments": []}
REVISE = {"decision": "REVISE", "comments": ["конкретизуйте пораду"]}

MARKERS = {
    "technical": "technical interviewer",
    "communication": "communication coach",
    "writer": "feedback writer for interview candidates",
    "critic": "lead interviewer",
}


def script(**overrides):
    base = {
        MARKERS["technical"]: [TECH],
        MARKERS["communication"]: [COMM],
        MARKERS["writer"]: [GOOD],
        MARKERS["critic"]: [APPROVE],
    }
    for key, value in overrides.items():
        base[MARKERS[key]] = value
    return base
