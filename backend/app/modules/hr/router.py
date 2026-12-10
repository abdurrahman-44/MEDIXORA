"""Module 13 — Human Resource Management API (Attendance, Leave, Shifts & Payroll)."""

from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.exceptions import DomainValidationError, NotFoundError
from app.models.finance_hr import AttendanceRecord, LeaveRequest, PayrollRecord, ShiftSchedule
from app.models.organization import Employee
from app.modules.auth.dependencies import CurrentUserContext, require_permissions

router = APIRouter(prefix="/hr", tags=["Human Resource Management"])


class AttendanceCreate(BaseModel):
    employee_id: UUID
    work_date: date
    status: str = Field(default="PRESENT")
    hours_worked: Decimal = Field(default=Decimal("8.00"), ge=Decimal("0"), le=Decimal("24"))


class LeaveCreate(BaseModel):
    employee_id: UUID
    leave_type: str = Field(min_length=2, max_length=32)
    start_date: date
    end_date: date
    reason: str | None = None


class LeaveDecisionIn(BaseModel):
    approved: bool


class ShiftCreate(BaseModel):
    employee_id: UUID
    branch_id: UUID | None = None
    shift_date: date
    shift_name: str = Field(min_length=2, max_length=40)
    start_time: str = Field(default="08:00")
    end_time: str = Field(default="16:00")


class PayrollCreate(BaseModel):
    employee_id: UUID
    pay_period: str = Field(min_length=6, max_length=16, description="YYYY-MM")
    base_salary: Decimal = Field(gt=Decimal("0"))
    allowances: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    deductions: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))


class PayrollOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    employee_id: UUID
    pay_period: str
    base_salary: Decimal
    allowances: Decimal
    deductions: Decimal
    net_pay: Decimal
    status: str


@router.post("/attendance", status_code=status.HTTP_201_CREATED)
async def record_attendance(
    payload: AttendanceCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("hr:records:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    rec = AttendanceRecord(
        company_id=ctx.company_id,
        employee_id=payload.employee_id,
        work_date=payload.work_date,
        status=payload.status.upper(),
        hours_worked=payload.hours_worked,
    )
    session.add(rec)
    await session.commit()
    return {"id": str(rec.id), "status": rec.status, "hours_worked": str(rec.hours_worked)}


@router.post("/leaves", status_code=status.HTTP_201_CREATED)
async def request_leave(
    payload: LeaveCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("hr:records:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    if payload.end_date < payload.start_date:
        raise DomainValidationError("Leave end_date cannot precede start_date.")
    req = LeaveRequest(
        company_id=ctx.company_id,
        employee_id=payload.employee_id,
        leave_type=payload.leave_type.upper(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        reason=payload.reason,
        status="PENDING",
    )
    session.add(req)
    await session.commit()
    return {"id": str(req.id), "status": req.status}


@router.post("/leaves/{leave_id}/decide")
async def decide_leave(
    leave_id: UUID,
    payload: LeaveDecisionIn,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("hr:records:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    req = (
        await session.execute(
            select(LeaveRequest).where(
                LeaveRequest.id == leave_id, LeaveRequest.company_id == ctx.company_id
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise NotFoundError("Leave request not found.")
    req.status = "APPROVED" if payload.approved else "REJECTED"
    req.approved_by_user_id = ctx.user.id
    await session.commit()
    return {"id": str(req.id), "status": req.status}


@router.post("/shifts", status_code=status.HTTP_201_CREATED)
async def create_shift_schedule(
    payload: ShiftCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("hr:records:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    shift = ShiftSchedule(
        company_id=ctx.company_id,
        employee_id=payload.employee_id,
        branch_id=payload.branch_id,
        shift_date=payload.shift_date,
        shift_name=payload.shift_name,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    session.add(shift)
    await session.commit()
    return {"id": str(shift.id), "shift_name": shift.shift_name}


@router.post("/payroll", response_model=PayrollOut, status_code=status.HTTP_201_CREATED)
async def process_payroll_record(
    payload: PayrollCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("hr:records:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PayrollOut:
    net_pay = (payload.base_salary + payload.allowances - payload.deductions).quantize(
        Decimal("0.0001")
    )
    if net_pay < Decimal("0"):
        raise DomainValidationError("Net pay cannot be negative.")
    pr = PayrollRecord(
        company_id=ctx.company_id,
        employee_id=payload.employee_id,
        pay_period=payload.pay_period,
        base_salary=payload.base_salary,
        allowances=payload.allowances,
        deductions=payload.deductions,
        net_pay=net_pay,
    )
    session.add(pr)
    await session.commit()
    await session.refresh(pr)
    return PayrollOut.model_validate(pr)


@router.get("/summary")
async def hr_summary(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("hr:records:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    total_emp = int(
        (
            await session.execute(
                select(func.count(Employee.id)).where(
                    Employee.company_id == ctx.company_id, Employee.deleted_at.is_(None)
                )
            )
        ).scalar_one()
    )
    pending_leaves = int(
        (
            await session.execute(
                select(func.count(LeaveRequest.id)).where(
                    LeaveRequest.company_id == ctx.company_id, LeaveRequest.status == "PENDING"
                )
            )
        ).scalar_one()
    )
    payroll_sum = (
        await session.execute(
            select(func.coalesce(func.sum(PayrollRecord.net_pay), 0)).where(
                PayrollRecord.company_id == ctx.company_id
            )
        )
    ).scalar_one()
    return {
        "total_employees": total_emp,
        "pending_leave_requests": pending_leaves,
        "total_payroll_disbursed": str(Decimal(str(payroll_sum)).quantize(Decimal("0.0001"))),
    }
