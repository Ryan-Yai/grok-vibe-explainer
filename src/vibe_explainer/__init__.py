"""Grok-powered code-rendered explainer-video generator.

Every scene is drawn in code (Pillow, frame by frame) — no generated
real people, no photos. Grok (via the xAI OpenAI-compatible API) writes
the storyboard; a built-in local provider works offline for demos.
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
