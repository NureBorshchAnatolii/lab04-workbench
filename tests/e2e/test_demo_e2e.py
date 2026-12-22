import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.fixtures import ANSWER, QUESTION

ROOT = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("localhost", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def demo_url():
    port = free_port()
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    process = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "tests/demo_app.py", "--server.port", str(port),
         "--server.headless", "true"],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://localhost:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=1)
            break
        except OSError:
            time.sleep(0.5)
    yield url
    process.terminate()
    process.wait(timeout=10)


@pytest.fixture
def page(demo_url):
    with sync_api.sync_playwright() as p:
        chrome = os.getenv("PLAYWRIGHT_CHROME")
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(demo_url)
        page.wait_for_selector("text=Питання до бази знань", timeout=30000)
        yield page
        browser.close()


def test_chat_answers_with_source_link(page):
    box = page.get_by_placeholder("Запитайте про рубрику")
    box.fill("Які є рівні оцінки відповіді?")
    box.press("Enter")
    page.wait_for_selector("text=Фрагменти, знайдені агентом", timeout=30000)
    link = page.get_by_role("link", name="Рубрика оцінювання#Рівні").first
    assert link.get_attribute("href").startswith("obsidian://open?vault=kb-vault")


def test_team_run_save_is_blocked_until_human_confirms(page):
    page.get_by_role("tab", name="Команда агентів").click()
    page.get_by_label("Питання співбесіди").fill(QUESTION)
    page.get_by_label("Ваша відповідь").fill(ANSWER)
    page.get_by_label("Питання співбесіди").press("Tab")
    page.get_by_role("button", name="Оцінити відповідь").click()
    page.wait_for_selector("text=Перевірка людиною", timeout=60000)
    save = page.get_by_role("button", name="Зберегти в Obsidian (Inbox)")
    assert save.is_disabled()
    page.get_by_label("Ваше ім'я").fill("Борщ")
    page.get_by_text("Я перевірив оцінки, цитати і поради").click()
    save.click()
    page.wait_for_selector("text=Збережено", timeout=30000)
    page.get_by_role("tab", name="Історія і метрики").click()
    page.wait_for_selector("text=Експорт CSV", timeout=30000)
