import shutil
import tempfile
from pathlib import Path

import chromadb
import streamlit as st

from app.agent import build_workflow
from app.kb_assistant import build_kb_assistant
from kb.embedder import HashEmbedder
from kb.indexer import index_vault
from kb.store import KnowledgeStore
from kb.tools import KnowledgeTools
from tests.fixtures import ANSWER, QUESTION, script
from tests.scripted import ScriptedLlm, ToolCallingLlm
from workbench.service import WorkbenchService
from workbench.storage import HistoryStore

ROOT = Path(__file__).resolve().parents[1]
VAULT_NAME = "kb-vault"
DEMO_ANSWER = (
    "Рівень «достатня» дають від шести до дев'яти балів із дванадцяти [[Рубрика оцінювання#Рівні]]."
)


class DemoKb(ToolCallingLlm):
    async def generate_content_async(self, llm_request, stream=False):
        if not self.calls and not llm_request.contents[-1].parts[0].function_response:
            self.calls = [("search_knowledge", {"query": "рівні оцінки відповіді"})]
        async for response in super().generate_content_async(llm_request, stream):
            yield response


@st.cache_resource
def demo_service() -> WorkbenchService:
    tmp = Path(tempfile.mkdtemp())
    vault = tmp / VAULT_NAME
    shutil.copytree(ROOT / "tests" / "vault", vault)
    store = KnowledgeStore(HashEmbedder(), "demo_kb", client=chromadb.PersistentClient(path=str(tmp / "chroma")))
    index_vault(vault, store)
    tools = KnowledgeTools(store, vault, top_k=3, max_distance=0.9)
    team = ScriptedLlm(model="demo", script=script())
    assistant = DemoKb(model="demo", answer=DEMO_ANSWER)
    return WorkbenchService(
        build_workflow(team, kb_search=tools.search_knowledge),
        build_kb_assistant(assistant, tools),
        HistoryStore(tmp / "history.db"),
        vault,
        VAULT_NAME,
    )


st.session_state.setdefault("service", demo_service())

with st.sidebar:
    st.warning("Демонстраційний режим: замість Gemini працюють підмінні моделі, оцінка заздалегідь задана "
               "для прикладу нижче. Для чату запитайте: «Які є рівні оцінки відповіді?»")
    st.caption("Питання для вкладки «Команда агентів»")
    st.code(QUESTION, language=None, wrap_lines=True)
    st.caption("Відповідь")
    st.code(ANSWER, language=None, wrap_lines=True)

exec((ROOT / "streamlit_app.py").read_text(encoding="utf-8"))
