import argparse
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models.auth import AuthUser
from app.services.auth import USERNAME_PATTERN, hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a dashboard account.")
    parser.add_argument("username")
    username = parser.parse_args().username.strip().lower()
    if USERNAME_PATTERN.fullmatch(username) is None:
        parser.error("Use 1–64 letters, numbers, periods, underscores, or hyphens, starting with a letter or number.")

    password = getpass("Password: ")
    if not 12 <= len(password) <= 256:
        parser.error("Use a password between 12 and 256 characters.")
    if getpass("Confirm password: ") != password:
        parser.error("Passwords do not match.")

    with SessionLocal() as session:
        session.add(AuthUser(username=username, password_hash=hash_password(password)))
        try:
            session.commit()
        except IntegrityError:
            parser.error("An account with this username already exists.")
    print(f"Created dashboard account: {username}")


if __name__ == "__main__":
    main()

