"""Create the first platform admin (works in production, unlike seed.py).

Usage:  python -m app.create_admin you@example.com "Your Name"
Prints a one-time set-password link (valid 72h). No password is passed on the command line.
"""
import sys

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import User
from .routers.auth import issue_token


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit('Usage: python -m app.create_admin EMAIL "NAME"')
    email, name = sys.argv[1].strip().lower(), sys.argv[2].strip()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            sys.exit("That email already exists.")
        user = User(email=email, name=name, role="platform_admin", org_id=None, active=True)
        db.add(user)
        db.commit()
        issue_token(db, user, "invite")


if __name__ == "__main__":
    main()
