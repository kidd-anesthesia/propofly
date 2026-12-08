"""Root ID <-> Brian index mapping. The ONLY place this conversion happens (CLAUDE.md rule 4).

Implemented in Prompt 01, Phase 2. Unknown IDs must raise KeyError; never skip, filter or .get() them.
"""
