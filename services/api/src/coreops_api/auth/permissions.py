"""Named permissions and the one map that says which role has which (approved 2026-11-13).

exec sees aggregates and sellers, never row-level customer data or review text. support works on
orders, deliveries, reviews and customers but not on revenue. analyst sees every mart. admin sees
everything plus the audit log and the user list.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from coreops_api.auth.roles import Role


class Permission(StrEnum):
    META_READ = "meta:read"
    SALES_READ = "sales:read"
    SUMMARY_READ = "summary:read"
    SELLERS_READ = "sellers:read"
    ORDERS_READ = "orders:read"
    REVIEWS_READ = "reviews:read"
    CUSTOMERS_READ = "customers:read"
    CATALOG_READ = "catalog:read"
    AUDIT_READ = "audit:read"
    USERS_READ = "users:read"


P = Permission
_EVERY_ROLE = frozenset({P.META_READ, P.SUMMARY_READ, P.CATALOG_READ})
_RECORDS = frozenset({P.ORDERS_READ, P.REVIEWS_READ, P.CUSTOMERS_READ})
_REVENUE = frozenset({P.SALES_READ, P.SELLERS_READ})

ROLE_PERMISSIONS: Mapping[Role, frozenset[Permission]] = MappingProxyType(
    {
        Role.EXEC: _EVERY_ROLE | _REVENUE,
        Role.SUPPORT: _EVERY_ROLE | _RECORDS,
        Role.ANALYST: _EVERY_ROLE | _REVENUE | _RECORDS,
        Role.ADMIN: frozenset(Permission),
    }
)


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS[role]
