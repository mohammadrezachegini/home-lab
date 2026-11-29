import functools
import json
import csv
from typing import Optional
from datetime import datetime

_current_user: Optional[str] = None
_roles: dict = {
    "admin": {"add", "remove", "adjust", "export", "import", "view"},
    "viewer": {"view"},
    "manager": {"add", "remove", "adjust", "export", "import", "view"},
}

def login(username: str, role: str = "admin"):
    global _current_user
    _current_user = username
    _roles[username] = _roles.get(role, set())

def logout():
    global _current_user
    _current_user = None
    print("[AUTH] Logged out.")
    
def require_auth(permission: str = "add"):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if _current_user is None:
                raise PermissionError("No user logged in. Call loginn() first.")
            user_perms = _roles.get(_current_user, set())
            if permission not in user_perms:
                raise PermissionError(
                    f"User '{_current_user}' lacks '{permission}' permission."
                )
            return func(*args, **kwargs)
        return wrapper
    return decorator

def validate_restock(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        qty = kwargs.get("quantity")
        if qty is None and len(args) > 3:
            qty = args[2]
        if qty is not None:
            if not isinstance(qty, int):
                raise ValueError("Quantity must be an integer.")
            if qty <= 0:
                raise ValueError("Quantity must be positive.")
        return func(*args, **kwargs)
    return wrapper


class Product: 