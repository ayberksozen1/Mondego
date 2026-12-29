# Calibration and validation protocol

This summary covers the vessel catalogue and the experiments that use it. The entry numbers identify
the methods used in the scenario files, scripts and results. The [experiment guide](../README.md#protocol-entries)
maps the numbers to the analyses and the [data catalogue](../data/README.md) lists the inputs and their sources.

## Aim

Use open records to calibrate the [vessel catalogue](../../src/yard_sim/catalogs/vessels.py) and test its
predictions on separate records. The weather, tide and scheduling logic are not part of this calibration.

## Quantities

| Quantity | Model parameter | Open sources |
|---|---|---|
| Build duration: contract to delivery, and construction start (steel cutting or keel laying) to delivery | stage `effort` (work content) and the quoted delivery period `duration` | builders' and trade-press delivery reports, classification registers, public procurement notices, theses and papers |
| Work content in person-hours | stage `effort` through the labour pace of the crew | compensated gross tonnage (OECD coefficients) times published person-hours per CGT; published man-hour figures for small craft |
| Hull material quantity | hull-stage materials (kg) | published structural-weight estimates and builders' published weights |
| Launch mass | `launch_mass_t` | published lightship or launch weights of comparable vessels |
| Price | `price` | contract values in public procurement notices and builders' reports |
| Material prices | `base_price` per unit in `catalogs/materials.py` | public price statistics and indices |

## Records

One row per vessel in `experiments/data/open_build_records.csv`, with: record id, type class, length overall
(m), beam (m), hull material, powered or not, country of the yard, contract date, construction-start date and
which event it is, launch date, delivery date, contract value with currency and year, lightship or launch
weight (t), source URLs, date retrieved, notes. A date given only to the month is set to the 15th; a date
given only to the year is not used. Yard and vessel names stay in the data file and its sources only; the
article does not name them.

Inclusion: new builds delivered from 2005 to 2026; length overall from 7 to 55 m; types that the catalogue
has (pilot, crew transfer, patrol, search and rescue, fishing, tug, workboat, ferry, research and survey,
fireboat, yacht, buoy tender, logistics); hull of steel, aluminium, composite or wood. Excluded: conversions
and refits, and records with a delivery date but neither a contract nor a construction-start date.

Selection follows the eligibility criteria regardless of the recorded duration. Each retained record identifies
its sources. Additional test groups are evaluated separately.

## Calibration and validation

The last hexadecimal digit of the SHA-256 digest of each record ID determines its group. Digits 0 to 4
assign a record to validation (5 of 16 possible values). The remaining digits assign it to calibration.
Only calibration records enter the fits. The same split applies to the price and weight records.

[Calibration targets](derive_calibration.py) use the observed durations, prices and weights. Prices are
converted to euros at the contract year's mean exchange rate and adjusted to 2025 euros using the
euro-area HICP. The [model parameters](../../src/yard_sim/catalogs/calibration.py) specify the share of
time for design and procurement (0.32), the share of work before launch (0.75) and the research time scale
(4.7 calendar days per catalogue day).

[Validation](validate.py) matches each eligible record to the two nearest catalogue designs of the same
role and hull material and interpolates in log length. The calibrated contract-to-delivery estimate is
4.7 times the quoted period. The construction-to-delivery estimate is 0.68 times that value.

Report the median ratio of predicted to observed duration with a 95% bootstrap interval, the fraction
within a factor of 1.5 and Spearman's rank correlation. Agreement requires a median ratio from 0.8 to
1.25 and a rank correlation of at least 0.5. Report both the uncalibrated and calibrated results.

## Method index

### Vessel data and operating assumptions

| Entry | Method |
|---|---|
| 1 | Include small craft with two dated events or a stated duration in group D. |
| 2 | Apply the record split to prices and weights. |
| 3 | Use Eurostat exchange rates and the euro-area HICP for price comparisons. |
| 4 | Estimate work content, crew allocation and design time separately. |
| 5 | Set the timing and work shares and the naval programme multiplier. |
| 6 | Compare predicted and observed durations for the held-out records. |
| 7 | Use group E as an independent test set and flag classes shared with the initial collection. |
| 8 | Score group E separately and with the initial validation set. |
| 9 | Estimate the time scale by operator type from dated records. |
| 15 | Use published labour figures from group L and assess the coverage of the builders in group Y. |
| 16 | Match EU award notices to public delivery records in group T. |
| 17 | Limit the crew on one hull to 0.54 workers per metre under simulation rules. |
| 18 | Estimate work-content factors for the simulation. |
| 19 | Use sufficient opening cash for comparisons across the same orders. |
| 20 | Fit contract price factors and compare opening cash levels. |
| 29 | Test commercial craft in group F. |
| 39 | Check service craft and throughput using group G. |

### Order book replays

| Entry | Method |
|---|---|
| 10 | Replay the order book of an eligible builder in group Y. |
| 11 | Isolate production delays from cash constraints. |
| 12–13 | Define announcement dates and the reports that qualify as evidence. |
| 14 | Apply the yard's hull size limits. |
| 24, 33 | Explore sensitivity to workforce, slipway positions and the announcement period. |
| 46–49 | Explore event date bounds, work in progress, additional sources and the number of building positions. |
| 50–54 | Explore annual staffing, working weeks, closures and the allocation of crews across years. |

### Environmental inputs

| Entry | Method |
|---|---|
| 28, 31 | Compare weather inputs with observations at Monte Real, Coimbra and Ovar. |
| 30, 32 | Check tides against the Cascais gauge and run paired schedules with measured tides. |
| 41 | Map offshore wave heights to nearshore conditions. |
| 42 | Cross-validate by year, check the port tide gauge and fit a length-based duration predictor. |
| 43 | Test alternative nearshore fits, pair duration errors by record and shift tide timing by 32 minutes. |
| 59 | Compare wave limits with recorded access restrictions at the port entrance. |
| 64 | Compare summer time counted from the start of the run with calendar-based summer time. |

### Scheduling and capacity

| Entry | Method |
|---|---|
| 21–22 | Vary the order arrival rate and isolate the crew and work-content effects. |
| 23 | Explore shortest processing time as a dispatching rule. |
| 25–27 | Vary the wave limit and outdoor work share and explore the effect of low water on deep hulls. |
| 34–36 | Compare fixed sea-trial limits and vessel-specific limits over runs to completion. |
| 37 | Separate the effects of the slipway position and the fabrication station. |
| 38 | Check the assignment of wave limits to designs, opening cash and Sobol index stability. |
| 40 | Compare an extra berth with an extra slipway position and fabrication station. |
| 44–45 | Explore the interaction of both additions and compare them at a lighter load. |
| 55 | Compute the berth-to-slipway load ratio and compare it with the ranking of the two additions. |
| 56 | Apply the fixed ratio thresholds to seven other model yards. |
| 57 | Vary channel depth, return conditions and shift length. |
| 58 | Test sea-trial windows of two and six hours. |
| 60 | Assess the distribution of delays, on-time share, seed subsets and simultaneous intervals. |
| 61–62 | Vary the nearshore fitting years and the crew limit per hull. |
| 63 | Estimate the share of variance attributable to seeds in the Sobol design. |
