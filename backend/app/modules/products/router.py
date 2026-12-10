"""Module 04 — Medicine & Product Management REST APIs (/api/v1/products)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.core.pagination import PaginatedResponse
from app.models.products import Product, ProductCategory, ProductUnit, UnitOfMeasure
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import CurrentUserContext, require_permissions
from app.modules.products.schemas import (
    BarcodeLookupOut,
    ProductCategoryCreate,
    ProductCategoryOut,
    ProductCategoryUpdate,
    ProductCreate,
    ProductOut,
    ProductUnitCreate,
    ProductUnitOut,
    ProductUpdate,
    UnitOfMeasureCreate,
    UnitOfMeasureOut,
)

router = APIRouter(prefix="/products", tags=["Products & Medicine Catalog"])


def _serialize_product(product: Product) -> ProductOut:
    units = [
        ProductUnitOut(
            id=pu.id,
            product_id=pu.product_id,
            uom_id=pu.uom_id,
            uom_code=pu.uom.code,
            uom_name=pu.uom.name,
            conversion_factor=pu.conversion_factor,
            barcode=pu.barcode,
            is_purchase_unit=pu.is_purchase_unit,
            is_sales_unit=pu.is_sales_unit,
        )
        for pu in product.product_units
        if pu.uom is not None
    ]
    return ProductOut(
        id=product.id,
        company_id=product.company_id,
        category_id=product.category_id,
        category_name=product.category.name if product.category else "",
        base_uom_id=product.base_uom_id,
        base_uom_code=product.base_uom.code if product.base_uom else "",
        product_type=product.product_type,
        product_code=product.product_code,
        sku=product.sku,
        barcode=product.barcode,
        generic_name=product.generic_name,
        brand_name=product.brand_name,
        dosage_form=product.dosage_form,
        strength_label=product.strength_label,
        manufacturer_name=product.manufacturer_name,
        storage_condition=product.storage_condition,
        min_storage_temp_c=product.min_storage_temp_c,
        max_storage_temp_c=product.max_storage_temp_c,
        requires_prescription=product.requires_prescription,
        is_controlled_substance=product.is_controlled_substance,
        is_batch_tracked=product.is_batch_tracked,
        reorder_level=product.reorder_level,
        standard_cost=product.standard_cost,
        unit_sell_price=product.unit_sell_price,
        specifications_json=product.specifications_json,
        status=product.status,
        units=units,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def _product_load_options():
    return (
        selectinload(Product.category),
        selectinload(Product.base_uom),
        selectinload(Product.product_units).selectinload(ProductUnit.uom),
    )


# =============================================================================
# PRODUCT CATEGORIES
# =============================================================================
@router.get("/categories", response_model=list[ProductCategoryOut])
async def list_categories(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ProductCategoryOut]:
    rows = (
        await session.execute(
            select(ProductCategory)
            .where(
                ProductCategory.company_id == ctx.company_id,
                ProductCategory.deleted_at.is_(None),
            )
            .order_by(ProductCategory.code.asc())
        )
    ).scalars().all()
    return [ProductCategoryOut.model_validate(r) for r in rows]


@router.post(
    "/categories",
    response_model=ProductCategoryOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    payload: ProductCategoryCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductCategoryOut:
    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(ProductCategory.id).where(
                ProductCategory.company_id == ctx.company_id,
                ProductCategory.code == code,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Product category code '{code}' already exists.")

    if payload.parent_id is not None:
        parent = (
            await session.execute(
                select(ProductCategory.id).where(
                    ProductCategory.id == payload.parent_id,
                    ProductCategory.company_id == ctx.company_id,
                    ProductCategory.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if parent is None:
            raise DomainValidationError("Parent category not found.")

    category = ProductCategory(
        company_id=ctx.company_id,
        parent_id=payload.parent_id,
        code=code,
        name=payload.name.strip(),
        description=payload.description,
    )
    session.add(category)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="product_category",
        entity_id=category.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"code": category.code, "name": category.name},
        request=request,
    )
    await session.commit()
    await session.refresh(category)
    return ProductCategoryOut.model_validate(category)


@router.patch("/categories/{category_id}", response_model=ProductCategoryOut)
async def update_category(
    category_id: UUID,
    payload: ProductCategoryUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductCategoryOut:
    category = (
        await session.execute(
            select(ProductCategory).where(
                ProductCategory.id == category_id,
                ProductCategory.company_id == ctx.company_id,
                ProductCategory.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFoundError("Product category not found.")

    updates = payload.model_dump(exclude_unset=True)
    before = {k: getattr(category, k) for k in updates}
    for field, value in updates.items():
        setattr(category, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="product_category",
        entity_id=category.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(category)
    return ProductCategoryOut.model_validate(category)


# =============================================================================
# UNITS OF MEASURE
# =============================================================================
@router.get("/uoms", response_model=list[UnitOfMeasureOut])
async def list_uoms(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[UnitOfMeasureOut]:
    rows = (
        await session.execute(
            select(UnitOfMeasure)
            .where(
                UnitOfMeasure.company_id == ctx.company_id,
                UnitOfMeasure.deleted_at.is_(None),
            )
            .order_by(UnitOfMeasure.code.asc())
        )
    ).scalars().all()
    return [UnitOfMeasureOut.model_validate(r) for r in rows]


@router.post("/uoms", response_model=UnitOfMeasureOut, status_code=status.HTTP_201_CREATED)
async def create_uom(
    payload: UnitOfMeasureCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UnitOfMeasureOut:
    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(UnitOfMeasure.id).where(
                UnitOfMeasure.company_id == ctx.company_id, UnitOfMeasure.code == code
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Unit of measure code '{code}' already exists.")

    uom = UnitOfMeasure(
        company_id=ctx.company_id,
        code=code,
        name=payload.name.strip(),
        uom_type=payload.uom_type.value,
    )
    session.add(uom)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="unit_of_measure",
        entity_id=uom.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"code": uom.code, "name": uom.name, "uom_type": uom.uom_type},
        request=request,
    )
    await session.commit()
    await session.refresh(uom)
    return UnitOfMeasureOut.model_validate(uom)


# =============================================================================
# PRODUCTS & BARCODE LOOKUP
# =============================================================================
@router.get("", response_model=PaginatedResponse[ProductOut])
async def list_products(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    product_type: Annotated[str | None, Query()] = None,
    category_id: Annotated[UUID | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    storage_condition: Annotated[str | None, Query()] = None,
    requires_prescription: Annotated[bool | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    sort_by: Annotated[Literal["sku", "brand_name", "generic_name", "created_at"], Query()] = "sku",
    sort_order: Annotated[Literal["asc", "desc"], Query()] = "asc",
) -> PaginatedResponse[ProductOut]:
    filters = [Product.company_id == ctx.company_id, Product.deleted_at.is_(None)]
    if product_type:
        filters.append(Product.product_type == product_type.upper())
    if category_id:
        filters.append(Product.category_id == category_id)
    if status_filter:
        filters.append(Product.status == status_filter.upper())
    if storage_condition:
        filters.append(Product.storage_condition == storage_condition.upper())
    if requires_prescription is not None:
        filters.append(Product.requires_prescription == requires_prescription)
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Product.sku.ilike(pattern),
                Product.product_code.ilike(pattern),
                Product.barcode.ilike(pattern),
                Product.generic_name.ilike(pattern),
                Product.brand_name.ilike(pattern),
            )
        )

    sort_col = getattr(Product, sort_by)
    order_clause = sort_col.asc() if sort_order == "asc" else sort_col.desc()

    total = int((await session.execute(select(func.count(Product.id)).where(*filters))).scalar_one())
    rows = (
        await session.execute(
            select(Product)
            .where(*filters)
            .options(*_product_load_options())
            .order_by(order_clause)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return PaginatedResponse[ProductOut].build(
        items=[_serialize_product(r) for r in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.get("/barcode/{barcode}", response_model=BarcodeLookupOut)
async def lookup_by_barcode(
    barcode: str,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BarcodeLookupOut:
    cleaned = barcode.strip()
    product = (
        await session.execute(
            select(Product)
            .where(
                Product.company_id == ctx.company_id,
                Product.barcode == cleaned,
                Product.deleted_at.is_(None),
            )
            .options(*_product_load_options())
        )
    ).scalar_one_or_none()
    if product is not None:
        return BarcodeLookupOut(
            matched_barcode=cleaned,
            matched_on="product",
            conversion_factor=Decimal("1"),
            unit_uom_code=product.base_uom.code,
            product=_serialize_product(product),
        )

    unit = (
        await session.execute(
            select(ProductUnit)
            .where(
                ProductUnit.company_id == ctx.company_id,
                ProductUnit.barcode == cleaned,
            )
            .options(
                selectinload(ProductUnit.uom),
                selectinload(ProductUnit.product).options(*_product_load_options()),
            )
        )
    ).scalar_one_or_none()
    if unit is not None and unit.product is not None and unit.product.deleted_at is None:
        return BarcodeLookupOut(
            matched_barcode=cleaned,
            matched_on="product_unit",
            conversion_factor=unit.conversion_factor,
            unit_uom_code=unit.uom.code,
            product=_serialize_product(unit.product),
        )

    raise NotFoundError(f"No product found for barcode '{cleaned}'.")


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductOut:
    # Verify category & base UoM belong to company
    cat = (
        await session.execute(
            select(ProductCategory.id).where(
                ProductCategory.id == payload.category_id,
                ProductCategory.company_id == ctx.company_id,
                ProductCategory.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if cat is None:
        raise DomainValidationError("Category not found in company.")

    uom = (
        await session.execute(
            select(UnitOfMeasure.id).where(
                UnitOfMeasure.id == payload.base_uom_id,
                UnitOfMeasure.company_id == ctx.company_id,
                UnitOfMeasure.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if uom is None:
        raise DomainValidationError("Base unit of measure not found in company.")

    code = payload.product_code.strip().upper()
    sku = payload.sku.strip().upper()
    barcode = payload.barcode.strip() if payload.barcode else None

    dup_clauses = [Product.product_code == code, Product.sku == sku]
    if barcode:
        dup_clauses.append(Product.barcode == barcode)
    dup = (
        await session.execute(
            select(Product.id).where(Product.company_id == ctx.company_id, or_(*dup_clauses))
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError("Product code, SKU, or barcode already exists.")

    product = Product(
        company_id=ctx.company_id,
        category_id=payload.category_id,
        base_uom_id=payload.base_uom_id,
        product_type=payload.product_type.value,
        product_code=code,
        sku=sku,
        barcode=barcode,
        generic_name=payload.generic_name.strip(),
        brand_name=payload.brand_name.strip(),
        dosage_form=payload.dosage_form,
        strength_label=payload.strength_label,
        manufacturer_name=payload.manufacturer_name,
        storage_condition=payload.storage_condition.value,
        min_storage_temp_c=payload.min_storage_temp_c,
        max_storage_temp_c=payload.max_storage_temp_c,
        requires_prescription=payload.requires_prescription,
        is_controlled_substance=payload.is_controlled_substance,
        is_batch_tracked=payload.is_batch_tracked,
        reorder_level=payload.reorder_level,
        standard_cost=payload.standard_cost,
        unit_sell_price=payload.unit_sell_price,
        specifications_json=payload.specifications_json,
        status=payload.status.value,
    )
    session.add(product)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="product",
        entity_id=product.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={
            "product_code": product.product_code,
            "sku": product.sku,
            "brand_name": product.brand_name,
            "product_type": product.product_type,
        },
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Product).where(Product.id == product.id).options(*_product_load_options())
        )
    ).scalar_one()
    return _serialize_product(reloaded)


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: UUID,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductOut:
    product = (
        await session.execute(
            select(Product)
            .where(
                Product.id == product_id,
                Product.company_id == ctx.company_id,
                Product.deleted_at.is_(None),
            )
            .options(*_product_load_options())
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("Product not found.")
    return _serialize_product(product)


@router.patch("/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductOut:
    product = (
        await session.execute(
            select(Product)
            .where(
                Product.id == product_id,
                Product.company_id == ctx.company_id,
                Product.deleted_at.is_(None),
            )
            .options(*_product_load_options())
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("Product not found.")

    updates = payload.model_dump(exclude_unset=True)
    for enum_field in ("product_type", "storage_condition", "status"):
        if enum_field in updates and updates[enum_field] is not None:
            updates[enum_field] = updates[enum_field].value

    min_t = updates.get("min_storage_temp_c", product.min_storage_temp_c)
    max_t = updates.get("max_storage_temp_c", product.max_storage_temp_c)
    if min_t is not None and max_t is not None and min_t > max_t:
        raise DomainValidationError("min_storage_temp_c cannot exceed max_storage_temp_c")

    before = {k: str(getattr(product, k)) for k in updates}
    for field, value in updates.items():
        setattr(product, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="product",
        entity_id=product.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data={k: str(v) for k, v in updates.items()},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Product).where(Product.id == product.id).options(*_product_load_options())
        )
    ).scalar_one()
    return _serialize_product(reloaded)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    product = (
        await session.execute(
            select(Product).where(
                Product.id == product_id,
                Product.company_id == ctx.company_id,
                Product.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("Product not found.")

    product.deleted_at = datetime.now(UTC)
    product.status = "DISCONTINUED"
    await record_audit(
        session,
        action="DELETE",
        entity_type="product",
        entity_id=product.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"sku": product.sku},
        request=request,
    )
    await session.commit()


@router.post(
    "/{product_id}/units",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_product_unit(
    product_id: UUID,
    payload: ProductUnitCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("products:catalog:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductOut:
    product = (
        await session.execute(
            select(Product).where(
                Product.id == product_id,
                Product.company_id == ctx.company_id,
                Product.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError("Product not found.")

    uom = (
        await session.execute(
            select(UnitOfMeasure).where(
                UnitOfMeasure.id == payload.uom_id,
                UnitOfMeasure.company_id == ctx.company_id,
                UnitOfMeasure.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if uom is None:
        raise DomainValidationError("Unit of measure not found.")

    dup = (
        await session.execute(
            select(ProductUnit.id).where(
                ProductUnit.product_id == product.id,
                ProductUnit.uom_id == payload.uom_id,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError("Conversion unit already defined for this product.")

    barcode = payload.barcode.strip() if payload.barcode else None
    if barcode:
        b_dup = (
            await session.execute(
                select(ProductUnit.id).where(
                    ProductUnit.company_id == ctx.company_id,
                    ProductUnit.barcode == barcode,
                )
            )
        ).scalar_one_or_none()
        if b_dup is not None:
            raise ConflictError(f"Unit barcode '{barcode}' already exists.")

    pu = ProductUnit(
        company_id=ctx.company_id,
        product_id=product.id,
        uom_id=payload.uom_id,
        conversion_factor=payload.conversion_factor,
        barcode=barcode,
        is_purchase_unit=payload.is_purchase_unit,
        is_sales_unit=payload.is_sales_unit,
    )
    session.add(pu)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="product_unit",
        entity_id=pu.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={
            "product_id": product.id,
            "uom_code": uom.code,
            "conversion_factor": str(payload.conversion_factor),
        },
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Product).where(Product.id == product.id).options(*_product_load_options())
        )
    ).scalar_one()
    return _serialize_product(reloaded)
