from types import SimpleNamespace

import pytest

from app.errors import ApiError
from app.models.releases import ReleaseAction
from app.services.comparison import require_version_increased, version_not_increased


def apk(code: str, sha: str = "a") -> SimpleNamespace:
    return SimpleNamespace(version_code=code, sha256=sha)


RELEASE = SimpleNamespace(action=ReleaseAction.RELEASE)
ROLLBACK = SimpleNamespace(action=ReleaseAction.ROLLBACK)


@pytest.mark.parametrize(
    ("release", "proposed", "baseline", "blocked"),
    [
        (RELEASE, apk("2"), apk("1"), False),  # normal upgrade
        (RELEASE, apk("1"), None, False),  # first install on the device
        (RELEASE, apk("1"), apk("2"), True),  # downgrade
        (RELEASE, apk("2", "new"), apk("2", "old"), True),  # same code, different build
        (RELEASE, apk("2"), apk("2"), False),  # reinstall the identical APK
        (ROLLBACK, apk("1"), apk("2"), False),  # rollback goes back on purpose
        # versionCodeMajor makes codes exceed 2^53; compare as integers, not text.
        (RELEASE, apk("10"), apk("9"), False),
        (RELEASE, apk("9007199254740993"), apk("9007199254740992"), False),
    ],
)
def test_version_not_increased(release, proposed, baseline, blocked) -> None:
    assert version_not_increased(release, proposed, baseline) is blocked


def test_blocked_version_has_its_own_error_code() -> None:
    with pytest.raises(ApiError) as error:
        require_version_increased(SimpleNamespace(policy_warnings=["VERSION_NOT_INCREASED"]))
    assert error.value.body.code == "APK_VERSION_NOT_INCREASED"
    require_version_increased(SimpleNamespace(policy_warnings=["PERMISSIONS_ADDED"]))


def certificate(common_name: str) -> bytes:
    from datetime import UTC, datetime, timedelta

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, common_name),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Android"),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
    ])
    now = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(now).not_valid_after(now + timedelta(days=1))
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.DER)


def test_android_debug_signer_is_recognised() -> None:
    from app.services.apk import certificate_identity

    subject, debug = certificate_identity(certificate("Android Debug"))
    assert debug and "CN=Android Debug" in subject
    assert certificate_identity(certificate("Team Release"))[1] is False
