# CI324 verifier lock evidence

Run 47328568319, job 145026006510, SHA 59749a3549cc3b4692d3ae49dfcba79afb2a8c11: successful, 39 standalone markers. ATTESTATION_LOCK_EVIDENCE contains 29 unique distributions, matched against attestation-versions.txt with normalized names. All 29 SHA256 values copied into attestation-requirements.lock (f65d43f2c062ac2f4179ba8d11fae139878f0892). Enforcement commit cc26145c77c94c3f16687e27f683b2f1d562863a uses pip --require-hashes and binary-only installation. Hashes originate from observed pip report, not independently authenticated provenance for each verifier wheel.

Official Ubuntu sources checked 2026-12-04:
- https://wiki.ubuntu.com/SecurityTeam/FAQ
- https://documentation.ubuntu.com/security/software-integrity/image-verification/
- https://ubuntu.com/chisel/docs/v1.3.0/reference/security/

All identify Ubuntu Archive Automatic Signing Key (2018), RSA4096, fingerprint F6ECB3762474EDA9D21B7022871920D1991BC93C, matching observed gpgv signer. Trust remains anchored in runner keyring and pinned fingerprint. No production acceptance, no merge. New hash-enforced regression pending.
