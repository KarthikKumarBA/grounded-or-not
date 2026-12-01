"""Three example answers against a fictional retailer's return policy."""

RETURN_POLICY = (
    "Customers can request returns within 21 days of delivery. "
    "Items must be unused. "
    "Shipping fees are not refunded."
)

EXAMPLES = (
    (
        "Fully supported",
        RETURN_POLICY,
        "Customers can request returns within 21 days of delivery; items must be unused.",
    ),
    (
        "No supported claims",
        RETURN_POLICY,
        "Shipping fees are refunded. Refunds arrive in 5 days.",
    ),
    (
        "Mixed support",
        RETURN_POLICY,
        "Items must be unused, and customers must include a printed receipt. "
        "Customers can request returns within 45 days of delivery.",
    ),
)
