"""Authenticated tenant context. Every service method receives one of these;
REST, AI tools and MCP tools all build it the same way, so none can bypass authz."""
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.core.exceptions import NotFoundError, PermissionDeniedError


class Role(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    STAFF = "staff"


MANAGERS = (Role.OWNER, Role.MANAGER)
OWNER_ONLY = (Role.OWNER,)


@dataclass(frozen=True)
class RequestContext:
    user_id: uuid.UUID
    member_id: uuid.UUID
    organization_id: uuid.UUID
    role: Role
    timezone: str
    org_branch_ids: frozenset[uuid.UUID]  # every branch of the organization
    branch_ids: frozenset[uuid.UUID]  # branches this user may access
    full_name: str = ""
    # Organization settings that drive expiry, restocking and analytics rules.
    currency: str = "BDT"
    expiry_warning_days: int = 90
    slow_moving_days: int = 60
    safety_stock_days: int = 3
    default_lead_time_days: int = 7
    restock_cover_days: int = 14
    restock_lookback_days: int = 30

    def require_roles(self, *roles: Role) -> None:
        if self.role not in roles:
            raise PermissionDeniedError()

    def ensure_branch(self, branch_id: uuid.UUID) -> uuid.UUID:
        if branch_id not in self.org_branch_ids:
            raise NotFoundError("Branch not found")  # same answer for other tenants' ids
        if branch_id not in self.branch_ids:
            raise PermissionDeniedError("You do not have access to this branch")
        return branch_id

    def resolve_branches(self, branch_id: uuid.UUID | None = None) -> list[uuid.UUID]:
        """One authorised branch, or all authorised branches when none is given."""
        if branch_id is not None:
            return [self.ensure_branch(branch_id)]
        return sorted(self.branch_ids)

    def now(self) -> datetime:
        return datetime.now(UTC)

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.timezone)).date()
