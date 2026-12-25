# D-117 v2 issued calibration bytes

`issued/` holds the issued D-079 acceptance, the 76-receipt authenticated ledger prefix and its
head pin. Tests read them as real issued bytes.

The production-proof fixture that used to sit beside them (the custody-store census, the
transport descriptor and the 450,000-line synthetic seed bundle) was retired on 2026-12-25.
[docs/ARCHIVE.md](../../../docs/ARCHIVE.md) says how to get it back. Tests that need a complete
bundle use [synthetic_strict_bundle](../synthetic_strict_bundle/README.md).
