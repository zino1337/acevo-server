# Verify each AC EVO dedicated server update

Repeat these checks for every new Steam server build and every change to the traffic fix. A successful Steam download, a matching version label or a passing unit suite cannot establish that the game accepted its configuration.

## Preserve the working installation

1. Keep the last working image and its matching server directory. Set `AUTO_UPDATE=false` before restarting a working container and avoid manual Steam updates during verification.
2. Use a separate Windows installation of Steam app `4564210`. Record its manifest build ID, embedded version, byte length and SHA-256 of `AssettoCorsaEVOServer.exe`. Check the launcher DLL hash as well.
3. Review the [Issue 15](https://github.com/zino1337/acevo-server/issues/15) fix against this executable. Check initialization, reservation markers, path trimming, lane changes, car removal, branch targets and CPU requirements. Check whether Kunos already fixed any of these paths.
4. Pin the reviewed input and output digests and edits in `scripts/server_patch.py`. Generate the patched file twice from separate clean copies. Compare the changed regions with the review, verify identical output hashes independently and recheck both originals. Unknown inputs and failed checks must block startup and retries.

## Compare the official launcher and the wrapper

Open the matching official Server Launcher. Inspect a fresh project in each mode, including defaults, new choices and any controls that become available when another setting changes. Use test values and no credentials. Keep captures outside the repository. Avoid the launcher's Run button because it starts the original executable.

In a fresh Windows PowerShell 7 process on .NET 10 or later, use the matching launcher to generate test configurations. Change the paths below to a disposable installation and a new output directory.

```powershell
$env:ACEVO_SERVER_INSTALL_DIR = 'C:\AC-EVO-test\server'
$env:ACEVO_LAUNCHER_CASES = 'C:\AC-EVO-test\cases-27449200'
pwsh -NoProfile -File tools/capture-launcher.ps1 -InstallDir $env:ACEVO_SERVER_INSTALL_DIR -OutputDir $env:ACEVO_LAUNCHER_CASES
python -B -m unittest discover -s tests -p test_launcher_release.py -v
```

The capture script calls the installed launcher's own settings model and converters. Each directory contains a serialized test profile, server config and season definition. The test imports each profile and compares both decoded wrapper payloads to the official documents. Confirm the capture test actually ran. It skips when the cases variable is absent.

- Cover every circuit layout, every spawn, all traffic mode, quantity and collision combinations, weather, rolling starts and representative slot counts. Compare the profile fields, defaults, enums and payload fields with the previous build. Extend the cases for new options. Check saved profiles, ENV overrides and dashboard round trips.
- Compare all three event catalogs and the installed car IDs, categories, scores and runtime names against the bundled mappings. Preserve older builds' supported settings. Recheck track limits when changing layouts.
- Keep generated files private. Publish only source changes, tests, sanitized results and operator guidance. Never commit game binaries, raw command lines, personal profiles or credentials.

## Start the actual patched game

Run the following checks on the combined revision, including any pending launcher or port changes.

1. Use a fresh local profile, unused TCP, UDP and HTTP ports, empty external URLs and `SERVER_LOCAL=true`. Inspect the actual command for `-no_lobby`. Generate both arguments with `scripts/launch_payloads.py`, decode the exact values of `-serverconfig` and `-seasondefinition` and compare them with the intended settings.
2. Run `python -B scripts/server_patch.py <path-to-original>`. Stop on any error. Verify the returned path is the separate `AssettoCorsaEVOServer.issue15.exe` and its SHA-256 matches the reviewed build. Start that copy directly on Windows from its installation directory using the inspected arguments.
3. Exercise Eifel Free Roam at 24, 250 and 500 slots when supported, High / Realistic traffic, collisions, default and named spawns. Check the cap with 501 requested. Run Practice and Race Weekend on Brands Hatch GP, including a full rolling start.
4. Repeat with saved TCP and UDP ports of 9700 and both environment ports set to 30013 under ENV and Dashboard priority. Verify all four listener and internal values and both actual bindings. Remove the overrides and check 9700. Keep HTTP separate. Compare the three Compose files with defaults, custom values and shell overrides.
5. For each run, verify the live PID, executable path and digest, a fresh startup log, effective track, mode, slots, spawn and traffic or start settings. Check the TCP listener and UDP endpoint belong to that PID. Confirm the process stays up. Stop only that test process and confirm socket release. Recheck the Steam original.
6. Record the revision, digests, decoded non-sensitive settings, results and any warnings. Resolve mismatches and rerun affected checks. Run `npm run check` on Linux. Verify the published image digest and the actual patched process and slot count on a test deployment before rollout. Never restart occupied servers for an update.

Report startup separately from real driving, stability under multiplayer load and external UDP reachability.
