# ReportLab installation gate (Timeweb)
Do not install anything until SQLite diagnostic confirms the live database is readable and the actual service environment is identified. The SSH account used for read-only checks may not be authorized to modify the application.
- Verify current production interpreter and installed distribution versions without printing environment variables.
- Verify a private server-side backup of the existing application/environment and an online SQLite backup before production changes.
- Create an isolated staging virtual environment; install a reviewed pinned ReportLab release and pinned dependency set there, using hashes from a trusted package source. Generate and extract a synthetic Cyrillic PDF with the same font. Do not use production student data in CI.
- Review dependency conflicts and rollback procedure before modifying the production environment. Never use sudo/pip globally or bypass restricted SSH controls. If the authorized deploy account cannot create the staging environment, stop and request authorized server administrator assistance.
- Only after staging and backup checks, prepare a separately approved protected workflow for the minimal dependency change. Keep PARENT_REPORT_TEST_SEND, PARENT_REPORT_PARENT_SEND and PARENT_REPORT_MONTHLY disabled. No bot restart or live data changes in the SQLite diagnostic.
- Verify PDF generation and existing bot health after the separately approved rollout; restore the previous environment/code if validation fails.
This is a preparation checklist, not an executable installer or confirmation of installation.
