import os
from collections.abc import Callable

from google.adk import Context, Workflow
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import FunctionNode, JoinNode
from google.genai import types

from .agents import build_agents
from .nodes import confirm, format_check, gate, intake, publish, reject, score_check, withdraw

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
WORKFLOW_NAME = "interview_team"
NO_KNOWLEDGE_BASE = "NOT_FOUND: no knowledge base"

KbSearch = Callable[[str], str]


def gate_edges(writer, human: bool) -> list:
    if not human:
        return [(gate, {"revise": writer, "publish": publish})]
    confirm_node = FunctionNode(func=confirm, name="confirm", rerun_on_resume=True)
    return [
        (gate, {"revise": writer, "publish": confirm_node}),
        (confirm_node, {"publish": publish, "withdraw": withdraw}),
    ]


def build_workflow(model: BaseLlm | str, kb_search: KbSearch | None = None, human: bool = False) -> Workflow:
    a = build_agents(model)
    reviews = JoinNode(name="reviews")
    parallel = (a["technical"], a["communication"])

    def retrieve_context(ctx: Context, node_input):
        question = ctx.state.get("question", "")
        ctx.state["kb_context"] = kb_search(question) if kb_search else NO_KNOWLEDGE_BASE
        return node_input

    return Workflow(
        name=WORKFLOW_NAME,
        max_concurrency=2,
        edges=[
            ("START", intake),
            (intake, {"ok": retrieve_context, "reject": reject}),
            (retrieve_context, parallel),
            *[(node, reviews) for node in parallel],
            (reviews, score_check, a["writer"], format_check),
            (format_check, {"ok": a["critic"], "fix": a["writer"]}),
            (a["critic"], gate),
            *gate_edges(a["writer"], human),
        ],
    )


def gemini() -> Gemini:
    return Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))


def build_search_tool() -> KbSearch:
    from functools import lru_cache

    from kb.tools import build_tools

    @lru_cache(maxsize=1)
    def tools():
        return build_tools(confirm=lambda preview: False)

    def search_knowledge(query: str) -> str:
        return tools().search_knowledge(query, None)

    return search_knowledge


_search = build_search_tool() if os.getenv("KB_ENABLED") == "1" else None

root_agent = build_workflow(gemini(), _search, os.getenv("HUMAN_REVIEW") == "1")

app = App(root_agent=root_agent, name="app")
