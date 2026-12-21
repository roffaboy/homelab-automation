"""Every template, rendered per scenario, must equal its committed golden file.

An unintended template edit fails with a unified diff. An intended one: run
`pytest --force-regen tests/test_render_goldens.py` and review `git diff tests/golden/`.
A Renovate image bump does not change the goldens (the render pins the tags).
"""
import pytest
import yaml

import harness_render
from harness_render import GOLDEN_DIR, SCENARIOS

GOLDEN = GOLDEN_DIR


def cases():
    found = []
    for scenario, spec in SCENARIOS.items():
        keys = sorted(harness_render.all_templates()) if spec["templates"] == "all" else spec["templates"]
        for key in keys:
            found.append(pytest.param(scenario, harness_render.rendered_name(key), id="%s:%s" % (scenario, key)))
    return found


@pytest.mark.parametrize("scenario,name", cases())
def test_golden(scenario, name, rendered, file_regression):
    text = rendered(scenario)[name]
    if name.endswith((".yml", ".yaml")):
        yaml.safe_load(text)  # a golden that is not valid YAML is a broken template
    file_regression.check(text, fullpath=GOLDEN / scenario / name, encoding="utf-8")