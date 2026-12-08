## Build comparison

The installed build ID is in `/data/server/steamapps/appmanifest_4564210.acf`. SteamCMD can read `depots → branches → public → buildid` with `+login anonymous +app_info_update 1 +app_info_print 4564210 +quit`. On 2026-12-08 the local manifest contained `24944328`. A fresh, isolated SteamCMD container returned `24991735` anonymously. Both IDs refer to the dedicated server. The Docker tag, repository VERSION and game client's Steam app ID have separate meanings. [Valve's app-manifest and app-info documentation](https://partner.steamgames.com/doc/sdk/uploading?l=english)

Run the read-only check once when the dashboard opens. Share an in-flight check and cache a successful result in memory for five minutes across tabs. The existing status poll reads that result. A new page load retries a failed or timed-out check. Use a separate SteamCMD home for the anonymous check so it cannot change the account used for installation.

## Dashboard and installation

The button beside Restart always reads Update. It starts disabled and becomes enabled only when the public build ID exceeds the installed build ID. Its tooltip explains availability. During installation the existing server status shows Updating…. On small screens the same control wraps with the server actions. Use the existing confirmation dialog for a running server, with both build IDs and the player disconnect notice. Keep the existing status and logs for progress and errors.

Run `scripts/update.sh` as one background operation using its existing credentials and `STEAM_VALIDATE`. Record whether the game was running before stopping it. Serialize installation with game controls, including Save & Apply, check the installed manifest after success, and restart only a previously running game. Preserve the error if installation or restart fails. Refresh the build status after installation.

`AUTO_UPDATE` governs container startup. An admin can explicitly install with it off. `AUTO_START_SERVER` governs startup of the game when the dashboard boots. Restart and Save & Apply keep their existing behavior.

Show a spinner on submission and while the server reports an active install. Keep a short, actionable failure message on the page. Preserve the verified target for manual retries and guard concurrent installs on the server. Compare the submitted configuration with the last acknowledged form to drive the save controls independently of status polling.
