"""
Dashboard numbers — computed exactly like the Phase 1 page (frontend/src/services/dashboard.ts).

"In force" = not archived, expired or terminated. Why one endpoint instead of four (stats, charts,
activity, deadlines)? The page always needs all of it at once: one request = one loading state and
one round trip. Each part is still its own small query below.
"""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dates import today
from app.models import ActivityLog, Contract, Reminder, User
from app.models.enums import ContractStatus, ReminderStatus
from app.services.contracts import refresh_statuses
from app.services.reminders import reminder_row
from app.services.risks import SEVERITY_ORDER

NOT_IN_FORCE = [ContractStatus.EXPIRED, ContractStatus.TERMINATED, ContractStatus.ARCHIVED]


def dashboard(db: Session, user: User) -> dict:
    refresh_statuses(db, user.id)
    t = today()
    mine = Contract.user_id == user.id
    visible = (mine, Contract.status != ContractStatus.ARCHIVED)
    in_force = (mine, Contract.status.not_in(NOT_IN_FORCE))

    count = lambda *where: db.scalar(select(func.count()).select_from(Contract).where(*where)) or 0  # noqa: E731
    stats = {
        "total_contracts": count(*visible),
        "active_contracts": count(mine, Contract.status.in_([ContractStatus.ACTIVE, ContractStatus.EXPIRING_SOON])),
        "expiring_in_30_days": count(*in_force, Contract.expiry_date.between(t, t + timedelta(days=30))),
        "high_risk_contracts": count(*in_force, Contract.risk_level.in_(["high", "critical"])),
        "open_risks": int(db.scalar(select(func.coalesce(func.sum(Contract.open_risks), 0)).where(*in_force)) or 0),
        "portfolio_value": db.scalar(select(func.coalesce(func.sum(Contract.contract_value), 0)).where(*in_force)) or Decimal(0),
    }

    by_level = dict(db.execute(select(Contract.risk_level, func.count()).where(*in_force).group_by(Contract.risk_level)).all())
    by_type = db.execute(
        select(Contract.contract_type, func.count().label("n"))
        .where(*visible).group_by(Contract.contract_type).order_by(func.count().desc())
    ).all()

    # Next 12 calendar months, starting with this one. Empty months included so the chart has no gaps.
    months = [(t.year + (t.month - 1 + i) // 12, (t.month - 1 + i) % 12 + 1) for i in range(12)]
    expiring = db.execute(
        select(Contract.title, Contract.expiry_date).where(*in_force, Contract.expiry_date >= t).order_by(Contract.expiry_date)
    ).all()
    timeline = []
    for year, month in months:
        titles = [title for title, day in expiring if (day.year, day.month) == (year, month)]
        timeline.append({"month": f"{year}-{month:02d}", "count": len(titles), "titles": titles})

    deadlines = db.execute(
        select(Reminder, Contract.title.label("contract_title"))
        .outerjoin(Contract, Contract.id == Reminder.contract_id)
        .where(Reminder.user_id == user.id, Reminder.status == ReminderStatus.PENDING, Reminder.due_date <= t + timedelta(days=30))
        .order_by(Reminder.due_date, Reminder.id)
    ).all()

    return {
        "stats": stats,
        "risk_distribution": [{"level": level, "count": by_level.get(level, 0)} for level in SEVERITY_ORDER],
        "contracts_by_type": [{"type": row.contract_type, "count": row.n} for row in by_type],
        "expiry_timeline": timeline,
        "upcoming_deadlines": [reminder_row(r.Reminder, r.contract_title) for r in deadlines],
        "needs_attention": db.scalars(
            select(Contract).where(*in_force, Contract.risk_score.is_not(None)).order_by(Contract.risk_score.desc(), Contract.id).limit(5)
        ).all(),
        "recent_activity": db.scalars(
            select(ActivityLog).where(ActivityLog.user_id == user.id)
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(10)
        ).all(),
    }
