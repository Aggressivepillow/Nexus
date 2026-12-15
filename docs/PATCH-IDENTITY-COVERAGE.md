# Cross-patch entity coverage

Use the native Planner operation **Compare entity identities across two patches** or `/patch-identity-compare ships | reference patch | target patch`. Supported categories are ships, locations, missions and exact items_TYPE categories.

The report compares two explicitly chosen local snapshots using exact UUID identities. It lists shared identities, changed names, reference-only and target-only identities, missing UUIDs, inconsistent indexed/body metadata, repeated UUID groups, case-variant conflicts and same-name overlaps among unmatched identities. Ambiguous groups are excluded rather than merged. Reference-only records are acquisition review leads, not evidence of removal or retirement. Target-only records are not proof of newly released content.

The report uses one read transaction, scans at most 50,000 rows and 64 MiB of record bodies, and displays at most 20 examples per group. It never performs network requests or changes knowledge. It does not infer which patch is newer, compare statistics, establish completeness, verify provider rights or automatically choose a refresh. Select a trusted reference and target manually; use reviewed additive reconciliation for authorized acquisition.

Use synthetic fixtures to test identities and verify actual source results separately. No personal acceptance or original feature status promotion.
