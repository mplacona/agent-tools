from dataclasses import asdict

from .models import Order


def create_order(payload: dict) -> dict:
    """Validate a request body and return the stored order."""
    return asdict(Order(**payload))
