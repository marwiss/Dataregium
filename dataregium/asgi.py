# This file was generated with the assistance of an AI coding tool.
"""ASGI entry point for uvicorn: ``uvicorn dataregium.asgi:app``."""

import sys

from dataregium.main import create_app

# A thread that reads a large upload holds the interpreter for this long at a time, and an answer to someone else asks
# for it many times over: Python's own 5 ms became tenths of a second of waiting.
sys.setswitchinterval(0.0005)

app = create_app()
