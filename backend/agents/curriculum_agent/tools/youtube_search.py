import os
from typing import Any

import requests
from pydantic import BaseModel, Field


class YouTubeSearchInput(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    max_results: int = Field(default=3, ge=1, le=5)


class YouTubeCandidate(BaseModel):
    video_id: str
    title: str
    channel_name: str = ""
    thumbnail_url: str = ""
    video_url: str
    description: str = ""


class YouTubeDiscoveryError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def require_youtube_api_key() -> None:
    if not os.getenv("YOUTUBE_API_KEY", "").strip():
        raise YouTubeDiscoveryError(
            "youtube_api_key_missing",
            "Set YOUTUBE_API_KEY to enable curriculum-agent YouTube discovery.",
        )


def _failure_message(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        body = {}
    error = body.get("error", {}) if isinstance(body, dict) else {}
    errors = error.get("errors", []) if isinstance(error, dict) else []
    reasons = {
        item.get("reason")
        for item in errors
        if isinstance(item, dict) and isinstance(item.get("reason"), str)
    }

    if "accessNotConfigured" in reasons:
        return "YouTube Data API v3 is not enabled for the Google Cloud project associated with this key."
    if reasons & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"}:
        return "YouTube Data API quota is exhausted or rate-limited. Check the project's quota in Google Cloud Console."
    if reasons & {"ipRefererBlocked", "refererBlocked"}:
        return "Google rejected the YouTube API key because its application restrictions do not match this backend."
    if "keyInvalid" in reasons:
        return "Google rejected the YouTube API key. Verify the key and its API restrictions."
    return f"YouTube Data API rejected the request (HTTP {response.status_code}). Check API enablement, key restrictions, and quota."


def discover_youtube_videos(query: str, max_results: int = 3) -> list[dict[str, Any]]:
    """Discover real YouTube videos through the official Data API."""
    params = YouTubeSearchInput(query=query, max_results=max_results)
    require_youtube_api_key()
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    try:
        response = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "key": api_key,
                "q": params.query,
                "part": "snippet",
                "type": "video",
                "videoEmbeddable": "true",
                "maxResults": params.max_results,
            },
            timeout=12,
        )
    except requests.RequestException as exc:
        raise YouTubeDiscoveryError(
            "youtube_api_unavailable",
            f"YouTube API request failed ({type(exc).__name__}). Check backend connectivity.",
        ) from None
    if not response.ok:
        raise YouTubeDiscoveryError("youtube_api_request_rejected", _failure_message(response))
    candidates: list[dict[str, Any]] = []
    for item in response.json().get("items", []):
        video_id = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        if not video_id:
            continue
        candidate = YouTubeCandidate(
            video_id=video_id,
            title=snippet.get("title", ""),
            channel_name=snippet.get("channelTitle", ""),
            thumbnail_url=snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
            video_url=f"https://www.youtube.com/watch?v={video_id}",
            description=snippet.get("description", ""),
        )
        candidates.append(candidate.model_dump())
    return candidates
