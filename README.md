# Cubase Native

**1.3.0 RC10 · macOS Universal · Intel and Apple Silicon**

[Download RC10 ZIP](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/52375890568/artifacts/18086525992) · [Build and tests](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/52375890568) · [Guida italiana](native/LEGGIMI.md)

## Install RC10

Save your project and quit Cubase. Sign in to GitHub, extract the ZIP and open Cubase-Native-RC10-1.3.10-Universal.pkg. Requires Python 3.9+ at `/usr/bin/python3`. The package has no Developer ID signature or Apple notarization. Verify the SHA-256 of the extracted PKG before installing.

`cbe2f8a44212e5cca03ce0cf6ad1b7c3e492c2b8c668147f17e8f8e7de084002`

Restart the MCP client, confirm `1.3.0-rc10` in `bridge_status` and check the CN6 MIDI ports. Use one project copy at a time. The installer backs up the client configuration. Restoring it does not revert VST3 binaries.

The corrected installer and the three VST3 bundles use 1.3.10. The server still reports 1.3.0-rc10. If package 1.3.0.10 left Monitor 0.4.0 on disk, quit Cubase and install the new package over it. The installer verifies SHA-256 hashes of installed binaries and version files. Check the installation log on failure. Reopen Cubase and look for RC10, Freeze and Clear in Monitor. A package receipt alone cannot confirm the loaded binary.

## Monitor views

[Render checks with synthetic inputs](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/52375890568/artifacts/18085458881)

Assign Kick and Bass on separate Monitor inserts. Select Kick in the reference menu of the Bass editor. Run one project. Use Freeze to inspect a frame and Clear to discard visual history. Reset mix is a separate audio control. The editor scales from 850 × 550 to 2160 × 1360. The timer targets 60 Hz with interpolation, while the worker advances by 8,192 samples per frame.

- Spectrum shows a logarithmic overlay of both buses. Select a range, hover for pitch and dBFS, or enable Hold. Smoothing averages local power over 1/6 or 1/3 octave.
- Phase displays bus minus reference on the mono sum. Each point needs at least five aligned windows above −60 dBFS in both inputs and magnitude-squared coherence of at least 0.72. The circular angle is weighted by the cross spectrum. Pink points indicate a drop greater than 3 dB relative to the sum of input powers.
- The 180 ms scope triggers on an onset in the bus labelled Kick. Free run means no qualifying onset. Purple is the sample sum. Sum vs power compares the mean square of the sum with the sum of the mean squares. Equal, identical signals score +3.01 dB and a perfect null reaches the −90 dB display floor. Positive lag means the bus trails the reference. Lag is withheld for weak or ambiguous matches within ±12 ms. Do not realign independent notes solely from this estimate.
- Masking displays up to six seconds of shared energy across 64 log bands. Gold ticks flag energy rises above 6 dB. The hover percentage counts slices above −48 dBFS. The onset view allocates each FFT bin by its fractional overlap with the display bands. Adjacent low bands share resolution within the short 2,048-sample window. Use Spectrum or Phase for sub detail.

The MCP phase report uses a separate 8,192-sample stream. It requires five valid observations at the shared peak frequency and circular concentration of at least 0.85. It can legitimately differ from the editor.

## Tonal calibration and Auto Mix

Monitor, Balance and imported WAV/AIFF files use the same ten-band tonal analysis. Low frequencies use 32,768 samples at 44.1/48 kHz and 65,536 at 88.2/96 kHz. The phase plot uses these longer windows below 300 Hz. Reload older references, particularly those above 64 kHz. Select the corresponding file section in seconds, enable Loop average and reset at the start of playback. The curve joins ten estimates.

Place Balance on Stereo Out and one Monitor on each independent group. Assign Kick and at least one other role. Avoid counting a Kick twice through a parent Drums group. Check `transport_status` before editing. Start a repeating passage with all groups active. Use `auto_mix` with `action=preview` and inspect each change. Only after approval, call `apply_preview` with the returned ID within 120 seconds in the same process during playback. Direct apply is disabled. Read `mix_state` and the returned status. If the check fails, verify rollback. Use `auto_mix` with `action=undo` before closing the session or Reset mix on an active Monitor.

Monitor starts dry. Approved settings process the signal inside the insert, leaving MixConsole faders untouched. Saving the project can retain those settings. A limiter already near 0 dBFS can trigger automatic rollback. Tests use synthetic audio and simulated MCP exchanges. Check playback and CPU in Cubase before using the build on a production session.



## Automatic Rack labels

Read `label_source` in `rack_list`. Manual Rack labels take priority over host track names, local aliases and audio estimates, in that order. On unnamed inputs, the detector examines the first channel before effects. It needs two matching four-second windows to suggest Kick or Bass. Duplicate audio guesses are suppressed. Live checks confirmed host track names and CN6 transport status. The audio fallback passed synthetic tests. Verify the estimate on real material before editing. Names alone cannot confirm routing.

## Transport

- Check `transport_status` for tempo, position, locators, playback and recording before sending commands.
- Use `transport_play`, `transport_pause`, `transport_stop`, `transport_loop` and `transport_locate` to control playback. Cycle uses existing locators.
- From stopped playback call `transport_analyze` with 8 or 16 bars. Poll `transport_status` until the analysis finishes. Check signal and warnings. Stop timing depends on MIDI Remote updates.


## Where does Cubase Native run?

```mermaid
flowchart TD
    A["ChatGPT · Cloud AI"]
    subgraph Mac["On your Mac"]
        B["ChatGPT Desktop · Mac"]
        C["Cubase Native · Local MCP server"]
        D["Cubase Rack VST3"]
        E["Cubase Monitor VST3"]
        F["Cubase Balance VST3"]
        G["Pro-Q 4 / Pro-C 2 / Pro-C 3"]
        B <-->|MCP stdio| C
        C <--> D
        E -->|Local UDP| C
        F -->|Local UDP| C
        D <--> G
        C <-->|CoreMIDI| H["Cubase MIDI Remote · CN Transport"]
        H <--> I["Cubase Transport"]
    end
    A <--> B
```

The MCP server and plug-ins run on your Mac. The cloud model receives the requested measurements and plug-in parameters. The audio stream stays in Cubase.

## Audio and Rack architecture

![The MCP client uses stdio. Native exchanges commands and replies with Rack through local files and receives UDP measurements from Monitor and Balance.](docs/native-rc4.svg)

| Component | Capabilities |
| --- | --- |
| Rack | Discover labeled instances and slots, read parameters, preview edits, toggle bypass and restore the last slot state |
| Monitor and Balance | Inspect levels, LUFS, true peak, spectrum, Mid/Side and mono compatibility during playback |
| Control profile | Preview Auto Mix and apply approved values with the same preview ID. Direct apply is disabled |

### Studio tools in RC4

| Tool | Scope |
| --- | --- |
| `fabfilter_map` | Explicitly scan all parameter pages of Pro-Q 4, Pro-C 2 or Pro-C 3. Cache descriptors, return count and fingerprint, or query by name/ID. Use `query="*"` with offset in steps of 24. Refresh after layout changes. Read live values separately before editing. |
| `rack_batch` | Read 1–8 Rack IDs with up to four workers across distinct racks. |
| `project_review` | Analyze incoming Monitor data, suggest roles from labels and flag sustained spectral overlap in aligned windows. One project at a time. Monitor cache capped at 128 instances. These are hypotheses, not routing or perceptual proof. |
| `compare_pass` | Use pre/post on the same timeline passage, or reference/compare with monitored reference audio. RMS compensation affects reported numbers only. |
| `project_memory` | Save, recall or diff selected compact Rack settings by a user-supplied project key. No audio or preset restoration. |
| `session_cost` | Last 256 calls, output bytes and handler time. Output-only token count requires locally installed tiktoken and cached o200k_base. Null if unavailable. No billing data. |

Use unique project keys. Saving replaces the corresponding JSON under `~/Library/Application Support/CubaseBridge/NativeStudio`. See [workflow and limitations](native/LEGGIMI.md). Run `/usr/bin/python3 -IB native/test_studio.py` for synthetic checks. Live validation is pending for all three FabFilter versions.

### Compact reads since RC3

- `rack_list(active_rack=ID)` collects ready slots in one MCP request. Local Rack queries run sequentially. `rack_parameters` skips bypassed slots and reports used, enabled Pro-Q 4 bands. Pro-C 2/3 summaries query core controls by name. Other effects require explicit search because Rack 0.5 has no universal active flag.
- Pass the last `cursor` as `since` for the same query. Merge by ID, discard `removed` IDs, replace on `reset`. The process keeps 64 snapshots and caches structural metadata only for lookup. Values are read live. Targeted requests can increase local latency.
- `meters` and `mix_review` summarize audio locally. `spectrum` returns the strongest bin per octave. Request `full=true` on these tools or `rack_parameters` for the RC2 payload. Parameter search includes inactive controls and bypassed slots.
- From a standard RC2 or RC3 profile run `/bin/sh native/Aggiorna.command` and restart the client. The installer preserves the old server and backs up the config. Restore the cubase_control section from that backup to roll back.

Run `/usr/bin/python3 -IB native/test_compact.py` for synthetic comparisons. One EQ fixture produced 3,649 bytes for a legacy 32-row page, 329 for a single active band and 70 for an unchanged read. This measures JSON payload size, not token billing.

### Configure cubase_control

1. Keep the checkout in a stable location. On macOS with Python 3.9+ at `/usr/bin/python3`, run `/usr/bin/python3 native/control_config.py` from the repository root.
2. Review the printed block. Add it to `~/.codex/config.toml` or replace the existing `[mcp_servers.cubase_control]` section. The generator leaves the file untouched. Regenerate after moving the checkout.
3. Use a trusted client and a project copy. Stop other clients using the same Rack or UDP port, restart the MCP client and open a fresh session. The generated profile enables 29 of 35 tools, including Rack writes. Remove `--control` and restart for Monitor mode. The Control profile includes preview and exact apply.
4. Insert Rack on the intended channel, give it a unique label and enable **Controllo AI** for edits. Check `bridge_status` for Control and `mailbox_writable=true`. Run `rack_list`, then use the current rack ID, slot number and slot token in `rack_parameters`. Search for `Threshold` on a compressor. Use `full=true` and page with `offset` after 32 results.

### Make a reversible edit

Use `rack_edit` with `apply=false`. Supply the parameter ID, the latest normalized value as `expected` and a target between 0 and 1 as `value`. Check the displayed units in `requested_text` before applying the approved change. Read back the parameter. Bypass is separate (`rack_bypass`). Each applied edit or bypass can replace the previous `rack_undo` point. Save the project manually.

**Troubleshooting.** Even parameter reads need write access to `~/Library/Application Support/CubaseBridge/Racks` for request files. Metering requires playback and local UDP port 48761. Rack control works independently of this port. Never infer the target track from slot order or a Monitor ID. Native cannot load new effects or move MixConsole faders.

**Verification.** Run `/usr/bin/python3 -I -B native/test_native.py` for simulated checks. RC2 live reads were verified on Intel with two Pro-Q 4 instances and one Pro-C 2. RC4 has been tested with simulations only.

Independent project by [gio-dev-bio](https://github.com/gio-dev-bio). Unaffiliated with Steinberg. No project license has been selected. Review dependency licenses before redistributing binaries.

---

## ⚠️ Obsolete architecture — Cubase Bridge 0.3.0

> [!WARNING]
> **Obsolete version.** The desktop bridge and setup below are archived for historical reference. For RC7 see [Install RC7](#install-rc7).

<details>
<summary>Show obsolete 0.3.0 instructions</summary>

**0.3.0 · macOS Universal · VST3 · Apple Silicon & Intel**

Check how kick and bass interact, then listen to what changes across the full mix. Both analyzers pass audio through unchanged. Use them independently in Cubase or connect a local MCP client for session reports and track-specific notes.

[Download 0.3.0 · Universal ZIP](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49834868763/artifacts/17018831567) · [Verified build](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49834868763) · [Installation](#installation) · [Kick and bass](#compare-a-kick-and-bass) · [MCP setup](#connect-an-mcp-client) · [Italian guide](LEGGIMI.md)

| Component | Placement | What you can check |
| --- | --- | --- |
| **Cubase Monitor** | One insert per selected track or group | Full-range spectrum and overlap, phase from 20 to 300 Hz |
| **Cubase Balance** | Last insert on Stereo Out | Ten-band reference comparison, vectorscope, stereo balance, mono loss, LUFS and true peak |
| **Cubase Bridge** | Optional local Python process | Compare captures, summarize master warnings and send notes to individual instances |

**Start with three inserts.** Add Monitor to Kick and Bass, then Balance to Stereo Out. Play a drop. Compare the two tracks once they align, then check the master in stereo and mono. No Python setup is needed for either plug-in display.



## Cubase Balance · master insert

> **Development build.** In-host validation is pending. Use the bridge from the same package as the plug-ins.

Insert **Cubase Balance** last on Stereo Out. The analyzer passes audio through unchanged. It measures the signal at the insert, so any later gain changes are outside the measurement.

### Read the stereo image

**Vectorscope.** Click **Vectorscope** on Cubase Balance during stereo playback. Click **Tonal balance** to return. Vertical motion shows the common signal. Horizontal motion shows opposite polarity. Left-only and right-only signals follow the corresponding diagonals. The adjacent bar shows L/R correlation when both channels have enough energy. The plot scales to the frame peak, so use the meters to judge level. The scope samples 512 points across each active 8,192-sample frame. It is a sampled visual aid and can miss brief events. Tonal diagnostics continue in both views. The scope points stay in the plug-in.

**Stereo check.** Play a stereo section above −60 dBFS RMS. No reference is required. The panel shows L/R correlation, Side energy as a share of Mid + Side power, the louder channel and its RMS advantage, and the level lost when folding to mono. Mono loss compares the RMS of (L + R) / 2 with the square root of the mean channel power. Identical channels lose 0 dB. Equal-power uncorrelated channels lose about 3 dB. The readout caps at 120 dB. Correlation is unavailable when either channel has negligible energy.

Amber marks a difference above 3 dB in channel level or mono loss above 6 dB. Each turns red after three continuous seconds, with channel bias required to stay on the same side. These are listening prompts. Intentional panning can trigger them. Negative correlation is flagged separately, including the 20–120 Hz band. Use `master_check` for a capture summary. Timers may include earlier audio. Update the local bridge alongside the plug-in.

**Resource use.** Scope capture runs on the analysis worker only while the scope view is selected and the stereo signal is active. Both plug-ins skip FFTs on exact silence and use one FFT for mono. Loudness and timing still advance. Monitor retains eight compact frames for aligned comparisons, with 512 power and 512 complex bins per frame. Full-resolution analysis and the bridge packet format are unchanged. Balance skips the comparison history. Worker polling adapts to sample rate. These changes have not been benchmarked in Cubase.

### Compare tonal balance

**File reference.** Click **Load WAV / AIFF**. Use a mono or stereo file at 40–192 kHz, up to 20 minutes long, with at least three seconds of active audio. Keep the editor open while it reads. The file is analyzed locally in the background. Only the ten-band profile is saved in the project. For a drop-to-drop comparison, use an excerpt. The file reader averages all active windows in the file.

**Live reference.** Alternatively:

1. Play a comparable section of a reference through this insert **alone**. Avoid processing an already mastered reference through your mix bus chain. Click **Learn reference** and feed 10 seconds of active audio.
2. Switch back to your mix, click **Reset meters** and play the corresponding section. The reference stays in the plug-in state. Save the project to keep it. There is no built-in genre target.
3. Read the ten bars as **relative energy**. Each frame is normalized by total power between 20 Hz and 20 kHz. The display smooths the proportions over approximately three seconds. The amber range is centered on the learned profile. Tolerance defaults to ±3 dB and can be set from 1 to 9 dB. Bands below the reference floor (−60 dB) are excluded from alerts.
4. Check the largest deviation by ear. A changing arrangement can move several bars at once. The display also flags negative stereo or 20–120 Hz correlation, held peaks at or above 0 dBTP and missing frames. It does not apply EQ, gain or limiting.

**Show delta** centers the chart on the reference. Positive values indicate more relative energy in your mix. The scale spans ±12 dB and the readouts retain larger values. Amber means outside tolerance. Red means a smoothed band has remained outside tolerance in one direction for at least three seconds. Silence, transport jumps, dropped frames, reference changes and tolerance changes interrupt the count. These are listening cues, not automatic corrections.

**Metering.** Momentary, short-term and integrated loudness plus held true peak use [libebur128 1.2.6](docs/libebur128-LICENSE.txt). A timeline jump, loop restart, dropped window or manual reset restarts accumulation. Use a continuous playback pass for integrated readings. Complete 8,192-sample windows only are analyzed. This preview can miss boundary peaks and has not been validated as a delivery meter. Crest is sample peak minus RMS. Attack rise is the largest eligible increase between 128-sample RMS blocks.

## Compare a kick and bass

1. Insert **Cubase Monitor** on the kick and bass channels. Choose the point in each signal chain you want to measure, for example after the bass sidechain processor.
2. Set **Bus** to **Kick** on the first instance and **Bass** on the second. Bus labels identify instances without changing audio routing.
3. Start playback. In the bass window, select **Kick** under **Reference**. Wait for the amber reference name before interpreting the comparison.

Only the tracks you want to inspect need an insert. The first three views work without Python or an AI client.

| View | What to look for |
| --- | --- |
| **Spectrum** | Follow the mint bus curve and amber reference curve from 20 Hz to 20 kHz. Check where their peaks fall relative to each other. |
| **Phase** | Read the angle of the bus relative to the reference at each frequency. The plot omits points where either mono signal falls below −60 dBFS. |
| **Masking** | Find frequencies where both tracks carry energy. The heatmap tracks the lower of the two band levels over time. A peak is a cue to listen, not proof of audible masking. |
| **MCP** | Read the latest note sent by your MCP client to this instance. The note leaves the mix unchanged. |

**Try it in a session.** Loop a section where the bass sustains through a kick hit. Compare the overlap with bass ducking enabled and bypassed. If the overlap drops, listen for whether the kick comes through more clearly and whether the bass still carries the groove.

## Installation

### VST3 plug-ins

1. Sign in to GitHub and open [build 0.3.0](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49834868763). Download **Cubase-Bridge-Universal** under **Artifacts**. The workflow verified both architectures, ad hoc signatures, installer contents and package checksums.
2. Extract the archive. Run `shasum -a 256 -c SHA256SUMS` in the extracted folder. Check both files report `OK`.
3. Quit Cubase and install `Cubase-Bridge-Universal.pkg`. It places **Cubase Monitor.vst3** and **Cubase Balance.vst3** in `/Library/Audio/Plug-Ins/VST3`. Check for duplicate copies in your user plug-in folder.
4. Reopen Cubase. Search for each plug-in in the insert menu. Play a short passage and compare with bypass engaged.

> **Development build** — Both plug-ins have ad hoc signatures. The installer is unsigned and has no Apple notarization. macOS may block installation. Test on a copy of your session.

### Optional local bridge

Extract `Cubase-Bridge.zip` to a permanent location. Install Python 3.12, then run the following from the extracted `Bridge` folder. Setup creates a local virtual environment and downloads the dependencies.

```bash
bash Setup.command
bash Monitor.command
```

Play the project to see readings in Terminal. **Stop the terminal monitor with Ctrl+C before using MCP.** Only one reader can listen on the local UDP port at a time.

## Connect an MCP client

Use a client that supports local Model Context Protocol (MCP) servers over standard input and output. Replace the example path with the absolute path to your copy of `Bridge.command`.

```json
{
  "mcpServers": {
    "cubase-bridge": {
      "command": "/bin/bash",
      "args": ["/Users/yourname/Music/Bridge/Bridge.command"]
    }
  }
}
```

With playback running, try this request in your client:

> Call `meters` for two seconds. Compare Kick and Bass in the 20–60 Hz and 60–120 Hz bands. Suggest one listening test and use `send_advice` to put it on the Bass instance. Leave playback and mixer settings unchanged.

| Tool | Behavior |
| --- | --- |
| `meters` | Captures 0.3–5 seconds from up to 64 instances. Returns the maximum sample peak over the capture plus the latest window’s peak, RMS, L/R correlation and five band levels. |
| `send_advice` | Uses the full instance ID returned by `meters` within the last five minutes. Accepts up to 400 characters and six lines. Send an empty message to clear the note. |
| `control` | Sends an optional MIDI pulse for play, stop, cycle, mute or solo. Disabled by default. |

### Session analysis and optional controls

The listener remains active after the first capture. It holds up to 256 frames per ID for up to 64 IDs. Use one client at a time. The AI model runs through your client, which must call these tools to interpret results or send advice. No API credentials or continuous cloud requests are required by the plug-ins.

| Tool | Use |
| --- | --- |
| `master_check` | Review a Master ID over up to five seconds. Rank persistent deviations first, report Side energy, channel bias, mono loss and held true peak, and count frames with negative stereo or sub correlation. The duration may include time before the capture. |
| `spectrum` | Read a recent FFT magnitude range up to 20 kHz or Nyquist. Magnitudes use 0.5 dB steps. The separate mono phase array starts at bin 0 and covers bins 0–255. Multiply bin index by sample rate / 8192 for Hz. |
| `mix_review` | Compare 2–12 IDs in one project. Returns the strongest common bin for each pair, the median shared peak and circular phase when stable. Matches require the same project sample and rate, received within 500 ms. Very short loops can repeat positions. |
| `trend` | Inspect up to 15 seconds of recent levels, attack and correlation. |
| `key_candidates` | Rank major/minor candidates from spectral peaks. Scores are heuristic. The dominant 30–500 Hz peak in meters can be a harmonic, not the fundamental. |
| `snapshot` | Measure A then B over equivalent passages. Compare peak, median RMS and band changes in dB. |
| `mapped_control` | Preview a CC message. Sending requires a local opt-in and explicit apply flag. |
| `measure_change` | Capture A, send one mapped continuous CC, wait 300 ms, then capture B. Leaves the new setting in place. |

Example request for a compatible client:

> Read meters, identify Kick, Bass and Master, and run mix_review on their IDs. Check the master against its learned reference. Report alignment and any missing data. Send the Bass instance one listening test via send_advice. Do not send MIDI.

**Control limits.** The bridge cannot see which Cubase channel is selected, discover arbitrary routing destinations, read plug-in parameter values or confirm mixer state. A measured change can also reflect a different part of the song. Keep automation write off during initial tests, use a copy and record original settings. The instance ID in measure_change identifies the audio to observe, not the MIDI destination.

<details>
<summary><strong>Optional MIDI Remote mapping</strong></summary>

Create a dedicated IAC bus in macOS Audio MIDI Setup. Run `.venv/bin/python bridge.py ports` and set `CUBASE_BRIDGE_PORT` in the server environment to the exact output name. In Cubase, use that bus as the MIDI Remote input. Exclude it from All MIDI Inputs and avoid routing MIDI back to the same bus.

Map momentary buttons on MIDI channel 16. Trigger only on press (127), ignoring release (0).

| CC | 20 | 21 | 22 | 23 | 24 |
| --- | --- | --- | --- | --- | --- |
| Action | Play | Stop | Toggle cycle | Toggle selected channel mute | Toggle selected channel solo |

For optional 0.3.0 controls, manually map CC 25 to a fader, 26 to pan, 27–34 to Quick Controls 1–8 and 35–42 to send levels 1–8. Reserve CC 43–46 for momentary user-defined routing commands if available. Names are fader, pan, quick1–8, send1–8, route1–4. Continuous values are raw MIDI 0–127, not dB. These controls require both the port and `CUBASE_BRIDGE_WRITE=1` in the server environment. A route pulse only invokes an existing mapping. No automatic channel discovery or route creation.

Test Stop first. The bridge reports MIDI transmission only. It cannot confirm the resulting mixer state. Unset the variable to disable control.

</details>

<details>
<summary><strong>Signal processing and synchronization</strong></summary>

With all mix corrections disabled, the Monitor passes audio through unchanged. A background thread analyzes 8,192-sample Hann-windowed FFT frames. At 44.1 kHz, each frame covers about 186 ms. The five RMS bands span 20–60 Hz, 60–120 Hz, 120–300 Hz, 300 Hz–4 kHz and 4–20 kHz.

Instances share recent spectra in the same VST3 module and host process. The comparison requires matching sample rates and the same project start sample for each frame. It does not compensate for differences in routing latency. Choose tracks from the same project.

If the display waits for matching samples, play a longer section with both channels active. Very short loops and suspended channels can prevent alignment. Reopening the editor resets Reference. Reloading the plug-in assigns a new instance ID.

</details>

<details>
<summary><strong>Data handling</strong></summary>

Meter packets go to `127.0.0.1:48761` over unauthenticated UDP. Other local processes can read or imitate packets. The client may send measurements to its model provider. No raw audio samples are sent to the bridge. Version 0.3 transmits detailed spectral measurements including low-frequency phase. Treat those measurements as sensitive project data.

The status line reports whether the bridge received measurements in the last ten seconds. Notes and receipt markers persist in `~/Library/Application Support/CubaseBridge`. Avoid sensitive content. You can remove these files after closing the plug-in and bridge.

</details>

## Build from source

On macOS with Xcode Command Line Tools and Python 3.12, run `bash Installa.command` from the repository root. The script runs the tests, downloads JUCE 8.0.6 with a pinned SHA-256 checksum, downloads libebur128 1.2.6, builds both plug-ins for both architectures and installs both plug-ins in `~/Library/Audio/Plug-Ins/VST3` unless a copy already exists there.

[Audio processor](Monitor.cpp) · [Comparison math](Compare.h) · [Channel editor](Panel.h) · [Master editor](BalancePanel.h) · [MCP server](bridge.py) · [Build workflow](.github/workflows/mac.yml)

CI checks synthetic DSP signals, MCP communication and simulated MIDI output. It does not test a live Cubase session.

</details>

### Historical diagram · OBSOLETE VERSION

![Obsolete Cubase Bridge 0.3.0 signal flow](docs/signal-flow.svg)

