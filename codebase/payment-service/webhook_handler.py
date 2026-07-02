# DEPRECATED: Do not use for new integrations
# Replaced by queue_consumer.py after Incident #47
# See ADR-003

import requests
from config import PAYMENT_GATEWAY_URL


def handle_payment_webhook(payload: dict):
    """
    Synchronous payment gateway call.
    WARNING: Deprecated. Causes timeout under load.
    """
    response = requests.post(
        PAYMENT_GATEWAY_URL,
        json=payload,
        timeout=30,
    )
    return response.json()
