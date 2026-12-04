"""YouTube Tool - Strumenti per navigare, trascrivere e analizzare video YouTube."""

from youtube_tool.navigate import search, channel_videos, playlist_videos, video_info, related
from youtube_tool.transcript import get_transcript
from youtube_tool.visual import describe_video

__all__ = [
    'search',
    'channel_videos',
    'playlist_videos',
    'video_info',
    'related',
    'get_transcript',
    'describe_video',
]

__version__ = '1.0.0'

