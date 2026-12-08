## 1. Review the dashboard

- [x] 1.1 Show the single update control in the local dashboard mockup. Verify automatic checking, cancellation, installation feedback, both themes and the mobile layout.
- [x] 1.2 Adopt the reviewed design with a permanent Update label and availability indicated by the enabled state.

## 2. Implement and verify

- [x] 2.1 Add the shared read-only build check. Test newer, equal, lower, missing and unreachable builds, concurrent page loads and retry.
- [x] 2.2 Wire the control to the existing updater and server lifecycle. Test a running and stopped game, cancellation, concurrent actions, install and restart failures, and the existing startup flags.
- [x] 2.3 Verify the control locally with Docker and document it in the dashboard README.
- [ ] 2.4 Deploy and verify the Steam comparison on Fleet Staging 5134. Exercise an actual installation when a newer build is available.

Local Docker verification: Firefox enabled Update for installed build `24944328`. SteamCMD installed `24991735` on an isolated copy with `AUTO_UPDATE=false`. The stopped game remained stopped and the button became disabled.
