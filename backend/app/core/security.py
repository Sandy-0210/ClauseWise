"""
Passwords: hashing, checking, and the strength rules.

We never store a password — only a bcrypt HASH. A hash is one-way: you can check a password
against it, but you can't turn it back into the password. bcrypt is deliberately SLOW (~0.25 s)
and adds a random SALT to every hash, so:
- two users with the same password get different hashes, and
- an attacker who steals the database can only guess a few passwords per second per account.

(Step 3.3 adds JWT tokens to this file.)
"""

import bcrypt

BCRYPT_ROUNDS = 12  # each +1 doubles the time; 12 ≈ 0.25 s on a laptop

# bcrypt only looks at the first 72 BYTES of a password, and bcrypt 5 rejects longer ones.
# We refuse them up front with a clear message instead of failing inside the hash function.
PASSWORD_MAX_BYTES = 72
PASSWORD_MIN_LENGTH = 8


def password_problems(password: str) -> list[str]:
    """Same rules as the frontend's Register page (frontend/src/services/settings.ts)."""
    problems = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    if not any(ch.isalpha() for ch in password):
        problems.append("a letter")
    if not any(ch.isdigit() for ch in password):
        problems.append("a number")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        problems.append(f"no more than {PASSWORD_MAX_BYTES} bytes")
    return problems


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time check (bcrypt.checkpw), so response timing doesn't reveal how close a guess was."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:  # malformed hash or over-long password
        return False
