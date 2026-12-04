# CI324 Final Freeze Readiness — 2026-12-04

Decision: offline cryptographic baseline accepted at 1c1db70053bc84e8b8340bc4192425aaf453731e; final freeze and production acceptance pending.

Runs 47329437295 (job 145028975869, SHA cc26145c77c94c3f16687e27f683b2f1d562863a) and 47329462057 (job 145029059635, SHA 1c1db70053bc84e8b8340bc4192425aaf453731e) both success, identical 39 standalone PASS markers. Both pip reports exactly match all 29 normalized lock entries including SHA256. Both verify three signed Ubuntu releases, three DEBs before install and Pillow PEP740 OK. See ci324-cryptographic-regression-53.md and ci324-verifier-lock-evidence.md for digests and provenance.

Negative test added at aefdbeae8d225eb6d6f40bb51cc36857095b945b: actual pip download with zero SHA256, require hash mismatch diagnostic, expected 40th marker CI324_VERIFIER_HASH_TAMPER_DENIED_PASS; not yet accepted.

Audit: candidate regression push-only, contents read, pinned checkout, no persisted credentials; legacy render workflow disabled on candidate; isolation test contains 32 writes on 8 threads and symlink denial. Remaining risks: mutable runner and APT transitive dependencies, observed rather than independently attested verifier hashes, no persistent archive antirollback, archive verifier only requires nonempty release set and stages DEBs in repository directory, no independent production security review. Offline authorization/replay and cache helpers not production integration; persistent cross-run replay protection and Studio secure dispatch/fallback tests remain open. Cloud environment and service account ACL not verified. Historical recovered registry not matched to original formal freeze document. No merge or cloud activation authorized.

Protected HEADs rechecked unchanged: renderer security 541a2e209c6e6bdb4d777dbc97e9848a28df7ec6; renderer accepted 0b62c41f59d7dfc444bda606b567d5db4e9c4972; renderer main 78ac0c2219fd8f290b6c4a67857b6683148aaee3; Studio accepted 8bf01f4d93a6919a6024d0328c555619d0d3e3ba; Studio main e95f733a00c803b196d8a5427dfd6ce72c587f7a.

## Negative regression update
Runs 47329691633 and 47329755230 failed after five standalone markers, but both actually rejected the zero verifier hash with pip hash mismatch diagnostics and emitted CI324_VERIFIER_HASH_TAMPER_DENIED_PASS. CI policy falsely matched Python write_text as token write permission. Fixed in decc0a38ec0fdf80221cc625952cb4fd9a6b1297; also checks installed Fonts version. Archive staging now requires all three suites, fresh private directory, exclusive file creation and rehash of staged DEBs in bbdc6df19e653ae404a172dc30417482ba3a69de. New full 40-marker regression pending. Production blockers remain. No freeze or merge.
