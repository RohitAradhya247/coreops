"""Smoke test: the agents package imports and can reach the shared core package."""

import importlib


def test_agents_package_imports_with_core_dependency() -> None:
    agents = importlib.import_module("coreops_agents")
    core = importlib.import_module("coreops_core")
    assert agents.__doc__ is not None
    assert core.__doc__ is not None
