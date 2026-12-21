"""Pins what the Telegram bot's commands do to deploys today: they only leave a note and start the unit.

The bot never runs git, so it cannot reset the server's copy of the repo; only the deploy does that
(test_homelab_deploy_reset.py). Environment changes go through monkeypatch, so they do not leak into
other tests (the helper in test_homelab_bot.py sets os.environ for good).
"""
import importlib.util
import os

import pytest

FILES = os.path.join(os.path.dirname(__file__), "..", "roles", "autodeploy", "files")


@pytest.fixture
def bot(monkeypatch, tmp_path):
    for name, value in {"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_CHAT_ID": "1", "HOMELAB_REPO_DIR": str(tmp_path),
                        "HOMELAB_STATE_DIR": str(tmp_path), "HOMELAB_REPO_URL": "https://example.com/repo",
                        "HOMELAB_DATA_DIR": str(tmp_path), "HOMELAB_LIB": FILES}.items():
        monkeypatch.setenv(name, value)
    spec = importlib.util.spec_from_file_location("homelab_bot_under_test", os.path.join(FILES, "homelab-bot.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.started = []
    # monkeypatch, because module.subprocess is the real subprocess module: put it back after the test.
    monkeypatch.setattr(module.subprocess, "run", lambda command, **kwargs: module.started.append(command))
    monkeypatch.setattr(module, "run", lambda *command, **kwargs: module.unit_state)
    module.unit_state = "inactive"
    return module


def test_hold_leaves_a_note_and_runs_nothing(bot, tmp_path):
    assert bot.answer("hold").startswith("✋ Auto-deploys on hold")
    assert (tmp_path / "hold").read_text() == "held from Telegram\n"
    assert bot.started == []


def test_main_asks_for_main_and_starts_the_deploy_unit_only(bot, tmp_path):
    assert bot.answer("main").startswith("▶️ Back to main")
    assert (tmp_path / "deploy-main").exists()
    assert bot.started == [["systemctl", "start", "--no-block", "homelab-autodeploy.service"]]


def test_main_while_a_deploy_runs_does_nothing(bot, tmp_path):
    bot.unit_state = "activating"
    assert "already running" in bot.answer("main")
    assert not (tmp_path / "deploy-main").exists()
    assert bot.started == []


def test_an_unknown_command_gets_the_help(bot):
    assert bot.answer("nonsense") == bot.HELP


def test_a_failing_command_is_reported_by_its_name_and_error_class(bot, monkeypatch):
    monkeypatch.setitem(bot.COMMANDS, "boom", ("fails", lambda: 1 / 0))
    assert bot.answer("boom") == "❌ /boom failed: ZeroDivisionError"


@pytest.mark.parametrize("text,name", [("/status@MyBot extra", "status"), ("/main", "main"), ("✋ Hold", "hold"), ("hello", None)])
def test_command_parsing(bot, text, name):
    assert bot.command(text) == name
