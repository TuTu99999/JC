from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from re import ASCII, fullmatch
from typing import Protocol
from zipfile import ZipFile

from androguard.core.apk import APK  # type: ignore[import-untyped]

from app.errors import ApiError, ErrorCode
from app.security.apk_signatures import verified_certificate


@dataclass(frozen=True)
class ApkMetadata:
    package_name: str
    version_name: str
    version_code: str
    certificate_sha256: str
    permissions: list[str]
    min_sdk: int | None
    target_sdk: int | None


class ApkInspector(Protocol):
    def inspect(self, path: Path) -> ApkMetadata: ...


def parse_version(value: str) -> int:
    parsed = int(value, 16 if value.lower().startswith("0x") else 10)
    if not 0 <= parsed < 2**32:
        raise ValueError("Invalid APK version code")
    return parsed


class AndroguardApkInspector:
    def inspect(self, path: Path) -> ApkMetadata:
        try:
            with ZipFile(path) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)) or names.count("AndroidManifest.xml") != 1:
                    raise ValueError("APK must have one manifest and unique entries")
                if archive.getinfo("AndroidManifest.xml").file_size > 4 * 1024 * 1024:
                    raise ValueError("APK manifest is too large")
                if any(name.lower().endswith(".apk") for name in names):
                    raise ValueError("Nested APK")
            certificate = verified_certificate(path)
            apk = APK(str(path))
            if not apk.is_valid_APK() or apk.get_attribute_value("manifest", "split"):
                raise ValueError("Invalid or split APK")
            if any(cert.dump() != certificate for cert in apk.get_certificates_v1()):
                raise ValueError("APK v1 and v2/v3 signer certificates differ")
            package: str = apk.get_package()
            if len(package) > 255 or not fullmatch(
                r"[a-zA-Z][\w]*(?:\.[a-zA-Z][\w]*)+", package, ASCII
            ):
                raise ValueError("Invalid APK package name")
            version_name: str = apk.get_androidversion_name() or ""
            if version_name.startswith("@"):
                raise ValueError("APK versionName must be a literal")
            minor = parse_version(apk.get_androidversion_code())
            major = parse_version(apk.get_attribute_value("manifest", "versionCodeMajor") or "0")
            version = (major << 32) | minor
            min_sdk = apk.get_min_sdk_version()
            target_sdk = apk.get_target_sdk_version()
            return ApkMetadata(
                package_name=package,
                version_name=version_name,
                version_code=str(version),
                certificate_sha256=sha256(certificate).hexdigest(),
                permissions=sorted(set(apk.get_permissions())),
                min_sdk=int(min_sdk) if min_sdk else None,
                target_sdk=int(target_sdk) if target_sdk else None,
            )
        except Exception as exc:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid single-signer APK.") from exc


def certificate_identity(der: bytes) -> tuple[str, bool]:
    """Signer subject, and whether it is the per-machine Android debug key ("CN=Android Debug")."""
    from cryptography import x509
    from cryptography.x509.oid import NameOID

    subject = x509.load_der_x509_certificate(der).subject
    names = [str(item.value) for item in subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    return subject.rfc4514_string(), "Android Debug" in names
