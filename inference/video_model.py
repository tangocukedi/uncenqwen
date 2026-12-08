"""MiniMax-H3 Diffusers checkpoint shared by the downloader, API and GPU worker."""

import os
import re
from pathlib import Path
from typing import Literal, get_args

APP_NAME = "studio-minimax-h3"
MODEL_ID = "MiniMaxAI/MiniMax-H3"
REVISION = os.getenv("H3_MODEL_REVISION", "101ecd0aa25532b6443c625340f095a617a2526a")
if not re.fullmatch(r"[a-f0-9]{40}", REVISION):
    raise ValueError("H3_MODEL_REVISION must be a full lowercase commit hash.")
VOLUME_NAME = "studio-minimax-h3-cache"
MOUNT = "/models"
BUNDLE = Path(MOUNT) / REVISION
VideoFrames = Literal[124, 192, 243, 294, 345]
FRAME_OPTIONS = get_args(VideoFrames)
DEFAULT_FRAMES: VideoFrames = 124
FPS = 24
