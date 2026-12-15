# Signed crew board trust boundary

Signed LAN boards now use a v2 signature domain and bind the signature to the SHA-256 digest of the canonical decoded group key as well as the exact serialized board bytes. Fernet encryption remains unchanged. A holder of multiple group keys cannot simply decrypt and re-encrypt a signed board for a different group and preserve the signature.

All signed LAN participants must update together. Old signatures are intentionally rejected; no silent downgrade. This does not change the separate group-key file exchange, which authenticates group membership only and allows any holder of that key to impersonate a declared sender.

Pinned Ed25519 public keys must still be exchanged and verified out of band. Signed acceptance receipts remain bound to the exact transmitted encrypted token. No automatic discovery or cloud relay. The receiver does not authenticate game-account identity. Boards are snapshots, not live game state. The board store remains keyed by sender fingerprint, not by separately named crew session; the same pinned sender across groups can replace its previous board with a newer valid one. No per-recipient binding or forward secrecy is claimed.

Before real use: test two updated PCs, wrong group and wrong sender keys, duplicate and reordered packets, cancellation and restart, key rotation, receipt verification, clock skew, and expiry. No real multi-host validation has been performed.
