# pipelines

Empty in Phase 0. Phase 1 adds:

- the Olist load script (CSV → `raw` schema)
- the dbt project (`staging` → `intermediate` → `marts`)

Phase 4 adds the chunking and embedding script for the documents in `docs/`.

`docs/` holds the synthetic company documents used for RAG (refund policy,
shipping SOP, seller onboarding guide, support playbook). Each one is labelled
as synthetic at the top. None exist yet.
