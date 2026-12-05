#!/usr/bin/env python3
"""Telegram bot for the homelab: /deploy, /status, /log, /hold and /main, answered in one chat only.
It also warns there when an app is stopped or unhealthy, and when it runs again.

It long-polls Telegram, so nothing has to reach the server from outside. Messages from other
chats are ignored, and commands older than a minute (sent while the bot was down) are
skipped instead of run late. Replies are Telegram HTML, with a row of buttons for the
commands under the message field. Started by homelab-bot.service; log: journalctl -u homelab-bot
"""

import html
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.environ.get("HOMELAB_LIB", "/usr/local/lib/homelab"))
from homelab_common import State, Telegram  # noqa: E402

CHAT_ID = int(os.environ["TELEGRAM_CHAT_ID"])
REPO = os.environ["HOMELAB_REPO_DIR"]
WEB = os.environ["HOMELAB_REPO_URL"]
telegram = Telegram(os.environ["TELEGRAM_BOT_TOKEN"], CHAT_ID)
notes = State(os.environ["HOMELAB_STATE_DIR"], REPO)  # shared with homelab-autodeploy
DISKS = {"System": "/", "Media": os.environ["HOMELAB_DATA_DIR"]}
DISK_WARN = 90  # percent used
STACK_ICONS = {"Books": "📚", "Download": "⬇️", "Media": "🎬", "Monitoring": "📊", "Home": "🏠"}
MAX_AGE = 60  # seconds
POLL = 50     # seconds Telegram holds getUpdates open
CHECK = 300   # seconds between checks of the apps


def run(*command, strip=True):
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    output = result.stdout or result.stderr
    return output.strip() if strip else output


def commit_link(commit):
    return f'<a href="{WEB}/commit/{commit}">{commit[:7]}</a>'


def deploy():
    if run("systemctl", "is-active", "homelab-autodeploy.service") == "activating":
        return "A deploy is already running."
    subprocess.run(["systemctl", "start", "--no-block", "homelab-autodeploy.service"], check=True, timeout=30)
    return "Checking GitHub now, for main and for your config repo. When either has changed, the deploy reports here; otherwise nothing follows."


def hold():
    notes.hold("held from Telegram")
    return "✋ Auto-deploys on hold: the server keeps what it runs now. /main puts main back."


def main_again():
    if run("systemctl", "is-active", "homelab-autodeploy.service") == "activating":
        return "A deploy is already running; try /main again when it is done."
    notes.ask_for_main()  # homelab-autodeploy lifts the hold and deploys main
    subprocess.run(["systemctl", "start", "--no-block", "homelab-autodeploy.service"], check=True, timeout=30)
    return "▶️ Back to main: deploying it now, the deploy reports here. Auto-deploys follow main again."


def held():
    on_hold = notes.held()
    if on_hold is None:
        return []
    why, since = on_hold
    return ["", f"✋ Auto-deploys on hold since {time.strftime('%-d %b %H:%M', time.localtime(since))}: "
                f"{html.escape(why)}. /main puts main back."]


def containers():
    """(stack, app, state, ok) for every container; "media-stack" becomes Media."""
    form = '{{.Label "com.docker.compose.project"}}\t{{.Label "com.docker.compose.service"}}\t{{.Names}}\t{{.Status}}'
    # Not stripped: a container that was not started by Compose has empty labels, so its line starts with tabs.
    for line in sorted(run("docker", "ps", "-a", "--format", form, strip=False).splitlines()):
        project, service, name, state = line.split("\t")
        ok = state.startswith("Up") and "unhealthy" not in state
        yield project.removesuffix("-stack").capitalize() or "Other", service or name, state, ok


def watch(down, alerted):
    """Warnings for apps down at two checks in a row (so not during a backup or deploy), and for
    the ones that run again. Returns the apps down now and the warnings."""
    now = {app: state for _, app, state, ok in containers() if not ok}
    messages = []
    for app, state in now.items():
        if app in down and app not in alerted:
            alerted.add(app)
            messages.append(f"⚠️ <b>{html.escape(app)}</b> is down: {html.escape(state)}")
    for app in sorted(alerted - now.keys()):
        alerted.discard(app)
        messages.append(f"✅ <b>{html.escape(app)}</b> runs again")
    return set(now), messages


def send(text):
    telegram.api("sendMessage", chat_id=CHAT_ID, text=text, parse_mode="HTML",
                 link_preview_options={"is_disabled": True}, reply_markup=KEYBOARD)


def status():
    # The ones in trouble on top, with their state; then a block per stack that you can expand.
    stacks, problems = {}, []
    for stack, app, state, ok in containers():
        stacks.setdefault(stack, []).append(f"{'✅' if ok else '⚠️'} {html.escape(app)}")
        if not ok:
            problems.append(f"⚠️ {html.escape(app)}: {html.escape(state)}")
    total = sum(len(apps) for apps in stacks.values())
    head = [f"✅ <b>All {total} apps running</b>"] if not problems else \
        [f"⚠️ <b>{len(problems)} of {total} apps need attention</b>"] + problems
    blocks = [f"<blockquote expandable>{STACK_ICONS.get(stack, '📦')} <b>{stack}</b>\n" + "\n".join(apps) + "</blockquote>"
              for stack, apps in sorted(stacks.items())]
    lines = head + [""] + blocks + [""]
    seen = set()
    for label, path in DISKS.items():
        if os.stat(path).st_dev in seen:  # same disk as one listed already
            continue
        seen.add(os.stat(path).st_dev)
        usage = shutil.disk_usage(path)
        used = round(usage.used / usage.total * 100)
        lines.append(f"{'⚠️' if used >= DISK_WARN else '💾'} <b>{label} disk</b>  {used}% used · {usage.free / 1e9:.0f} GB free")
    commit, title = run("git", "-C", REPO, "log", "-1", "--format=%H%n%s").split("\n", 1)
    # v1.1.0, or v1.1.0 + 3 since that release
    version = re.sub(r"-(\d+)-g[0-9a-f]+$", r" + \1", run("git", "-C", REPO, "describe", "--tags", "--always"))
    failed = "\n⚠️ A newer commit failed, see /log" if notes.failed() else ""
    return "\n".join(lines + [f"🚀 <b>Deployed</b>  {html.escape(version)} · {commit_link(commit)} {html.escape(title)}{failed}"]
                     + held())


def log():
    last = notes.last_failure()  # written by homelab-autodeploy
    if last is None:
        return "No failed deploy recorded."
    when, commit, what = last
    fixed = "" if notes.failed() else "\n\nA later deploy succeeded."
    return (f"❌ Last failed deploy: {when}, {commit_link(commit)}\n{html.escape(what)}{fixed}"
            "\n\nFull log: journalctl -u homelab-autodeploy")


COMMANDS = {
    "deploy": ("Check GitHub now and deploy main if it changed", deploy),
    "status": ("Containers, disk space and the deployed commit", status),
    "log": ("Why the last deploy failed", log),
    "hold": ("Keep what runs now: no automatic deploys until /main", hold),
    "main": ("Back to main: deploy it now and follow it again", main_again),
}
HELP = "\n".join(f"/{name} – {description}" for name, (description, _) in COMMANDS.items())
# Buttons under the message field; a tap sends the label, which stands for the command.
BUTTONS = {"📊 Status": "status", "🔄 Deploy": "deploy", "📜 Log": "log", "✋ Hold": "hold", "▶️ Main": "main"}
KEYBOARD = {"keyboard": [[{"text": label} for label in BUTTONS]], "resize_keyboard": True, "is_persistent": True}


def command(text):
    if text in BUTTONS:
        return BUTTONS[text]
    if text.startswith("/"):
        return text.split()[0][1:].split("@")[0]  # "/status@MyBot extra" -> "status"
    return None


def answer(name):
    if name not in COMMANDS:
        return HELP
    try:
        return COMMANDS[name][1]()
    except Exception as error:  # any failure becomes a reply
        return f"❌ /{name} failed: {type(error).__name__}"


def main():
    offset = 0
    down, alerted, checked = set(), set(), 0
    while True:
        if time.time() - checked >= CHECK:
            checked = time.time()
            try:
                down, messages = watch(down, alerted)
                for message in messages:
                    send(message)
            except Exception as error:  # Telegram or Docker unreachable: try again at the next check
                print(f"Check failed: {type(error).__name__}", flush=True)
        try:
            updates = telegram.api("getUpdates", wait=POLL + 10, offset=offset, timeout=POLL, allowed_updates=["message"])
        except Exception as error:  # a network hiccup: wait and poll again
            print(f"Telegram unreachable: {type(error).__name__}", flush=True)  # not the error itself: its URL holds the token
            time.sleep(10)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message", {})
            name = command(message.get("text", ""))
            if message.get("chat", {}).get("id") != CHAT_ID or not name or time.time() - message.get("date", 0) > MAX_AGE:
                continue
            print(f"Command: {name}", flush=True)
            try:
                send(answer(name))
            except Exception as error:
                print(f"Reply failed: {type(error).__name__}", flush=True)


if __name__ == "__main__":
    main()
