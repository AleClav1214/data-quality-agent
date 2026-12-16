# Data Quality Report: package_log_messy

**Mode:** agent · **Rows audited:** 3,035 · **Issues:** 12 · **Rows affected:** 240 (7.9%)

**Data unchanged during audit:** yes (verified by fingerprint)

## Summary

I logged 12 real problems in the package log. The most serious are package IDs that are shared by rows with different details (20 rows) and 25 groups of exact duplicate rows (50 rows). Other serious problems are impossible weights (negative values, and values up to 1245.9 lbs), 2027 arrival and pickup dates (10 rows each), and 20 packages picked up before they arrived. Smaller problems are mixed date formats, carrier spellings that don't match (30 rows), malformed or missing emails, and missing carriers and weights (15 rows each). I did not log blank pickup dates. All 199 are Waiting or Returned packages, and every Picked Up row has a date, so those blanks are expected. One of my range checks (F014, weight above 150) used the wrong limits and flagged almost every row, so I discarded it. The weight problems are already covered by the earlier check (F004).

## Issues

| ID | Severity | Column | Problem | Rows | Suggested fix |
| --- | --- | --- | --- | ---: | --- |
| I02 | high | package_id | 20 rows share an ID in 'package_id' but have different details | 20 | Review the conflicting pairs against the source mailroom records, then correct or reissue IDs so each package has one. |
| I04 | high | weight_lbs | 20 values in 'weight_lbs' fall outside the business rule: outside [0.1, 150] | 20 | Check against the source or scale logs. Fix sign errors and misplaced decimals, and set values that can't be verified to blank. |
| I08 | high | arrival_date -> pickup_date | 20 rows have 'pickup_date' earlier than 'arrival_date' | 20 | Check the source log and correct the arrival or pickup date on these 20 rows. |
| I06 | high | arrival_date | 10 dates in 'arrival_date' fall outside [any, 2026-04-30] | 10 | Likely a year typo (2027 vs 2026). Confirm against source records and correct. |
| I07 | high | pickup_date | 10 dates in 'pickup_date' fall outside [any, 2026-04-30] | 10 | Likely a year typo. Verify and correct, and add entry validation against future dates. |
| I01 | medium | all | 50 rows are exact duplicates (25 groups of identical rows) | 50 | Remove the extra copy from each of the 25 duplicate groups, keeping one row each. |
| I05 | medium | arrival_date | 30 values in 'arrival_date' do not match the format %Y-%m-%d | 30 | Convert all arrival dates to YYYY-MM-DD. |
| I09 | medium | resident_email | 15 values in 'resident_email' do not match the email pattern | 15 | Correct them, or regenerate from resident_id using the r####@example.edu pattern, after confirming with the resident directory. |
| I03 | low | carrier | 30 rows in 'carrier' use a non-standard spelling of a category | 30 | Standardize to Amazon, UPS, USPS, FedEx, DHL, and use a dropdown or validation at entry. |
| I10 | low | resident_email | 15 missing values in 'resident_email' (broken down by 'status' in examples) | 15 | Fill from the resident directory using resident_id. |
| I11 | low | carrier | 15 missing values in 'carrier' (broken down by 'status' in examples) | 15 | Fill from carrier labels or logs where available, otherwise mark 'Unknown'. |
| I12 | low | weight_lbs | 15 missing values in 'weight_lbs' (broken down by 'status' in examples) | 15 | Backfill from source records if available, otherwise leave as blank and exclude from averages. |

## Details

### I02 · HIGH · 20 rows share an ID in 'package_id' but have different details

- **Why it matters:** The same package_id on rows with different details means the key isn't unique, which breaks migration and lookups, and it's unclear which record is right.
- **Suggested fix:** Review the conflicting pairs against the source mailroom records, then correct or reissue IDs so each package has one.
- **Examples:** package_id=PKG-00085 appears on 2 different rows; package_id=PKG-00331 appears on 2 different rows; package_id=PKG-00627 appears on 2 different rows; package_id=PKG-00679 appears on 2 different rows; package_id=PKG-01249 appears on 2 different rows
- **Spreadsheet rows:** 86, 90, 334, 338, 632, 636, 685, 689, 1261, 1265 (+10 more)

### I04 · HIGH · 20 values in 'weight_lbs' fall outside the business rule: outside [0.1, 150]

- **Why it matters:** Negative weights and values up to 1245.9 lbs are impossible for mailroom packages and distort weight averages and totals.
- **Suggested fix:** Check against the source or scale logs. Fix sign errors and misplaced decimals, and set values that can't be verified to blank.
- **Examples:** -2.9; -2.8; -2.5; -2.4; -2.3
- **Spreadsheet rows:** 668, 811, 937, 1148, 1365, 1380, 1398, 1601, 1727, 1836 (+10 more)

### I08 · HIGH · 20 rows have 'pickup_date' earlier than 'arrival_date'

- **Why it matters:** Packages picked up before they arrived give negative dwell times and signal bad dates.
- **Suggested fix:** Check the source log and correct the arrival or pickup date on these 20 rows.
- **Examples:** arrival_date=2026-01-13, pickup_date=2026-01-12; arrival_date=2026-01-14, pickup_date=2026-01-12; arrival_date=2026-01-15, pickup_date=2026-01-12; arrival_date=2026-01-16, pickup_date=2026-01-15; arrival_date=2026-01-16, pickup_date=2026-01-11
- **Spreadsheet rows:** 40, 67, 93, 107, 114, 438, 654, 873, 1097, 1177 (+10 more)

### I06 · HIGH · 10 dates in 'arrival_date' fall outside [any, 2026-04-30]

- **Why it matters:** Arrival dates in 2027 are in the future relative to the 2026-04-30 snapshot, so they are wrong and skew timelines.
- **Suggested fix:** Likely a year typo (2027 vs 2026). Confirm against source records and correct.
- **Examples:** 2027-01-19; 2027-01-28; 2027-01-30; 2027-02-07; 2027-02-10
- **Spreadsheet rows:** 211, 483, 538, 766, 837, 1591, 2006, 2055, 2072, 2691

### I07 · HIGH · 10 dates in 'pickup_date' fall outside [any, 2026-04-30]

- **Why it matters:** Pickup dates in 2027 are impossible for a 2026-04-30 snapshot and corrupt turnaround-time metrics.
- **Suggested fix:** Likely a year typo. Verify and correct, and add entry validation against future dates.
- **Examples:** 2027-01-20; 2027-01-30; 2027-02-01; 2027-02-08; 2027-02-10
- **Spreadsheet rows:** 211, 483, 538, 766, 837, 1591, 2006, 2055, 2072, 2691

### I01 · MEDIUM · 50 rows are exact duplicates (25 groups of identical rows)

- **Why it matters:** Exact duplicate rows inflate package counts and volume metrics.
- **Suggested fix:** Remove the extra copy from each of the 25 duplicate groups, keeping one row each.
- **Examples:** {'package_id': 'PKG-00235', 'resident_id': 'R-0229', 'resident_email': 'r0229@example.edu', 'carrier': 'Amazon', 'arrival_date': '2026-01-21', 'pickup_date': '2026-01-23', 'status': 'Picked Up', 'weight_lbs': '1.1', 'size_category': 'Small'}; {'package_id': 'PKG-00235', 'resident_id': 'R-0229', 'resident_email': 'r0229@example.edu', 'carrier': 'Amazon', 'arrival_date': '2026-01-21', 'pickup_date': '2026-01-23', 'status': 'Picked Up', 'weight_lbs': '1.1', 'size_category': 'Small'}
- **Spreadsheet rows:** 237, 238, 413, 414, 822, 823, 912, 913, 926, 927 (+40 more)

### I05 · MEDIUM · 30 values in 'arrival_date' do not match the format %Y-%m-%d

- **Why it matters:** Mixed date formats (e.g. 13-01-2026, 'January 14, 2026') may be misparsed or rejected, breaking time-based reports.
- **Suggested fix:** Convert all arrival dates to YYYY-MM-DD.
- **Examples:** 13-01-2026; January 14, 2026; 15-01-2026; January 16, 2026; 18-01-2026
- **Spreadsheet rows:** 39, 61, 95, 134, 182, 295, 395, 463, 480, 593 (+20 more)

### I09 · MEDIUM · 15 values in 'resident_email' do not match the email pattern

- **Why it matters:** Malformed emails (missing @, missing .edu, stray spaces) will bounce pickup notifications.
- **Suggested fix:** Correct them, or regenerate from resident_id using the r####@example.edu pattern, after confirming with the resident directory.
- **Examples:** r0329example.edu; r0334@example; r0389 @example.edu; r0178@example; r0063@example
- **Spreadsheet rows:** 83, 1083, 1146, 1544, 1573, 1651, 1694, 1762, 1790, 1861 (+5 more)

### I03 · LOW · 30 rows in 'carrier' use a non-standard spelling of a category

- **Why it matters:** Variant spellings (e.g. 'amazon', 'U.P.S.') split carrier totals in reports.
- **Suggested fix:** Standardize to Amazon, UPS, USPS, FedEx, DHL, and use a dropdown or validation at entry.
- **Examples:** 'amazon' looks like 'Amazon' (4 rows); 'AMAZON' looks like 'Amazon' (2 rows); 'ups' looks like 'UPS' (3 rows); 'U.P.S.' looks like 'UPS' (1 rows); 'usps' looks like 'USPS' (4 rows)
- **Spreadsheet rows:** 73, 230, 303, 651, 705, 759, 820, 824, 929, 958 (+20 more)

### I10 · LOW · 15 missing values in 'resident_email' (broken down by 'status' in examples)

- **Why it matters:** Packages without an email can't trigger notifications.
- **Suggested fix:** Fill from the resident directory using resident_id.
- **Examples:** status=Picked Up: 13 rows; status=Returned: 1 rows; status=Waiting: 1 rows
- **Spreadsheet rows:** 218, 569, 773, 1036, 1050, 1139, 1142, 1730, 1800, 1970 (+5 more)

### I11 · LOW · 15 missing values in 'carrier' (broken down by 'status' in examples)

- **Why it matters:** Missing carriers leave carrier-level reporting incomplete.
- **Suggested fix:** Fill from carrier labels or logs where available, otherwise mark 'Unknown'.
- **Examples:** status=Picked Up: 11 rows; status=Returned: 2 rows; status=Waiting: 2 rows
- **Spreadsheet rows:** 20, 148, 226, 253, 388, 475, 790, 930, 1056, 1222 (+5 more)

### I12 · LOW · 15 missing values in 'weight_lbs' (broken down by 'status' in examples)

- **Why it matters:** Missing weights bias weight statistics and may affect size categorization.
- **Suggested fix:** Backfill from source records if available, otherwise leave as blank and exclude from averages.
- **Examples:** status=Picked Up: 14 rows; status=Waiting: 1 rows
- **Spreadsheet rows:** 112, 768, 842, 1006, 1065, 1324, 1440, 1676, 1760, 1921 (+5 more)

## Steps the auditor took

1. `profile_dataset` 
2. `check_duplicates`  → F001
3. `check_duplicate_keys` {'column': 'package_id'} → F002
4. `check_category_variants` {'column': 'carrier'} → F003
5. `check_numeric_range` {'column': 'weight_lbs', 'min_value': 0.1, 'max_value': 150} → F004
6. `check_date_values` {'column': 'arrival_date'} → F005, F006
7. `check_date_values` {'column': 'pickup_date'} → F007
8. `check_date_order` {'start_column': 'arrival_date', 'end_column': 'pickup_date'} → F008
9. `check_pattern` {'column': 'resident_email', 'pattern': 'email'} → F009
10. `check_missing` {'group_by': 'status'} → F010, F011, F012, F013
11. `check_cross_field` {'if_column': 'status', 'if_values': ['Picked Up'], 'then_column': 'pickup_date', 'require': 'present'}
12. `check_cross_field` {'if_column': 'status', 'if_values': ['Waiting', 'Returned'], 'then_column': 'pickup_date', 'require': 'blank'}
13. `check_numeric_range` {'column': 'weight_lbs', 'min_value': 150} → F014
14. `log_issue` {'finding_id': 'F001', 'severity': 'medium', 'why_it_matters': 'Exact duplicate rows inflate package counts and volume metrics.', 'suggested_fix': 'Remove the extra copy from each of the 25 duplicate groups, keeping one row each.'}
15. `log_issue` {'finding_id': 'F002', 'severity': 'high', 'why_it_matters': "The same package_id on rows with different details means the key isn't unique, which breaks migration and lookups, and it's unclear which record is right.", 'suggested_fix': 'Review the conflicting pairs against the source mailroom records, then correct or reissue IDs so each package has one.'}
16. `log_issue` {'finding_id': 'F003', 'severity': 'low', 'why_it_matters': "Variant spellings (e.g. 'amazon', 'U.P.S.') split carrier totals in reports.", 'suggested_fix': 'Standardize to Amazon, UPS, USPS, FedEx, DHL, and use a dropdown or validation at entry.'}
17. `log_issue` {'finding_id': 'F004', 'severity': 'high', 'why_it_matters': 'Negative weights and values up to 1245.9 lbs are impossible for mailroom packages and distort weight averages and totals.', 'suggested_fix': "Check against the source or scale logs. Fix sign errors and misplaced decimals, and set values that can't be verified to blank."}
18. `log_issue` {'finding_id': 'F005', 'severity': 'medium', 'why_it_matters': "Mixed date formats (e.g. 13-01-2026, 'January 14, 2026') may be misparsed or rejected, breaking time-based reports.", 'suggested_fix': 'Convert all arrival dates to YYYY-MM-DD.'}
19. `log_issue` {'finding_id': 'F006', 'severity': 'high', 'why_it_matters': 'Arrival dates in 2027 are in the future relative to the 2026-04-30 snapshot, so they are wrong and skew timelines.', 'suggested_fix': 'Likely a year typo (2027 vs 2026). Confirm against source records and correct.'}
20. `log_issue` {'finding_id': 'F007', 'severity': 'high', 'why_it_matters': 'Pickup dates in 2027 are impossible for a 2026-04-30 snapshot and corrupt turnaround-time metrics.', 'suggested_fix': 'Likely a year typo. Verify and correct, and add entry validation against future dates.'}
21. `log_issue` {'finding_id': 'F008', 'severity': 'high', 'why_it_matters': 'Packages picked up before they arrived give negative dwell times and signal bad dates.', 'suggested_fix': 'Check the source log and correct the arrival or pickup date on these 20 rows.'}
22. `log_issue` {'finding_id': 'F009', 'severity': 'medium', 'why_it_matters': 'Malformed emails (missing @, missing .edu, stray spaces) will bounce pickup notifications.', 'suggested_fix': 'Correct them, or regenerate from resident_id using the r####@example.edu pattern, after confirming with the resident directory.'}
23. `log_issue` {'finding_id': 'F010', 'severity': 'low', 'why_it_matters': "Packages without an email can't trigger notifications.", 'suggested_fix': 'Fill from the resident directory using resident_id.'}
24. `log_issue` {'finding_id': 'F011', 'severity': 'low', 'why_it_matters': 'Missing carriers leave carrier-level reporting incomplete.', 'suggested_fix': "Fill from carrier labels or logs where available, otherwise mark 'Unknown'."}
25. `log_issue` {'finding_id': 'F013', 'severity': 'low', 'why_it_matters': 'Missing weights bias weight statistics and may affect size categorization.', 'suggested_fix': 'Backfill from source records if available, otherwise leave as blank and exclude from averages.'}
26. `finish` {'summary': "I logged 12 real problems in the package log. The most serious are package IDs that are shared by rows with different details (20 rows) and 25 groups of exact duplicate rows (50 rows). Other serious problems are impossible weights (negative values, and values up to 1245.9 lbs), 2027 arrival and pickup dates (10 rows each), and 20 packages picked up before they arrived. Smaller problems are mixed date formats, carrier spellings that don't match (30 rows), malformed or missing emails, and missing carriers and weights (15 rows each). I did not log blank pickup dates. All 199 are Waiting or Returned packages, and every Picked Up row has a date, so those blanks are expected. One of my range checks (F014, weight above 150) used the wrong limits and flagged almost every row, so I discarded it. The weight problems are already covered by the earlier check (F004)."}

_Stopped because: agent finished_
