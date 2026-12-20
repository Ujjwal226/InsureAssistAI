import getpass
import os
from typing import Optional

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.customer import Customer
from app.models.user import User

_password_hasher = PasswordHasher()


def bootstrap_owner(
    db: Session,
    email: str,
    password: str,
    full_name: str = "Initial Owner",
) -> dict[str, int | str | bool]:
    """Create the initial owner user if absent and assign unassigned customers."""
    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("A valid BOOTSTRAP_USER_EMAIL is required.")
    if not password or len(password) < 8:
        raise ValueError("BOOTSTRAP_USER_PASSWORD must be at least 8 characters.")

    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    user_created = False

    if user is None:
        user = User(
            email=normalized_email,
            hashed_password=_password_hasher.hash(password),
            full_name=full_name,
            role="admin",
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.flush()
        user_created = True

    unassigned_customers = (
        db.execute(select(Customer).where(Customer.user_id.is_(None))).scalars().all()
    )
    for customer in unassigned_customers:
        customer.user_id = user.id

    db.commit()
    return {
        "user_created": user_created,
        "user_id": str(user.id),
        "assigned_customers": len(unassigned_customers),
    }


def main(
    email: Optional[str] = None,
    password: Optional[str] = None,
) -> None:
    resolved_email = email or os.environ.get("BOOTSTRAP_USER_EMAIL") or input("Bootstrap email: ")
    resolved_password = (
        password
        or os.environ.get("BOOTSTRAP_USER_PASSWORD")
        or getpass.getpass("Bootstrap password: ")
    )

    with SessionLocal() as db:
        result = bootstrap_owner(db=db, email=resolved_email, password=resolved_password)
        print(
            f"Bootstrap complete: user_created={result['user_created']}, "
            f"assigned_customers={result['assigned_customers']}"
        )


if __name__ == "__main__":
    main()
