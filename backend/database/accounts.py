"""Run locally on the Workbench host. Never log or send these codes automatically."""
import argparse

from pydantic import EmailStr, TypeAdapter, ValidationError

from app.features.user.codes import issue
from database import database


def main():
    parser = argparse.ArgumentParser(description="Generate a private account code or an MFA encryption key.")
    parser.add_argument("purpose", choices=["setup", "reset", "key"])
    args = parser.parse_args()
    if args.purpose == "key":
        from cryptography.fernet import Fernet
        print(Fernet.generate_key().decode())
        return
    email = ""
    if args.purpose == "reset":
        try:
            email = TypeAdapter(EmailStr).validate_python(input("Account email: ").strip())
        except ValidationError:
            parser.error("Enter a valid account email.")
    database.init_db()
    try:
        with database.SessionLocal.begin() as db:
            _, raw = issue(db, args.purpose, email)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Private {args.purpose} code (one use, 15 minutes): {raw}")


if __name__ == "__main__":
    main()
