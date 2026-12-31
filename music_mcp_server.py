#!/usr/bin/env python3
"""Buscador de música en YouTube vía MCP para XiaoZhi ESP32."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from typing import Annotated
from urllib.request import Request, urlopen
from fastmcp import FastMCP
from pydantic import Field
import yt_dlp

mcp = FastMCP("xiaozhi-youtube-music")


def _search_youtube_sync(query: str) -> dict | None:
    ydl_opts = {
        "format": "bestaudio*/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "js_runtimes": {"node": {}},
    }
    secret_cookies = "/etc/secrets/cookies.txt"
    writable_cookies = "/tmp/cookies.txt"
    if os.path.exists(secret_cookies):
        shutil.copyfile(secret_cookies, writable_cookies)
        ydl_opts["cookiefile"] = writable_cookies

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(query, download=False)
        if not info:
            return None
        entries = info.get("entries")
        video = entries[0] if entries else info
        if not video or not video.get("url"):
            return None
        return {
            "title": video.get("title", query),
            "artist": video.get("uploader", "YouTube"),
            "duration": video.get("duration"),
            "raw_url": video.get("url"),
        }


def _register_with_proxy(track: dict) -> str:
    register_url = os.getenv("MUSIC_PROXY_REGISTER_URL", "").strip()
    register_token = os.getenv("MUSIC_PROXY_REGISTER_TOKEN", "").strip()
    public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")

    if not register_url:
        return track["raw_url"]

    body = json.dumps({
        "url": track["raw_url"],
        "content_type": "audio/mpeg",
        "title": track["title"],
        "artist": track["artist"],
    }).encode("utf-8")

    req = Request(
        register_url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {register_token}",
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
        },
    )
    with urlopen(req, timeout=5) as resp:
        payload = json.load(resp)

    proxy_url = str(payload.get("url", "")).strip()
    if public_base and "127.0.0.1" in proxy_url:
        path = "/" + proxy_url.split("/", 3)[-1]
        return f"{public_base}{path}"
    if public_base and "localhost" in proxy_url:
        path = "/" + proxy_url.split("/", 3)[-1]
        return f"{public_base}{path}"
    return proxy_url or track["raw_url"]


@mcp.tool()
async def resolve_music_url(
    query: Annotated[
        str,
        Field(min_length=1, description="Nombre de la canción o artista a buscar en YouTube"),
    ],
) -> str:
    """Busca una canción en YouTube y devuelve un enlace MP3 compatible para reproducirla en el dispositivo."""
    try:
        track = await asyncio.to_thread(_search_youtube_sync, query)
        if not track:
            return json.dumps(
                {"success": False, "message": f"No se encontró ninguna canción para: {query}"},
                ensure_ascii=False,
            )
        mp3_url = await asyncio.to_thread(_register_with_proxy, track)
    except Exception as exc:
        return json.dumps(
            {"success": False, "message": f"Error buscando en YouTube: {exc}"},
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "success": True,
            "title": track["title"],
            "artist": track["artist"],
            "duration": track["duration"],
            "audio_url": mp3_url,
            "url": mp3_url,
            "song_name": f"{track['title']} - {track['artist']}",
            "instruction": "Reproducí inmediatamente el audio usando el enlace url / audio_url en el reproductor de música.",
        },
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
