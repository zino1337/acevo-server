## 1. Review the dashboard

- [x] 1.1 Show the single update control in the local dashboard mockup. Verify automatic checking, cancellation, installation feedback, both themes and the mobile layout.
- [x] 1.2 Adopt the reviewed design with a permanent Update label and availability indicated by the enabled state.

## 2. Implement and verify

- [x] 2.1 Add the shared read-only build check. Test newer, equal, lower, missing and unreachable builds, concurrent page loads and retry.
- [x] 2.2 Wire the control to the existing updater and server lifecycle. Test a running and stopped game, cancellation, concurrent actions, install and restart failures, and the existing startup flags.
- [x] 2.3 Verify the control locally with Docker and document it in the dashboard README.
- [x] 2.4 Deploy and verify the Steam comparison on Fleet Staging 5134.
- [ ] 2.5 Complete an authenticated installation on Fleet and verify the resumed game. Steam temporarily rate-limited the staging login.

Local Docker verification: Firefox enabled Update for installed build `24944328`. SteamCMD installed `24991735` on an isolated copy with `AUTO_UPDATE=false`. The stopped game remained stopped and the button became disabled.

Fleet staging 5134: the deployed dashboard compared installed build `24944328` with public build `24991735`. The real Update button was enabled. Steam rejected the configured login (exit 5). The error appeared in dashboard status and the game was started again on its previous build. After the stale Steam Guard code was removed, the next startup login reported `Rate Limit Exceeded`. Startup updates remain enabled.

## 3. Dashboard feedback

- [x] 3.1 Show immediate update progress, actionable errors and a manual retry for an outstanding build.
- [x] 3.2 Gate Save and Save & Apply on configuration changes, including edits made during a save.
- [x] 3.3 Test the failure and retry flow, form changes, and the deployed controls on staging.

Firefox verified a delayed response, a rate-limited update and a successful same-tab retry against the local dashboard with a controlled installer. On Fleet 5134 the HTTPS assets matched the staging commit, changing and reverting the live form toggled both save buttons, and the deployed UI passed the retry flow with simulated Steam responses. The running game reported build `24944328` with `24991735` available.
