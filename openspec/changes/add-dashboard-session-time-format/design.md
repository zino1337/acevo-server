## Context

Session cards already edit integer seconds. The validation report returns numeric durations, including a lap count for lap-based races.

## Decisions

- Convert only in the shared session-time field and the preview. Keep the existing form as the source for saving, profiles and pitstop eligibility.
- Keep the format in page memory. It applies across tabs and event changes and starts in seconds on reload, matching the approved mockup.
- Reuse the dashboard's Material fields and field-level errors. Edit `min:sec` as text so a short wait such as `0:07` represents exactly seven seconds.

## Risks

An unfinished time can look like zero or a partial value during typing. Validate the complete input before accepting it for saving or switching units.
