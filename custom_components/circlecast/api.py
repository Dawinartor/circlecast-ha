"""Small client for the CircleCast device API (the same one the CircleCast app uses).

POST /api/claim          {pin, type: "ha"} -> {deviceId, token, circle: {name}}
GET  /api/device/latest  newest message and running announcement, ETag / 304;
                         ?after=<at> also the messages sent since ("items", server from Patch 72b)
GET  /api/device/image   ?id=<ref> -> the JPEG of a picture message (server from Patch 93)
POST /api/status         {details: true} -> settings (quiet hours), countdown, channels, device
POST /api/device/leave   the device leaves the circle
POST /api/settings       {channels: {<id>: {subscribed, important}}} the channels this device gets
                         (server from Patch 78; /api/status lists them in "channels")
POST /api/device/iot     -> {host, deviceId, key}: own IoT Hub identity for the nudge (server from
                         Patch 80; older servers answer 404)

Nothing here sends a message: Home Assistant only receives.

Errors of the server come as {"error": "<German text>"}; that text is passed on as is.
"""

from __future__ import annotations

import asyncio
from urllib.parse import quote
from dataclasses import dataclass
from typing import Any

import aiohttp

TIMEOUT = aiohttp.ClientTimeout(total=20)


class CircleCastError(Exception):
    """The server refused the request (message = the server's text)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class CircleCastConnectionError(CircleCastError):
    """The server could not be reached."""


class CircleCastAuthError(CircleCastError):
    """401: the device was removed from the circle, the token no longer works."""


@dataclass
class Latest:
    """Answer of GET /api/device/latest (None: unchanged since the last call)."""

    message: dict[str, Any] | None
    announce: dict[str, Any] | None
    items: list[dict[str, Any]] | None = None   # sent since "after", oldest first; None: old server


def kind_of(item: dict[str, Any]) -> str:
    """What a message is: "text", "image" (Patch 93) or "secret" (Patch 133)."""
    if item.get("image"):
        return "image"
    return "secret" if "vault" in item else "text"   # null in "items": secret, without its cables


def normalize_server(url: str) -> str:
    """https://host/ -> https://host (no trailing slash, https added when missing)."""
    url = url.strip().rstrip("/")
    if url and "://" not in url:
        url = "https://" + url
    return url


class CircleCastApi:
    """Calls of one Home Assistant device (deviceId + token)."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        server: str,
        device_id: str | None = None,
        token: str | None = None,
    ) -> None:
        self._session = session
        self._server = normalize_server(server)
        self._device_id = device_id
        self._token = token
        self._etag: str | None = None

    async def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        auth: bool = True,
    ) -> tuple[int, Any, Any]:
        all_headers = dict(headers or {})
        if auth:
            all_headers["Authorization"] = f"Bearer {self._device_id}:{self._token}"
        try:
            async with self._session.request(
                method, self._server + path, json=body, headers=all_headers, timeout=TIMEOUT
            ) as resp:
                data: Any = None
                if resp.status != 304:
                    try:
                        data = await resp.json(content_type=None)   # errors come as JSON too
                    except ValueError:
                        data = None
                if resp.status == 401 and auth:
                    raise CircleCastAuthError(_error_text(data, "Dieses Gerät ist nicht mehr im Circle."), 401)
                if resp.status >= 400:
                    raise CircleCastError(_error_text(data, f"Fehler {resp.status} vom Server."), resp.status)
                return resp.status, data, resp.headers
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CircleCastConnectionError(f"CircleCast nicht erreichbar: {err}") from err

    async def claim(self, pin: str) -> dict[str, Any]:
        """Redeems the PIN from the admin page; returns {deviceId, token, circle}."""
        _, data, _ = await self._request("POST", "/api/claim", {"pin": pin, "type": "ha"}, auth=False)
        if not isinstance(data, dict) or not data.get("deviceId") or not data.get("token"):
            raise CircleCastError("Unerwartete Antwort vom Server.")
        return data

    async def latest(self, after: str | None = None) -> Latest | None:
        """Newest message and running announcement; None while nothing changed (304).
        after: "at" of the newest message seen, to also get the ones sent since (items)."""
        headers = {"If-None-Match": self._etag} if self._etag else None
        path = "/api/device/latest" + (f"?after={quote(after)}" if after else "")
        status, data, resp_headers = await self._request("GET", path, headers=headers)
        if status == 304:
            return None
        self._etag = resp_headers.get("ETag")
        data = data or {}
        items = data.get("items")
        return Latest(message=data.get("message"), announce=data.get("announce"), items=items if isinstance(items, list) else None)

    async def status(self) -> dict[str, Any]:
        """Quiet hours, countdown, channels and circles of this device."""
        _, data, _ = await self._request("POST", "/api/status", {"details": True})
        return data or {}

    async def image(self, ref: str) -> bytes:
        """The JPEG of a picture message; ref: its "image" in latest."""
        try:
            async with self._session.request(
                "GET", f"{self._server}/api/device/image?id={quote(ref)}",
                headers={"Authorization": f"Bearer {self._device_id}:{self._token}"}, timeout=TIMEOUT,
            ) as resp:
                if resp.status != 200:
                    raise CircleCastError(f"Fehler {resp.status} vom Server.", resp.status)
                return await resp.read()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CircleCastConnectionError(f"CircleCast nicht erreichbar: {err}") from err

    async def settings(self, channels: dict[str, dict[str, bool]]) -> dict[str, Any]:
        """Subscribes to channels or not and marks them important: {<id>: {subscribed, important}}."""
        _, data, _ = await self._request("POST", "/api/settings", {"channels": channels})
        return data or {}

    async def iot(self) -> dict[str, Any]:
        """Own IoT Hub identity (created on the first call): {host, deviceId, key}."""
        _, data, _ = await self._request("POST", "/api/device/iot", {})
        if not isinstance(data, dict) or not data.get("host") or not data.get("deviceId") or not data.get("key"):
            raise CircleCastError("Unerwartete Antwort vom Server.")
        return data

    async def leave(self) -> None:
        """Leaves the circle (the token stops working)."""
        await self._request("POST", "/api/device/leave", {})


def _error_text(data: Any, fallback: str) -> str:
    if isinstance(data, dict) and isinstance(data.get("error"), str):
        return data["error"]
    return fallback
