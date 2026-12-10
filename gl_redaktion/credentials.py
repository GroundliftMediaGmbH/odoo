"""Password verification independent of Werkzeug version."""
import hashlib
import hmac
import secrets

ITERATIONS = 600_000


def password_digest(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, ITERATIONS)
    return 'pbkdf2-sha256$%d$%s$%s' % (ITERATIONS, salt.hex(), digest.hex())


def verify_digest(stored, password):
    try:
        algorithm, rounds, salt, digest = stored.split('$')
        rounds = int(rounds)
        if algorithm != 'pbkdf2-sha256' or not 100_000 <= rounds <= 2_000_000:
            return False
        salt, expected = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(salt) != 16 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, rounds)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, AttributeError, UnicodeError):
        return False
