"""The DB tests must never create, alter or drop the real roles (they are cluster-wide)."""

from collections.abc import Callable


def test_real_roles_untouched(real_role_problems: Callable[[], list[str]]) -> None:
    """Runs after every other test (conftest.pytest_collection_modifyitems).

    The real roles' state (password verifier, attributes, settings) was captured when the
    first DB test started. The verifier gets a new salt on every ALTER ROLE ... PASSWORD, so a
    test that re-set a real role, even to the same password, shows up here. The check also
    confirms the DB tests really ran under the coreops_test_* roles.
    """
    assert real_role_problems() == []
