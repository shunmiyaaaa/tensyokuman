"""Local administration. No endpoint can grant admin rights."""

import argparse

from sqlalchemy import select

from .config import PREVIEW
from .db import SessionLocal
from .models import Account, Audit, Control


def init():
    with SessionLocal() as db:
        if db.get(Control, 1) is None:
            db.add(Control(id=1))
            db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init", "grant", "revoke"])
    parser.add_argument("id", type=int, nargs="?")
    args = parser.parse_args()
    if args.command == "init":
        from alembic import command
        from alembic.config import Config

        command.upgrade(Config("alembic.ini"), "head")
        init()
    else:
        if PREVIEW:
            raise SystemExit("Preview mode")
        with SessionLocal() as db:
            user = db.scalar(select(Account).filter_by(id=args.id))
            if user is None:
                raise SystemExit("Unknown account ID")
            user.admin = args.command == "grant"
            db.add(Audit(action=f"cli.{args.command} #{user.id}"))
            db.commit()
