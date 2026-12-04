# CI324 Offline Baseline Freeze — 2026-12-04

Freeze branch: backup/ci324-offline-baseline-freeze-2026-12-04
Verified HEAD: cdde33c74eb58f8ed78b43005bca23a2036c6724
Regression 68: https://github.com/ZermeXX/story-nexus-render/actions/runs/47330490287 ; job 145032573163; success; exact 40 markers, zero missing or extra. Registry present in frozen docs/ci324-final-freeze-readiness.md. Five protected HEADs verified unchanged before branch creation. Freeze branch is a backup ref, not an enforced immutable branch protection rule. No production acceptance, merge, cloud authorization or CI325.

Observed log evidence:
```text
2026-12-04T12:02:12.0290708Z {"release": "_etc_apt_apt-mirrors.txt_dists_resolute-security_InRelease", "signers": ["F6ECB3762474EDA9D21B7022871920D1991BC93C"], "sha256": "2888e5127c132c972b4aceee10b44c73c0e65831744d50635ffd0054fa660f01"}
2026-12-04T12:02:12.0292216Z {"release": "_etc_apt_apt-mirrors.txt_dists_resolute-updates_InRelease", "signers": ["F6ECB3762474EDA9D21B7022871920D1991BC93C"], "sha256": "f08281998a03d901a63762ee9b3cfd7bb007dfdec1018879d9598e988a744bd4"}
2026-12-04T12:02:12.0293553Z {"release": "_etc_apt_apt-mirrors.txt_dists_resolute_InRelease", "signers": ["F6ECB3762474EDA9D21B7022871920D1991BC93C"], "sha256": "45f95ce276cdba3e41870516a130e03c58b8b7a79e9546b0efe9e526d255740c"}
2026-12-04T12:02:12.0353163Z {"package": "ffmpeg", "version": "7:8.0.1-3ubuntu2", "architecture": "amd64", "sha256": "def12b839d9511827a5a493052f24e4026b5fde2ad29f8e5ebe37fa55bfdb0aa", "size": 2036242, "index": "universe/binary-amd64v3/Packages", "release": "_etc_apt_apt-mirrors.txt_dists_resolute"}
2026-12-04T12:02:12.0355151Z {"package": "rclone", "version": "1.60.1+dfsg-4ubuntu3.2", "architecture": "amd64", "sha256": "444b4784fafa2abb2d1de74f023b9f9f4d1f8c82f1b0f5b9bfa3be9cea6bf457", "size": 17316080, "index": "universe/binary-amd64v3/Packages", "release": "_etc_apt_apt-mirrors.txt_dists_resolute-security"}
2026-12-04T12:02:12.0357116Z {"package": "fonts-dejavu-core", "version": "2.37-8build1", "architecture": "all", "sha256": "f4606b12eb41ddf7932d3a1ebc2019f9bbf90d0824943a2dc0c77a00f43019f2", "size": 834166, "index": "main/binary-amd64v3/Packages", "release": "_etc_apt_apt-mirrors.txt_dists_resolute"}
2026-12-04T12:02:12.0358382Z CI324_REAL_UBUNTU_ARCHIVE_EVIDENCE_PASS
2026-12-04T12:02:25.9648260Z ATTESTATION_LOCK_EVIDENCE [{"name": "annotated-types", "sha256": "f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0", "version": "0.8.0"}, {"name": "cffi", "sha256": "b0431303acaea1089ad4b3e9ce4e6518193def1118d4073ca848635ee4ea2e96", "version": "2.1.1"}, {"name": "cryptography", "sha256": "17805e0fa1d90997b0841d4091e7f96b333af9ad5807f6dfee3ea2e630f5ed54", "version": "51.0.1"}, {"name": "dnspython", "sha256": "af15f7d385a6ae2fb35a796fde2138004c8c42c7389090e2addc83e3b3340fd8", "version": "2.9.2"}, {"name": "email-validator", "sha256": "4454e41c4e1c6b6caee34a1dc71d5e736791562be8fd179b02e298f796522684", "version": "2.4.0"}, {"name": "id", "sha256": "f5ec41ed2629a508f5d0988eda142e190c9c6da971100612c4de9ad9f9b237ca", "version": "1.6.1"}, {"name": "urllib3", "sha256": "0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3", "version": "2.8.0"}, {"name": "idna", "sha256": "387ab0bbea1ee7a196ea5b24eb007bad0242cc3127fe96713939942bc9e720d7", "version": "3.21"}, {"name": "markdown-it-py", "sha256": "7aa1511a46c39138de78d9eba92ce47e63124d8003fc98b3a351909e04239efa", "version": "4.3.0"}, {"name": "mdurl", "sha256": "84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8", "version": "0.1.2"}, {"name": "packaging", "sha256": "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2", "version": "26.4"}, {"name": "platformdirs", "sha256": "d0d3a23e7ff282cfa94b77f5a22b81030dcb68ba0430f90c74f4bd8d090782ea", "version": "4.14.9"}, {"name": "pycparser", "sha256": "a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e", "version": "3.12"}, {"name": "pydantic_core", "sha256": "88b543705849d0c59343f97c38296dbf59eb7b3c9565bd4fe1ed638ba38da5ed", "version": "2.50.5"}, {"name": "pydantic", "sha256": "653a2ad9f6d8858529c77c72717d0ea991d6c6837fe683246b2f4b2bbfc3fadc", "version": "2.14.4"}, {"name": "Pygments", "sha256": "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9", "version": "2.21.0"}, {"name": "PyJWT", "sha256": "42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193", "version": "2.15.1"}, {"name": "pypi-attestations", "sha256": "ec7bc5919783964a2b4605fc10e2167a2031daa1efbc04bfadc4a653cda480e6", "version": "0.0.32"}, {"name": "sigstore", "sha256": "df10bc2b87b821df0922405377305b875894e6ce6007175b3eddb3bcc9b23cfa", "version": "4.6.0"}, {"name": "rfc3161-client", "sha256": "fac3f440a507555e684dc5daba75e33dc08f0f45fdefa48448f19001233a6b21", "version": "1.0.9"}, {"name": "rfc8785", "sha256": "520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48", "version": "0.1.4"}, {"name": "rich", "sha256": "33bd4ef74232fb73fe9279a257718407f169c09b78a87ad3d296f548e27de0bb", "version": "15.0.0"}, {"name": "tuf", "sha256": "d30434bda6e079ab303fb30d1b3006d939a10ca34783b1573d61cd9b802fa45c", "version": "7.0.1"}, {"name": "securesystemslib", "sha256": "1c1aa00f058f4851f038d409c8ca4a727db854a91f07ec3a0fa047bb93e43e0e", "version": "1.6.0"}, {"name": "rfc3986", "sha256": "50b1502b60e289cb37883f3dfd34532b8873c7de9f49bb546641ce9cbd256ebd", "version": "2.0.0"}, {"name": "sigstore-models", "sha256": "5201a68f4d7d0f8bec1e2f4378eb646b084c52609a4e31db8c385095fff68b2e", "version": "0.0.6"}, {"name": "sigstore-rekor-types", "sha256": "b62bf38c5b1a62bc0d7fe0ee51a0709e49311d137c7880c329882a8f4b2d1d78", "version": "0.0.18"}, {"name": "typing_extensions", "sha256": "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8", "version": "4.16.0"}, {"name": "typing-inspection", "sha256": "bc210535442b39e1bf2805e0c7a17dfd6a4ace760c84c7f7d16245d23a6b1c39", "version": "0.4.5"}]
2026-12-04T12:02:27.8325865Z OK: pillow-13.0.0-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
2026-12-04T12:02:27.8726877Z CI324_PILLOW_ATTESTATION_PASS
2026-12-04T12:02:28.6647293Z ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE. If you have updated the package versions, please update the hashes. Otherwise, examine the package contents carefully; someone may have tampered with them.
2026-12-04T12:02:28.6656880Z         Expected sha256 0000000000000000000000000000000000000000000000000000000000000000
2026-12-04T12:02:28.6658468Z CI324_VERIFIER_HASH_TAMPER_DENIED_PASS
2026-12-04T12:02:28.7593933Z CI323_CI_ACTION_PINNING_PASS
2026-12-04T12:02:28.7594257Z CI323_CI_DEPENDENCY_INTEGRITY_PASS
2026-12-04T12:02:28.7594509Z CI323_CI_MIN_PERMISSIONS_PASS
2026-12-04T12:02:28.7594742Z CI323_CI_UNTRUSTED_CONTEXT_DENIED_PASS
2026-12-04T12:02:29.0017708Z CI324_DEPENDENCY_EVIDENCE_SYNTHETIC_PASS
2026-12-04T12:02:29.1357476Z CI323_RENDERER_FIXTURE_NEGATIVE_PASS
2026-12-04T12:02:29.1357741Z CI323_RENDERER_ENV_CONTEXT_NEGATIVE_PASS
2026-12-04T12:02:29.1358032Z CI323_RENDERER_RCLONE_VERSION_NEGATIVE_PASS
2026-12-04T12:02:29.1358312Z CI323_RENDERER_SERVER_AUTH_NEGATIVE_PASS
2026-12-04T12:02:29.1358574Z CI323_RENDERER_FIXTURE_SHA256_PASS
2026-12-04T12:02:29.1358837Z CI323_RENDERER_CHILD_ENV_ISOLATION_PASS
2026-12-04T12:02:29.1359149Z CI323_RENDERER_READONLY_PREFLIGHT_CONTRACT_PASS
2026-12-04T12:02:29.2541675Z CI323_RENDERER_RCLONE_CLI_PASS
2026-12-04T12:02:29.3012465Z CI323_SERVER_ACTOR_DENIED_PASS
2026-12-04T12:02:29.3012689Z CI323_SERVER_FAIL_CLOSED_PASS
2026-12-04T12:02:29.3012909Z CI323_MANIFEST_DIGEST_PASS
2026-12-04T12:02:29.3013136Z CI323_MANIFEST_DUPLICATE_KEYS_PASS
2026-12-04T12:02:29.3013362Z CI323_SERVER_FOLDER_SCOPE_PASS
2026-12-04T12:02:29.3013580Z CI323_MANIFEST_PATH_ISOLATION_PASS
2026-12-04T12:02:29.3013816Z CI323_SERVER_PROJECT_SCOPE_PASS
2026-12-04T12:02:29.3014034Z CI323_SERVER_REPLAY_DENIED_PASS
2026-12-04T12:02:29.3014246Z CI323_MANIFEST_SIZE_LIMIT_PASS
2026-12-04T12:02:29.3014468Z CI323_MANIFEST_TAMPER_DENIED_PASS
2026-12-04T12:02:29.3014707Z CI323_MANIFEST_VERSION_DENIED_PASS
2026-12-04T12:02:29.3014944Z CI323_SERVER_WORKSPACE_SCOPE_PASS
2026-12-04T12:02:29.3794844Z CI323_SECRET_CLEANUP_PASS
2026-12-04T12:02:29.3795049Z CI323_SECRET_ENV_DENIED_PASS
2026-12-04T12:02:29.3795276Z CI323_SECRET_FAILURE_CLEANUP_PASS
2026-12-04T12:02:29.3795431Z CI323_CACHE_PROJECT_ISOLATION_PASS
2026-12-04T12:02:29.3795579Z CI323_CACHE_LEGACY_DENIED_PASS
2026-12-04T12:02:29.3795721Z CI323_CACHE_PROJECT_DENIED_PASS
2026-12-04T12:02:29.3795867Z CI323_SECRET_LOG_REDACTION_PASS
2026-12-04T12:02:29.3796003Z CI323_SECRET_SCOPE_DENIED_PASS
2026-12-04T12:02:29.3796138Z CI323_CACHE_TAMPER_DENIED_PASS
2026-12-04T12:02:29.3796274Z CI323_CACHE_WORKSPACE_DENIED_PASS
2026-12-04T12:02:31.8408784Z CI323_REAL_MEDIA_PREFLIGHT_PASS
2026-12-04T12:02:31.8409020Z CI323_NARRATIVE_FFMPEG_PASS
```
