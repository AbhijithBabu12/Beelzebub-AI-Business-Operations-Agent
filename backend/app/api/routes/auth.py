from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext, get_business_context, get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import (
    AuditLog,
    Business,
    BusinessMembership,
    InventoryLocation,
    User,
)
from app.schemas.operations import (
    BusinessMemberOut,
    BusinessSummary,
    CreateBusinessRequest,
    InviteMemberRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateBusinessBudgetRequest,
    UserMeResponse,
)

router = APIRouter(prefix="/api/v1", tags=["auth"])


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
    )
    business = Business(
        name=payload.business_name,
        industry=payload.industry,
        currency_code=payload.currency_code.upper(),
        timezone=payload.timezone,
        purchasing_budget=payload.purchasing_budget,
    )
    db.add_all([user, business])
    db.flush()

    db.add(
        BusinessMembership(
            business_id=business.id,
            user_id=user.id,
            role="OWNER",
        )
    )
    db.add(
        InventoryLocation(
            business_id=business.id,
            name="Main Warehouse",
        )
    )
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/auth/me", response_model=UserMeResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserMeResponse:
    rows = db.execute(
        select(Business, BusinessMembership)
        .join(BusinessMembership, BusinessMembership.business_id == Business.id)
        .where(
            BusinessMembership.user_id == current_user.id,
            BusinessMembership.is_active.is_(True),
            Business.is_active.is_(True),
        )
        .order_by(Business.created_at.asc())
    ).all()

    businesses = [
        BusinessSummary(
            id=biz.id,
            name=biz.name,
            industry=biz.industry,
            currency_code=biz.currency_code,
            timezone=biz.timezone,
            purchasing_budget=biz.purchasing_budget,
            role=membership.role,
        )
        for biz, membership in rows
    ]
    return UserMeResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        businesses=businesses,
    )


@router.post("/businesses", response_model=BusinessSummary, status_code=status.HTTP_201_CREATED)
def create_business(
    payload: CreateBusinessRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessSummary:
    business = Business(
        name=payload.name,
        industry=payload.industry,
        currency_code=payload.currency_code.upper(),
        timezone=payload.timezone,
        purchasing_budget=payload.purchasing_budget,
    )
    db.add(business)
    db.flush()

    membership = BusinessMembership(
        business_id=business.id,
        user_id=current_user.id,
        role="OWNER",
    )
    db.add(membership)
    db.add(InventoryLocation(business_id=business.id, name="Main Warehouse"))
    db.commit()
    return BusinessSummary(
        id=business.id,
        name=business.name,
        industry=business.industry,
        currency_code=business.currency_code,
        timezone=business.timezone,
        purchasing_budget=business.purchasing_budget,
        role=membership.role,
    )


@router.patch("/businesses/{business_id}/budget", response_model=BusinessSummary)
def update_business_budget(
    payload: UpdateBusinessBudgetRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> BusinessSummary:
    if ctx.membership.role not in {"OWNER", "ADMIN", "MANAGER"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only OWNER, ADMIN, or MANAGER can update the company purchasing budget.",
        )

    previous_budget = ctx.business.purchasing_budget
    ctx.business.purchasing_budget = payload.purchasing_budget
    db.add(
        AuditLog(
            business_id=ctx.business.id,
            actor_user_id=ctx.user.id,
            actor_type="USER",
            action="BUSINESS_BUDGET_UPDATED",
            entity_type="business",
            entity_id=ctx.business.id,
            previous_state={
                "purchasing_budget": str(previous_budget) if previous_budget is not None else None
            },
            new_state={
                "purchasing_budget": (
                    str(payload.purchasing_budget)
                    if payload.purchasing_budget is not None
                    else None
                )
            },
        )
    )
    db.commit()
    db.refresh(ctx.business)
    return BusinessSummary(
        id=ctx.business.id,
        name=ctx.business.name,
        industry=ctx.business.industry,
        currency_code=ctx.business.currency_code,
        timezone=ctx.business.timezone,
        purchasing_budget=ctx.business.purchasing_budget,
        role=ctx.membership.role,
    )


@router.get("/businesses/{business_id}/members", response_model=list[BusinessMemberOut])
def list_members(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[BusinessMemberOut]:
    rows = db.execute(
        select(BusinessMembership, User)
        .join(User, User.id == BusinessMembership.user_id)
        .where(BusinessMembership.business_id == ctx.business.id)
        .order_by(BusinessMembership.created_at.asc())
    ).all()
    return [
        BusinessMemberOut(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            is_active=membership.is_active,
        )
        for membership, user in rows
    ]


@router.post("/businesses/{business_id}/members", response_model=BusinessMemberOut, status_code=status.HTTP_201_CREATED)
def invite_or_add_member(
    payload: InviteMemberRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> BusinessMemberOut:
    if ctx.membership.role not in {"OWNER", "ADMIN"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only OWNER or ADMIN can invite team members.",
        )

    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None:
        if not payload.password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password is required when creating a new user account.",
            )
        user = User(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
        )
        db.add(user)
        db.flush()

    existing_membership = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.business_id == ctx.business.id,
            BusinessMembership.user_id == user.id,
        )
    )
    if existing_membership is not None:
        existing_membership.role = payload.role
        existing_membership.is_active = True
        membership = existing_membership
    else:
        membership = BusinessMembership(
            business_id=ctx.business.id,
            user_id=user.id,
            role=payload.role,
        )
        db.add(membership)

    db.add(
        AuditLog(
            business_id=ctx.business.id,
            actor_user_id=ctx.user.id,
            actor_type="USER",
            action="BUSINESS_MEMBER_ADDED",
            entity_type="business_membership",
            entity_id=user.id,
            new_state={"email": user.email, "role": payload.role},
        )
    )
    db.commit()
    return BusinessMemberOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        is_active=membership.is_active,
    )
