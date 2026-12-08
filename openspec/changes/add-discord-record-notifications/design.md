# Design

## Context

The Practice parser already submits attributed personal bests to one SQLite writer. Both HTTP listeners run in the same process. Dashboard profiles represent game configuration and can be copied between servers.

## Decisions

- Compare the lap with the previous minimum for its track and layout in the existing writer. When there is no previous time, use the shared “Announce first record” setting (on by default). Commit and publish the result before handing a qualifying notification to a background sender. Keep the public standings independent of network latency.
- Use a small settings row in the existing leaderboard database. An optional `LEADERBOARD_DISCORD_WEBHOOK_URL` supplies the initial destination. A locally saved destination takes precedence. Toggling delivery preserves the destination and takes effect immediately.
- Use the Discord HTTPS webhook endpoint directly with a short timeout and disabled mentions. Only accept Discord webhook URLs, keep the token on the server and report delivery failures without logging the URL. Send once per record.
- Use one shared setting for both admin interfaces. Configuration contains a small Discord section. A Discord action next to leaderboard moderation opens a compact dialog. Both offer a write-only Webhook URL field, an announcements switch and Save. Follow the existing light and dark themes.

## Risks and verification

If Discord is unavailable the record persists but its notification can be missed. Exercise the normal parser with an isolated local database, verify delivery to the operator's channel and inspect both interfaces in the browser.
