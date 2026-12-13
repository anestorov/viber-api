import asyncio
import os
import secrets

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import viber

API_TOKEN = os.environ.get("API_TOKEN", "")
if len(API_TOKEN) < 16:
    raise SystemExit("Set API_TOKEN (at least 16 characters) in the environment / .env")

app = FastAPI(title="Viber personal-account API")


def auth(request: Request, token: str | None = Query(default=None)):
    header = request.headers.get("authorization", "")
    given = header[7:] if header.lower().startswith("bearer ") else (token or "")
    if not secrets.compare_digest(given, API_TOKEN):
        raise HTTPException(401, "bad or missing token")


class SendRequest(BaseModel):
    phone: str = Field(..., examples=["+359888123456"])
    text: str = Field(..., max_length=7000)


@app.get("/status", dependencies=[Depends(auth)])
async def status():
    """Whether Viber is running, logged in and connected to its servers."""
    return await asyncio.to_thread(viber.status)


@app.post("/send", dependencies=[Depends(auth)])
async def send(req: SendRequest):
    try:
        return await asyncio.to_thread(viber.send_message, req.phone, req.text)
    except viber.ViberError as e:
        raise HTTPException(400, str(e))


@app.get("/screenshot", dependencies=[Depends(auth)])
async def screenshot():
    """See the virtual screen - use it to scan the login QR code or debug."""
    try:
        png = await asyncio.to_thread(viber.screenshot_png)
    except viber.ViberError as e:
        raise HTTPException(500, str(e))
    return Response(png, media_type="image/png")
