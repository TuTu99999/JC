"""Resumable card replacement. Caller encrypts checkpoints; PINs stay in local RAM."""

import hashlib
import json
from collections.abc import Callable
from typing import Any
from uuid import uuid4


class ReplacementError(RuntimeError):
    pass


class CardReplacement:
    def __init__(
        self,
        api: Any,
        bridge: Any,
        admin: dict,
        owner: dict,
        job: dict,
        save: Callable,
        pin_provider: Callable[[str], str] | None = None,
    ):
        self.api, self.bridge = api, bridge
        self.admin, self.owner, self.job, self.save = admin, owner, job, save
        self.pin_provider = pin_provider

    def checkpoint(self, **values):
        self.job.update(values)
        self.save(self.job)

    def pin(self, purpose):
        if self.pin_provider is None:
            raise ReplacementError(
                "Owner must enter their PIN locally before continuing"
            )
        value = self.pin_provider(purpose)
        valid_length = isinstance(value, str) and (
            6 <= len(value) <= 12 if purpose == "source" else len(value) == 6
        )
        if not valid_length or not value.isascii() or not value.isdigit():
            raise ReplacementError("Owner PIN has an invalid format")
        return value

    def request(self, target, method, path, body=None, *, admin=False):
        headers = dict(self.admin if admin else self.owner)
        if method == "POST":
            # Do not persist a digest that could be used to guess a six-digit PIN.
            suffix = (
                ""
                if target is self.bridge
                else hashlib.sha256(
                    json.dumps(body, sort_keys=True).encode()
                ).hexdigest()
            )
            identity = ("admin" if admin else "owner") + method + path + suffix
            keys = self.job.setdefault("request_keys", {})
            if identity not in keys:
                keys[identity] = str(uuid4())
                self.save(self.job)
            headers["Idempotency-Key"] = keys[identity]
        response = target.request(
            method,
            path,
            headers=headers,
            **({"json": body} if body is not None else {}),
        )
        if response.status_code >= 400:
            data = response.json()
            error = data.get("error", data.get("detail", {}))
            code = (
                error.get("code", "REQUEST_FAILED")
                if isinstance(error, dict)
                else "REQUEST_FAILED"
            )
            raise ReplacementError(
                f"{method} {path}: HTTP {response.status_code} {code}"
            )
        return response.json() if response.content else None

    def local(self, method, path, body=None, *, admin=False):
        data = self.request(
            self.bridge, method, "/card-console/" + path, body, admin=admin
        )
        return data["result"] if path.startswith("bridge/") else data

    def sync_retirement(self):
        self.local(
            "POST",
            "virtual-cards/select",
            {"slot_id": self.job["old_slot_id"]},
            admin=True,
        )
        names = self.local("GET", "bridge/readers", admin=True)["readers"]
        names = [name for name in names if "Oracle" in name]
        if len(names) != 1:
            raise ReplacementError("Exactly one Oracle reader is required")
        self.local("POST", "bridge/connect", {"reader": names[0]}, admin=True)
        if not self.local("POST", "bridge/control/sync", admin=True).get(
            "persisted_on_card"
        ):
            raise ReplacementError("Source revocation is not confirmed on the card")
        self.local("POST", "bridge/disconnect", admin=True)
        self.checkpoint(revocation_synced=True)

    def recover_source(self):
        old = self.job["old_card_id"]
        supported = self.request(
            self.api, "GET", f"/oracle/cards/{old}/recovery-capability"
        )
        if not supported["supported"]:
            raise ReplacementError(
                "Source requires its owner's known PIN; recovery was not provisioned"
            )
        if "recovery_request" not in self.job:
            row = self.request(
                self.api,
                "POST",
                f"/oracle/cards/{old}/pin-recovery-requests",
                {"reason": "Owner requests recovery before card replacement"},
            )
            self.checkpoint(recovery_request=row)
        row = self.job["recovery_request"]
        self.request(
            self.api,
            "POST",
            f"/oracle/pin-recovery-requests/{row['id']}/decision",
            {"expected_version": row["version"], "approve": True},
            admin=True,
        )
        op = self.request(
            self.api, "POST", f"/oracle/pin-recovery-requests/{row['id']}/open", {}
        )
        value = self.pin("recovery")
        self.local("POST", "pin-reset", {"operation_id": op["id"], "pin": value})
        return value

    def export_source(self):
        old = self.job["old_card_id"]
        self.local("POST", "connection/connect", {"card_id": old})
        value = (
            self.recover_source()
            if self.job.get("recover_source")
            else self.pin("source")
        )
        if not self.local("POST", "bridge/verify-pin", {"pin": value})["verified"]:
            raise ReplacementError(
                "Change the expired source PIN before replacing this card"
            )
        profile = self.local("GET", "bridge/profile")["profile"]
        photo = self.local("GET", "bridge/profile/photo")
        archive = self.local("POST", "bridge/receipts/archive")
        storage = self.local("GET", "bridge/storage")
        card = self.request(self.api, "GET", f"/cards/{old}", admin=True)
        if (
            card["last_sign_counter"] != storage["sign_counter"]
            or storage["receipt_count"]
        ):
            raise ReplacementError(
                "Source evidence needs reconciliation before replacement"
            )
        exported = {
            "profile": profile,
            "photo": photo,
            "archive": archive,
            "card": card,
            "counter": storage["sign_counter"],
        }
        self.checkpoint(export=exported)
        return exported

    def run(self):
        job = self.job
        if any(k in job for k in ("new_pin", "old_reset_pin", "balance_grant")):
            raise ReplacementError(
                "Legacy journal needs manual review; it will not be replayed"
            )
        if job.get("done"):
            return job
        actor = self.request(self.api, "GET", "/me")
        if actor["id"] != job["owner_id"] or actor.get("is_admin"):
            raise ReplacementError("Owner session belongs to another account")
        old = job["old_card_id"]
        if not job.get("old_retired"):
            source = self.request(self.api, "GET", f"/cards/{old}", admin=True)
            if source["owner_id"] != job["owner_id"] or (
                source["status"] != "ACTIVE" and not job.get("retirement")
            ):
                raise ReplacementError("Source is not the expected active owner card")
            if "retirement" not in job:
                exported = self.export_source()
                self.local("POST", "release")
                self.checkpoint(
                    retirement={
                        "expected_version": exported["card"]["version"],
                        "expected_sign_counter": exported["counter"],
                        "reason": (
                            "Owner-confirmed replacement; encrypted export and history retained"
                        ),
                    }
                )
            # Verify local input is available before the irreversible retirement step.
            new_pin = self.pin("replacement")
            self.request(
                self.api,
                "POST",
                f"/cards/{old}/replacement",
                job["retirement"],
                admin=True,
            )
            self.checkpoint(old_retired=True)
        else:
            new_pin = self.pin("replacement")
        exported = job["export"]
        if not job.get("revocation_synced"):
            self.sync_retirement()
        if "enrollment" not in job:
            row = self.request(
                self.api,
                "POST",
                "/cards/enrollments",
                {
                    "user_id": job["owner_id"],
                    "pin_validity_days": exported["card"]["pin_validity_days"],
                    "key_validity_days": exported["card"]["key_validity_days"],
                },
            )
            self.checkpoint(enrollment=row)
        enrollment = job["enrollment"]
        if "new_card_id" not in job:
            self.local("POST", "virtual-cards/mine?enrollment_id=" + enrollment["id"])
            readers = self.local("GET", "bridge/readers")["readers"]
            names = [name for name in readers if "Oracle" in name]
            if len(names) != 1:
                raise ReplacementError("Exactly one Oracle reader is required")
            self.local("POST", "bridge/connect", {"reader": names[0]})
            ticket = self.local(
                "POST",
                "bridge/enrollments/prepare-existing",
                {"enrollment_id": enrollment["id"]},
            )
            if ticket["card_id"] != enrollment["card_id"]:
                raise ReplacementError("Replacement enrollment identity differs")
            body = {
                "enrollment_id": enrollment["id"],
                "pin": new_pin,
                "profile": exported["profile"],
            }
            if exported["photo"].get("has_photo"):
                body["photo"] = {
                    k: exported["photo"][k] for k in ("mime_type", "image_base64")
                }
            issued = self.local("POST", "bridge/enrollments/personalize", body)
            if body.get("photo") and not issued.get("photo_stored"):
                raise ReplacementError(
                    "Replacement photo is unconfirmed; resume this journal"
                )
            self.checkpoint(new_card_id=issued["id"])
        new = job["new_card_id"]
        self.local("POST", "connection/connect", {"card_id": new})
        if not self.local("POST", "bridge/verify-pin", {"pin": new_pin})["verified"]:
            raise ReplacementError("Replacement PIN verification failed")
        caps = self.local("GET", "bridge/capabilities")
        if (
            not caps.get("unlimited_signing")
            or caps.get("data_key_model") != "PIN_SALT_WRAPPED_RANDOM_AES"
        ):
            raise ReplacementError(
                "Replacement applet does not support the required key model"
            )
        if self.local("GET", "bridge/profile")["profile"] != exported["profile"]:
            raise ReplacementError(
                "Replacement profile differs; encrypted export retained"
            )
        photo = self.local("GET", "bridge/profile/photo")
        if photo.get("has_photo") != exported["photo"].get("has_photo") or (
            photo.get("has_photo")
            and photo["image_base64"] != exported["photo"]["image_base64"]
        ):
            raise ReplacementError(
                "Replacement photo differs; encrypted export retained"
            )
        if not self.request(
            self.api, "GET", f"/oracle/cards/{new}/recovery-capability"
        )["supported"]:
            raise ReplacementError("Replacement recovery custody is not ready")
        self.local("POST", "release")
        self.checkpoint(done=True)
        return job
