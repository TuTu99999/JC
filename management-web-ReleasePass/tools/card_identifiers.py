"""Safe card identifiers accepted by workstation tools, including legacy cards."""

import re
from uuid import UUID


def canonical_card_id(value: str) -> str:
    if re.fullmatch(r"RP-[0-9]{4}[A-Z]-(?!0000)[0-9]{4}", value):
        return value
    return str(UUID(value))
