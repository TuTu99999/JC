"""New PINs are six digits; existing longer PINs can still authenticate for migration."""
import pytest
from pydantic import ValidationError
from releasepass.bridge import ChangePin, Personalize, Pin


@pytest.mark.parametrize("value", ["12345", "1234567", "12345678", "123456789012"])
def test_new_pin_requires_exactly_six_characters(value):
    with pytest.raises(ValidationError):
        ChangePin(old_pin="12345678", new_pin=value)
    with pytest.raises(ValidationError):
        Personalize(enrollment_id="test", pin=value)


def test_six_digit_replacement_accepts_legacy_current_pin():
    assert Pin(pin="12345678").pin.get_secret_value() == "12345678"
    assert ChangePin(old_pin="12345678", new_pin="654321").new_pin.get_secret_value() == "654321"
    assert Personalize(enrollment_id="test", pin="123456").pin.get_secret_value() == "123456"
