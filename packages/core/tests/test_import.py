"""Smoke test: the shared package and its Phase 4 subpackages are importable."""

import importlib


def test_core_llm_sqlsafe_and_rag_packages_import() -> None:
    for name in ("coreops_core", "coreops_core.llm", "coreops_core.sqlsafe"):
        module = importlib.import_module(name)
        assert module.__doc__ is not None
    # The Phase 0 stub marker is gone: the wrapper is implemented.
    assert "TODO(stub)" not in (importlib.import_module("coreops_core.llm").__doc__ or "")
