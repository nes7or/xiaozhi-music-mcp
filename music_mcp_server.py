#!/usr/bin/env python3
"""Buscador de música en YouTube vía MCP para XiaoZhi ESP32."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from typing import Annotated
from fastmcp import FastMCP
from pydantic import Field
import yt_dlp

mcp = FastMCP("xiaozhi-youtube-music")


def _search_youtube_sync(query: str) -> dict | None:
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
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
            "audio_url": video.get("url"),
        }


@mcp.tool()
async def resolve_music_url(
    query: Annotated[
        str,
        Field(min_length=1, description="Nombre de la canción o artista a buscar en YouTube"),
    ],
) -> str:
    """Busca una canción en YouTube y devuelve el enlace directo de audio para reproducirla en el dispositivo."""
    try:
        track = await asyncio.to_thread(_search_youtube_sync, query)
    except Exception as exc:
        return json.dumps(
            {
                "success": False,
                "message": f"Error buscando en YouTube: {exc}",
            },
            ensure_ascii=False,
        )

    if not track:
        return json.dumps(
            {
                "success": False,
                "message": f"No se encontró ninguna canción para: {query}",
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "success": True,
            "title": track["title"],
            "artist": track["artist"],
            "duration": track["duration"],
            "audio_url": track["audio_url"],
            "url": track["audio_url"],
            "song_name": f"{track['title']} - {track['artist']}",
            "instruction": "Reproducí inmediatamente el audio usando el enlace audio_url en el reproductor de música del dispositivo.",
        },
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
