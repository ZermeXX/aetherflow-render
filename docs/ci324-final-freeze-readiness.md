# CI324 Final Freeze Readiness — 2026-12-04

Decision: offline cryptographic baseline accepted at 1c1db70053bc84e8b8340bc4192425aaf453731e; final freeze and production acceptance pending.

Runs 47329437295 (job 145028975869, SHA cc26145c77c94c3f16687e27f683b2f1d562863a) and 47329462057 (job 145029059635, SHA 1c1db70053bc84e8b8340bc4192425aaf453731e) both success, identical 39 standalone PASS markers. Both pip reports exactly match all 29 normalized lock entries including SHA256. Both verify three signed Ubuntu releases, three DEBs before install and Pillow PEP740 OK. See ci324-cryptographic-regression-53.md and ci324-verifier-lock-evidence.md for digests and provenance.

Negative test added at aefdbeae8d225eb6d6f40bb51cc36857095b945b: actual pip download with zero SHA256, require hash mismatch diagnostic, expected 40th marker CI324_VERIFIER_HASH_TAMPER_DENIED_PASS; not yet accepted.

Audit: candidate regression push-only, contents read, pinned checkout, no persisted credentials; legacy render workflow disabled on candidate; isolation test contains 32 writes on 8 threads and symlink denial. Remaining risks: mutable runner and APT transitive dependencies, observed rather than independently attested verifier hashes, no persistent archive antirollback, archive verifier only requires nonempty release set and stages DEBs in repository directory, no independent production security review. Offline authorization/replay and cache helpers not production integration; persistent cross-run replay protection and Studio secure dispatch/fallback tests remain open. Cloud environment and service account ACL not verified. Historical recovered registry not matched to original formal freeze document. No merge or cloud activation authorized.

Protected HEADs rechecked unchanged: renderer security 541a2e209c6e6bdb4d777dbc97e9848a28df7ec6; renderer accepted 0b62c41f59d7dfc444bda606b567d5db4e9c4972; renderer main 78ac0c2219fd8f290b6c4a67857b6683148aaee3; Studio accepted 8bf01f4d93a6919a6024d0328c555619d0d3e3ba; Studio main e95f733a00c803b196d8a5427dfd6ce72c587f7a.

## Negative regression update
Runs 47329691633 and 47329755230 failed after five standalone markers, but both actually rejected the zero verifier hash with pip hash mismatch diagnostics and emitted CI324_VERIFIER_HASH_TAMPER_DENIED_PASS. CI policy falsely matched Python write_text as token write permission. Fixed in decc0a38ec0fdf80221cc625952cb4fd9a6b1297; also checks installed Fonts version. Archive staging now requires all three suites, fresh private directory, exclusive file creation and rehash of staged DEBs in bbdc6df19e653ae404a172dc30417482ba3a69de. New full 40-marker regression pending. Production blockers remain. No freeze or merge.

## Regression 64/65 update
Runs 47329929753 (job 145030687187) and 47329948726 (job 145030754698) failed with zero standalone markers. Both verified all three signed suites and FFmpeg digest before staging failed: TypeError at staged = target / deb.name, because APT index loop shadowed directory Path. Fixed by distinct staging_dir and index_target names in 7f85351286a9417b6e47b0baddcb62b50b6748f1. Full 40-marker acceptance pending. Five protected HEADs rechecked unchanged. Prior 39-marker baseline and separately observed negative test remain evidence, not acceptance of current HEAD. Remaining Renderer risks: persistent replay ledger, production integration, archive antirollback, mutable runner and transitive APT trust; no independent production review. No freeze or merge.

## Stable offline baseline acceptance — 2026-12-04
Accepted tested SHA 8cbbe8d223a35ca1c0c64fd01b3e864c6750ea6b (run 47330301477, job 145031946909), corroborated by SHA 7f85351286a9417b6e47b0baddcb62b50b6748f1 (run 47330267256, job 145031837789). Both success, exact expected 40 standalone markers, zero missing or extra. Both pip reports exactly match all 29 lock entries; all three signed suites and DEB hashes verified, staging completed, Pillow PEP740 OK, zero-hash verifier rejected with actual pip mismatch diagnostic. No code changes needed. This is offline baseline acceptance only; production blockers above remain. This report update itself is not yet a tested SHA. No freeze tag or merge.

Exact marker registry:
```text
CI323_CACHE_LEGACY_DENIED_PASS
CI323_CACHE_PROJECT_DENIED_PASS
CI323_CACHE_PROJECT_ISOLATION_PASS
CI323_CACHE_TAMPER_DENIED_PASS
CI323_CACHE_WORKSPACE_DENIED_PASS
CI323_CI_ACTION_PINNING_PASS
CI323_CI_DEPENDENCY_INTEGRITY_PASS
CI323_CI_MIN_PERMISSIONS_PASS
CI323_CI_UNTRUSTED_CONTEXT_DENIED_PASS
CI323_MANIFEST_DIGEST_PASS
CI323_MANIFEST_DUPLICATE_KEYS_PASS
CI323_MANIFEST_PATH_ISOLATION_PASS
CI323_MANIFEST_SIZE_LIMIT_PASS
CI323_MANIFEST_TAMPER_DENIED_PASS
CI323_MANIFEST_VERSION_DENIED_PASS
CI323_NARRATIVE_FFMPEG_PASS
CI323_REAL_MEDIA_PREFLIGHT_PASS
CI323_RENDERER_CHILD_ENV_ISOLATION_PASS
CI323_RENDERER_ENV_CONTEXT_NEGATIVE_PASS
CI323_RENDERER_FIXTURE_NEGATIVE_PASS
CI323_RENDERER_FIXTURE_SHA256_PASS
CI323_RENDERER_RCLONE_CLI_PASS
CI323_RENDERER_RCLONE_VERSION_NEGATIVE_PASS
CI323_RENDERER_READONLY_PREFLIGHT_CONTRACT_PASS
CI323_RENDERER_SERVER_AUTH_NEGATIVE_PASS
CI323_SECRET_CLEANUP_PASS
CI323_SECRET_ENV_DENIED_PASS
CI323_SECRET_FAILURE_CLEANUP_PASS
CI323_SECRET_LOG_REDACTION_PASS
CI323_SECRET_SCOPE_DENIED_PASS
CI323_SERVER_ACTOR_DENIED_PASS
CI323_SERVER_FAIL_CLOSED_PASS
CI323_SERVER_FOLDER_SCOPE_PASS
CI323_SERVER_PROJECT_SCOPE_PASS
CI323_SERVER_REPLAY_DENIED_PASS
CI323_SERVER_WORKSPACE_SCOPE_PASS
CI324_DEPENDENCY_EVIDENCE_SYNTHETIC_PASS
CI324_PILLOW_ATTESTATION_PASS
CI324_REAL_UBUNTU_ARCHIVE_EVIDENCE_PASS
CI324_VERIFIER_HASH_TAMPER_DENIED_PASS
```
