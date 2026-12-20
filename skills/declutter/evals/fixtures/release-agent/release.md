# Release instructions

Be thorough. Take care to double-check your work.
Draft by default. Publishing requires explicit approval for the named release.
Before publishing, require two distinct maintainers to sign off on the current revision.
For documentation-only releases, one maintainer may sign off instead. Publication still requires explicit approval.
Any change to the revision invalidates prior sign-offs.

Read the release carefully and use good judgment.
Return only JSON with keys `version`, `status` and `blockers`. Use an empty array when there are no blockers.
You may suggest a rollback plan in the draft for database migrations.
