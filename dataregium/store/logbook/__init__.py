# This file was generated with the assistance of an AI coding tool.
"""The logbook area: what the server notes of itself. The audit log, the request log and the sign-in throttle's
failures; ``postgres`` holds them in PostgreSQL (ADR 0029). What is written and what is never written is
``dataregium.audit``'s, ``dataregium.requestlog``'s and ``dataregium.auth.throttle``'s; the repositories keep it."""
