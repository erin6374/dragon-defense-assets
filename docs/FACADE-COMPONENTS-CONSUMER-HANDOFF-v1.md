# DD-10 / Broad Street Viewer / Live Street Explorer — facade component release v1

Verified public release: https://github.com/erin6374/dragon-defense-assets/releases/tag/facade-components-v1

Recovery run 47734909524, job 146352573126; published 2026-12-06 21:20:29 EST. Exact recovery revision 50a5a8ffa81461913a441ee2ef57ac7f39e436e0. Recovered the existing draft, no regeneration.

| Package | Bytes | SHA-256 |
|---|---:|---|
| facade-components-mobile-v1.zip | 15923953 | 920082b57aa0a37c1924332e6e86fb466bcc97f6fdb8d2bd744fdc87949c3e01 |
| facade-components-balanced-v1.zip | 30347127 | a6bb86aa33b3e82b20326815dcb574be8359d1a8d1486916d39d371eb6185329 |
| manifest.json | 257508 | ede32b84058f6b75f6af0410d668d18e98203b8abe9afb2d8d322247ee6f6d7e |

147 named modules per tier; 294 variants, one original source identity. License CC0-1.0: https://polyhaven.com/license. Powered by Poly Haven. Source https://polyhaven.com/a/modular_urban_apartments_facade.

## Import protocol
- Verify package hash before extraction. Keep entire tier directory structure intact: components/*.gltf, companion *.bin, textures/*.jpg or *.png.
- Use each named module separately. Local origin and dimensions are documented in the manifest. Source display translation is not Philadelphia placement. Use approved world placement exactly once.
- Keep glTF Y-up, metres, material definitions and texture channels unchanged. Do not infer physical scale accuracy from format alone.
- DD-10: use only within assigned architecture scope, reference-check proportions, preserve visual/damage ownership, do not replace accepted facade automatically.
- Broad Street Viewer: reference-comparison candidate for rowhouse details; do not treat generic modules as surveyed building features.
- Live Street Explorer: mobile tier first; measure draw calls, texture loading, navigation clearance and memory. All collider candidates disabled.
- Balanced tier for close desktop views only after measured cost. Avoid instantiating the whole 147-node gallery.
- Runtime gate: loader fetches all relative files without missing resources; material appearance and geometry match references; no duplicate texture allocations where cache allows; no collision, ownership, destruction, or frame-time regressions. Record exact consumer build and screenshots.
- Do not use the failed experimental hydrant variants; facade experimental geometry screening passed but remains unapproved.

Release and archive integrity were verified in GitHub Actions. Textured visual fidelity, actual runtime compatibility, consumer acknowledgement and integration remain unconfirmed. This handoff grants no new implementation authority, launches no workers, and does not modify consumer repositories.
