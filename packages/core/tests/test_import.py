"""Smoke test: the shared package and its llm subpackage are importable."""

import importlib


def test_core_and_llm_packages_import() -> None:
    core = importlib.import_module("coreops_core")
    llm = importlib.import_module("coreops_core.llm")
    assert core.__doc__ is not None
    assert llm.__doc__ is not None and "TODO(stub)" in llm.__doc__
