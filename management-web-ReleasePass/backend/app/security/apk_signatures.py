"""Verify the whole-file signature on a single-signer APK (Android schemes v2/v3)."""

from hashlib import new as new_hash
from mmap import ACCESS_READ, mmap
from pathlib import Path
from struct import pack, pack_into, unpack_from

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import dsa, ec, padding, rsa

APK_V2 = 0x7109871A
APK_V3 = 0xF05368C0
APK_V31 = 0x1B93AD61
CHUNK_SIZE = 1 << 20
ZIP_EOCD = b"PK\x05\x06"
SIGNING_MAGIC = b"APK Sig Block 42"
ALGORITHMS = {
    0x0101: ("rsa-pss", hashes.SHA256),
    0x0102: ("rsa-pss", hashes.SHA512),
    0x0103: ("rsa-pkcs1", hashes.SHA256),
    0x0104: ("rsa-pkcs1", hashes.SHA512),
    0x0201: ("ec", hashes.SHA256),
    0x0202: ("ec", hashes.SHA512),
    0x0301: ("dsa", hashes.SHA256),
}


class Fields:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.offset = 0

    def take(self, size: int) -> bytes:
        end = self.offset + size
        if end > len(self.data):
            raise ValueError("Truncated APK signature")
        value = self.data[self.offset : end]
        self.offset = end
        return value

    def number(self) -> int:
        return int.from_bytes(self.take(4), "little")

    def value(self) -> bytes:
        return self.take(self.number())

    def pairs(self, *, raw: bool = False) -> dict[int, bytes]:
        pairs = {}
        while self.offset < len(self.data):
            record = Fields(self.value())
            identifier = record.number()
            if identifier in pairs:
                raise ValueError("Duplicate APK signature field")
            pairs[identifier] = record.take(len(record.data) - 4) if raw else record.value()
            record.finish()
        return pairs

    def finish(self) -> None:
        if self.offset != len(self.data):
            raise ValueError("Unexpected APK signature data")


def zip_offsets(raw: mmap) -> tuple[int, int]:
    minimum = max(0, len(raw) - 65557)
    candidate = len(raw)
    while (candidate := raw.rfind(ZIP_EOCD, minimum, candidate)) >= 0:
        if candidate + 22 > len(raw):
            continue
        disk, directory_disk, disk_entries, entries, size, offset, comment = unpack_from(
            "<4H2IH",
            raw,
            candidate + 4,
        )
        if candidate + 22 + comment != len(raw):
            continue
        if disk or directory_disk or disk_entries != entries or offset + size != candidate:
            raise ValueError("Invalid APK central directory")
        return offset, candidate
    raise ValueError("APK has no ZIP directory")


def signing_blocks(raw: mmap, directory: int) -> tuple[int, dict[int, bytes]]:
    if directory < 32 or raw[directory - 16 : directory] != SIGNING_MAGIC:
        raise ValueError("APK requires a v2 or v3 whole-file signature")
    size = unpack_from("<Q", raw, directory - 24)[0]
    start = directory - size - 8
    if size < 24 or start < 0 or unpack_from("<Q", raw, start)[0] != size:
        raise ValueError("Invalid APK signing block size")
    offset = start + 8
    limit = directory - 24
    blocks = {}
    while offset < limit:
        if limit - offset < 12:
            raise ValueError("Truncated APK signing block")
        pair_size, identifier = unpack_from("<QI", raw, offset)
        end = offset + 8 + pair_size
        if pair_size < 4 or end > limit or identifier in blocks:
            raise ValueError("Invalid APK signing block entry")
        blocks[identifier] = raw[offset + 12 : end]
        offset = end
    return start, blocks


def chunked_digest(
    raw: mmap,
    start: int,
    directory: int,
    eocd_offset: int,
    algorithm: str,
) -> bytes:
    eocd = bytearray(raw[eocd_offset:])
    pack_into("<I", eocd, 16, start)
    digests = []
    for section_start, section_end in ((0, start), (directory, eocd_offset)):
        for offset in range(section_start, section_end, CHUNK_SIZE):
            chunk = raw[offset : min(offset + CHUNK_SIZE, section_end)]
            digests.append(new_hash(algorithm, b"\xa5" + pack("<I", len(chunk)) + chunk).digest())
    digests.append(new_hash(algorithm, b"\xa5" + pack("<I", len(eocd)) + eocd).digest())
    return new_hash(algorithm, b"\x5a" + pack("<I", len(digests)) + b"".join(digests)).digest()


def validate_signature(
    algorithm_id: int,
    public_key: bytes,
    signature: bytes,
    signed_data: bytes,
) -> str:
    scheme, hash_type = ALGORITHMS[algorithm_id]
    digest = hash_type()
    key = serialization.load_der_public_key(public_key)
    if scheme.startswith("rsa") and isinstance(key, rsa.RSAPublicKey):
        pss = padding.PSS(mgf=padding.MGF1(digest), salt_length=digest.digest_size)
        key.verify(
            signature, signed_data, pss if scheme == "rsa-pss" else padding.PKCS1v15(), digest
        )
    elif scheme == "ec" and isinstance(key, ec.EllipticCurvePublicKey):
        key.verify(signature, signed_data, ec.ECDSA(digest))
    elif scheme == "dsa" and isinstance(key, dsa.DSAPublicKey):
        key.verify(signature, signed_data, digest)
    else:
        raise ValueError("APK public key type differs from its signature algorithm")
    return digest.name


def verify_block(
    block: bytes,
    *,
    v3: bool,
    other_scheme_present: bool,
    digests_by_name: dict[str, bytes],
    raw: mmap,
    offsets: tuple[int, int, int],
) -> bytes:
    envelope = Fields(block)
    sequence = Fields(envelope.value())
    envelope.finish()
    signer = Fields(sequence.value())
    sequence.finish()  # ReleasePass accepts exactly one signer per scheme.
    signed_data = signer.value()
    sdk_bounds = (signer.number(), signer.number()) if v3 else None
    signatures = Fields(signer.value()).pairs()
    public_key = signer.value()
    signer.finish()
    supported = [identifier for identifier in signatures if identifier in ALGORITHMS]
    if not supported:
        raise ValueError("No supported APK signature algorithm")
    digest_names = {
        identifier: validate_signature(identifier, public_key, signatures[identifier], signed_data)
        for identifier in supported
    }
    fields = Fields(signed_data)
    signed_digests = Fields(fields.value()).pairs()
    certificates = Fields(fields.value())
    certificate_bytes = certificates.value()
    certificate = x509.load_der_x509_certificate(certificate_bytes)
    if (
        certificate.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        != public_key
    ):
        raise ValueError("APK signer certificate does not match its public key")
    if v3 and (fields.number(), fields.number()) != sdk_bounds:
        raise ValueError("APK signer SDK range does not match its signature")
    attributes = Fields(fields.value()).pairs(raw=True)
    if (
        fields.offset < len(fields.data)
        and fields.take(len(fields.data) - fields.offset) != b"\0" * 4
    ):
        raise ValueError("Unexpected data after APK signer attributes")
    if 0x3BA06F8C in attributes:
        raise ValueError("APK certificate rotation is unsupported")
    if attributes.get(0xBEEFF00D) == pack("<I", 3) and not other_scheme_present:
        raise ValueError("Required APK v3 signature is missing")
    if list(signatures) != list(signed_digests):
        raise ValueError("APK signature algorithms do not match the protected digests")
    for identifier, name in digest_names.items():
        if name not in digests_by_name:
            digests_by_name[name] = chunked_digest(raw, *offsets, name)
        if signed_digests[identifier] != digests_by_name[name]:
            raise ValueError("APK signature does not match the file contents")
    return certificate_bytes


def verified_certificate(path: Path) -> bytes:
    with path.open("rb") as stream, mmap(stream.fileno(), 0, access=ACCESS_READ) as raw:
        directory, eocd = zip_offsets(raw)
        start, blocks = signing_blocks(raw, directory)
        if APK_V31 in blocks:
            raise ValueError("APK v3.1 rotation is unsupported")
        digests: dict[str, bytes] = {}
        certificates = {
            verify_block(
                blocks[identifier],
                v3=identifier == APK_V3,
                other_scheme_present=APK_V3 in blocks,
                digests_by_name=digests,
                raw=raw,
                offsets=(start, directory, eocd),
            )
            for identifier in (APK_V2, APK_V3)
            if identifier in blocks
        }
        if len(certificates) != 1:
            raise ValueError("APK must have one consistent signer across supported signatures")
        return certificates.pop()
