import re
import unicodedata

SECRET = re.compile(
    r"(?i)((?:authorization|cookie|set-cookie|password|passwd|pin|old_pin|new_pin|"
    r"api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|private[_ -]?key)"
    r"[\"']?\s*[:=]\s*)[^\r\n,;}]+"
)


def redact(value: str, limit: int = 65536) -> str:
    value = unicodedata.normalize("NFC", value[:limit])
    value = re.sub(
        r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----",
        "[ĐÃ CHE KHÓA]",
        value,
        flags=re.S,
    )
    value = SECRET.sub(r"\1[ĐÃ CHE]", value)
    value = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [ĐÃ CHE]", value)
    value = re.sub(r"\bsk-[A-Za-z0-9_-]{8,}\b", "[ĐÃ CHE KHÓA API]", value)
    value = re.sub(
        r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[ĐÃ CHE TOKEN]", value
    )
    value = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[ĐÃ CHE EMAIL]", value)
    return "".join(c for c in value if c in "\n\t" or ord(c) >= 32)
