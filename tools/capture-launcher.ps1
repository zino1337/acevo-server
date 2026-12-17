# Run in a fresh PowerShell 7 process on Windows, using a disposable Steam installation.
# Only the official configuration converters run. No game, lobby or saved user profile is opened.
param(
    [Parameter(Mandatory)][string]$InstallDir,
    [Parameter(Mandatory)][string]$OutputDir
)
$ErrorActionPreference = 'Stop'
if ([Environment]::Version.Major -lt 10) { throw 'Use PowerShell with .NET 10 or later.' }
$install = (Resolve-Path -LiteralPath $InstallDir).Path
$out = (New-Item -ItemType Directory -Path $OutputDir).FullName
Set-Location -LiteralPath $install
[Environment]::CurrentDirectory = $install
$assembly = [Reflection.Assembly]::LoadFrom((Join-Path $install 'ServerLauncher.dll'))
[Runtime.CompilerServices.RuntimeHelpers]::RunModuleConstructor($assembly.ManifestModule.ModuleHandle)

# Give the launcher's settings model its application object without creating a desktop window.
$app = [Activator]::CreateInstance($assembly.GetType('ServerLauncher.App', $true))
$locator = [type]::GetType('Avalonia.AvaloniaLocator, Avalonia.Base', $true)
$bind = $locator.GetMethod('BindToSelf').MakeGenericMethod($app.GetType().BaseType)
$null = $bind.Invoke($locator::CurrentMutable, @($app))
$settingsType = $assembly.GetType('ServerLauncher.Settings', $true)
$settingsType.GetField('defaultConfigFolder', 'Static,NonPublic,Public').SetValue($null, $out)
$settings = $settingsType::Instance
if (!$settings) { throw 'Launcher settings initialization failed.' }
# Suppress history and user config persistence on exit. Serialize only the profile DTO.
$settingsType.GetField('disposed', 'Instance,NonPublic').SetValue($settings, $true)
$converter = $assembly.GetType('ServerLauncher.Utils', $true)
$serializer = [type]::GetType('Newtonsoft.Json.JsonConvert, Newtonsoft.Json', $true)
$profile = [Activator]::CreateInstance($assembly.GetType('ServerLauncher.SettingsData', $true))

function Export-LauncherCase([string]$Name) {
    $dir = (New-Item -ItemType Directory -Path (Join-Path $out $Name)).FullName
    [IO.File]::WriteAllText("$dir/profile.json", $serializer::SerializeObject($profile))
    [IO.File]::WriteAllText("$dir/serverconfig.json", $converter::ConvertConfig())
    [IO.File]::WriteAllText("$dir/seasondefinition.json", $converter::ConvertSeason())
}

foreach ($mode in 'PRACTICE', 'RACE_WEEKEND', 'FREEROAM') {
    $settings.New()
    $profile.Server = $settings.Server
    $profile.Server.ServerName = 'Local launcher comparison'
    $profile.Server.IsLocalServer = $true
    $profile.Sessions = $settings.Sessions
    $profile.Event = $settings.Event
    $eventModel = $settings.Event
    $eventModel.SelectedSessionType = $eventModel.SessionTypes | Where-Object Value -EQ "GameModeType_$mode"
    $eventModel.Cars[0].IsSelected = $true
    Export-LauncherCase "$mode-default"
    if ($mode -eq 'FREEROAM') {
        $free = $settings.Sessions.FreeroamSession
        $i = 0
        foreach ($spawn in $free.AvailableSpawns) {
            $free.SelectedSpawn = $spawn
            Export-LauncherCase "spawn-$i"
            $i++
        }
        foreach ($traffic in $free.TrafficModes) {
            foreach ($quantity in $free.TrafficQuantities) {
                foreach ($collisions in $true, $false) {
                    $free.SelectedTrafficMode = $traffic
                    $free.SelectedTrafficQuantity = $quantity
                    $free.EnableTrafficCollisions = $collisions
                    Export-LauncherCase "traffic-$($traffic.Display)-$($quantity.Display)-$collisions"
                }
            }
        }
        foreach ($slots in 24, 250, 500) {
            $profile.Server.MaxPlayers = $slots
            Export-LauncherCase "slots-$slots"
        }
    } else {
        $i = 0
        foreach ($track in $eventModel.Tracks) {
            $eventModel.SelectedTrack = $track
            $profile.Server.MaxPlayers = [Math]::Min(8, [int]$profile.Server.MaxPlayersLimit)
            Export-LauncherCase "$mode-track-$i"
            $i++
        }
        $eventModel.SelectedTrack = $eventModel.Tracks[0]
        if ($mode -eq 'RACE_WEEKEND') {
            $race = $settings.Sessions.RaceSession
            foreach ($start in $race.StartModes) {
                $race.SelectedStartMode = $start
                Export-LauncherCase $start.Value
            }
        }
    }
    foreach ($weather in $eventModel.WeatherTypes) {
        $eventModel.SelectedWeatherType = $weather
        Export-LauncherCase "$mode-$($weather.Value)"
    }
}
Get-FileHash -LiteralPath "$install/ServerLauncher.dll", "$install/AssettoCorsaEVOServer.exe"
Get-ChildItem -LiteralPath $out -Directory | Measure-Object | Select-Object Count
