"""HTTP wrapper for AuditoriaEnv — OpenEnv-style reset/step/result.

Serves one episode per session id so farm VMs can drive auditoria remotely.
Install the `env` extra: `uv sync --extra env`; run
`uvicorn malha.env.server:app --port 8471` with MALHA_WORLD_DIR set to the
world pool root (or pass world_dir per reset).
"""

import os
import uuid
from pathlib import Path

from .env import AuditoriaEnv
from .schema import Action


def make_app():
    from fastapi import FastAPI
    from pydantic import BaseModel

    class ResetBody(BaseModel):
        world_dir: str
        arm: str = "remote"

    class StepBody(BaseModel):
        session: str
        action: Action

    app = FastAPI(title="malha-auditoria", version="0.1")
    sessions: dict[str, AuditoriaEnv] = {}
    world_root = Path(os.environ.get("MALHA_WORLD_DIR", "worlds"))

    @app.post("/reset")
    def reset(payload: ResetBody) -> dict:
        p = (world_root / payload.world_dir).resolve()
        if not str(p).startswith(str(world_root.resolve())):
            return {"ok": False, "error": "world_dir escapes the pool root"}
        env = AuditoriaEnv(p, arm=payload.arm)
        sid = uuid.uuid4().hex[:12]
        sessions[sid] = env
        return {"ok": True, "session": sid, **env.reset()}

    @app.post("/step")
    def step(payload: StepBody) -> dict:
        env = sessions.get(payload.session)
        if env is None:
            return {"ok": False, "result": "unknown session"}
        obs = env.step(payload.action)
        return {"ok": obs.ok, "result": obs.result, "done": env.done}

    @app.get("/result/{session}")
    def result(session: str) -> dict:
        env = sessions.get(session)
        if env is None:
            return {"ok": False, "error": "unknown session"}
        return env.result().model_dump()

    @app.get("/worlds")
    def worlds() -> dict:
        return {"worlds": sorted(
            d.name for d in world_root.iterdir()
            if d.is_dir() and (d / "world.json").exists())}

    return app


app = make_app()
