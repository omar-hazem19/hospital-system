"""Adapter that isolates Werkzeug's password-hashing API behind hash()/verify()."""
from werkzeug.security import check_password_hash, generate_password_hash


class PasswordHasher:
    def hash(self, password):
        return generate_password_hash(password)

    def verify(self, hash, password):
        return check_password_hash(hash, password)


password_hasher = PasswordHasher()
