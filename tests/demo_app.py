from pathlib import Path

import streamlit as st

from tests.demo_service import make_demo_service
from tests.fixtures import ANSWER, QUESTION

ROOT = Path(__file__).resolve().parents[1]


@st.cache_resource
def demo_service():
    return make_demo_service()


st.session_state.setdefault("service", demo_service())

with st.sidebar:
    st.warning("Демонстраційний режим: замість Gemini працюють підмінні моделі, оцінка заздалегідь задана "
               "для прикладу нижче. Для чату запитайте: «Які є рівні оцінки відповіді?»")
    st.caption("Питання для вкладки «Команда агентів»")
    st.code(QUESTION, language=None, wrap_lines=True)
    st.caption("Відповідь")
    st.code(ANSWER, language=None, wrap_lines=True)

exec((ROOT / "streamlit_app.py").read_text(encoding="utf-8"))
