import pytest

from workbench.exporters import note_title, save_to_vault, slugify, to_report_file, to_vault_note


def test_report_file_contains_answer_and_time():
    text = to_report_file("# Звіт", "Перший рядок\nДругий рядок", "abc123", 47.4)
    assert "> Перший рядок\n> Другий рядок" in text
    assert "## Час відповіді\n47 с" in text
    assert text.rstrip().endswith("Запуск робочого місця: abc123")


def test_report_file_without_timer_has_no_time_section():
    assert "Час відповіді" not in to_report_file("# Звіт", "Відповідь", "abc123")


def test_slugify_removes_unsafe_characters():
    assert slugify("Що таке REST API? ../../etc/passwd") == "Що таке REST API etcpasswd"
    assert slugify("???") == "interview-report"
    assert len(note_title("а" * 200)) == 80


def test_vault_note_has_front_matter_with_reviewer():
    note = to_vault_note("# Звіт\n", "abc123", 'Іван "Тест"', "достатня", 9)
    assert note.startswith("---\ntags: [interview-report, generated, approved]")
    assert "approved_by: \"Іван 'Тест'\"" in note
    assert "rubric_total: 9" in note and 'level: "достатня"' in note


def test_save_to_vault_never_overwrites(tmp_path):
    first = save_to_vault(tmp_path, "перший", "Звіт REST")
    second = save_to_vault(tmp_path, "другий", "Звіт REST")
    assert first.parent.name == "Inbox"
    assert first.name == "Звіт REST.md" and second.name == "Звіт REST (2).md"
    assert first.read_text(encoding="utf-8") == "перший"


def test_save_to_vault_rejects_folder_outside_vault(tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    with pytest.raises(ValueError):
        save_to_vault(vault, "текст", "Звіт", folder="../outside")
