"""python -m loanpredict: starts the app. With "reset-password" it sets a new password for an account instead."""

import getpass
import os
import sys


def reset_password() -> None:
    from sqlalchemy import delete, select

    from .db import Login, SessionLocal, User
    from .security import hash_password

    with SessionLocal() as db:
        email = input("Email of the account: ").strip().lower()
        user = db.scalar(select(User).where(User.email == email, User.guest.is_(False)))
        if not user:
            sys.exit("There is no account with this email.")
        password = getpass.getpass("New password, at least 8 characters: ")
        if len(password) < 8:
            sys.exit("That is too short. Nothing was changed.")
        user.password_hash = hash_password(password)
        db.execute(delete(Login).where(Login.user_id == user.id))
        db.commit()
    print("Done. Sign in with the new password.")


if __name__ == "__main__":
    if sys.argv[1:] == ["reset-password"]:
        reset_password()
    else:
        import uvicorn

        uvicorn.run("loanpredict.main:app", host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
