"""Sai for Windows.

A voice/text screen agent in the spirit of OpenAI Skydive, built as an
original clean-room Windows implementation. Architecture informed by the
MIT-licensed Freefall project (github.com/walidboulanouar/freefall):
streaming one-action-per-line planner output, a safety gate in front of
the executor, change-gated downscaled screen frames, instant local
commands, and Dry-run / Drive / Guide modes. No Freefall code is copied.
"""

__version__ = "1.0.0"
