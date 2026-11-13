# SYNTHETIC test data — not from the Olist dataset

These CSVs have the same file names and columns as the real Olist files, but
every row is invented. They exist so tests and CI can run the loader (and,
later, dbt) without the real dataset, which is not stored in git.

Do not edit them by hand. They are written by
`pipelines/tests/fixtures/make_olist_fixtures.py`, which marks each
deliberate edge case (BOM, multi-line quoted review, rejected rows, duplicate
review id, missing translation, out-of-order dates, the Sep–Oct 2018 tail).
