"""Shared rules for user-entered text, including the on-card UTF-8 budget."""

import re
import unicodedata
from typing import Annotated

from pydantic import AfterValidator, StringConstraints


def clean_text(value: str, *, multiline: bool = False) -> str:
    value = unicodedata.normalize("NFC", value.strip())
    if any(
        unicodedata.category(char) in ("Cc", "Cf", "Cs") and not (multiline and char in "\r\n\t")
        for char in value
    ):
        raise ValueError("Không dùng ký tự điều khiển hoặc ký tự ẩn.")
    return value


def email_address(value: str) -> str:
    value = clean_text(value)
    if not value:
        return value
    if len(value) > 254 or value.count("@") != 1:
        raise ValueError("Email không hợp lệ, ví dụ ten@congty.vn.")
    local, domain = value.rsplit("@", 1)
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError("Tên miền email không hợp lệ.") from exc
    if (
        len(local.encode("utf-8")) > 64
        or not re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+", local)
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or "." not in domain
        or any(
            not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
            for part in domain.split(".")
        )
    ):
        raise ValueError("Email không hợp lệ, ví dụ ten@congty.vn.")
    return value


def card_text(maximum: int) -> AfterValidator:
    def validate(value: str) -> str:
        value = clean_text(value)
        if len(value.encode("utf-8")) > maximum:
            raise ValueError(f"Tối đa {maximum} byte UTF-8 khi lưu lên thẻ; hãy rút gọn.")
        return value

    return AfterValidator(validate)


Email = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=254), AfterValidator(email_address)
]
CardName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128), card_text(128)
]
CardEmployeeCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$"
    ),
    card_text(64),
]
CardText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=128), card_text(128)]
CardEmail = Annotated[Email, card_text(128)]
