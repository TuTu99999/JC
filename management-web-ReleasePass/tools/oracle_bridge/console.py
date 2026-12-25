"""Browser UI for the local card application; PIN never reaches the web backend."""

import hmac
import json
import threading
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4, uuid5

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, SecretStr, field_validator
from starlette.concurrency import run_in_threadpool
from tools.card_identifiers import canonical_card_id
from tools.oracle_bridge.monitor import operation_trace
from tools.oracle_bridge.recovery import install_recovery
from tools.oracle_bridge.status import install_status
from tools.oracle_bridge.unlock import install_unlock


class ConsoleLogin(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=1024)


class NewCardSlot(BaseModel):
    model_config = {"extra": "forbid"}
    operation_id: UUID
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")


class SelectCardSlot(BaseModel):
    model_config = {"extra": "forbid"}
    slot_id: str = Field(
        pattern=r"^(original|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
    )


class ConnectOwnCard(BaseModel):
    model_config = {"extra": "forbid"}
    card_id: str | None = None  # None: the caller's single ACTIVE card

    @field_validator("card_id")
    @classmethod
    def valid_card_id(cls, value: str | None) -> str | None:
        return None if value is None else canonical_card_id(value)


class SubmissionPin(BaseModel):
    model_config = {"extra": "forbid"}
    pin: SecretStr = Field(min_length=6, max_length=6)

    @field_validator("pin")
    @classmethod
    def valid_pin(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw.isascii() or not raw.isdigit():
            raise ValueError("PIN phải gồm đúng 6 chữ số.")
        return value


def install_console(
    app: FastAPI,
    backend: Any,
    pairing: str,
    provider: dict[str, Any],
    runner: Any = None,
) -> None:
    assets = Path(__file__).parent / "console_assets"
    app.state.persistent_connections = True
    # Every card operation still goes through the unchanged bridge checks.
    shared = {
        ("GET", "readers"),
        ("POST", "connect"),
        ("POST", "disconnect"),
        ("GET", "session"),
        ("GET", "capabilities"),
        ("GET", "storage"),
    }
    personal = {
        ("POST", "verify-pin"),
        ("POST", "change-pin"),
        ("GET", "profile"),
        ("POST", "profile"),
        ("POST", "profile/sync"),
        ("POST", "profile/change"),
        ("GET", "signing-state"),
        ("GET", "profile/photo"),
        ("POST", "receipts/archive"),
    }
    approver = {
        ("POST", "decisions/sign"),
    }
    admin = {
        ("POST", "admin/profile/read"),
        ("POST", "admin/profile"),
        ("POST", "enrollments/prepare"),
        ("POST", "control/sync"),
    }
    # Admin, or a new cardholder on an enrollment they opened (enforced by backend/bridge).
    enrollment = {
        ("POST", "enrollments/prepare-existing"),
        ("POST", "enrollments/personalize"),
    }

    def local(request: Request, *, embedding: bool = False) -> None:
        if request.url.hostname not in ("localhost", "127.0.0.1", "testserver"):
            raise HTTPException(403, detail={"code": "HOST_FORBIDDEN"})
        origin = request.headers.get("origin")
        # localhost and 127.0.0.1 are different browser sites. Loading the
        # public iframe document is safe; CSP restricts its embedding parents.
        # API calls never use this exception and remain strictly same-origin.
        if (
            embedding
            and request.method == "GET"
            and request.headers.get("sec-fetch-dest") == "iframe"
            and request.headers.get("sec-fetch-mode") == "navigate"
            and origin in (None, "http://localhost:5173", "http://127.0.0.1:5173")
        ):
            return
        if (origin and not hmac.compare_digest(origin, str(request.base_url).rstrip("/"))) or (
            request.headers.get("sec-fetch-site") == "cross-site"
        ):
            raise HTTPException(403, detail={"code": "ORIGIN_FORBIDDEN"})

    def remote(method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response: httpx.Response = backend.request(method, path, **kwargs)
            return response
        except httpx.HTTPError:
            raise HTTPException(503, detail={"code": "BACKEND_UNAVAILABLE"}) from None

    def checked(response: httpx.Response) -> Any:
        if response.is_error:
            body = response.json()
            raise HTTPException(
                response.status_code, detail=body.get("error", body.get("detail", {}))
            )
        return response.json() if response.content else None

    def identity(request: Request) -> tuple[dict[str, str], dict[str, Any]]:
        local(request)
        authorization = request.headers.get("authorization", "")
        if not authorization.startswith("Bearer "):
            raise HTTPException(401, detail={"code": "AUTH_REQUIRED"})
        headers = {"Authorization": authorization}
        user = checked(remote("GET", "/oracle/me", headers=headers))
        if not user.get("active"):
            raise HTTPException(403, detail={"code": "ACCOUNT_DISABLED"})
        if not user.get("is_admin") and not is_cardholder(user) and not is_deployer(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        # Any authenticated use by this login (e.g. a reloaded page) keeps its card.
        cancel_pending_release(authorization)
        return headers, user

    def is_approver(user: dict[str, Any]) -> bool:
        return any(m["role"] == "APPROVER" for m in user.get("memberships", []))

    def is_cardholder(user: dict[str, Any]) -> bool:
        return any(m["role"] in ("DEVELOPER", "APPROVER") for m in user.get("memberships", []))

    def target(request: Request) -> Any:
        from tools.oracle_bridge.runtime_pool import request_bridge

        return request_bridge(app, request.headers.get("authorization", ""))

    def observe(info: dict[str, Any], request: Request) -> None:
        pool = getattr(app.state, "runtime_pool", None)
        if pool:
            pool.observe(info, request.headers.get("authorization", ""))
        else:
            app.state.card_slots.observe(info)

    install_status(app, identity)
    install_recovery(app, backend, identity, checked)
    install_unlock(app, backend, identity, checked)

    def is_deployer(user: dict[str, Any]) -> bool:
        return any(m["role"] == "APPROVER" for m in user.get("memberships", []))

    async def payload(request: Request) -> dict[str, Any]:
        raw = await request.body()
        if len(raw) > 65536:
            raise HTTPException(413, detail={"code": "PAYLOAD_TOO_LARGE"})
        try:
            result = json.loads(raw) if raw else {}
        except (ValueError, UnicodeDecodeError):
            raise HTTPException(422, detail={"code": "VALIDATION_ERROR"}) from None
        if not isinstance(result, dict):
            raise HTTPException(422, detail={"code": "VALIDATION_ERROR"})
        return result

    async def card_call(
        request: Request, method: str, path: str, body: Any = None
    ) -> httpx.Response:
        # No origin is forwarded: this is a trusted same-process call after the
        # console's stricter same-origin check. Pairing stays on the laptop server.
        headers = {
            "Authorization": request.headers.get("authorization", ""),
            "X-Bridge-Token": pairing,
        }
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=target(request)),
            base_url="http://127.0.0.1",
        ) as client:
            return await client.request(
                method,
                path,
                headers=headers,
                **({"json": body} if body is not None else {}),
            )

    @app.middleware("http")
    async def console_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if request.url.path.startswith("/card-console"):
            response.headers.update(
                {
                    "Cache-Control": "no-store",
                    "Referrer-Policy": "no-referrer",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'none'; script-src 'self'; "
                    "style-src 'self'; "
                    "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
                    "frame-ancestors http://127.0.0.1:5173 http://localhost:5173; "
                    "form-action 'self'",
                }
            )
        return response

    @app.get("/card-console", include_in_schema=False)
    def page(request: Request) -> FileResponse:
        local(request, embedding=True)
        return FileResponse(assets / "index.html", media_type="text/html")

    @app.get("/card-console/{asset}", include_in_schema=False)
    def asset_file(asset: str, request: Request) -> FileResponse:
        local(request)
        if asset not in ("console.js", "console.css", "pin-input.js", "pin-input.css"):
            raise HTTPException(404)
        folder = assets.parent / "pin_assets" if asset.startswith("pin-input.") else assets
        return FileResponse(
            folder / asset,
            media_type=("text/javascript" if asset.endswith(".js") else "text/css"),
        )

    @app.post("/card-console/login", include_in_schema=False)
    def login(request: Request, body: ConsoleLogin) -> JSONResponse:
        local(request)
        response = remote(
            "POST",
            "/auth/login",
            json={
                "username": body.username,
                "password": body.password.get_secret_value(),
            },
        )
        if response.is_error:
            return JSONResponse(
                response.json(),
                status_code=response.status_code,
                headers={"Retry-After": response.headers.get("Retry-After", "1")},
            )
        data = response.json()
        headers = {"Authorization": "Bearer " + data["token"]}
        try:
            user = checked(remote("GET", "/oracle/me", headers=headers))
            if not user.get("active") or not (
                user.get("is_admin") or is_cardholder(user) or is_deployer(user)
            ):
                raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        except HTTPException:
            remote("POST", "/auth/logout", headers=headers)
            raise
        return JSONResponse(data | {"user": user, "provider": provider})

    @app.post("/card-console/logout", include_in_schema=False)
    async def logout(request: Request) -> JSONResponse:
        local(request)
        release = getattr(target(request).state, "disconnect_owned", None)
        if release:
            release(request.headers.get("authorization", ""))
        else:
            await card_call(request, "POST", "/disconnect")
        await run_in_threadpool(
            remote,
            "POST",
            "/auth/logout",
            headers={"Authorization": request.headers.get("authorization", "")},
        )
        return JSONResponse({"logged_out": True})

    @app.get("/card-console/auth/context", include_in_schema=False)
    def auth_context(request: Request) -> Any:
        _, user = identity(request)
        return {"user": user, "provider": provider}

    @app.post("/card-console/release", include_in_schema=False)
    def release_reader(request: Request) -> Any:
        local(request)
        release = getattr(target(request).state, "disconnect_owned", None)
        if release:
            release(request.headers.get("authorization", ""))
        return {"released": True}

    # Tab closed or reloaded (pagehide). A reload's new page reads status within seconds
    # and cancels; a closed tab never returns, so its card is released for other logins.
    app.state.release_grace = 15.0
    pending_release: dict[str, threading.Timer] = {}
    pending_lock = threading.Lock()

    def cancel_pending_release(authorization: str) -> None:
        with pending_lock:
            timer = pending_release.pop(sha256(authorization.encode()).hexdigest(), None)
        if timer:
            timer.cancel()

    @app.post("/card-console/release-soon", include_in_schema=False)
    def release_soon(request: Request) -> Any:
        local(request)
        authorization = request.headers.get("authorization", "")
        digest = sha256(authorization.encode()).hexdigest()

        def fire() -> None:
            with pending_lock:
                if pending_release.get(digest) is not timer:
                    return
                del pending_release[digest]
            from tools.oracle_bridge.runtime_pool import request_bridge

            release = getattr(request_bridge(app, authorization).state, "disconnect_owned", None)
            if release:
                release(authorization)

        cancel_pending_release(authorization)
        timer = threading.Timer(app.state.release_grace, fire)
        timer.daemon = True
        with pending_lock:
            pending_release[digest] = timer
        timer.start()
        return {"release_after_seconds": app.state.release_grace}

    @app.post("/card-console/end-operation", include_in_schema=False)
    def end_operation(request: Request) -> Any:
        local(request)
        end = getattr(target(request).state, "end_card_operation", None)
        if end:
            end(request.headers.get("authorization", ""))
        return {"ended": True}

    @app.get("/card-console/connection/status", include_in_schema=False)
    def connection(request: Request) -> Any:
        identity(request)
        with target(request).state.card_lock:
            state = target(request).state.bridge
            same_login = (
                state.get("login")
                == sha256(request.headers.get("authorization", "").encode()).hexdigest()
            )
            if not same_login or not state.get("info"):
                return {"connected": False}
            info = state["info"]
            return {
                "connected": True,
                "card_id": info["card_id"] if info.get("personalized") else None,
                "owner_user_id": info["user_id"] if info.get("personalized") else None,
                "reader_name": getattr(state["transport"], "reader", None),
            }

    @app.post("/card-console/connection/connect", include_in_schema=False)
    async def connect_own_card(request: Request, body: ConnectOwnCard) -> Any:
        headers, user = await run_in_threadpool(identity, request)
        if not is_cardholder(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        if body.card_id is None:
            mine = checked(
                await run_in_threadpool(lambda: remote("GET", "/me/cards", headers=headers))
            )
            active = [row["id"] for row in mine if row.get("status") == "ACTIVE"]
            if len(active) != 1:
                raise HTTPException(409, detail={"code": "CARD_IMAGE_NOT_INDEXED"})
            body.card_id = active[0]
        card_id = str(body.card_id)
        registry = checked(
            await run_in_threadpool(lambda: remote("GET", "/cards/" + card_id, headers=headers))
        )
        if registry.get("owner_id") != user["id"]:
            raise HTTPException(403, detail={"code": "CARD_OWNER_MISMATCH"})
        if registry.get("status") != "ACTIVE":
            raise HTTPException(409, detail={"code": "CARD_REVOKED"})
        manager = getattr(app.state, "card_slots", None)
        if manager is None:
            raise HTTPException(503, detail={"code": "VIRTUAL_CARDS_UNAVAILABLE"})
        slot_id = manager.owned_slot(card_id, user["id"])
        try:
            await run_in_threadpool(
                manager.activate, slot_id, request.headers.get("authorization", ""), user["id"]
            )
        except (OSError, RuntimeError):
            raise HTTPException(503, detail={"code": "CARD_RUNTIME_FAILED"}) from None
        readers = checked(await card_call(request, "GET", "/readers", None))
        names = [
            name
            for name in readers["readers"]
            if name.startswith("Oracle Java Card PCSC Reader ")
            or name == "Oracle JCDK Simulator - ReleasePass web V3 (SDK socket)"
        ]
        if len(names) != 1:
            raise HTTPException(409, detail={"code": "ORACLE_READER_NOT_FOUND"})
        result = checked(await card_call(request, "POST", "/connect", {"reader": names[0]}))
        if result.get("card_id") != card_id or result.get("user_id") != user["id"]:
            await card_call(request, "POST", "/disconnect", {})
            raise HTTPException(409, detail={"code": "CARD_OWNER_MISMATCH"})
        observe(result, request)
        result["reader_name"] = names[0]
        return result

    @app.api_route(
        "/card-console/bridge/{action:path}",
        methods=["GET", "POST"],
        include_in_schema=False,
    )
    async def operation(action: str, request: Request) -> JSONResponse:
        _, user = await run_in_threadpool(identity, request)
        command = (request.method, action)
        if command in shared and not (user.get("is_admin") or is_cardholder(user)):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        if command not in shared | personal | approver | admin | enrollment:
            raise HTTPException(404, detail={"code": "OPERATION_NOT_ALLOWED"})
        if (
            (command in admin and not user.get("is_admin"))
            or (command in enrollment and not (user.get("is_admin") or is_cardholder(user)))
            or (command in personal and not is_cardholder(user))
            or (command in approver and not is_approver(user))
        ):
            raise HTTPException(403, detail={"code": "FORBIDDEN"})
        body = await payload(request) if request.method == "POST" else None
        events: list[dict[str, Any]] = []
        context = operation_trace.set(events)
        try:
            response = await card_call(request, request.method, "/" + action, body)
            data = response.json()
            if response.is_success and action in {"connect", "enrollments/personalize"}:
                manager = getattr(app.state, "card_slots", None)
                if manager is not None:
                    if action == "connect":
                        observe(data, request)
                    else:
                        # Personalization leaves the cached pre-enrollment
                        # identity stale. Read APDU identity again before
                        # binding this image to the newly issued card.
                        snapshot = checked(await card_call(request, "GET", "/session"))
                        if snapshot.get("card_id") == data.get("id") and snapshot.get(
                            "user_id"
                        ) == data.get("owner_id"):
                            observe(snapshot, request)
            return JSONResponse(
                {"result": data, "events": events}, status_code=response.status_code
            )
        finally:
            operation_trace.reset(context)

    def owned_job(request: Request, deployment_id: UUID) -> tuple[dict[str, str], dict[str, Any]]:
        headers, user = identity(request)
        if not is_deployer(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        job = checked(remote("GET", f"/deployments/{deployment_id}", headers=headers))
        release = checked(remote("GET", f"/release-requests/{job['request_id']}", headers=headers))
        if job["prepared_by"] != user["id"] or not any(
            m["role"] == "APPROVER" and m["project_id"] == release["project_id"]
            for m in user["memberships"]
        ):
            raise HTTPException(403, detail={"code": "OPERATOR_MISMATCH"})
        return headers, job

    @app.get("/card-console/context/{flow}/{operation_id}", include_in_schema=False)
    def frame_context(flow: str, operation_id: UUID, request: Request) -> Any:
        headers, user = identity(request)
        if flow == "submit-release":
            return checked(remote("GET", f"/submission-challenges/{operation_id}", headers=headers))
        if flow == "profile-consent":
            change = checked(remote("GET", f"/profile-changes/{operation_id}", headers=headers))
            if change["descriptor"]["owner_user_id"] != user["id"]:
                raise HTTPException(403, detail={"code": "CARD_OWNER_MISMATCH"})
            return change
        if flow in ("sign", "revoke-approval"):
            return checked(
                remote("GET", f"/oracle/signing-challenges/{operation_id}", headers=headers)
            )
        raise HTTPException(404)

    @app.post("/card-console/submissions/{operation_id}/sign", include_in_schema=False)
    async def submit_release_with_card(
        operation_id: UUID,
        request: Request,
        body: SubmissionPin,
    ) -> Any:
        headers, _ = await run_in_threadpool(identity, request)
        context = checked(
            await run_in_threadpool(
                lambda: remote("GET", f"/submission-challenges/{operation_id}", headers=headers)
            )
        )
        proof = checked(
            await card_call(
                request,
                "POST",
                "/submissions/sign",
                {
                    "challenge_id": str(operation_id),
                    "pin": body.pin.get_secret_value(),
                },
            )
        )
        # Keep proof and PIN inside the local frame/bridge. A retry after a lost
        # response uses the same key; the backend commits signature + submit together.
        response = checked(
            await run_in_threadpool(
                lambda: remote(
                    "POST",
                    f"/release-requests/{context['request_id']}/{context['action']}",
                    headers={**headers, "Idempotency-Key": "developer-submit:" + str(operation_id)},
                    json=proof,
                )
            )
        )
        return {"submitted": response["status"] == "PENDING_APPROVAL"}

    @app.get("/card-console/runner/{deployment_id}", include_in_schema=False)
    def runner_preview(deployment_id: UUID, request: Request) -> Any:
        _, job = owned_job(request, deployment_id)
        return job

    @app.post("/card-console/runner/{deployment_id}/run", include_in_schema=False)
    def runner_start(deployment_id: UUID, request: Request) -> Any:
        headers, job = owned_job(request, deployment_id)
        if job["status"] != "PREPARED":
            raise HTTPException(409, detail={"code": "RUNNER_ATTEMPT_REQUIRES_RECONCILIATION"})
        executor = runner or getattr(app.state, "console_runner", None)
        if executor is None:
            raise HTTPException(503, detail={"code": "LOCAL_RUNNER_NOT_CONFIGURED"})
        return executor(job, headers["Authorization"].removeprefix("Bearer "))

    @app.get("/card-console/users/list", include_in_schema=False)
    def users(request: Request, all_accounts: bool = False) -> Any:
        headers, user = identity(request)
        if not user.get("is_admin"):
            raise HTTPException(403, detail={"code": "ADMIN_REQUIRED"})
        accounts = checked(remote("GET", "/users", headers=headers))
        if all_accounts:
            return [
                {
                    "id": account["id"],
                    "username": account["username"],
                    "active": account["active"],
                }
                for account in accounts
            ]
        existing_cards = checked(remote("GET", "/cards", headers=headers))
        already_issued = {card["owner_id"] for card in existing_cards if card["status"] == "ACTIVE"}
        eligible: set[str] = set()
        for project in checked(remote("GET", "/projects", headers=headers)):
            members = checked(remote("GET", f"/projects/{project['id']}/members", headers=headers))
            eligible.update(
                member["id"]
                for member in members
                if set(member["roles"]) & {"APPROVER", "DEVELOPER"}
            )
        return [
            account
            for account in accounts
            if account["active"]
            and account["id"] in eligible
            and account["id"] not in already_issued
        ]

    def slots_manager(request: Request) -> tuple[Any, dict[str, Any]]:
        _, user = identity(request)
        if not user.get("is_admin"):
            raise HTTPException(403, detail={"code": "ADMIN_REQUIRED"})
        manager = getattr(app.state, "card_slots", None)
        if manager is None:
            raise HTTPException(503, detail={"code": "VIRTUAL_CARDS_UNAVAILABLE"})
        return manager, user

    @app.get("/card-console/virtual-cards/list", include_in_schema=False)
    def virtual_cards(request: Request) -> Any:
        manager, _ = slots_manager(request)
        result = manager.list()
        pool = getattr(app.state, "runtime_pool", None)
        if pool:
            result["active"] = pool.routes.get(
                sha256(request.headers.get("authorization", "").encode()).hexdigest(),
                "original",
            )
        return result

    @app.post("/card-console/virtual-cards/create", include_in_schema=False)
    def create_virtual_card(request: Request, body: NewCardSlot) -> Any:
        manager, user = slots_manager(request)
        try:
            return manager.create(str(body.operation_id), body.name.strip(), user["id"])
        except (OSError, RuntimeError):
            raise HTTPException(503, detail={"code": "CARD_RUNTIME_FAILED"}) from None

    @app.post("/card-console/virtual-cards/mine", include_in_schema=False)
    def own_blank_card(request: Request, enrollment_id: UUID | None = None) -> Any:
        """First login: create (idempotently) and load this account's own blank card."""
        _, user = identity(request)
        if user.get("is_admin") or not is_cardholder(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        if enrollment_id is not None:
            # Backend verifies the opener/session; permits recovery of a lost personalization reply.
            checked(
                remote(
                    "POST",
                    f"/oracle/cards/enrollments/{enrollment_id}/prepare",
                    headers={"Authorization": request.headers.get("authorization", "")},
                )
            )
        elif not user.get("card_activation_required") or user.get("activation_card_id"):
            raise HTTPException(409, detail={"code": "CARD_ALREADY_ISSUED"})
        manager = getattr(app.state, "card_slots", None)
        if manager is None:
            raise HTTPException(503, detail={"code": "VIRTUAL_CARDS_UNAVAILABLE"})
        # A replacement gets a fresh image; retries of that replacement reuse its port.
        headers = {"Authorization": request.headers.get("authorization", "")}
        cards = checked(remote("GET", "/me/cards", headers=headers))
        retired = sorted(
            (c for c in cards if c["status"] == "REVOKED"),
            key=lambda c: (c.get("revoked_at") or 0, c["id"]),
        )
        generation = ":" + retired[-1]["id"] if retired else ""
        slot_id = str(uuid5(UUID(user["id"]), "releasepass-own-card" + generation))
        try:
            manager.create(slot_id, user["username"], user["id"])
            return manager.activate(slot_id, request.headers.get("authorization", ""))
        except (OSError, RuntimeError):
            raise HTTPException(503, detail={"code": "CARD_RUNTIME_FAILED"}) from None

    @app.post("/card-console/virtual-cards/select", include_in_schema=False)
    def select_virtual_card(request: Request, body: SelectCardSlot) -> Any:
        manager, _ = slots_manager(request)
        try:
            return manager.activate(body.slot_id, request.headers.get("authorization", ""))
        except (OSError, RuntimeError):
            raise HTTPException(503, detail={"code": "CARD_RUNTIME_FAILED"}) from None

    @app.get("/card-console/requests/{request_id}", include_in_schema=False)
    def request_details(request_id: UUID, request: Request) -> Any:
        headers, user = identity(request)
        if not is_approver(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        release = checked(remote("GET", f"/release-requests/{request_id}", headers=headers))
        comparison = checked(
            remote("GET", f"/release-requests/{request_id}/comparison", headers=headers)
        )
        return {"release": release, "comparison": comparison}

    @app.post("/card-console/signing/prepare", include_in_schema=False)
    async def prepare_signing(request: Request) -> Any:
        headers, user = await run_in_threadpool(identity, request)
        if not is_approver(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        body = await payload(request)
        try:
            request_id = UUID(body["request_id"])
            revision = int(body["revision"])
        except (KeyError, ValueError, TypeError):
            raise HTTPException(422, detail={"code": "VALIDATION_ERROR"}) from None
        if body.get("comparison_ack") is not True:
            raise HTTPException(422, detail={"code": "COMPARISON_ACK_REQUIRED"})
        session = checked(await card_call(request, "GET", "/session"))
        if not session.get("backend_authenticated"):
            raise HTTPException(401, detail={"code": "CARD_AUTH_REQUIRED"})
        release = checked(
            await run_in_threadpool(
                remote, "GET", f"/release-requests/{request_id}", headers=headers
            )
        )
        prefix = "/v2" if release.get("approver_ids") else ""
        challenge = checked(
            await run_in_threadpool(
                remote,
                "POST",
                f"{prefix}/release-requests/{request_id}/signing-challenges",
                headers=headers | {"Idempotency-Key": str(uuid4())},
                json={
                    "revision": revision,
                    "card_id": session["card_id"],
                    "comparison_version": body.get("comparison_version"),
                    "comparison_ack": True,
                },
            )
        )
        descriptor = checked(
            await run_in_threadpool(
                remote,
                "GET",
                f"/oracle/signing-challenges/{challenge['id']}",
                headers=headers,
            )
        )
        return {"challenge": challenge, "descriptor": descriptor}

    @app.post("/card-console/revocation/prepare", include_in_schema=False)
    async def prepare_revocation(request: Request) -> Any:
        headers, user = await run_in_threadpool(identity, request)
        if not is_approver(user):
            raise HTTPException(403, detail={"code": "APPROVER_REQUIRED"})
        body = await payload(request)
        try:
            approval_id = UUID(body["approval_id"])
        except (KeyError, ValueError, TypeError):
            raise HTTPException(422, detail={"code": "VALIDATION_ERROR"}) from None
        session = checked(await card_call(request, "GET", "/session"))
        if not session.get("backend_authenticated"):
            raise HTTPException(401, detail={"code": "CARD_AUTH_REQUIRED"})
        challenge = checked(
            await run_in_threadpool(
                remote,
                "POST",
                f"/approvals/{approval_id}/revocation-challenges",
                headers=headers | {"Idempotency-Key": str(uuid4())},
                json={"card_id": session["card_id"], "reason": body.get("reason", "")},
            )
        )
        descriptor = checked(
            await run_in_threadpool(
                remote,
                "GET",
                f"/oracle/signing-challenges/{challenge['id']}",
                headers=headers,
            )
        )
        return {"challenge": challenge, "descriptor": descriptor}
