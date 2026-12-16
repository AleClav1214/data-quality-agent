# 5 agent runs on mpg with claude-haiku-5-5

| Run | Caught | False alarms | Kg weights | Slope error | Issues | Checks | API calls | Cost | Ended |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 70 / 72 | 3 | 4 | 2.5% | 9 | 10 | 5 | $0.0034 | agent finished |
| 2 | 70 / 72 | 0 | 4 | 2.5% | 8 | 11 | 4 | $0.0022 | agent finished |
| 3 | 70 / 72 | 0 | 4 | 2.5% | 8 | 9 | 4 | $0.0024 | agent finished |
| 4 | 70 / 72 | 0 | 4 | 2.5% | 8 | 8 | 4 | $0.0023 | agent finished |
| 5 | 70 / 72 | 0 | 4 | 2.5% | 8 | 9 | 3 | $0.0020 | agent finished |

Total cost: about $0.012

Checks made in every run (7):
  - check_category_variants(column=origin)
  - check_duplicates()
  - check_missing()
  - check_numeric_range(column=horsepower, max_value=300, min_value=40)
  - check_numeric_range(column=model_year, max_value=82, min_value=70)
  - check_numeric_range(column=mpg, max_value=60, min_value=5)
  - check_numeric_range(column=weight, max_value=6000, min_value=1500)
Checks made in only some runs (7):
  - 4 of 5: check_numeric_range(column=cylinders, max_value=8, min_value=3)
  - 3 of 5: check_duplicate_keys(column=name)
  - 1 of 5: check_missing(columns=['mpg', 'horsepower', 'weight'], group_by=name)
  - 1 of 5: check_duplicates(subset=['name', 'model_year'])
  - 1 of 5: check_numeric_range(column=mpg, max_value=46.6, min_value=9)
  - 1 of 5: check_numeric_range(column=acceleration, max_value=25, min_value=8)
  - 1 of 5: check_pattern(column=weight, pattern=^\d+(\.\d+)?$)

Issues logged (times logged, severities given, rows):
  - duplicate_row in None: 6 times in 5 runs; medium x4, high x2; rows [16, 19]
  - category_variant in origin: 5 times in 5 runs; low x3, medium x2; rows [15]
  - invalid_format in weight: 5 times in 5 runs; medium x5; rows [8]
  - missing in horsepower: 5 times in 5 runs; medium x5; rows [6]
  - missing in mpg: 5 times in 5 runs; medium x4, low x1; rows [5]
  - missing in weight: 5 times in 5 runs; medium x4, low x1; rows [5]
  - out_of_range in mpg: 5 times in 5 runs; high x5; rows [5]
  - out_of_range in weight: 5 times in 5 runs; high x5; rows [10]
