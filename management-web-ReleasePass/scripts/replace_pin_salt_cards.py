"""Replace one card interactively; PINs/passwords/tokens are never saved or printed."""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from time import time
from uuid import uuid4

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "backend"), str(REPO.parent)]

from app.config import Settings
from app.security.crypto import decrypt, encrypt

from tools.oracle_bridge.card_replacement import CardReplacement, ReplacementError

DIRECTORY = REPO / ".runtime/card-replacements-v2"


def journal_context(path):
    return ("releasepass.card-replacement.v2:" + path.stem).encode()


def save_journal(path, data, key):
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    with temporary.open("wb") as output:
        output.write(encrypt(key, json.dumps(data).encode(), journal_context(path)))
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)
    if load_journal(path, key) != data:
        raise ReplacementError("Encrypted journal verification failed")


def load_journal(path, key):
    return json.loads(decrypt(key, path.read_bytes(), journal_context(path)))


def require_backup(path):
    if path is None or not path.is_file() or time() - path.stat().st_mtime > 86400:
        raise ReplacementError(
            "A verified full backup manifest from the last 24 hours is required"
        )
    report = json.loads(path.read_text(encoding="utf-8-sig").strip().splitlines()[-1])
    if not report.get("restore_verified") or not report.get("includes_original_nvm"):
        raise ReplacementError(
            "Backup must include Oracle images and pass a restore check"
        )
    if not report.get("files") or any(not Path(p).is_file() for p in report["files"]):
        raise ReplacementError("Backup files are unavailable")


def login(api, username):
    response = api.post(
        "/auth/login",
        json={
            "username": username,
            "password": getpass.getpass(f"Password for {username}: "),
        },
    )
    if response.status_code != 200:
        raise ReplacementError("Login failed; check the account locally")
    return {"Authorization": "Bearer " + response.json()["token"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card-id", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--admin", default="admin")
    parser.add_argument("--recover-source", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-manifest", type=Path)
    args = parser.parse_args()
    if any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"
        for c in args.card_id
    ):
        parser.error("Invalid card ID")
    with (
        httpx.Client(
            base_url="http://127.0.0.1:8001", timeout=60, trust_env=False
        ) as api,
        httpx.Client(
            base_url="http://127.0.0.1:8766", timeout=120, trust_env=False
        ) as bridge,
    ):
        admin = login(api, args.admin)
        source = api.get("/cards/" + args.card_id, headers=admin)
        if source.status_code != 200:
            raise ReplacementError("Source card is unavailable to this administrator")
        card = source.json()
        print(
            json.dumps(
                {
                    "source_card_id": card["id"],
                    "status": card["status"],
                    "new_card_id_and_keys": True,
                    "apply": args.apply,
                }
            )
        )
        if not args.apply:
            return
        require_backup(args.backup_manifest)
        owner = login(api, args.owner)
        me = api.get("/me", headers=owner)
        if (
            me.status_code != 200
            or me.json()["id"] != card["owner_id"]
            or me.json()["is_admin"]
        ):
            raise ReplacementError(
                "The card owner must sign in using their own account"
            )
        DIRECTORY.mkdir(exist_ok=True)
        key = Settings().audit_key_bytes
        path = DIRECTORY / (args.card_id + ".enc")
        if path.exists():
            job = load_journal(path, key)
        else:
            catalog = api.get("/cards/" + args.card_id, headers=admin)
            catalog.raise_for_status()
            slots = bridge.get("/card-console/virtual-cards/list", headers=admin)
            slots.raise_for_status()
            matches = [
                s
                for s in slots.json()["slots"]
                if s.get("card_id") == args.card_id
                and s.get("owner_user_id") == card["owner_id"]
            ]
            if len(matches) != 1:
                raise ReplacementError(
                    "Source image must be indexed before replacement"
                )
            job = {
                "old_card_id": args.card_id,
                "old_slot_id": matches[0]["id"],
                "owner_id": card["owner_id"],
                "username": args.owner,
                "recover_source": args.recover_source,
            }
        save_journal(path, job, key)

        def owner_pin(purpose):
            labels = {
                "source": "Current source-card PIN",
                "recovery": "Choose recovery PIN",
                "replacement": "Choose replacement-card PIN",
            }
            value = getpass.getpass(labels[purpose] + ": ")
            if purpose != "source" and getpass.getpass("Confirm PIN: ") != value:
                raise ReplacementError("PIN confirmation differs")
            return value

        result = CardReplacement(
            api,
            bridge,
            admin,
            owner,
            job,
            lambda saved: save_journal(path, saved, key),
            owner_pin,
        ).run()
        print(
            json.dumps(
                {
                    "completed": True,
                    "old_card_id": result["old_card_id"],
                    "new_card_id": result["new_card_id"],
                    "profile_verified": True,
                    "photo_verified": True,
                    "recovery_ready": True,
                    "history_retained": True,
                }
            )
        )


if __name__ == "__main__":
    try:
        main()
    except (ReplacementError, httpx.HTTPError) as error:
        raise SystemExit(str(error)) from None
