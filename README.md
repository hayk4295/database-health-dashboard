# Database Health Dashboard

Check a consistent, offline SQLite snapshot using `PRAGMA quick_check` and report allocated pages, reusable freelist pages, and schema object counts. Python 3.10+ with the standard `sqlite3` module; no servers, credentials, or dependencies. The JSON and optional static HTML report omit paths, schema names, row values, and SQLite error detail.

    python make_demo.py demo.sqlite3
    python db_health.py --db demo.sqlite3 --html demo-health.html

The fixture generator and HTML builder refuse to overwrite existing files. Open the HTML locally; it contains no scripts or external assets.

Use only a consistent snapshot you control, not a live production file or a copied main file that omitted pending WAL data. A consistent snapshot can be obtained with SQLite's backup facility or an application-supported export. The checker rejects nonempty WAL and rollback-journal sidecars and opens the main file with read-only immutable URI flags so it cannot write SQLite sidecars. The sender of the snapshot is responsible for ensuring it is not modified while being inspected.

The SQL progress budget defaults to 5 seconds (range 0.2–15); it cannot bound time blocked by the OS on a failing or remote filesystem, so use a local file. Files are limited to 1 GiB. Exit **0** means checks passed, **1** means a SQLite integrity/read issue, and **2** means invalid input, output failure, or incomplete check. A passed quick check is not recovery, foreign key validation, index consistency verification, backup verification, or proof that the original application's traffic is healthy.

## Exercise

Create and check the fixture. Note its table, index, and view counts. Change the fixture generator to create a second table and write a new snapshot. Compare reports using the two paths. To try failure without risking data, pass a text file to the checker and observe the non-SQLite error.

## Tests

    python -m unittest discover -v
