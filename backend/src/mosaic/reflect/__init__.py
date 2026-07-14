"""Reflect — daily analysis of the user's own Claude Code sessions.

Two layers, mirroring the coach's deterministic-score + LLM-narrative split:
``ingest``/``analyzer`` compute every number locally from ~/.claude/projects
transcripts (incrementally, via byte-offset checkpoints); ``pipeline`` sends one
compact digest per day through the configured LLM for interpretation.
"""
