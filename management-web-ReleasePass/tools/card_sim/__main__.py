"""Development card simulator. Run from backend using uv run python ../tools/card_sim."""

import argparse
import json
import sys
from getpass import getpass
from hashlib import sha256
from pathlib import Path
from time import time
from uuid import UUID, uuid4

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

# Also support the documented `python ../tools/card_sim` invocation.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.card_identifiers import canonical_card_id

CARDS = Path(__file__).resolve().parent / ".cards"


def sign(key: ec.EllipticCurvePrivateKey, data: bytes) -> str:
    return key.sign(data, ec.ECDSA(hashes.SHA256())).hex()


def canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def card_file(card_id: str) -> Path:
    return CARDS / f"{canonical_card_id(card_id)}.json"


def save_card(path: Path, data: dict) -> None:
    CARDS.mkdir(exist_ok=True)
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(data), encoding="utf-8")
    pending.replace(path)


def call(client: httpx.Client, method: str, url: str, body: dict | None = None, *, idem_key=None):
    response = client.request(
        method,
        url,
        json=body,
        headers={"Idempotency-Key": idem_key or str(uuid4())},
    )
    if response.is_error:
        raise SystemExit(f"{response.status_code} {response.text}")
    return response.json()


def authenticate(client: httpx.Client, username: str) -> None:
    result = call(client, "POST", "/auth/login", {"username": username, "password": getpass()})
    client.headers["Authorization"] = f"Bearer {result['token']}"


def enroll(client: httpx.Client, args: argparse.Namespace) -> dict:
    enrollment = call(
        client,
        "POST",
        "/cards/enrollments",
        {
            "user_id": args.owner_id,
            "key_validity_days": 365,
            "pin_validity_days": 180,
        },
    )
    key = ec.generate_private_key(ec.SECP256R1())
    card_id = enrollment["card_id"]
    local = {
        "private_scalar": f"{key.private_numbers().private_value:064x}",
        "sign_counter": "0",
        "receipts": [],
    }
    save_card(card_file(card_id), local)
    return call(
        client,
        "POST",
        f"/cards/enrollments/{enrollment['id']}/complete",
        {
            "public_key_hex": key.public_key()
            .public_bytes(
                serialization.Encoding.X962,
                serialization.PublicFormat.UncompressedPoint,
            )
            .hex(),
            "proof_signature_hex": sign(key, bytes.fromhex(enrollment["nonce"])),
        },
    )


def owner_command(client: httpx.Client, args: argparse.Namespace) -> dict | list:
    card_id = canonical_card_id(args.card_id)
    path = card_file(card_id)
    local = json.loads(path.read_text(encoding="utf-8"))
    card = call(client, "GET", f"/cards/{card_id}")
    if args.command == "show":
        return card
    if args.command == "archive":
        receipts = local["receipts"][:32]
        if not receipts:
            return []
        result = call(client, "POST", f"/cards/{card_id}/receipt-archives", {"receipts": receipts})
        local["receipts"] = local["receipts"][len(receipts) :]
        save_card(path, local)
        return result
    version = card["key_version"]
    counter = max(int(local["sign_counter"]), int(card["last_sign_counter"])) + 1
    digest = sha256(
        canonical(
            {
                "domain": "releasepass.card.pin-event.v1",
                "card_id": card_id,
                "key_version": version,
            }
        )
    ).digest()
    key = ec.derive_private_key(int(local["private_scalar"], 16), ec.SECP256R1())
    local["sign_counter"] = str(counter)
    save_card(path, local)
    return call(
        client,
        "POST",
        f"/cards/{card_id}/pin-events",
        {
            "key_version": version,
            "sign_counter": str(counter),
            "signature_hex": sign(key, digest + counter.to_bytes(8, "big")),
        },
    )


def card_private_key(local: dict) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int(local["private_scalar"], 16), ec.SECP256R1())


def sign_challenge(client: httpx.Client, challenge: dict, *, confirm: bool = True) -> dict:
    card_id = challenge["card_id"]
    operation_id = challenge["id"]
    path = card_file(card_id)
    local = json.loads(path.read_text(encoding="utf-8"))
    pending = local.setdefault("pending_decisions", {})
    if operation_id not in pending:
        if len(local["receipts"]) >= 32:
            raise SystemExit("Archive the 32 pending receipts before signing again.")
        descriptor = challenge["descriptor"]
        if pending:
            raise SystemExit("Reconcile the pending card operation first.")
        if challenge["completed_at"] is not None or challenge["expires_at"] <= int(time()):
            raise SystemExit("Signing challenge is no longer open.")
        digest = sha256(canonical(descriptor)).digest()
        if digest.hex() != challenge["descriptor_hash"]:
            raise SystemExit("Challenge descriptor hash mismatch.")
        if confirm:
            print(json.dumps(descriptor, indent=2, ensure_ascii=False))
        if confirm and input("Sign this decision? [y/N] ").strip().lower() != "y":
            raise SystemExit("Signing cancelled.")
        card = call(client, "GET", f"/cards/{card_id}")
        counter = max(int(local["sign_counter"]), int(card["last_sign_counter"])) + 1
        key = card_private_key(local)
        signature = sign(key, digest + counter.to_bytes(8, "big"))
        body = {"sign_counter": str(counter), "signature_hex": signature}
        pending[operation_id] = {"body": body, "key": str(uuid4())}
        local["sign_counter"] = str(counter)
        local["receipts"].append(
            {
                "key_version": challenge["key_version"],
                "descriptor_hash": digest.hex(),
                "sign_counter": str(counter),
                "signature_hex": signature,
            }
        )
        save_card(path, local)
    result = call(
        client,
        "POST",
        f"/signing-challenges/{operation_id}/complete",
        pending[operation_id]["body"],
        idem_key=pending[operation_id]["key"],
    )
    del pending[operation_id]
    save_card(path, local)
    return result



def confirm_profile_change(client: httpx.Client, change_id: str, *, confirm: bool = True) -> dict:
    change_id = str(UUID(change_id))
    endpoint = f"/profile-changes/{change_id}"
    change = call(client, "GET", endpoint)
    descriptor = change["descriptor"]
    card_id = change["card_id"]
    owner = call(client, "GET", "/me")
    if (
        descriptor["domain"] != "releasepass.profile_change.v1"
        or descriptor["card_id"] != card_id
        or descriptor["owner_user_id"] != owner["id"]
    ):
        raise SystemExit("Use the cardholder's session to confirm this profile change.")
    path = card_file(card_id)
    local = json.loads(path.read_text(encoding="utf-8"))
    pending = local.setdefault("pending_profile_changes", {})
    if change_id not in pending:
        if change["status"] != "PENDING" or descriptor["expires_at"] <= int(time()):
            raise SystemExit("Profile change is no longer open.")
        content = {"fields": change["fields"], "photo": change["photo"]}
        digest = sha256(canonical(descriptor)).digest()
        if (
            sha256(canonical(content)).hexdigest() != descriptor["content_hash"]
            or digest.hex() != change["descriptor_hash"]
        ):
            raise SystemExit("Profile change hash mismatch.")
        if confirm:
            print(json.dumps(content, indent=2, ensure_ascii=False))
            if input("Sign this profile change? [y/N] ").strip().lower() != "y":
                raise SystemExit("Signing cancelled.")
        card = call(client, "GET", f"/cards/{card_id}")
        if card["key_version"] != descriptor["key_version"]:
            raise SystemExit("Profile change uses a different card key version.")
        counter = max(int(local["sign_counter"]), int(card["last_sign_counter"])) + 1
        body = {
            "key_version": descriptor["key_version"],
            "sign_counter": str(counter),
            "signature_hex": sign(card_private_key(local), digest + counter.to_bytes(8, "big")),
        }
        pending[change_id] = {"body": body, "key": str(uuid4())}
        local["sign_counter"] = str(counter)
        save_card(path, local)
    result = call(
        client,
        "POST",
        f"{endpoint}/complete",
        pending[change_id]["body"],
        idem_key=pending[change_id]["key"],
    )
    del pending[change_id]
    save_card(path, local)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--user")
    parser.add_argument("--session-token-file", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("login")
    commands.add_parser("enroll").add_argument("owner_id")
    for name in ("show", "archive", "change-pin"):
        commands.add_parser(name).add_argument("card_id")
    commands.add_parser("confirm-profile-change").add_argument("profile_change_id")
    commands.add_parser("sign-challenge").add_argument("challenge_id")
    sign_request = commands.add_parser("sign-request")
    sign_request.add_argument("request_id")
    sign_request.add_argument("card_id")
    revoke = commands.add_parser("revoke-approval")
    revoke.add_argument("approval_id")
    revoke.add_argument("card_id")
    revoke.add_argument("reason")
    args = parser.parse_args()
    if not args.user and not args.session_token_file:
        parser.error("Supply --user or --session-token-file.")
    with httpx.Client(base_url=args.url, timeout=20) as client:
        if args.command != "login" and args.session_token_file is not None:
            token = args.session_token_file.read_text(encoding="utf-8").strip()
            client.headers["Authorization"] = f"Bearer {token}"
        elif args.user:
            authenticate(client, args.user)
        else:
            parser.error("login requires --user.")
        if args.command == "login":
            result = call(client, "GET", "/me")
            if args.session_token_file is not None:
                token = client.headers["Authorization"].split(" ", 1)[1]
                args.session_token_file.write_text(token, encoding="utf-8")
        elif args.command == "enroll":
            result = enroll(client, args)
        elif args.command == "confirm-profile-change":
            result = confirm_profile_change(client, args.profile_change_id)
        elif args.command == "sign-challenge":
            result = sign_challenge(
                client,
                call(client, "GET", f"/signing-challenges/{args.challenge_id}"),
            )
        elif args.command == "sign-request":
            release = call(client, "GET", f"/release-requests/{args.request_id}")
            comparison = call(client, "GET", f"/release-requests/{args.request_id}/comparison")
            print(json.dumps(comparison, indent=2, ensure_ascii=False))
            if input("Acknowledge this APK comparison? [y/N] ").strip().lower() != "y":
                raise SystemExit("Comparison not acknowledged.")
            prefix = "/v2" if release.get("approver_ids") else ""
            endpoint = f"{prefix}/release-requests/{args.request_id}/signing-challenges"
            result = sign_challenge(
                client,
                call(
                    client,
                    "POST",
                    endpoint,
                    {
                        "revision": release["revision"],
                        "card_id": args.card_id,
                        "comparison_version": comparison["comparison_version"],
                        "comparison_ack": True,
                    },
                ),
            )
        elif args.command == "revoke-approval":
            endpoint = f"/approvals/{args.approval_id}/revocation-challenges"
            result = sign_challenge(
                client,
                call(
                    client,
                    "POST",
                    endpoint,
                    {
                        "card_id": args.card_id,
                        "reason": args.reason,
                    },
                ),
            )
        else:
            result = owner_command(client, args)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
