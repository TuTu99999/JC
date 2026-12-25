"""Validate profile text before the local bridge sends a write to the card."""

import re
import unicodedata


def profile_text(name: str, value: str) -> str:
    text = unicodedata.normalize('NFC', value.strip())
    if any(unicodedata.category(char) in ('Cc', 'Cf', 'Cs') for char in text):
        raise ValueError('Không dùng ký tự điều khiển hoặc ký tự ẩn.')
    maximum = 64 if name == 'employee_code' else 128
    if len(text.encode('utf-8')) > maximum:
        raise ValueError(f'Tối đa {maximum} byte UTF-8 khi ghi lên thẻ.')
    if name in ('display_name', 'employee_code') and not text:
        raise ValueError('Thông tin này không được để trống.')
    if name == 'employee_code' and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]*', text):
        raise ValueError('Mã nhân viên chỉ gồm chữ không dấu, số và dấu . _ / -.')
    if name == 'email' and text:
        if text.count('@') != 1:
            raise ValueError('Email không hợp lệ.')
        local, domain = text.rsplit('@', 1)
        try:
            domain = domain.encode('idna').decode('ascii')
        except UnicodeError as exc:
            raise ValueError('Email không hợp lệ.') from exc
        if (len(local.encode('utf-8')) > 64
                or not re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+", local)
                or local.startswith('.') or local.endswith('.') or '..' in local
                or '.' not in domain
                or any(not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', part)
                       for part in domain.split('.'))):
            raise ValueError('Email không hợp lệ.')
    return text
