"""Idempotent development demonstration seed script for Phase 3 (Products, UoM & Suppliers).

SAFETY:
- Refuses to execute when APP_ENV=production.
- Uses 100% fictional medicines, raw materials, packaging, and suppliers.
- Contains zero clinical recommendations or dosage instructions.
"""

import asyncio
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.auth import User
from app.models.organization import Company
from app.models.products import (
    Product,
    ProductCategory,
    ProductStatus,
    ProductType,
    ProductUnit,
    StorageCondition,
    UnitOfMeasure,
    UomType,
)
from app.models.suppliers import (
    Supplier,
    SupplierType,
    SupplierVerification,
    SupplierVerificationStatus,
    VerificationOutcome,
    VerificationType,
)
from app.seeds.seed_phase2 import seed_phase2_demo_data


async def seed_phase3_demo_data(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed categories, UoMs, fictional medicine/raw material catalog, and suppliers."""
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Refusing to seed demonstration data in production environment.")

    await seed_phase2_demo_data(session)

    company = (
        await session.execute(select(Company).where(Company.code == "MEDX-DEMO"))
    ).scalar_one()
    qa_user = (
        await session.execute(select(User).where(User.username == "qalead"))
    ).scalar_one_or_none()

    # 1. Categories
    category_specs = [
        ("CAT-ANALG", "Analgesics & Antipyretics [DEMO]", "Over-the-counter and prescription analgesic formulations"),
        ("CAT-ANTIB", "Antimicrobials & Antibiotics [DEMO]", "Prescription antimicrobial pharmaceutical products"),
        ("CAT-CARDI", "Cardiovascular Formulations [DEMO]", "Prescription cardiovascular product line"),
        ("CAT-BIOL", "Cold-Chain Biologics [DEMO]", "Temperature-controlled 2C-8C biologic vials"),
        ("CAT-API", "Active Pharmaceutical Ingredients [DEMO]", "Raw API powders and synthesis excipients"),
        ("CAT-PACK", "Pharmaceutical Packaging [DEMO]", "Primary blister foils, vials, and serialized cartons"),
    ]
    categories: dict[str, ProductCategory] = {}
    for code, name, desc in category_specs:
        cat = (
            await session.execute(
                select(ProductCategory).where(
                    ProductCategory.company_id == company.id, ProductCategory.code == code
                )
            )
        ).scalar_one_or_none()
        if cat is None:
            cat = ProductCategory(
                company_id=company.id,
                code=code,
                name=name,
                description=desc,
            )
            session.add(cat)
        categories[code] = cat
    await session.flush()

    # 2. Units of Measure
    uom_specs = [
        ("TAB", "Tablet", UomType.COUNT),
        ("CAP", "Capsule", UomType.COUNT),
        ("VIAL", "Sterile Vial", UomType.COUNT),
        ("BTL", "Bottle", UomType.PACKAGING),
        ("STRIP", "Blister Strip", UomType.PACKAGING),
        ("BOX", "Retail Box", UomType.PACKAGING),
        ("KG", "Kilogram", UomType.WEIGHT),
        ("ROLL", "Packaging Roll", UomType.PACKAGING),
    ]
    uoms: dict[str, UnitOfMeasure] = {}
    for code, name, utype in uom_specs:
        uom = (
            await session.execute(
                select(UnitOfMeasure).where(
                    UnitOfMeasure.company_id == company.id, UnitOfMeasure.code == code
                )
            )
        ).scalar_one_or_none()
        if uom is None:
            uom = UnitOfMeasure(
                company_id=company.id,
                code=code,
                name=name,
                uom_type=utype.value,
            )
            session.add(uom)
        uoms[code] = uom
    await session.flush()

    # 3. Fictional Products (6 finished medicines, 4 raw materials, 2 packaging)
    product_specs = [
        {
            "product_code": "MED-001",
            "sku": "MX-MED-001",
            "barcode": "8901001000011",
            "category": "CAT-ANALG",
            "uom": "TAB",
            "type": ProductType.FINISHED_MEDICINE,
            "generic_name": "Acetamex Demo Compound",
            "brand_name": "Medixol Relief 500 [DEMO]",
            "dosage_form": "TABLET",
            "strength_label": "500mg",
            "storage": StorageCondition.AMBIENT_15_25C,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("5000.0000"),
            "cost": Decimal("0.0450"),
            "price": Decimal("0.1200"),
            "box_factor": Decimal("100.000000"),
            "box_barcode": "8901001000019",
        },
        {
            "product_code": "MED-002",
            "sku": "MX-MED-002",
            "barcode": "8901001000028",
            "category": "CAT-ANTIB",
            "uom": "CAP",
            "type": ProductType.FINISHED_MEDICINE,
            "generic_name": "Amoxiflo Demo Trihydrate",
            "brand_name": "XoraCillin 250 [DEMO]",
            "dosage_form": "CAPSULE",
            "strength_label": "250mg",
            "storage": StorageCondition.CONTROLLED_DRY,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": True,
            "controlled": False,
            "reorder": Decimal("3000.0000"),
            "cost": Decimal("0.1100"),
            "price": Decimal("0.2800"),
            "box_factor": Decimal("30.000000"),
            "box_barcode": "8901001000026",
        },
        {
            "product_code": "MED-003",
            "sku": "MX-MED-003",
            "barcode": "8901001000035",
            "category": "CAT-CARDI",
            "uom": "TAB",
            "type": ProductType.FINISHED_MEDICINE,
            "generic_name": "Cardiopril Demo Maleate",
            "brand_name": "VascuXora 10 [DEMO]",
            "dosage_form": "TABLET",
            "strength_label": "10mg",
            "storage": StorageCondition.AMBIENT_15_25C,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": True,
            "controlled": False,
            "reorder": Decimal("2500.0000"),
            "cost": Decimal("0.0900"),
            "price": Decimal("0.2400"),
            "box_factor": Decimal("30.000000"),
            "box_barcode": "8901001000033",
        },
        {
            "product_code": "MED-004",
            "sku": "MX-MED-004",
            "barcode": "8901001000042",
            "category": "CAT-BIOL",
            "uom": "VIAL",
            "type": ProductType.FINISHED_MEDICINE,
            "generic_name": "Glucovex Demo Recombinant",
            "brand_name": "CryoVex Biologic Vial [DEMO]",
            "dosage_form": "INJECTION_VIAL",
            "strength_label": "100IU/mL",
            "storage": StorageCondition.COLD_CHAIN_2_8C,
            "min_t": Decimal("2.00"),
            "max_t": Decimal("8.00"),
            "rx": True,
            "controlled": False,
            "reorder": Decimal("400.0000"),
            "cost": Decimal("14.5000"),
            "price": Decimal("28.0000"),
            "box_factor": Decimal("5.000000"),
            "box_barcode": "8901001000040",
        },
        {
            "product_code": "MED-005",
            "sku": "MX-MED-005",
            "barcode": "8901001000059",
            "category": "CAT-ANALG",
            "uom": "TAB",
            "type": ProductType.FINISHED_MEDICINE,
            "generic_name": "Sedaphen Demo Controlled",
            "brand_name": "NeuroCalm Restricted [DEMO]",
            "dosage_form": "TABLET",
            "strength_label": "5mg",
            "storage": StorageCondition.AMBIENT_15_25C,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": True,
            "controlled": True,
            "reorder": Decimal("600.0000"),
            "cost": Decimal("0.3200"),
            "price": Decimal("0.8500"),
            "box_factor": Decimal("20.000000"),
            "box_barcode": "8901001000057",
        },
        {
            "product_code": "MED-006",
            "sku": "MX-MED-006",
            "barcode": "8901001000066",
            "category": "CAT-ANALG",
            "uom": "BTL",
            "type": ProductType.FINISHED_MEDICINE,
            "generic_name": "RespiraClear Demo Suspension",
            "brand_name": "Medixora Pediatric Oral Bottle [DEMO]",
            "dosage_form": "ORAL_SUSPENSION",
            "strength_label": "120mL",
            "storage": StorageCondition.LIGHT_PROTECTED,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("800.0000"),
            "cost": Decimal("1.8500"),
            "price": Decimal("4.5000"),
            "box_factor": None,
            "box_barcode": None,
        },
        # Raw Materials
        {
            "product_code": "RAW-001",
            "sku": "MX-RAW-001",
            "barcode": "8902001000018",
            "category": "CAT-API",
            "uom": "KG",
            "type": ProductType.RAW_MATERIAL,
            "generic_name": "Acetamex Active Powder USP-Demo",
            "brand_name": "API Grade Acetamex Bulk [DEMO]",
            "dosage_form": "API_POWDER",
            "strength_label": "99.5% Purity",
            "storage": StorageCondition.CONTROLLED_DRY,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("150.0000"),
            "cost": Decimal("22.5000"),
            "price": Decimal("0.0000"),
            "box_factor": None,
            "box_barcode": None,
        },
        {
            "product_code": "RAW-002",
            "sku": "MX-RAW-002",
            "barcode": "8902001000025",
            "category": "CAT-API",
            "uom": "KG",
            "type": ProductType.RAW_MATERIAL,
            "generic_name": "Microcrystalline Cellulose Excipient",
            "brand_name": "CelluBind PH-102 [DEMO]",
            "dosage_form": "EXCIPIENT_POWDER",
            "strength_label": "Pharma Grade",
            "storage": StorageCondition.CONTROLLED_DRY,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("200.0000"),
            "cost": Decimal("8.4000"),
            "price": Decimal("0.0000"),
            "box_factor": None,
            "box_barcode": None,
        },
        {
            "product_code": "RAW-003",
            "sku": "MX-RAW-003",
            "barcode": "8902001000032",
            "category": "CAT-API",
            "uom": "KG",
            "type": ProductType.RAW_MATERIAL,
            "generic_name": "Amoxiflo Trihydrate Bulk API",
            "brand_name": "SynthAmox API Bulk [DEMO]",
            "dosage_form": "API_POWDER",
            "strength_label": "99.0% Purity",
            "storage": StorageCondition.CONTROLLED_DRY,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("100.0000"),
            "cost": Decimal("48.0000"),
            "price": Decimal("0.0000"),
            "box_factor": None,
            "box_barcode": None,
        },
        {
            "product_code": "RAW-004",
            "sku": "MX-RAW-004",
            "barcode": "8902001000049",
            "category": "CAT-API",
            "uom": "KG",
            "type": ProductType.RAW_MATERIAL,
            "generic_name": "Magnesium Stearate Lubricant",
            "brand_name": "LubriPharma MgSt [DEMO]",
            "dosage_form": "EXCIPIENT_POWDER",
            "strength_label": "NF Grade",
            "storage": StorageCondition.AMBIENT_15_25C,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("25.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("75.0000"),
            "cost": Decimal("11.2000"),
            "price": Decimal("0.0000"),
            "box_factor": None,
            "box_barcode": None,
        },
        # Packaging Materials
        {
            "product_code": "PKG-001",
            "sku": "MX-PKG-001",
            "barcode": "8903001000015",
            "category": "CAT-PACK",
            "uom": "ROLL",
            "type": ProductType.PACKAGING_MATERIAL,
            "generic_name": "Alu-PVC Pharmaceutical Blister Foil",
            "brand_name": "ShieldFoil 250mm Roll [DEMO]",
            "dosage_form": "BLISTER_FOIL",
            "strength_label": "250mm x 500m",
            "storage": StorageCondition.AMBIENT_15_25C,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("30.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("40.0000"),
            "cost": Decimal("65.0000"),
            "price": Decimal("0.0000"),
            "box_factor": None,
            "box_barcode": None,
        },
        {
            "product_code": "PKG-002",
            "sku": "MX-PKG-002",
            "barcode": "8903001000022",
            "category": "CAT-PACK",
            "uom": "BOX",
            "type": ProductType.PACKAGING_MATERIAL,
            "generic_name": "Serialized Folding Medicine Carton",
            "brand_name": "Medixora Tamper-Evident Carton [DEMO]",
            "dosage_form": "CARTON",
            "strength_label": "100-Tab Spec",
            "storage": StorageCondition.CONTROLLED_DRY,
            "min_t": Decimal("15.00"),
            "max_t": Decimal("30.00"),
            "rx": False,
            "controlled": False,
            "reorder": Decimal("2000.0000"),
            "cost": Decimal("0.1800"),
            "price": Decimal("0.0000"),
            "box_factor": None,
            "box_barcode": None,
        },
    ]

    product_count = 0
    for spec in product_specs:
        prod = (
            await session.execute(
                select(Product).where(
                    Product.company_id == company.id, Product.sku == spec["sku"]
                )
            )
        ).scalar_one_or_none()
        if prod is None:
            prod = Product(
                company_id=company.id,
                category_id=categories[spec["category"]].id,
                base_uom_id=uoms[spec["uom"]].id,
                product_type=spec["type"].value,
                product_code=spec["product_code"],
                sku=spec["sku"],
                barcode=spec["barcode"],
                generic_name=spec["generic_name"],
                brand_name=spec["brand_name"],
                dosage_form=spec["dosage_form"],
                strength_label=spec["strength_label"],
                manufacturer_name="Medixora Bio-Manufacturing [DEMO]",
                storage_condition=spec["storage"].value,
                min_storage_temp_c=spec["min_t"],
                max_storage_temp_c=spec["max_t"],
                requires_prescription=spec["rx"],
                is_controlled_substance=spec["controlled"],
                reorder_level=spec["reorder"],
                standard_cost=spec["cost"],
                unit_sell_price=spec["price"],
                status=ProductStatus.ACTIVE.value,
            )
            session.add(prod)
            await session.flush()

            if spec["box_factor"] is not None:
                session.add(
                    ProductUnit(
                        company_id=company.id,
                        product_id=prod.id,
                        uom_id=uoms["BOX"].id,
                        conversion_factor=spec["box_factor"],
                        barcode=spec["box_barcode"],
                        is_purchase_unit=True,
                        is_sales_unit=True,
                    )
                )
        product_count += 1
    await session.flush()

    # 4. Fictional Suppliers & Compliance Verifications
    supplier_specs = [
        (
            "SUP-API-01",
            "Helios BioChem APIs [DEMO]",
            "Helios BioChemical Manufacturing Corp. (Demo)",
            SupplierType.RAW_MATERIAL,
            "GMP-API-88210",
            "Basel",
            "DemoLand",
            45,
            SupplierVerificationStatus.VERIFIED,
            Decimal("4.80"),
            True,
        ),
        (
            "SUP-API-02",
            "Veridian Pharma Excipients [DEMO]",
            "Veridian Industrial Excipients Ltd. (Demo)",
            SupplierType.RAW_MATERIAL,
            "GMP-EXC-44109",
            "Frankfurt",
            "DemoLand",
            30,
            SupplierVerificationStatus.VERIFIED,
            Decimal("4.55"),
            True,
        ),
        (
            "SUP-PKG-01",
            "Aegis Sterile Packaging [DEMO]",
            "Aegis Barrier & Blister Packaging Inc. (Demo)",
            SupplierType.PACKAGING,
            "ISO-15378-7731",
            "Metropolis",
            "DemoLand",
            30,
            SupplierVerificationStatus.VERIFIED,
            Decimal("4.70"),
            True,
        ),
        (
            "SUP-BIO-01",
            "Nordic Cold-Chain Biologics [DEMO]",
            "Nordic CryoPharma Distribution AB (Demo)",
            SupplierType.FINISHED_GOODS,
            "GDP-COLD-2094",
            "Northgate",
            "DemoLand",
            30,
            SupplierVerificationStatus.VERIFIED,
            Decimal("4.90"),
            True,
        ),
        (
            "SUP-NEW-01",
            "Apex Candidate Chemicals [DEMO]",
            "Apex Candidate Synthesis LLC (Demo)",
            SupplierType.RAW_MATERIAL,
            "PEND-9910",
            "Eastview",
            "DemoLand",
            30,
            SupplierVerificationStatus.PENDING,
            None,
            False,
        ),
    ]
    supplier_count = 0
    for (
        code,
        name,
        legal,
        stype,
        lic,
        city,
        country,
        terms,
        vstatus,
        rating,
        add_verif,
    ) in supplier_specs:
        sup = (
            await session.execute(
                select(Supplier).where(Supplier.company_id == company.id, Supplier.code == code)
            )
        ).scalar_one_or_none()
        if sup is None:
            sup = Supplier(
                company_id=company.id,
                code=code,
                name=name,
                legal_name=legal,
                supplier_type=stype.value,
                license_number=lic,
                contact_name="Demo Account Manager",
                email=f"orders@{code.lower()}.medixora-demo.example",
                phone="+1-555-0200",
                city=city,
                country=country,
                payment_terms_days=terms,
                verification_status=vstatus.value,
                rating_score=rating,
            )
            session.add(sup)
            await session.flush()

            if add_verif:
                session.add(
                    SupplierVerification(
                        company_id=company.id,
                        supplier_id=sup.id,
                        verification_type=VerificationType.GMP_CERTIFICATE.value,
                        certificate_number=lic,
                        issuing_authority="Demo Pharmaceutical Regulatory Board",
                        outcome=VerificationOutcome.PASSED.value,
                        verified_by_user_id=qa_user.id if qa_user else None,
                        expires_at=date(2028, 12, 31),
                        findings="[DEMO] Routine GMP & documentation audit passed with zero critical findings.",
                    )
                )
        supplier_count += 1

    await session.commit()
    return {
        "categories": len(categories),
        "uoms": len(uoms),
        "products": product_count,
        "suppliers": supplier_count,
    }


async def _main() -> None:
    async with AsyncSessionLocal() as session:
        summary = await seed_phase3_demo_data(session)
        print("MEDIXORA Phase 3 Demo Seed Complete:", summary)


if __name__ == "__main__":
    asyncio.run(_main())
