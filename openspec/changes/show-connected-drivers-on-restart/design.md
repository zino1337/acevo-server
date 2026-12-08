## Decisions

Read `/api/server/live` once when a relevant confirmation opens. Use the same count as the Live tab. Keep the action text, build numbers and configuration-conflict details in the existing dialog.

A short lookup timeout lets the admin proceed with a generic disconnect notice if live data is unavailable. The count is a snapshot at confirmation time.
