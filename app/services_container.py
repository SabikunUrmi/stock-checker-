"""Single place where services are wired. FastAPI dependencies, AI tools and the MCP
server all obtain services from here, so business logic is never duplicated."""
from functools import cached_property
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.modules.audit.repositories import AuditRepository
from app.modules.audit.services import AuditService
from app.modules.auth.repositories import UserRepository
from app.modules.branches.repositories import BranchRepository
from app.modules.branches.services import BranchService
from app.modules.medicines.repositories import MedicineRepository
from app.modules.medicines.services import MedicineService
from app.modules.expiry.repositories import ExpiryRepository
from app.modules.expiry.services import ExpiryService
from app.modules.inventory.repositories import InventoryRepository
from app.modules.inventory.services import InventoryService
from app.modules.purchase_orders.repositories import PurchaseOrderRepository
from app.modules.purchase_orders.services import PurchaseOrderService
from app.modules.sales.repositories import SaleRepository
from app.modules.sales.services import SalesService
from app.modules.suppliers.repositories import SupplierRepository
from app.modules.suppliers.services import SupplierService
from app.modules.analytics.repositories import AnalyticsRepository
from app.modules.analytics.services import AnalyticsService
from app.modules.notifications.repositories import NotificationRepository
from app.modules.notifications.services import NotificationService
from app.modules.restocking.repositories import RestockingRepository
from app.modules.restocking.services import RestockingService
from app.modules.ai_agent.repositories import ConversationRepository
from app.modules.ai_agent.services import AgentService
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService
from app.modules.organizations.repositories import OrganizationRepository
from app.modules.organizations.services import OrganizationService


class Services:
    def __init__(self, session: AsyncSession):
        self.session = session

    @cached_property
    def users(self) -> UserRepository:
        return UserRepository(self.session)

    @cached_property
    def audit(self) -> AuditService:
        return AuditService(AuditRepository(self.session))

    @cached_property
    def branches(self) -> BranchService:
        return BranchService(self.session, BranchRepository(self.session), self.audit)

    @cached_property
    def organizations(self) -> OrganizationService:
        return OrganizationService(self.session, OrganizationRepository(self.session),
                                   BranchRepository(self.session), self.users, self.audit)

    @cached_property
    def medicines(self) -> MedicineService:
        return MedicineService(self.session, MedicineRepository(self.session), self.audit)

    @cached_property
    def suppliers(self) -> SupplierService:
        return SupplierService(self.session, SupplierRepository(self.session), MedicineRepository(self.session),
                               self.audit)

    @cached_property
    def inventory(self) -> InventoryService:
        return InventoryService(self.session, InventoryRepository(self.session), MedicineRepository(self.session),
                                SupplierRepository(self.session), self.audit)

    @cached_property
    def expiry(self) -> ExpiryService:
        return ExpiryService(self.session, ExpiryRepository(self.session), self.inventory, self.audit)

    @cached_property
    def purchase_orders(self) -> PurchaseOrderService:
        return PurchaseOrderService(self.session, PurchaseOrderRepository(self.session), self.inventory,
                                    SupplierRepository(self.session), self.suppliers,
                                    MedicineRepository(self.session), self.audit)

    @cached_property
    def sales(self) -> SalesService:
        return SalesService(self.session, SaleRepository(self.session), self.inventory,
                            MedicineRepository(self.session), self.audit)

    @cached_property
    def restocking(self) -> RestockingService:
        return RestockingService(self.session, RestockingRepository(self.session), self.inventory,
                                 PurchaseOrderRepository(self.session), SupplierRepository(self.session))

    @cached_property
    def analytics(self) -> AnalyticsService:
        return AnalyticsService(self.session, AnalyticsRepository(self.session), self.inventory, self.expiry,
                                self.restocking, PurchaseOrderRepository(self.session), self.purchase_orders)

    @cached_property
    def notifications(self) -> NotificationService:
        return NotificationService(self.session, NotificationRepository(self.session), self.inventory,
                                   self.restocking)

    @cached_property
    def knowledge(self) -> KnowledgeService:
        return KnowledgeService(self.session, KnowledgeRepository(self.session), self.audit)

    @cached_property
    def agent(self) -> AgentService:
        return AgentService(self.session, ConversationRepository(self.session), self)


def get_services(session: Annotated[AsyncSession, Depends(get_session)]) -> Services:
    return Services(session)


ServicesDep = Annotated[Services, Depends(get_services)]
