# Proposal

## Why

Drivers who follow the server on Discord want to hear when someone beats the overall Practice record for a track and layout.

## What Changes

- Send one short Discord message for a new overall record. Operators choose whether the first valid time on an empty leaderboard counts.
- Let operators configure the integration in the server dashboard and control announcements from the leaderboard admin view.
- Support an optional environment variable for unattended setups.

## Capabilities

### New Capabilities

- `discord-record-notifications` covers the Discord destination, its admin controls and the delivery of record messages.

### Modified Capabilities

## Impact

Uses the existing leaderboard writer, both admin interfaces and a Discord incoming webhook. The feature is optional and requires no published leaderboard port.
