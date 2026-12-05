"""Import every model module here so Alembic autogenerate sees all tables."""
from app.modules.auth.models import User  # noqa: F401
from app.modules.organizations.models import Organization, OrganizationMember  # noqa: F401
from app.modules.branches.models import Branch, BranchMember  # noqa: F401
from app.modules.audit.models import AuditLog  # noqa: F401
from app.modules.medicines.models import Medicine  # noqa: F401
from app.modules.suppliers.models import Supplier, SupplierMedicine, SupplierPriceHistory  # noqa: F401
from app.modules.inventory.models import MedicineBatch, InventoryTransaction  # noqa: F401
from app.modules.purchase_orders.models import PurchaseOrder, PurchaseOrderItem, SupplierPayment  # noqa: F401
from app.modules.sales.models import Sale, SaleItem  # noqa: F401
from app.modules.notifications.models import Notification  # noqa: F401
from app.modules.ai_agent.models import Conversation, Message  # noqa: F401
from app.modules.knowledge.models import KnowledgeChunk, KnowledgeDocument  # noqa: F401
