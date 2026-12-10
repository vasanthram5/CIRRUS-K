from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import LicenseLease, LicensePool, Task, utcnow


def available(session: Session, license_name: str) -> int:
    now = utcnow()
    session.execute(delete(LicenseLease).where(LicenseLease.expires_at <= now))
    configured_capacity = get_settings().license_pools.get(license_name, 0)
    pool = session.get(LicensePool, license_name)
    pool_size = pool.capacity if pool else configured_capacity
    leased = (
        session.scalar(
            select(func.count())
            .select_from(LicenseLease)
            .where(LicenseLease.license_name == license_name)
        )
        or 0
    )
    return max(pool_size - leased, 0)


def acquire(session: Session, task: Task, ttl_seconds: int | None = None) -> bool:
    if not task.license_name:
        return True
    existing = session.scalar(select(LicenseLease).where(LicenseLease.task_id == task.id))
    if existing:
        existing.expires_at = utcnow() + timedelta(
            seconds=ttl_seconds or get_settings().task_lease_seconds
        )
        existing.heartbeat_at = utcnow()
        return True
    pool = session.scalar(
        select(LicensePool).where(LicensePool.name == task.license_name).with_for_update()
    )
    if pool is None:
        capacity = get_settings().license_pools.get(task.license_name, 0)
        if capacity <= 0:
            return False
        pool = LicensePool(name=task.license_name, capacity=capacity)
        session.add(pool)
        session.flush()
    if available(session, task.license_name) <= 0:
        return False
    session.add(
        LicenseLease(
            license_name=task.license_name,
            task_id=task.id,
            expires_at=utcnow()
            + timedelta(seconds=ttl_seconds or get_settings().task_lease_seconds),
        )
    )
    return True


def heartbeat(session: Session, task_id: str, ttl_seconds: int | None = None) -> bool:
    lease = session.scalar(select(LicenseLease).where(LicenseLease.task_id == task_id))
    if lease is None:
        return False
    lease.expires_at = utcnow() + timedelta(
        seconds=ttl_seconds or get_settings().task_lease_seconds
    )
    lease.heartbeat_at = utcnow()
    return True


def release(session: Session, task_id: str) -> None:
    session.execute(delete(LicenseLease).where(LicenseLease.task_id == task_id))
