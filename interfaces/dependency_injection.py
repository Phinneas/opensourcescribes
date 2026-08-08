"""
Composition Root - SINGLE PLACE where all dependencies are wired together.
This is the ONLY place that knows about concrete implementations.

NOTE: The SOLID video pipeline (VideoPipeline/VideoRenderer/VideoAssembler)
was removed in favor of video_automated.py as the sole renderer. The
composition root retains wiring for non-video SOLID components (audio,
graphics, project, services) should they be needed in the future.
"""
from pathlib import Path
from typing import Dict

# Import interfaces
from interfaces.interfaces import (
    IProjectProvider, IAudioGenerator, IGraphicsRenderer,
    ILLMClient, IGitHubClient, IFFmpegExecutor, IDatabaseClient
)

# Import concrete implementations
from components.project.project_manager import ProjectManager
from components.audio.audio_generator import AudioGenerator
from components.graphics.graphics_renderer import GraphicsRenderer
from services.llm_clients import MiniMaxClient, HumeClient
from services.github_client import GitHubClient
from services.ffmpeg_executor import FFmpegExecutor
from core.db import DB


class CompositionRoot:
    """
    Composition root for SOLID component wiring.

    The video pipeline create_video_pipeline() method was removed when the
    SOLID video renderer was superseded by video_automated.py. The non-video
    component wiring below is retained for reference or future use.
    """
