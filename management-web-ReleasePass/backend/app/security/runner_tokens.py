from typing import Annotated

from fastapi import Depends, Security
from fastapi.security import APIKeyHeader
from sqlalchemy import select

from app.models.inventory import Runner
from app.security.tokens import Database, auth_invalid, token_hash

runner_header = APIKeyHeader(name="X-Runner-Token", auto_error=False)


def authenticate_runner(
    db: Database,
    token: Annotated[str | None, Security(runner_header)],
) -> Runner:
    if token is None:
        raise auth_invalid()
    runner = db.scalar(select(Runner).where(Runner.token_hash == token_hash(token), Runner.active))
    if runner is None:
        raise auth_invalid()
    return runner


RunnerIdentity = Annotated[Runner, Depends(authenticate_runner)]
