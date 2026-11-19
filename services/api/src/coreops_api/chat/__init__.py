"""The chatbot (Phase 4): router, SQL writer, checked SQL, RAG, answer, grounding, audit.

See docs/plans/phase-4.md. The pipeline is a fixed sequence of plain functions (pipeline.py);
the safety boundary is the database (coreops_core.chat_access, coreops_core.sqlsafe).
"""
