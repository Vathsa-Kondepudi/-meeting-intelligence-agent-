# Active payment service handler
# All new payment integrations go here
# See ADR-003

import time

import requests

from config import MESSAGE_TYPES, PAYMENT_GATEWAY_URL, RETRY_CONFIG


def process_payment(message: dict):
    """Handler for PAYMENT message type."""
    return _call_gateway_with_retry(message["payload"])


# --- ADD NEW HANDLERS BELOW THIS LINE ---
# To add a new payment type:
# 1. Add the type string to MESSAGE_TYPES in config.py
# 2. Add a handler function here following the same pattern
# 3. Register it in consume() below


def consume(message: dict):
    """
    Main consumer. Routes messages to correct handler.
    Retry logic applied automatically via _call_gateway_with_retry.
    """
    msg_type = message.get("type")

    if msg_type not in MESSAGE_TYPES:
        raise ValueError(f"Unknown message type: {msg_type}")

    if msg_type == "PAYMENT":
        return process_payment(message)

    # VENDOR_PAYMENT handler goes here (not yet implemented)


def _call_gateway_with_retry(payload: dict):
    """
    Calls payment gateway with retry logic.
    Config: RETRY_CONFIG in config.py
    """
    attempts = 0
    delay = RETRY_CONFIG["initial_delay"]

    while attempts < RETRY_CONFIG["max_attempts"]:
        try:
            response = requests.post(
                PAYMENT_GATEWAY_URL,
                json=payload,
                timeout=10,
            )
            response.raise_for_status()
            return response.json()
        except Exception:
            attempts += 1
            if attempts == RETRY_CONFIG["max_attempts"]:
                raise
            time.sleep(delay)
            delay *= RETRY_CONFIG["backoff_factor"]
