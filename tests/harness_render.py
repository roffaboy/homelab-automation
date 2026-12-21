"""Renders the roles' templates with a restricted Ansible play, for the golden-file tests.

The play (tests/render/render.yml) runs on localhost with its own ansible.cfg, only includes
variable files, pins the image tags and renders templates into a temporary directory. It never
touches the real host paths, `config/` or the repo's ansible.cfg (which wants the vault password).
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = ROOT / "tests" / "golden"
RENDER = ROOT / "tests" / "render"
SCENARIOS = yaml.safe_load((RENDER / "scenarios.yml").read_text())
# The image dicts Renovate bumps; the play pins their tags.
IMAGE_DICTS = ["media_stack_images", "download_stack_images", "books_stack_images", "monitoring_stack_images"]


def all_templates():
    """Every template of every role: role/file.j2 -> absolute path."""
    found = {}
    for path in sorted(glob.glob(str(ROOT / "roles" / "*" / "templates" / "*.j2"))):
        path = Path(path)
        found["%s/%s" % (path.parts[-3], path.name)] = path
    return found


def var_files():
    """The variable files, lowest precedence first, like the real play loads them."""
    files = sorted(glob.glob(str(ROOT / "roles" / "*" / "defaults" / "main.yml")))
    files += sorted(glob.glob(str(ROOT / "inventory" / "group_vars" / "homelab" / "*.yml")))
    files += sorted(glob.glob(str(ROOT / "roles" / "*" / "vars" / "main.yml")))
    files.append(str(RENDER / "base.yml"))
    return files


def rendered_name(key):
    """role/file.j2 -> role/file"""
    return key[: -len(".j2")]


def render(scenario, dest):
    """Render a scenario into the (temporary) directory dest. Returns {role/file: text}."""
    dest = Path(dest).resolve()
    wanted = SCENARIOS[scenario]["templates"]
    templates = all_templates()
    keys = sorted(templates) if wanted == "all" else wanted
    extra = dict(SCENARIOS[scenario]["vars"])
    extra.update(
        render_var_files=var_files(),
        render_image_dicts=IMAGE_DICTS,
        render_fixture_dir=str(RENDER),
        render_dest=str(dest),
        render_templates=[{"src": str(templates[k]), "dest": rendered_name(k)} for k in keys],
    )
    for key in keys:
        (dest / rendered_name(key)).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        extra_file = Path(tmp) / "extra.json"
        extra_file.write_text(json.dumps(extra))
        env = {k: v for k, v in os.environ.items() if not k.startswith("ANSIBLE_")}
        env.update(ANSIBLE_CONFIG=str(RENDER / "ansible.cfg"), ANSIBLE_HOME=str(Path(tmp) / "home"), ANSIBLE_NOCOLOR="1")
        cmd = [str(Path(sys.executable).parent / "ansible-playbook"), "-i", "localhost,",
               str(RENDER / "render.yml"), "-e", "@%s" % extra_file]
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=tmp)
    if result.returncode:
        raise RuntimeError("render of %s failed:\n%s\n%s" % (scenario, result.stdout[-3000:], result.stderr[-1500:]))
    return {rendered_name(k): (dest / rendered_name(k)).read_text() for k in keys}
