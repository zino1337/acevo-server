# AC EVO 0.10 acceptance record

## Local comparison on 2026-12-09

The official Windows reference uses Steam dedicated-server app 4564210, build 27201407. The 72 original commands and the two supplemental circuit ignition captures are described in [the evidence index](impact.md). The automated regressions compare the server and season documents for the stored profiles, the changing assist block for each intermediate assist command and the reference fields for the combined Eifel configuration. The single-precision slider comparison allows a difference of 0.0000001. Numeric catalog PIs are checked at their published precision.

Chromium exercised the real dashboard and its HTTP service on a temporary profile at desktop width and 390 CSS pixels in light and dark mode. Checks included keyboard tabs, all three mode menus, nine assists, runtime-model search, per-variant selection and ballast, named profile save/load, Save & Apply, and a legacy Damp → Rain edit in both circuit modes. The [dashboard image](../../../../docs/dashboard-light-dark.png) shows this candidate.

Five network-isolated containers exercised the normal `run_server.sh` startup with an executable recording the arguments supplied to Proton. Normal, local, empty, quoted and malformed inputs preserved gameplay logging and both decodable native documents. Quoted spaces, an empty argument, a Unicode name, dollar signs and a wildcard retained their literal argument boundaries.

## Fleet Staging

On 2026-12-09 the operator selected the ACEVO project in Fleet Production. Its existing STAGING server 5134 belongs to app 680, configuration 525, deployment 1806 and binary 1131 in Gravelines. The authenticated dashboard initially reported the game running on installed build 24944328 with zero drivers and zero installed mods. Fleet accepted a backup of both persistent mounts named `before-acevo-0-10-20261209`. The [acceptance tasks](../tasks.md#6-fleet-staging-live-acceptance) define the expectations for one driver and one client.

| Case | Expected observation                                                                                           | Actual observation                                                 | Status |
| ---- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------ |
| 6.1  | Restore point, candidate image digest, installed manifest, endpoints and running Proton server                 | Server 5134 identified, pre-update mount backup requested          | Open   |
| 6.2  | Authenticated update changes an older manifest, preserves both prior running/stopped states and persisted data | Requires an eligible staging installation                          | Open   |
| 6.3  | Operator can edit, preview, switch priority, save/apply and control the deployed server                        | Requires deployed dashboard                                        | Open   |
| 6.4  | Client accepts included variants and rejects exclusions, deployed catalogs match the running build             | Requires deployed catalogs and client                              | Open   |
| 6.5  | One driver joins Eifel, exercises traffic, parks, Time Attack, solo Sprint eligibility and lobby visibility    | Requires running game and driver                                   | Open   |
| 6.6  | One driver completes Practice and six race starts with the expected finish and pit-stop rules                  | Requires running game and driver                                   | Open   |
| 6.7  | A valid improvement reaches the leaderboard and staging Discord, ineligible activity is excluded               | Requires driver, persisted records and staging Discord destination | Open   |
| 6.8  | Each case links its time, revision, game build, evidence and result. Prior state restored                      | Awaiting live cases                                                | Open   |

### Coverage by specification scenario

| Specification                                                     | Scenario                                          | Fleet case |
| ----------------------------------------------------------------- | ------------------------------------------------- | ---------- |
| [event-configuration](../specs/event-configuration/spec.md)       | An existing server upgrades                       | 6.2, 6.6   |
| [event-configuration](../specs/event-configuration/spec.md)       | Match the native Practice payload                 | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | Start or switch to Free Roam                      | 6.5        |
| [event-configuration](../specs/event-configuration/spec.md)       | Combine independently captured Free Roam settings | 6.5        |
| [event-configuration](../specs/event-configuration/spec.md)       | Preserve park names and distinguish capacities    | 6.4, 6.5   |
| [event-configuration](../specs/event-configuration/spec.md)       | Configure a new event                             | 6.3        |
| [event-configuration](../specs/event-configuration/spec.md)       | Preserve observed Eifel weather and grip settings | 6.5        |
| [event-configuration](../specs/event-configuration/spec.md)       | Edit a circuit profile with legacy Damp weather   | 6.3        |
| [event-configuration](../specs/event-configuration/spec.md)       | Each supported combination reaches the race       | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | Mandatory pit stop remains independent            | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | All three assist choices round-trip               | 6.3, 6.6   |
| [event-configuration](../specs/event-configuration/spec.md)       | Verify a non-default assist in each circuit mode  | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | Stability, damage and imported ideal line         | 6.3, 6.6   |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | An operator edits an imported Windows profile     | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Configuration source conflicts                    | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Older configuration and invalid inputs            | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Session editing and previews                      | 6.3, 6.6   |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Review and switch tabs                            | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Desktop and narrow screens                        | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Local and advertised server                       | 6.5        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Additional arguments                              | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Steam update on a persistent installation         | 6.2        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Free Roam follows a Practice session              | 6.5, 6.7   |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Exercise the deployed system                      | 6.1–6.8    |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Check Eifel Sprint with one driver                | 6.5        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Account for the outcome of every live check       | 6.8        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Clean installation and offline configuration      | 6.1, 6.4   |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Updated score reaches the operator                | 6.4        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Filter and select a variant near a PI boundary    | 6.4        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Two trims share a runtime model                   | 6.4        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Existing mod alongside new official cars          | 6.4        |
