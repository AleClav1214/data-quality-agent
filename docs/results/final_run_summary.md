# Evaluation summary (final run, model claude-sonnet-5-5)

Run 2026-12-16T01:11:41 at commit 90ec096. Italic rows are reference points, not auditor results.

True slope: -7.65 mpg per 1,000 lbs

| Dataset | Auditor | Caught | Recall | False alarms | Precision | kg weights caught | Slope error |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mpg | *No cleaning* | — |  | — |  |  | 93.1% |
| mpg | **Baseline script** | 66 / 72 | 92% | 0 | 100% | 0 / 6 | 4.5% |
| mpg | **AI agent** | 70 / 72 | 97% | 0 | 100% | 4 / 6 | 2.5% |
| mpg | *Script + described ranges* | 70 / 72 | 97% | 0 | 100% | 4 / 6 | 2.5% |
| mpg | *Projection: script + weight rule 1,500-6,000 lbs* | — |  | — |  | 4 / 6 | 2.5% |
| mpg | *Floor: every planted error caught* | — |  | — |  |  | 1.0% |
| package_log | **Baseline script** | 227 / 240 | 95% | 197 | 54% |  | — |
| package_log | **AI agent** | 240 / 240 | 100% | 0 | 100% |  | — |
| package_log | *Script + described ranges* | 240 / 240 | 100% | 192 | 56% |  | — |

Agent on mpg: model claude-sonnet-5-5, 4 API calls, 19 tool calls, 22,035 input + 2,471 output tokens, about $0.047; stop: agent finished
Agent on package_log: model claude-sonnet-5-5, 5 API calls, 26 tool calls, 33,922 input + 3,597 output tokens, about $0.066; stop: agent finished

What the numbers say:
  - MPG slope error: agent 2.5% vs script 4.5% -> agent is better by 1.9 points.
  - MPG vs projection (2.5%): agent is equal by 0.0 points. (The projection is a what-if, not an agent result.)
  - Expected range 1.0%-4.5% (floor to script): agent is inside it.
  - Kilogram weights caught: agent 4/6, script 0/6, projection 4/6.
  - mpg: recall 97% vs 92% (script), precision 100% vs 100%, false alarms 0 vs 0.
  - mpg, fairer test: against the script given the described ranges, the agent caught 70 vs 70 with 0 vs 0 false alarms.
  - package_log: recall 100% vs 95% (script), precision 100% vs 54%, false alarms 0 vs 197.
  - package_log, fairer test: against the script given the described ranges, the agent caught 240 vs 240 with 0 vs 192 false alarms.

README check: the script, ranges, raw, projection and floor numbers match the README.
