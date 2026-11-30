"""forge — the world generator.

GEN_VERSION is part of every published artifact's identity. Bump on any change
that alters what a seed produces; a bump rotates the test pool (CONTRACTS §splits).

2.0  locked v2 pool (seeds 501-530), pre-D046 SPED renderer.
2.1  D046 SPED renderer corrections (D051). No measured pool.
2.2  defect-independent scan inventory (exactly 20 scans: 4 receipts, 8 DANFEs,
     4 NFS-e, 4 canhotos, planned before injection; scan-class defects replace
     a planned scan, never append one) + `lexical_profile` (overt | subtle).
     See docs/V22_GENERATOR.md. Test pools: seeds 601-660 and 701-730.
"""

GEN_VERSION = "2.2"
