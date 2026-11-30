# Code book — Erasmus mobility network v4.0.0

Generated from the release files by `scripts/datapackage.py`.

## nodes

Institutions and other organisations.

| variable | type | description |
|---|---|---|
| `node_id` | string | Node identifier: 'EC:<Erasmus code>' (HEI with an Erasmus code), 'ROR:<id>' (partner-country HEI), 'U:<country>|<city>|<normalised name>' (organisation not linked to the register), 'UNK:<country>|<city>' (organisation name missing in the source) or 'UNK:<country>' (LLP unknown partner). |
| `out_participants` | integer | Participants sent, all years and layers. |
| `in_participants` | integer | Participants received, all years and layers. |
| `first_academic_year` | string | First academic year with mobility. |
| `last_academic_year` | string | Last academic year with mobility. |
| `node_type` | string | HEI (Erasmus code) | HEI (ROR, partner country) | unresolved organisation | unknown organisation (missing name). |
| `name` | string | Name (ETER local name when available, otherwise a register name or the most frequent raw string). |
| `name_en` | string | English name from ETER/EHESO. |
| `country` | string | Country, EU convention (EL = Greece, UK = United Kingdom). |
| `city` | string | City (register or source spelling). |
| `erasmus_code` | string | Erasmus institution code (normalised: single spaces). |
| `pic` | string | Participant Identification Code (ECHE 2021-2027 list). |
| `oid` | string | Organisation ID (ECHE 2021-2027 list). |
| `eter_id` | string | ETER/EHESO institution identifier (when the link is unique). |
| `eter_ids_all` | string | All ETER identifiers linked to the Erasmus code (semicolon separated). |
| `ror_id` | string | Research Organization Registry identifier (URL). |
| `grid_id` | string | GRID identifier (from the 2020 release or ROR). |
| `website` | string | Website (ECHE or ROR). |
| `lat` | number | Latitude (WGS84). |
| `lon` | number | Longitude (WGS84). |
| `coord_source` | string | Source of the coordinates: ETER | 2020 release | ROR (city level). |
| `nuts2` | string | NUTS 2 code (ETER). |
| `nuts3` | string | NUTS 3 code (ETER). |
| `eter_legal_status` | string | ETER legal status code (0 public, 1 private government-dependent, 2 private independent). |
| `in_eche_2021_2027` | boolean | True if the code is in the ECHE 2021-2027 list (24 Sep 2026). |
| `in_2020_release` | boolean | True if the code was a node of the 2020 release (v3). |
| `harmonised_id` | string | Identifier of the institution across mergers and double codes (component of codes linked by ETER, named after the current ECHE holder). |
| `alliance` | string | European Universities alliance(s) recorded by ETER/EHESO. |
| `kekva` | boolean | True for the 21 Hungarian universities maintained by public interest trusts (Council Implementing Decision (EU) 2022/2506). |
| `alliance_call_year` | number | First year in which ETER/EHESO records membership of the alliance. |
| `poi_bar_1000m` | number | Overture Maps places of group 'bar' within 1000 m of the institution. |
| `poi_culture_1000m` | number | Overture Maps places of group 'culture' within 1000 m of the institution. |
| `poi_food_1000m` | number | Overture Maps places of group 'food' within 1000 m of the institution. |
| `poi_green_1000m` | number | Overture Maps places of group 'green' within 1000 m of the institution. |
| `poi_bar_250m` | number | Overture Maps places of group 'bar' within 250 m of the institution. |
| `poi_culture_250m` | number | Overture Maps places of group 'culture' within 250 m of the institution. |
| `poi_food_250m` | number | Overture Maps places of group 'food' within 250 m of the institution. |
| `poi_green_250m` | number | Overture Maps places of group 'green' within 250 m of the institution. |

## edges_yearly

Directed weighted edges per academic year, layer and dimension.

| variable | type | description |
|---|---|---|
| `academic_year` | string | Academic year of the start of mobility (a year starts on 1 June), e.g. 2014/15. |
| `layer` | string | SMS student mobility for studies | SMT student traineeship | STA staff teaching | STT staff training. |
| `dimension` | string | intra (between programme countries) | international (to/from partner countries). |
| `s_node` | string | Sending node. |
| `r_node` | string | Receiving node. |
| `participants` | integer | Number of participants. |
| `female` | integer | Number of female participants. |
| `short_term` | integer | Participants with a short stay (student mobility < 60 days; all staff mobility). |
| `mean_duration_days` | number | Mean duration in days. |
| `s_harmonised` | string | Harmonised identifier of the sending node. |
| `r_harmonised` | string | Harmonised identifier of the receiving node. |

## linkage_audit

Organisation strings of the Erasmus+ records and linkage decisions.

| variable | type | description |
|---|---|---|
| `country` | string | Country, EU convention (EL = Greece, UK = United Kingdom). |
| `city` | string | City (register or source spelling). |
| `org` | string | Organisation string. |
| `n` | integer | Participants with this string. |
| `sides` | string | S sending, R receiving, RS both. |
| `node_id` | string | Node identifier: 'EC:<Erasmus code>' (HEI with an Erasmus code), 'ROR:<id>' (partner-country HEI), 'U:<country>|<city>|<normalised name>' (organisation not linked to the register), 'UNK:<country>|<city>' (organisation name missing in the source) or 'UNK:<country>' (LLP unknown partner). |
| `tier` | string | Confidence tier: A exact name, B explicit acronym or strong fuzzy, C weaker lexical evidence or name propagation, S structural. |
| `rule` | string | Rule that took the decision. |
| `name_score` | number | Best fuzzy name score (0-100). |
| `s_cos` | number | Cosine similarity of partner profiles (structural step). |
| `string_id` | string | Identifier of the organisation string (U: node id). |

## mobility_records

Harmonised record-level mobility table, one file per academic year.

| variable | type | description |
|---|---|---|
| `source` | string | LLP Erasmus | Erasmus+. |
| `period` | string | LLP 2007-2013 | E+ 2014-2020 | E+ 2021-2027. |
| `academic_year` | string | Academic year of the start of mobility (a year starts on 1 June), e.g. 2014/15. |
| `academic_year_reported` | string | Academic year as reported in the source. |
| `calendar_year` | integer | Calendar year of the Erasmus+ source file (start year). |
| `start_month` | string | Start month (YYYY-MM), Erasmus+ only. |
| `activity` | string | Activity label of the source. |
| `layer` | string | SMS student mobility for studies | SMT student traineeship | STA staff teaching | STT staff training. |
| `dimension` | string | intra (between programme countries) | international (to/from partner countries). |
| `short_term` | boolean | Participants with a short stay (student mobility < 60 days; all staff mobility). |
| `duration_days` | number | Duration in days (LLP students: months x 30.44). |
| `field_h` | string | Harmonised broad field (ISCED 1997 groups). |
| `field_isced_f` | string | ISCED-F 2013 field code (Erasmus+). |
| `level` | string | Study level: S short cycle, 1 first, 2 second, 3 third cycle. |
| `gender` | string | F | M. |
| `age` | number | Age. |
| `fewer_opp` | number | 1 if participant with fewer opportunities. |
| `sending_country` | string | Country of the sending organisation. |
| `sending_city` | string | City of the sending organisation (source). |
| `sending_org` | string | Sending organisation as written in the source (Erasmus+). |
| `sending_code` | string | Erasmus code of the sending HEI (LLP). |
| `s_node` | string | Sending node. |
| `receiving_country` | string | Country of the receiving organisation. |
| `receiving_city` | string | City of the receiving organisation (source). |
| `receiving_org` | string | Receiving organisation as written in the source (Erasmus+). |
| `receiving_code` | string | Erasmus code of the receiving HEI (LLP). |
| `r_node` | string | Receiving node. |
| `participants` | integer | Number of participants. |

## crosswalk_identifiers

Erasmus code, PIC, OID, ETER, ROR, GRID and harmonised identifier.

## alliance_membership_eter

European Universities alliance membership with first year (ETER/EHESO).

## validation_coverage

Share of participants linked to institutions by year, layer and side.

## validation_eter

Agreement of institution-year counts with ETER/EHESO.

## validation_structural_holdout

Hold-out test of the structural linkage.

## network_metrics

Yearly network statistics of the institution network.

## network_persistence_sms

Persistence of institution pairs between years (SMS).
