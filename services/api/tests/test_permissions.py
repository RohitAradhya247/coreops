"""The role -> permission map, as approved."""

from coreops_api.auth.permissions import ROLE_PERMISSIONS, Permission
from coreops_api.auth.roles import Role

P = Permission


def test_matrix_matches_the_approved_plan() -> None:
    assert ROLE_PERMISSIONS[Role.EXEC] == {
        P.META_READ,
        P.SALES_READ,
        P.SUMMARY_READ,
        P.SELLERS_READ,
        P.CATALOG_READ,
        P.CHAT_USE,
    }
    assert ROLE_PERMISSIONS[Role.SUPPORT] == {
        P.META_READ,
        P.SUMMARY_READ,
        P.ORDERS_READ,
        P.REVIEWS_READ,
        P.CUSTOMERS_READ,
        P.CATALOG_READ,
        P.CHAT_USE,
    }
    assert ROLE_PERMISSIONS[Role.ANALYST] == set(Permission) - {P.AUDIT_READ, P.USERS_READ}
    assert ROLE_PERMISSIONS[Role.ADMIN] == set(Permission)


def test_exec_never_sees_row_level_customer_data_or_review_text() -> None:
    assert not ROLE_PERMISSIONS[Role.EXEC] & {P.ORDERS_READ, P.REVIEWS_READ, P.CUSTOMERS_READ}


def test_support_never_sees_revenue() -> None:
    assert not ROLE_PERMISSIONS[Role.SUPPORT] & {P.SALES_READ, P.SELLERS_READ}


def test_every_role_may_use_the_chatbot() -> None:
    for role in Role:
        assert P.CHAT_USE in ROLE_PERMISSIONS[role]


def test_only_admin_reads_the_audit_log_and_users() -> None:
    for role in Role:
        has_admin = bool(ROLE_PERMISSIONS[role] & {P.AUDIT_READ, P.USERS_READ})
        assert has_admin == (role is Role.ADMIN)
