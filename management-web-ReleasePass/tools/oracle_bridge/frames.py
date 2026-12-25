"""Origin-bound frames for the three-role web; credentials never enter URLs."""

import re
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from tools.card_identifiers import canonical_card_id

FLOWS = {
    "connect",
    "enroll",
    "sign",
    "submit-release",
    "revoke-approval",
    "change-pin",
    "profile-consent",
    "deploy",
    "status",
    "reset-pin",
    "unlock-pin",
    "session",
}


def install_frames(app: FastAPI) -> None:
    assets = Path(__file__).parent / "frame_assets"

    @app.middleware("http")
    async def frame_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if request.url.path == "/card-console/status":
            response.headers["Cache-Control"] = "no-store"
        if request.url.path.startswith("/frame/") or request.url.path.startswith("/frame-assets/"):
            response.headers.update(
                {
                    "Cache-Control": "no-store",
                    "Referrer-Policy": "no-referrer",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": (
                        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                        "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
                        "frame-ancestors http://127.0.0.1:5173 http://localhost:5173; "
                        "form-action 'none'"
                    ),
                }
            )
        return response

    @app.get("/frame/{flow}", include_in_schema=False)
    def frame(flow: str, op: str, request: Request) -> FileResponse:
        if flow not in FLOWS or request.url.hostname not in (
            "127.0.0.1",
            "localhost",
            "testserver",
        ):
            raise HTTPException(404)
        try:
            if flow in ("connect", "change-pin"):
                canonical_card_id(op)
            else:
                UUID(op)
        except ValueError as exc:
            raise HTTPException(422, detail="Invalid operation identifier") from exc
        document = {"session": "session.html", "status": "status.html"}.get(flow, "index.html")
        return FileResponse(assets / document, media_type="text/html")

    @app.get("/frame-assets/fonts/{name}", include_in_schema=False)
    def font_file(name: str) -> FileResponse:
        # Same typeface as the web app, served locally: the frame CSP allows no other origin.
        if not re.fullmatch(r"be-vietnam-pro-(vietnamese|latin-ext|latin)-(400|600|700)-normal\.woff2", name):
            raise HTTPException(404)
        return FileResponse(assets / "fonts" / name, media_type="font/woff2")

    @app.get("/frame-assets/{asset}", include_in_schema=False)
    def asset_file(asset: str) -> FileResponse:
        if asset not in (
            "frame.js", "frame.css", "status.js", "session.js", "pin-input.js", "pin-input.css"
        ):
            raise HTTPException(404)
        folder = assets.parent / "pin_assets" if asset.startswith("pin-input.") else assets
        return FileResponse(
            folder / asset,
            media_type="text/javascript" if asset.endswith(".js") else "text/css",
        )
