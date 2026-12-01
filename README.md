# Data branch of `erasmus-network`

* `release/v4.0.0/` – working copy of release 4.0.0. The archived, citable release is the Zenodo record
  <https://doi.org/10.5281/zenodo.24703413>; please cite that DOI.
* `source/` – provenance only: `manifest.json` (URL, size, SHA-256 checksum and retrieval date of every source file),
  `acquire.log`, the ROR and Overture release identifiers, the HEI coordinates used for the point-of-interest step and
  the Overture point-of-interest counts. Third-party source files are not redistributed; `scripts/acquire.py` on the
  `main` branch downloads them from the providers.
* `geo/` – inputs (`geo_input.csv`: city strings, ECHE addresses of institutions without coordinates, existing points)
  and derived outputs of the geographic step (`out/`: GeoNames points of the city strings, Nominatim points of the
  addresses, NUTS 2021 and 2024 codes of every point). Only derived codes and coordinates are kept; the gazetteer and
  the boundary files are not redistributed.

Data licence: CC BY 4.0 (see the main README for the licences of the sources).
