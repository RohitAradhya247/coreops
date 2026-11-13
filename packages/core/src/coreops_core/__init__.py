"""Shared code used by both services/api and services/agents.

Anything both sides need (the LLM provider wrapper, shared types, config
helpers) lives here so the agents never import from the API.
"""
