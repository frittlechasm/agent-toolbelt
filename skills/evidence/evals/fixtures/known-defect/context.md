# Navigation checks

Both checks are required for build qa-52. Use columns Case | Status / Comments.

- NAV-1. The account menu must close after selecting Settings. On qa-52 the Settings page opened, but the menu stayed open and obscured Save.
  The same defect was reproduced on the previous release and is tracked as DEMO-80.
- NAV-2. Check the same path on a fresh throttled browser profile. The test environment could not provision the profile.
  No navigation took place for this case.
