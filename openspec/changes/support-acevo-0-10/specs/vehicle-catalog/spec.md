# Vehicle catalog

## Purpose

Give operators the official selectable AC EVO presets and their current performance indicators in every supported configuration flow.

## ADDED Requirements

### Requirement: Resolve the complete official fleet and current scores

For a 0.10 installation, the server SHALL expose the official catalog by mechanical preset ID, using the published display name, exact numeric performance indicator and classifying properties for each variant. The bundled 0.10 fallback SHALL give the same selectable presets and scores when the installed catalog is unavailable. A readable installed catalog SHALL supply its published values, including after a dashboard Steam update.

#### Scenario: Clean installation and offline configuration

- **WHEN** an operator selects all official cars on reference build 27201407, or configures this image before Steam downloads the catalog
- **THEN** the catalog has 110 unique official presets, covering the 100 returning variants and the ten additions in the score comparison
- **AND** the 100 existing selection tokens still resolve to their original presets and the ten new variants can each be selected and excluded individually

#### Scenario: Updated score reaches the operator

- **WHEN** the installed catalog becomes available or is refreshed after a Steam update
- **THEN** the next metadata/configuration read uses the current PI for each official preset, preserving source precision for downstream consumers
- **AND** the dashboard and documented Score column show the same value to one decimal place, including the 85 returning presets whose displayed score changes on 27201407

#### Scenario: Filter and select a variant near a PI boundary

- **WHEN** the full PI range is selected on build 27201407
- **THEN** it includes both Morgan Super 3 variants at 7.3249383 and the top preset at 42.9728661, with displayed limits 7.3 and 43.0
- **AND** searching, selecting, saving and reloading preserves variant IDs, ballast and restrictor even when two variants share the same displayed PI

### Requirement: Keep the same vehicle identity across configuration and timing

Selection, category and exclusion filters, the dashboard, public documentation and allowed-car payloads SHALL use the same preset identity. Live driver labels, existing standings and Discord records SHALL resolve verified runtime model IDs through the existing naming rules. Installed mods SHALL retain the existing overlay/conflict behavior and unknown-PI handling.

#### Scenario: Two trims share a runtime model

- **WHEN** separate official variants have a common runtime car name
- **THEN** the operator can select them separately while a timing event carrying only the model resolves to the model display name
- **AND** upgrading display metadata preserves existing leaderboard keys and recorded times

#### Scenario: Existing mod alongside new official cars

- **WHEN** a mod with an unknown PI or a supported official-preset overlay is installed
- **THEN** the operator can still find the mod under its existing filters, with its mod status and no invented score
- **AND** overlapping preset IDs follow the existing ownership behavior and the allowed list contains no duplicate ID
