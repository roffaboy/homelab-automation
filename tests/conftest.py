"""Shared fixtures: each scenario is rendered once per test session."""
import pytest

import harness_render


@pytest.fixture(scope="session")
def rendered(tmp_path_factory):
    cache = {}

    def get(scenario):
        if scenario not in cache:
            cache[scenario] = harness_render.render(scenario, tmp_path_factory.mktemp(scenario))
        return cache[scenario]

    return get
