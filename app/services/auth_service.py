import hashlib
import os
import hmac

SALT = "school_procurement_system_salt_2026"

def hash_password(password: str) -> str:
    """Hashes a password using PBKDF2 HMAC SHA256 for secure, dependency-free hashing."""
    pwd_bytes = password.encode('utf-8')
    salt_bytes = SALT.encode('utf-8')
    key = hashlib.pbkdf2_hmac('sha256', pwd_bytes, salt_bytes, 100000)
    return key.hex()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain password against the stored hash in constant time."""
    candidate_hash = hash_password(plain_password)
    return hmac.compare_digest(candidate_hash, hashed_password)
