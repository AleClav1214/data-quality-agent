# Data Quality Report: mpg_messy

**Mode:** agent · **Rows audited:** 400 · **Issues:** 8 · **Rows affected:** 70 (17.5%)

**Data unchanged during audit:** yes (verified by fingerprint)

## Summary

I found and logged 8 problems. The most serious are impossible values: 5 mpg readings between 130 and 288, and 10 weights outside 1,500–6,000 lbs (from 828 up to 34,300). Other problems: 16 rows are exact duplicates (8 groups). The origin column has 15 rows with inconsistent spelling or case. 8 weights are stored as text, such as "2220 lbs". There are also placeholder or missing values in mpg (5), horsepower (6) and weight (5). Horsepower, model year, acceleration and displacement were all within realistic ranges. I didn't flag repeated car names, because the same model can appear in different years. Fixing these needs a person to check the source data.

## Issues

| ID | Severity | Column | Problem | Rows | Suggested fix |
| --- | --- | --- | --- | ---: | --- |
| I04 | high | weight | 10 values in 'weight' fall outside the business rule: outside [1500, 6000] | 10 | Verify against source; fix scaling/typos (e.g. 21500 might be 2150) or blank them out. |
| I02 | high | mpg | 5 values in 'mpg' fall outside the business rule: outside [5, 60] | 5 | Check against the source; correct (possible scaling/typo) or set to missing. |
| I05 | medium | all | 16 rows are exact duplicates (8 groups of identical rows) | 16 | Remove the repeated copies, keeping one row per car model/year. |
| I01 | medium | origin | 15 rows in 'origin' use a non-standard spelling of a category | 15 | Trim whitespace and lowercase origin to usa/japan/europe. |
| I03 | medium | weight | 8 values in 'weight' are not numbers | 8 | Strip units and thousands separators and store weight as a plain number in lbs. |
| I06 | medium | mpg | 5 missing values in 'mpg' | 5 | Recover from the source or exclude those rows from mpg analysis; use real nulls. |
| I08 | medium | weight | 5 missing values in 'weight' | 5 | Recover from the source or leave as proper nulls and exclude from weight analysis. |
| I07 | low | horsepower | 6 missing values in 'horsepower' | 6 | Replace '?' with null or fill from the source. |

## Details

### I04 · HIGH · 10 values in 'weight' fall outside the business rule: outside [1500, 6000]

- **Why it matters:** Weights such as 828 or 34,300 lbs are implausible for cars and skew weight-based analysis.
- **Suggested fix:** Verify against source; fix scaling/typos (e.g. 21500 might be 2150) or blank them out.
- **Examples:** 828.0; 891.0; 973.0; 1356.0; 21500.0
- **Spreadsheet rows:** 36, 176, 178, 208, 261, 286, 307, 314, 344, 385

### I02 · HIGH · 5 values in 'mpg' fall outside the business rule: outside [5, 60]

- **Why it matters:** mpg values of 130-288 are impossible and would badly distort averages.
- **Suggested fix:** Check against the source; correct (possible scaling/typo) or set to missing.
- **Examples:** 130.0; 150.0; 194.0; 202.0; 288.0
- **Spreadsheet rows:** 71, 158, 255, 311, 368

### I05 · MEDIUM · 16 rows are exact duplicates (8 groups of identical rows)

- **Why it matters:** Exact duplicate rows double-count some cars in totals and averages.
- **Suggested fix:** Remove the repeated copies, keeping one row per car model/year.
- **Examples:** {'mpg': '23', 'cylinders': '4', 'displacement': '120', 'horsepower': '97', 'weight': '2506', 'acceleration': '14.5', 'model_year': '72', 'origin': 'japan', 'name': 'toyouta corona mark ii (sw)'}; {'mpg': '23', 'cylinders': '4', 'displacement': '120', 'horsepower': '97', 'weight': '2506', 'acceleration': '14.5', 'model_year': '72', 'origin': 'japan', 'name': 'toyouta corona mark ii (sw)'}
- **Spreadsheet rows:** 83, 84, 109, 110, 135, 136, 160, 161, 170, 171 (+6 more)

### I01 · MEDIUM · 15 rows in 'origin' use a non-standard spelling of a category

- **Why it matters:** Case and spacing variants of origin split groupings, so charts by origin undercount each region.
- **Suggested fix:** Trim whitespace and lowercase origin to usa/japan/europe.
- **Examples:** 'Usa' looks like 'usa' (4 rows); 'USA' looks like 'usa' (2 rows); 'usa ' looks like 'usa' (2 rows); 'JAPAN' looks like 'japan' (2 rows); 'Japan' looks like 'japan' (1 rows)
- **Spreadsheet rows:** 4, 53, 77, 93, 111, 191, 246, 264, 310, 312 (+5 more)

### I03 · MEDIUM · 8 values in 'weight' are not numbers

- **Why it matters:** Weights stored as text ("2220 lbs", "3,892") break numeric calculations and imports.
- **Suggested fix:** Strip units and thousands separators and store weight as a plain number in lbs.
- **Examples:** 2220 lbs; 3,892; 4042 lbs; 3,102; 2957 lbs
- **Spreadsheet rows:** 50, 73, 90, 128, 183, 189, 224, 268

### I06 · MEDIUM · 5 missing values in 'mpg'

- **Why it matters:** mpg is the key metric, and blank or 'N/A' values are excluded or mishandled in analysis.
- **Suggested fix:** Recover from the source or exclude those rows from mpg analysis; use real nulls.
- **Examples:** ''; 'N/A'
- **Spreadsheet rows:** 25, 35, 64, 249, 350

### I08 · MEDIUM · 5 missing values in 'weight'

- **Why it matters:** Missing weights lead to incomplete weight/mpg analysis.
- **Suggested fix:** Recover from the source or leave as proper nulls and exclude from weight analysis.
- **Examples:** 'N/A'; ''
- **Spreadsheet rows:** 88, 108, 217, 328, 339

### I07 · LOW · 6 missing values in 'horsepower'

- **Why it matters:** '?' placeholders in horsepower make the column non-numeric and can break loads.
- **Suggested fix:** Replace '?' with null or fill from the source.
- **Examples:** '?'
- **Spreadsheet rows:** 129, 144, 163, 291, 365, 386

## Steps the auditor took

1. `profile_dataset` 
2. `check_category_variants` {'column': 'origin'} → F001
3. `check_numeric_range` {'column': 'mpg', 'min_value': 5, 'max_value': 60} → F002
4. `check_numeric_range` {'column': 'weight', 'min_value': 1500, 'max_value': 6000} → F003, F004
5. `check_numeric_range` {'column': 'horsepower', 'min_value': 40, 'max_value': 300}
6. `check_numeric_range` {'column': 'model_year', 'min_value': 70, 'max_value': 82}
7. `check_numeric_range` {'column': 'acceleration', 'min_value': 6, 'max_value': 30}
8. `check_numeric_range` {'column': 'displacement', 'min_value': 60, 'max_value': 500}
9. `check_duplicates`  → F005
10. `check_missing`  → F006, F007, F008
11. `log_issue` {'finding_id': 'F001', 'severity': 'medium', 'why_it_matters': 'Case and spacing variants of origin split groupings, so charts by origin undercount each region.', 'suggested_fix': 'Trim whitespace and lowercase origin to usa/japan/europe.'}
12. `log_issue` {'finding_id': 'F002', 'severity': 'high', 'why_it_matters': 'mpg values of 130-288 are impossible and would badly distort averages.', 'suggested_fix': 'Check against the source; correct (possible scaling/typo) or set to missing.'}
13. `log_issue` {'finding_id': 'F003', 'severity': 'medium', 'why_it_matters': 'Weights stored as text ("2220 lbs", "3,892") break numeric calculations and imports.', 'suggested_fix': 'Strip units and thousands separators and store weight as a plain number in lbs.'}
14. `log_issue` {'finding_id': 'F004', 'severity': 'high', 'why_it_matters': 'Weights such as 828 or 34,300 lbs are implausible for cars and skew weight-based analysis.', 'suggested_fix': 'Verify against source; fix scaling/typos (e.g. 21500 might be 2150) or blank them out.'}
15. `log_issue` {'finding_id': 'F005', 'severity': 'medium', 'why_it_matters': 'Exact duplicate rows double-count some cars in totals and averages.', 'suggested_fix': 'Remove the repeated copies, keeping one row per car model/year.'}
16. `log_issue` {'finding_id': 'F006', 'severity': 'medium', 'why_it_matters': "mpg is the key metric, and blank or 'N/A' values are excluded or mishandled in analysis.", 'suggested_fix': 'Recover from the source or exclude those rows from mpg analysis; use real nulls.'}
17. `log_issue` {'finding_id': 'F007', 'severity': 'low', 'why_it_matters': "'?' placeholders in horsepower make the column non-numeric and can break loads.", 'suggested_fix': "Replace '?' with null or fill from the source."}
18. `log_issue` {'finding_id': 'F008', 'severity': 'medium', 'why_it_matters': 'Missing weights lead to incomplete weight/mpg analysis.', 'suggested_fix': 'Recover from the source or leave as proper nulls and exclude from weight analysis.'}
19. `finish` {'summary': 'I found and logged 8 problems. The most serious are impossible values: 5 mpg readings between 130 and 288, and 10 weights outside 1,500–6,000 lbs (from 828 up to 34,300). Other problems: 16 rows are exact duplicates (8 groups). The origin column has 15 rows with inconsistent spelling or case. 8 weights are stored as text, such as "2220 lbs". There are also placeholder or missing values in mpg (5), horsepower (6) and weight (5). Horsepower, model year, acceleration and displacement were all within realistic ranges. I didn\'t flag repeated car names, because the same model can appear in different years. Fixing these needs a person to check the source data.'}

_Stopped because: agent finished_
