# Clinical protocols

A doctor approves a plan for a specific diagnosis, schedule and questionnaire. The plan captures its author, activation timestamp, source URL, and versioned question and rule snapshots. The same patient may have multiple active plans. The form supports required and optional fields, conditional rendering, English/Hindi/Marathi question labels, and an optional custom text prompt.

| Condition | Monitoring examples | Clinical reference |
|---|---|---|
| Oncology | Patient-reported fever and pain change, optional temperature | [NCI: Infection and neutropenia during cancer treatment](https://www.cancer.gov/about-cancer/treatment/side-effects/infection) |
| Heart failure | Increased breathlessness, swelling, optional weight | [AHA: Managing heart failure symptoms](https://www.heart.org/en/health-topics/heart-failure/warning-signs-of-heart-failure/managing-heart-failure-symptoms) |
| Type 2 diabetes | Glucose availability, value and context | [CDC: Monitoring blood sugar](https://www.cdc.gov/diabetes/diabetes-testing/monitoring-blood-sugar.html) |

References support the subjects covered by the sample questions. The prototype's default rule opens a human review when the patient requests it. Synthetic mode adds a clearly labelled combined symptom scenario and the backend enforces the synthetic patient requirement. The API accepts clinician-specified per-plan limits only with canonical units, reason, source, and approving clinician. The application supplies no numeric treatment or emergency thresholds. NEWS2 is outside the home monitoring implementation.

Numeric trends use available readings in a 30-day window, retaining the latest source, sample count, unit, baseline deviation, and a rate of change where enough time has elapsed. The engine records completeness and current evidence separately. Missingness is not treated as evidence of stability. Scheduled check-ins that pass their submission deadline generate a missed event, task, and in-app reminders. Staff choose and document clinical actions.
