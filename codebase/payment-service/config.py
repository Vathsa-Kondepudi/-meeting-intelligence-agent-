# Payment service configuration

PAYMENT_GATEWAY_URL = "https://gateway.internal/payments"

# All active message types for queue_consumer.py
# Add new types here when adding new payment integrations
MESSAGE_TYPES = [
    "PAYMENT",
    # "VENDOR_PAYMENT"  # uncomment when implemented
]

# Retry configuration — applies to all payment types
# Per ADR-007: minimum 3 attempts with exponential backoff
RETRY_CONFIG = {
    "max_attempts": 3,
    "initial_delay": 1,      # seconds
    "backoff_factor": 2,     # exponential: 1s, 2s, 4s
}
