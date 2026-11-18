"""Server-side admin commands. Run from the backend folder:

    python -m app.manage make-admin <username>
    python -m app.manage remove-admin <username>
    python -m app.manage list-admins

These change the database directly, so only whoever runs the server can use them. The user has to
log out and back in for a change to take effect, because the admin flag is stored in the login token.
"""

import argparse
import sys

from app import config
from app.db import open_database
from app.services.auth_service import ensure_users_table, list_admins, set_admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage", description="Manage Replayd admin accounts.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("make-admin", "give a user admin access"), ("remove-admin", "remove a user's admin access")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("username")
    commands.add_parser("list-admins", help="show all admin accounts")
    args = parser.parse_args(argv)

    db = open_database(config.DATABASE_URL or config.DB_PATH)
    ensure_users_table(db)

    if args.command == "list-admins":
        admins = list_admins(db)
        print("\n".join(admins) if admins else "No admin accounts.")
        return 0

    grant = args.command == "make-admin"
    if not set_admin(db, args.username, grant):
        print(f"No user named '{args.username}'.", file=sys.stderr)
        return 1
    print(f"{args.username} is {'now' if grant else 'no longer'} an admin. They need to log out and back in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
