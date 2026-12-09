# Event configuration

## Purpose

Let operators configure each dedicated-server event using the same mode, session and assist semantics as the official launcher.

## ADDED Requirements

### Requirement: Select an event and its eligible tracks

The server and dashboard SHALL support Practice, Race Weekend and Free Roam as distinct top-level events and resolve tracks within the selected event catalog. The 0.10 catalog SHALL include 36 Practice entries, 35 Race Weekend entries and the Eifel Freeroam entry. Operators SHALL see only settings relevant to the active mode in the session editor and its duration preview.

#### Scenario: An existing server upgrades

- **WHEN** a Practice or Race Weekend configuration from 0.9 is opened or started
- **THEN** its selected track, car restrictions, clock, duration units and ENV precedence are preserved
- **AND** an installation relying on the project's existing defaults continues to start its configured Practice trackday

#### Scenario: Match the native Practice payload

- **WHEN** the reference Practice profile is launched
- **THEN** its game configuration contains the four Practice fields for duration, clock, overtime and box wait, with inactive weekend fields omitted
- **AND** the existing operator-defined Practice settings and its configured date remain effective

#### Scenario: Start or switch to Free Roam

- **WHEN** the operator selects Free Roam with its default track or imports the Eifel launcher profile
- **THEN** the selected track is Eifel Freeroam with 24 track slots and the season type is `GameModeType_FREEROAM`
- **AND** the launcher token is `Eifel|Freeroam|Freeroam|0`, the wire event length is the string `"0"`, and the dashboard identifies the open map without displaying a zero-kilometre circuit
- **AND** the Free Roam session contains its own clock, traffic and spawn configuration, with circuit session duration, lap and pit-stop fields omitted

### Requirement: Configure Eifel traffic, time and spawn

Free Roam SHALL expose the 13 named spawns in catalog order, Standard/Realistic traffic behavior, Off/Low/Medium/High traffic quantity, traffic collisions, time of day, time multiplier, initial grip and the launcher weather choices. A fresh Free Roam session SHALL use the observed session defaults of 16:00, ×1, Standard, Medium, collisions enabled and Touristenfahrten. Existing server-level and explicitly configured event settings SHALL keep their precedence.

#### Scenario: Combine independently captured Free Roam settings

- **WHEN** the operator chooses Realistic, Low, collisions off, Adenau, and 18:02 at ×48
- **THEN** traffic mode matches `freeroam-realistic`, quantity matches `traffic-low`, collisions match `collisions-off`, the park matches `spawn-02` and the clock and multiplier match `eifel-clock-confirmed`
- **AND** the saved spawn is `Adenau` and the wire value is integer 2. The combination is a derived test case. [Field-level evidence](../../evidence/impact.md#free-roam-command-samples)

#### Scenario: Preserve park names and distinguish capacities

- **WHEN** the operator selects any of the 13 spawns, including Bundesstraße and Müllenbach, and reopens the profile
- **THEN** the original name and corresponding zero-based index resolve to the same park
- **AND** the label shows the park capacity while max players follows the track limit of 24. A configuration with eight players and Wirft [3] continues to send eight players

### Requirement: Offer the launcher weather choices and preserve legacy circuit weather

The weather selector SHALL offer the seven 0.10 launcher choices in all three modes. A previously saved Practice or Race Weekend profile with `Damp` SHALL keep its effective weather until the operator changes it or switches to Free Roam.

#### Scenario: Configure a new event

- **WHEN** an operator opens the weather selector in a new Practice, Race Weekend or Free Roam configuration
- **THEN** it offers Clear, Scattered Clouds, Broken Clouds, Overcast, Drizzle, Rain and Heavy Rain in launcher order

#### Scenario: Preserve observed Eifel weather and grip settings

- **WHEN** an Eifel profile selects Static or Dynamic, any of Clear, Scattered Clouds, Broken Clouds, Overcast, Drizzle, Rain or Heavy Rain, and Green, Fast or Optimum
- **THEN** the chosen values survive import, export and launch using the reference enums

#### Scenario: Edit a circuit profile with legacy Damp weather

- **WHEN** the operator opens a saved Practice or Race Weekend profile using `Damp`, edits a different field and saves it
- **THEN** the form displays the current legacy value, the saved profile retains it and the season still emits `GameModeSelectionWeatherType_DAMP`
- **WHEN** the operator explicitly changes the weather to Rain and reopens the selector
- **THEN** Rain is selected and the seven current choices are available

### Requirement: Select a race start independently of duration

Race Weekend SHALL expose Standing Grid, RollingStart Short and RollingStart Full on eligible layouts for both timed and lap races. It SHALL use the catalog's rolling-start eligibility and fall back to Standing Grid with the existing validation feedback if an unsupported rolling start is requested. An absent start setting SHALL mean Standing Grid.

#### Scenario: Each supported combination reaches the race

- **WHEN** a Brands Hatch GP race is configured with any of the three starts, for 300 seconds or five laps
- **THEN** its Race session persists `SelectedStartModeValue` and emits `race_start_mode` as `Standing_Grid`, `RollingStart_Short` or `RollingStart_Full`
- **AND** lap counts and timed durations keep their respective units and the remaining sessions retain their own settings

#### Scenario: Mandatory pit stop remains independent

- **WHEN** a timed Race Weekend lasts 1200 seconds or less, or the race duration is in laps
- **THEN** the existing mandatory-stop eligibility and inactive payload behavior are preserved for every start mode
- **WHEN** the race lasts 1201 seconds and the operator explicitly enables the stop
- **THEN** the generated payload includes the enabled stop, configured pit window, refuelling and tyre requirements
- **AND** eligible native profiles with no serialized main switch follow the existing importer warning/default. The dashboard's explicit switch continues to round-trip

### Requirement: Apply the event's driving assists

All three event types SHALL emit the season-level `asssist_preset` with `type = AssistPresetListType_CUSTOM`. Each of the nine visible assists SHALL support Off, On and Free and default to Free. Import and save SHALL preserve the native ideal-line and damage bypass settings.

#### Scenario: All three assist choices round-trip

- **WHEN** an operator selects Free, On or Off for ignition, gearbox, pit limiter, clutch, clutch on start, standing start assist, throttle blip, headlights or wipers and reopens the saved configuration
- **THEN** the displayed setting is preserved, and its payload field has the captured value for that selection
- **AND** automatic ignition Off yields `manual_ignition = RacingSetting_ON`, On yields `RacingSetting_OFF`, and Free yields `RacingSetting_FREE`

#### Scenario: Verify a non-default assist in each circuit mode

- **WHEN** automatic ignition is set to Off in Practice and separately in Race Weekend
- **THEN** each season keeps its own game type and emits `asssist_preset.manual_ignition = RacingSetting_ON`
- **AND** the other assist fields match the default block for that mode. The two supplemental Windows circuit commands verify the override directly in each mode. [Assist evidence by mode](../../evidence/impact.md#assist-captures-by-mode)

#### Scenario: Stability, damage and imported ideal line

- **WHEN** stability is fixed at 50%, damage is 37% and the imported ideal line is On
- **THEN** stability minimum, maximum and value are 0.5, `damage_rate` is approximately −0.63 and `ideal_line` is `RacingSetting_ON`
- **WHEN** stability bypass is enabled with 50% saved
- **THEN** the wire minimum, maximum and value are 0, 1 and 0, while the saved slider setting remains 50%
- **AND** missing assist fields in an old profile use the launcher defaults of stability bypass enabled at 0% and damage at 100%, producing wire damage 0
