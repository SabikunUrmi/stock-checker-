"""Seed realistic DEMONSTRATION data for a Bangladeshi pharmacy chain.

    uv run python -m scripts.seed            # fails if demo data already exists
    uv run python -m scripts.seed --reset    # wipes ALL data first (refused when ENVIRONMENT=production)

Everything goes through the application's service layer, so batches, the stock ledger, sales and purchase orders are
mutually consistent. Brand names are common Bangladeshi products used purely as realistic labels; prices, stock and
sales are SYNTHETIC and must not be relied on for any real purpose."""
import argparse
import asyncio
import os
import random
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import text

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.exceptions import BusinessRuleError
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_sessionmaker
from app.modules.auth.models import User
from app.core.security import hash_password
from app.modules.branches.schemas import BranchCreate
from app.modules.inventory.schemas import ReceiveStockRequest
from app.modules.medicines.schemas import MedicineCreate
from app.modules.organizations.schemas import MemberCreate, OrganizationCreate
from app.modules.purchase_orders.schemas import PaymentCreate, POCreate, POItemIn, POReceive, POReceiveLine
from app.modules.sales.schemas import SaleCreate, SaleItemIn
from app.modules.suppliers.schemas import SupplierCreate, SupplierMedicineSet
from app.services_container import Services

PASSWORD = os.environ.get("SEED_PASSWORD", "Demo@12345678")
OWNER_EMAIL = "owner@shapla-pharmacy.example"
HISTORY_DAYS = 60

# Constrained fast movers (branch, medicine) -> stock factor, to create realistic stockout risk in the demo.
TIGHT_STOCK = {("Dhanmondi", "Napa 500"): 0.30, ("Dhanmondi", "Fexo 120"): 0.35, ("Dhanmondi", "ORS Saline"): 0.30,
               ("Uttara", "Seclo 20"): 0.35, ("Agrabad", "Alatrol 10"): 0.30}

# name, generic, brand, manufacturer, strength, form, category, min_stock, cost, price, popularity(0-10)
MEDICINES = [
    ("Napa 500", "Paracetamol", "Napa", "Beximco", "500 mg", "Tablet", "Analgesic", 60, 8.0, 10.0, 10),
    ("Napa Extend", "Paracetamol", "Napa Extend", "Beximco", "665 mg", "Tablet", "Analgesic", 30, 14.0, 18.0, 6),
    ("Ace 500", "Paracetamol", "Ace", "Square", "500 mg", "Tablet", "Analgesic", 50, 7.5, 9.5, 8),
    ("Seclo 20", "Omeprazole", "Seclo", "Square", "20 mg", "Capsule", "Antacid / PPI", 40, 42.0, 50.0, 9),
    ("Maxpro 20", "Esomeprazole", "Maxpro", "Renata", "20 mg", "Tablet", "Antacid / PPI", 30, 60.0, 72.0, 7),
    ("Losectil 20", "Omeprazole", "Losectil", "Eskayef", "20 mg", "Capsule", "Antacid / PPI", 25, 40.0, 48.0, 5),
    ("Fexo 120", "Fexofenadine", "Fexo", "Square", "120 mg", "Tablet", "Antihistamine", 30, 55.0, 68.0, 7),
    ("Alatrol 10", "Cetirizine", "Alatrol", "Square", "10 mg", "Tablet", "Antihistamine", 30, 18.0, 24.0, 7),
    ("Monas 10", "Montelukast", "Monas", "Acme", "10 mg", "Tablet", "Respiratory", 20, 90.0, 110.0, 5),
    ("Ciprocin 500", "Ciprofloxacin", "Ciprocin", "Square", "500 mg", "Tablet", "Antibiotic", 25, 72.0, 90.0, 6),
    ("Zimax 500", "Azithromycin", "Zimax", "Square", "500 mg", "Tablet", "Antibiotic", 25, 150.0, 180.0, 6),
    ("Filmet 400", "Metronidazole", "Filmet", "Beximco", "400 mg", "Tablet", "Antibiotic", 25, 22.0, 28.0, 6),
    ("Amoxil 500", "Amoxicillin", "Amoxil", "Beximco", "500 mg", "Capsule", "Antibiotic", 30, 48.0, 60.0, 6),
    ("Sergel 20", "Esomeprazole", "Sergel", "Healthcare", "20 mg", "Capsule", "Antacid / PPI", 25, 65.0, 78.0, 4),
    ("Amdocal 5", "Amlodipine", "Amdocal", "Square", "5 mg", "Tablet", "Cardiovascular", 25, 35.0, 44.0, 5),
    ("Losartan 50", "Losartan", "Osartan", "Square", "50 mg", "Tablet", "Cardiovascular", 20, 52.0, 64.0, 4),
    ("Atova 10", "Atorvastatin", "Atova", "Incepta", "10 mg", "Tablet", "Cardiovascular", 20, 70.0, 88.0, 4),
    ("Metformin 500", "Metformin", "Diabex", "Square", "500 mg", "Tablet", "Antidiabetic", 30, 20.0, 26.0, 6),
    ("Gliclazide 80", "Gliclazide", "Diamicron", "Servier", "80 mg", "Tablet", "Antidiabetic", 15, 85.0, 105.0, 0),
    ("Insulin Glargine Pen", "Insulin glargine", "Basalog", "Biocon", "100 IU/ml", "Injection", "Antidiabetic", 5, 1450.0, 1750.0, 2),
    ("ORS Saline", "Oral rehydration salts", "ORSaline-N", "Square", "20.5 g", "Powder", "Rehydration", 80, 5.0, 7.0, 8),
    ("Entacyd Plus", "Aluminium/magnesium hydroxide", "Entacyd Plus", "Square", "200 ml", "Suspension", "Antacid / PPI", 20, 75.0, 95.0, 5),
    ("Cough Syrup 100ml", "Ambroxol", "Mucosolvan", "Sanofi", "100 ml", "Syrup", "Respiratory", 15, 85.0, 110.0, 4),
    ("Calbo-D", "Calcium + Vitamin D3", "Calbo-D", "Square", "500 mg", "Tablet", "Supplement", 20, 90.0, 115.0, 4),
    ("Vitamin C 500", "Ascorbic acid", "Ceevit", "Square", "500 mg", "Tablet", "Supplement", 30, 25.0, 32.0, 5),
    ("Zinc 20", "Zinc sulphate", "Zinc-20", "Renata", "20 mg", "Tablet", "Supplement", 25, 18.0, 25.0, 5),
    ("Omeprazole IV", "Omeprazole", "Seclo IV", "Square", "40 mg", "Injection", "Antacid / PPI", 8, 160.0, 200.0, 0),
    ("Betadine 50ml", "Povidone iodine", "Betadine", "Mundipharma", "5%", "Solution", "Antiseptic", 15, 95.0, 120.0, 3),
    ("Digital Thermometer", "n/a", "Omron", "Omron", "n/a", "Device", "Medical device", 5, 220.0, 300.0, 0),
    ("Surgical Mask (50)", "n/a", "SafeGuard", "SafeGuard", "n/a", "Box", "Medical device", 10, 120.0, 160.0, 3),
    ("Baby Diaper Rash Cream", "Zinc oxide", "Desitin", "Johnson", "50 g", "Cream", "Baby care", 10, 210.0, 260.0, 0),
    ("Salbutamol Inhaler", "Salbutamol", "Ventolin", "GSK", "100 mcg", "Inhaler", "Respiratory", 8, 260.0, 320.0, 2),
    ("Pantoprazole 40", "Pantoprazole", "Pantonix", "Aristopharma", "40 mg", "Tablet", "Antacid / PPI", 20, 58.0, 72.0, 3),
    ("Domperidone 10", "Domperidone", "Domstal", "Square", "10 mg", "Tablet", "Gastrointestinal", 25, 28.0, 36.0, 5),
]
SUPPLIERS = [("Dhaka Medi Distributors", 2, "Mr. Kamal Hossain", "01711-000111", "Net 30"),
             ("Chattogram Pharma Supply", 4, "Ms. Nasrin Akter", "01811-000222", "Net 15"),
             ("Metro Healthcare Wholesale", 3, "Mr. Rafiq Ahmed", "01911-000333", "Net 30"),
             ("Eastern Drug House", 5, "Mr. Sajib Das", "01511-000444", "Cash on delivery")]
BRANCHES = [("Dhanmondi", "DHM", "House 12, Road 27, Dhanmondi, Dhaka"), ("Uttara", "UTT", "Sector 7, Uttara, Dhaka"),
            ("Agrabad", "AGR", "CDA Avenue, Agrabad, Chattogram")]


def at(days_ago: int, hour: int = 11) -> datetime:
    d = datetime.now(UTC) - timedelta(days=days_ago)
    return d.replace(hour=hour, minute=0, second=0, microsecond=0)


async def ctx_for(services: Services, email: str) -> RequestContext:
    user = await services.users.get_by_email(email)
    return await services.organizations.build_context(user)


async def reset(session) -> None:
    await session.execute(text("TRUNCATE users, organizations CASCADE"))
    await session.commit()


async def seed() -> None:
    rnd = random.Random(42)
    async with get_sessionmaker()() as session:
        services = Services(session)
        if await services.users.get_by_email(OWNER_EMAIL):
            sys.exit("Demo data already exists. Re-run with --reset to wipe and recreate it.")

        # ---- organization, branches, people
        owner = await services.users.add(User(email=OWNER_EMAIL, full_name="Farhana Rahman",
                                              password_hash=hash_password(PASSWORD)))
        await session.commit()
        await services.organizations.create_organization(owner, OrganizationCreate(name="Shapla Pharmacy Chain"))
        ctx = await ctx_for(services, OWNER_EMAIL)
        branches = {}
        for name, code, addr in BRANCHES:
            b = await services.branches.create(ctx, BranchCreate(name=name, code=code, address=addr))
            branches[name] = SimpleNamespace(id=b.id, name=b.name)  # plain values survive session rollbacks
        ctx = await ctx_for(services, OWNER_EMAIL)  # refresh branch list
        await services.organizations.create_member(ctx, MemberCreate(
            email="manager@shapla-pharmacy.example", full_name="Imran Chowdhury", password=PASSWORD, role="manager",
            branch_ids=[branches["Dhanmondi"].id, branches["Uttara"].id]))
        await services.organizations.create_member(ctx, MemberCreate(
            email="staff@shapla-pharmacy.example", full_name="Nusrat Jahan", password=PASSWORD, role="staff",
            branch_ids=[branches["Dhanmondi"].id]))

        # ---- suppliers and catalog
        suppliers = []
        for n, lead, c, p, t in SUPPLIERS:
            sup = await services.suppliers.create(ctx, SupplierCreate(
                name=n, lead_time_days=lead, contact_person=c, phone=p, payment_terms=t,
                email=f"orders@{n.split()[0].lower()}.example", address="Dhaka, Bangladesh"))
            suppliers.append(SimpleNamespace(id=sup.id, name=sup.name))
        meds = []
        for i, m in enumerate(MEDICINES):
            name, generic, brand, mfr, strength, form, cat, min_stock, cost, price, pop = m
            med = await services.medicines.create(ctx, MedicineCreate(
                name=name, generic_name=generic, brand=brand, manufacturer=mfr, strength=strength, dosage_form=form,
                category=cat, barcode=f"880{1000000 + i}", unit="strip" if form in ("Tablet", "Capsule") else "pack",
                min_stock_threshold=min_stock))
            meds.append((SimpleNamespace(id=med.id, name=med.name), Decimal(str(cost)), Decimal(str(price)), pop, min_stock))
            sup = suppliers[i % len(suppliers)]
            await services.suppliers.set_catalog_price(ctx, sup.id, SupplierMedicineSet(
                medicine_id=med.id, unit_price=Decimal(str(cost))))
        print(f"created {len(meds)} medicines, {len(suppliers)} suppliers, {len(branches)} branches")

        # ---- stock: aged initial receipts (day -75) and a restock (day -30), with a spread of expiry dates
        today = ctx.today()
        for bname, branch in branches.items():
            scale = {"Dhanmondi": 1.0, "Uttara": 0.8, "Agrabad": 0.6}[bname]
            for i, (med, cost, price, pop, min_stock) in enumerate(meds):
                sup = suppliers[i % len(suppliers)]
                base = max(int((pop * 28 + min_stock) * scale * TIGHT_STOCK.get((bname, med.name), 1.0)), 6)
                plan = [(75, base, 240 + rnd.randint(0, 300))]  # (days ago received, qty, days to expiry)
                if pop >= 4:
                    plan.append((30, int(base * 0.7), 300 + rnd.randint(0, 300)))
                roll = rnd.random()
                if roll < 0.12:
                    plan.append((75, rnd.randint(4, 14), -rnd.randint(3, 40)))      # expired leftovers
                elif roll < 0.30:
                    plan.append((60, rnd.randint(8, 30), rnd.choice([12, 25, 40, 58, 80])))  # near expiry
                for n, (ago, qty, dte) in enumerate(plan, 1):
                    await services.inventory.receive_stock(ctx, ReceiveStockRequest(
                        branch_id=branch.id, medicine_id=med.id, supplier_id=sup.id,
                        batch_number=f"{med.name[:3].upper()}{bname[:2].upper()}{26 - n}{i:02d}{n}",
                        manufacturing_date=today + timedelta(days=dte - 720), expiry_date=today + timedelta(days=dte),
                        purchase_price=cost, selling_price=price, quantity=qty),
                        occurred_at=at(ago, 9), allow_past_expiry=True)
        print("received opening stock")

        # ---- sales history (real POS path: FEFO, ledger, totals), skipped when stock runs out
        weights = [m[3] for m in meds]
        sold = skipped = 0
        for ago in range(HISTORY_DAYS, -1, -1):
            weekday = (datetime.now(UTC) - timedelta(days=ago)).weekday()
            for bname, branch in branches.items():
                n_sales = max(2, int(rnd.gauss({"Dhanmondi": 9, "Uttara": 7, "Agrabad": 5}[bname] * (1.25 if weekday in (4, 5) else 1), 2)))
                for _ in range(n_sales):
                    picks = {rnd.choices(range(len(meds)), weights)[0] for _ in range(rnd.randint(1, 4))}
                    items = [SaleItemIn(medicine_id=meds[k][0].id, quantity=1 if meds[k][2] > 500 else rnd.randint(1, 3) * (3 if meds[k][3] >= 8 else 1))
                             for k in picks if meds[k][3] > 0]
                    discount = Decimal("0") if rnd.random() < 0.85 else Decimal(str(rnd.choice([5, 10, 20])))
                    try:
                        await services.sales.create_sale(ctx, SaleCreate(
                            branch_id=branch.id, items=items, payment_method=rnd.choices(
                                ["cash", "mobile_banking", "card"], [6, 3, 1])[0], discount_amount=discount),
                            sold_at=at(ago, rnd.randint(9, 21)).replace(minute=rnd.randint(0, 59)))
                        sold += 1
                    except BusinessRuleError:
                        skipped += 1  # create_sale already rolled back
        print(f"recorded {sold} sales ({skipped} skipped for lack of saleable stock)")

        # ---- purchase orders in every state
        async def po(branch, supplier, lines):
            return await services.purchase_orders.create(ctx, POCreate(
                branch_id=branch.id, supplier_id=supplier.id, expected_date=today + timedelta(days=4),
                items=[POItemIn(medicine_id=meds[k][0].id, quantity=q, unit_price=meds[k][1]) for k, q in lines]))

        done = await po(branches["Dhanmondi"], suppliers[0], [(0, 300), (2, 200)])
        await services.purchase_orders.submit(ctx, done["id"])
        await services.purchase_orders.receive(ctx, done["id"], POReceive(lines=[POReceiveLine(
            item_id=i["id"], quantity=i["ordered_quantity"], batch_number=f"PO-{n}", expiry_date=today + timedelta(days=420),
            selling_price=[m for m in meds if m[0].id == i["medicine_id"]][0][2]) for n, i in enumerate(done["items"])]))
        await services.purchase_orders.add_payment(ctx, done["id"], PaymentCreate(
            amount=Decimal(done["total_amount"]), method="bank_transfer", reference="TRX-88213"))
        pending = await po(branches["Uttara"], suppliers[1], [(3, 150), (6, 80)])
        await services.purchase_orders.submit(ctx, pending["id"])
        await services.purchase_orders.add_payment(ctx, pending["id"], PaymentCreate(
            amount=Decimal("1000.00"), method="mobile_banking", reference="BKASH-5521"))
        part = await po(branches["Dhanmondi"], suppliers[2], [(9, 100), (10, 60)])
        await services.purchase_orders.submit(ctx, part["id"])
        first = part["items"][0]
        await services.purchase_orders.receive(ctx, part["id"], POReceive(lines=[POReceiveLine(
            item_id=first["id"], quantity=40, batch_number="PO-PART-1", expiry_date=today + timedelta(days=380),
            selling_price=[m for m in meds if m[0].id == first["medicine_id"]][0][2])]))
        await po(branches["Agrabad"], suppliers[3], [(11, 120)])  # stays a draft
        print("created purchase orders (received, pending, partially received, draft)")

        await services.notifications.refresh(ctx)
        print("\nDemo logins (password: %s)\n  owner    %s\n  manager  manager@shapla-pharmacy.example (Dhanmondi, Uttara)\n"
              "  staff    staff@shapla-pharmacy.example (Dhanmondi)" % (PASSWORD, OWNER_EMAIL))


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete ALL existing data first")
    args = parser.parse_args()
    settings = get_settings()
    configure_logging("WARNING")
    if args.reset:
        if settings.environment.lower() == "production":
            sys.exit("Refusing to --reset when ENVIRONMENT=production")
        async with get_sessionmaker()() as session:
            await reset(session)
    await seed()
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
