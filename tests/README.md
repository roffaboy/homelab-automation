# Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

The tests never touch the server: no `provision.yml`, no `--check`, nothing from `config/`.

## Golden files (`tests/golden/`)

Every template in `roles/*/templates/` is rendered with the real Ansible `template` action and compared
with the committed result. A template edit that you did not mean fails with a diff.

- **How:** `tests/render/render.yml` is a tiny play on `localhost` (only `include_vars`, `set_fact`,
  `template`) with its own `ansible.cfg`, writing to a temporary folder. The variables come from the roles'
  defaults, `inventory/group_vars/` and the dummy values in `tests/render/base.yml`.
- **Scenarios** (`tests/render/scenarios.yml`) turn the settings on and off. `all-on` renders every template;
  the other scenarios only list the templates whose text differs from it. Every scenario pins what depends
  on the machine (GPU, VPN, config folder), so the goldens are the same everywhere.
- **Image tags** are pinned in the render: a Renovate image bump does not change a golden.
- **After a change on purpose:** `python -m pytest --force-regen tests/test_render_goldens.py`, then read
  `git diff tests/golden/` before you commit it. A new template or scenario needs this too.
- **Not covered:** files that Ansible writes from inline `content:` in a task (env files and the like).

## The rest

- `test_filters.py`: what `qbt_password_hash` and the Bazarr filters return today.
- `test_homelab_deploy_reset.py`: what an automatic deploy does to local changes (`git reset --hard`).
- `test_homelab_bot_commands.py`: the bot's `/hold` and `/main` only leave a note and start the unit.
- `test_modules.py`, `test_homelab_bot.py`, `test_homelab_deploy.py`: the older tests.
