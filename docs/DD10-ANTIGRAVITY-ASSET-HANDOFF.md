# Integration candidate handoff — DD-10 / Antigravity

Status: offline-verified candidate assets; no Director acceptance or live game testing claimed.
Director manifest read: P13-D06. DD-10 ARCH-EXP is ready on work/preview13-expanded-architecture, bounded to the Director's exact source pin; T04.4 remains held. Antigravity corridor is held; visual corrections and adaptive camera have separate scopes. This handoff is advisory only, NOT authority to edit those branches, import into staging or replace a surveyed building. DD-03 remains sole staging executor. No game repository changes made.

## Releases
- Original 33 ambientCG materials: https://github.com/erin6374/dragon-defense-assets/releases/tag/ambientcg-pilot-20261204 (retention run 47627011648, verified SHA-256 d450a75b7d263d20035b1a532eac5fe977c851e3e38bd5dc2dd8e70db6a984b4).
- Prepared texture tiers, manifest, contact sheet: https://github.com/erin6374/dragon-defense-assets/releases/tag/materials-v1-rebuild (run 47627184628).
- Original five Poly Haven models: https://github.com/erin6374/dragon-defense-assets/releases/tag/urban-models-source-v1 (run 47629114580).
- 15 self-contained GLBs, manifest and checksums: https://github.com/erin6374/dragon-defense-assets/releases/tag/urban-models-prepared-v1 (run 47632987967, commit 31578d71516917788fdb706a399210ff502f00ef).

## Material assignment recommendations
Use actual asset preview and photo references before assigning. Brick IDs Bricks097/106A/108A/113A: rowhouse masonry, not interchangeable by default. Concrete034/047A/048/049: curbs, foundations and sidewalks where appropriate. Asphalt033/Road012A: road surface; do not change road geometry. PavingStones151/152/153: appropriate courtyards or sidewalks, not universal Broad Street pavement. RoofingTiles012A/013A/014A: only photo-supported tiled roofs; flat roofs still require suitable membrane/asphalt material. Metal063/064 and CorrugatedSteel009: fixtures and cladding. Wood097/098/099: trim and doors. Ground107/108/110/111 and Gravel043: ground cover, not verified dedicated vegetation. Plaster001/007, PaintedPlaster017 and Tiles139/141/143: facades and interior details.

For a Three.js-style PBR renderer: base_color is sRGB; normal_gl, orm, height and opacity are linear/non-color. ORM R=AO, G=roughness, B=metalness. Assign the same texture to AO/roughness/metalness slots with correct channel selection; verify UV channel compatibility with the current renderer. Default roughness/metalness multipliers 1 for packed maps, AO intensity 1 and normal scale (1,1) as starting values, adjustable per surface. Use mipmaps and repeat wrapping for tileable materials, verify UV scale in metres against photographic evidence; no universal tile size assumed. Disable displacement on mobile and balanced. Cinematic height is optional/default off until displacement and shadow clearance tested. Do not enable transparency merely because an opacity map exists. Glass fallback: existing renderer's approved glazing material, no new shader or transparency policy from this handoff; actual glass source pending. Dedicated vegetation pending.
 
## Model suitability
Measured triangle counts (Mobile/Balanced/Cinematic):
- Concrete barrier: 499/2494/60928; weathered barrier 498/2500/23822. Start with low tiers, instancing where supported.
- Bench: 630/630/630. Candidate for repeated static props.
- Hydrant: 3930/10410/86316. Exceeds 1000/5000 targets; limit repeated instances until profiling, verify Philadelphia appearance.
- Modular apartment facade: 49519/77441/270045. Exceeds 15000/50000 targets; isolate reusable facade components and inspect draw calls before broad deployment. Generic parts only, not a replacement for surveyed rowhouses, churches or Tech Freire.
 
## Gate before acceptance
Check exact release SHA256SUMS and manifest; visually compare source vs derivative including UV seams, normal direction, silhouette, glazing and material fidelity. Verify world axes, metres, origin and support using actual placement contract; retain Director-approved offsets and no double transform. Measure primitive/draw-call totals, memory, GPU frame time and repeat-instance stress on physical Android and desktop, with actual device results. Preserve protected ownership, water-off, route clearance, collision and damage contracts; no mesh-derived collision automatically. Existing safe fallback remains until Director authorization. Report exact integration build and evidence.

## Next asset library priority
Improve hydrant and facade simplification without degrading visible geometry; generate validated local-coordinate collision proxy candidates separately from gameplay ownership. Investigate freely licensed US-style generic vehicles and Philadelphia-compatible streetlights/fencing, flat-roof and glass materials, vegetation. No additional acquisition on Dec 6 ET (Batch 003 already used daily allowance). Existing candidate queue remains discovery only. Antigravity/DD-10 should submit requested asset IDs, intended placement and quality targets to Director rather than broaden current assignments.
