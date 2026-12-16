# ReelStudio local font library

This curated offline library is distributed for Phase 4 under the **SIL Open Font License 1.1**. The retained upstream
license notice is beside each family. These font files may be bundled with ReelStudio under the OFL terms; do not sell
font files by themselves or rename modified derivatives. The rendered PNGs are documents and are not subject to the font
license. No Windows system font is copied into this directory.

| Family | Use | Coverage | Variable axes | Upstream |
|---|---|---|---|---|
| Cormorant Garamond | Editorial serif | Latin and extended Latin | Weight 300–700; Roman and italic | [Google Fonts family](https://github.com/google/fonts/tree/main/ofl/cormorantgaramond) |
| Inter | Contemporary sans serif | Latin and extended Latin | Weight 100–900, optical size 14–32; Roman and italic | [Google Fonts family](https://github.com/google/fonts/tree/main/ofl/inter) |
| Caveat | Handwritten accent | Latin and extended Latin | Weight 400–700 | [Google Fonts family](https://github.com/google/fonts/tree/main/ofl/caveat) |
| Noto Sans Devanagari | Devanagari sans fallback and Hindi display | Devanagari plus Latin | Width 62.5–100; weight 100–900 | [Google Fonts family](https://github.com/google/fonts/tree/main/ofl/notosansdevanagari) |
| Noto Serif Devanagari | Devanagari serif fallback and Hindi display | Devanagari plus Latin | Width 62.5–100; weight 100–900 | [Google Fonts family](https://github.com/google/fonts/tree/main/ofl/notoserifdevanagari) |

The family selection reflects Phase 3's actual aggregate: serif was the most frequent font category, sans serif was also
recurring, and a smaller handwritten/script group exists. Centered alignment was the strongest repeated alignment. These
are collection-specific observations, not quality or engagement claims. The software keeps every family overrideable;
it does not map emotion to a fixed typeface. Runtime retrieval can inspect current local evidence without making network
calls.

`manifest.json` records file hashes, source URLs, family source revisions where available, axes and license paths.
Generated typography overlays, previews, reports and actual knowledge records remain under ignored local output paths.
