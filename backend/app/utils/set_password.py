"""Emergency password reset, run on the server (for when you can't log in at all).

    docker exec -it nerdtracker-backend python -m app.utils.set_password fabioadmin
    docker exec -it nerdtracker-backend python -m app.utils.set_password someone --admin

Asks for the new password (not echoed), logs that user out everywhere. --admin also makes them admin.
"""
import argparse
import asyncio
import getpass

from app.core.auth import check_password_rules, end_sessions_of, hash_password
from app.db import init_db
from app.models.catalog import utcnow
from app.models.user import User


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("--admin", action="store_true", help="also give this user admin rights")
    args = parser.parse_args()

    await init_db()
    user = await User.find_one(User.username == args.username.strip().lower())
    if not user:
        raise SystemExit(f"No user called {args.username!r}.")
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Again: "):
        raise SystemExit("The passwords don't match.")
    try:
        check_password_rules(password)
    except Exception as e:
        raise SystemExit(getattr(e, "detail", str(e)))
    changes = {"password_hash": await hash_password(password), "password_changed_at": utcnow()}
    if args.admin:
        changes["is_admin"] = True
    await user.set(changes)
    await end_sessions_of(user.id)
    print(f"Password for {user.username} changed{' and made admin' if args.admin else ''}.")


if __name__ == "__main__":
    asyncio.run(main())
