# QORVEX P7 Key Management Status

- **Interface:** `KeyManagementProvider` (`src/compliance/kms.py`) supports `get_active_key()`, `get_key(key_id, version)`, `verify_key_available()`, `is_available()`, and `is_production_kms()`.
- **Fail-Closed Default:** `UnconfiguredKmsProvider` reports `is_available() == False`, `is_production_kms() == False`, and raises `KmsError("external_kms_not_configured")`.
- **Test Implementation:** `LocalTestKeyManager` generates ephemeral 32-byte keys (`os.urandom(32)`), supports key rotation (`v1 -> v2 -> ...`) while preserving historical versions for backup decryption, and logs `COMPLIANCE_DECISION` audit events with zero plaintext key material.
- **Production KMS Status:** `NOT_CONFIGURED`. No external cloud KMS account, credentials, or permanent production key has been provisioned.
