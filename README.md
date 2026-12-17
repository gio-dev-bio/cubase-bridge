# Cubase Rack 0.5.0 · VST3 host

[Guida italiana](RACK.md) · [Test coverage](RACK-TESTS.md) · [Rack build](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50101918693) · [Manager builds](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50102444877)

![Cubase Rack editor with proposed three-slot chain before loading](docs/Cubase-Rack.png)

The three slots start empty. **Carica catena** looks for locally installed FabFilter Pro-Q 4, Pro-C 2 and a second Pro-Q 4. Every newly loaded effect starts in bypass. **Scegli** selects another VST3 effect. Third-party plug-ins and licenses are not distributed. The third slot is intended for Mid/Side work. Select placement inside the hosted EQ before use.

**Control** in Manager and **Controllo AI** in the rack allow targeted writes through the local MCP client. The app exposes rack_list, rack_parameters, rack_edit, rack_bypass and rack_undo alongside the previous tools. Auto Mix still targets the built-in Monitor DSP. Existing inserts outside the rack are unaffected by the new rack tools. Test on a copy of the session. Commercial plug-in compatibility and Cubase in-host validation are pending.

---

# Cubase Bridge · Auto Mix 0.4.0

**Experimental macOS build** · [Build status and installers](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50070097135) · [Guida italiana](AUTO-MIX.md)

Install the package for your Mac after quitting Cubase and the previous Manager. The PKG includes the desktop app, Monitor and Balance VST3, and a small Desktop configuration ZIP accessible via **Mostra ZIP**. It is unsigned and lacks Apple notarization. Test on a saved copy of one project. Older 0.3.0 installers below lack Auto Mix.

![Mid and Side band readings from simulated bus data](docs/Mid-Side.png)

*Manager showing simulated bass measurements. The panel averages active frames from the last three seconds.*

### First pass

Use Monitor on independent group inserts with distinct roles, including Kick and at least one other role besides Mix. Insert Balance last on Stereo Out. Play a representative loop continuously. Click **Analizza** to see a proposal. Select **Control** only when ready to authorize changes, then click **Mix automatico**. Check **Mid / Side**, audition in mono, and use **Annulla mix** during playback or **Reset mix** on each Monitor to return to dry. Restarting the server clears undo history. Save a separate project version and verify recall.

The new tools are `auto_mix`, `mid_side`, `mix_state` and `set_mid_side`. The Manager starts in Monitor mode. Assistant enables notes. Control additionally enables audio edits on Monitor. MIDI output requires a separately selected port and manual mappings. The Manager cannot verify which external plug-in receives a MIDI change. Its undo covers the built-in insert processing only.

This version measures a short passage and applies static trim, routed bell EQ, M/S gain, low-Side shelving and linked compression inside Monitor. Balance stays passive. Results depend on arrangement and routing. A second measurement checks peak and mono loss and attempts rollback for extreme readings. Playback interruptions can prevent acknowledgment. There is no automated whole-song pass or sample-exact A/B playback.

## Previous version · 0.3.0

**0.3.0 · macOS Universal · VST3 · Apple Silicon & Intel**

Check how kick and bass interact, then listen to what changes across the full mix. Both analyzers pass audio through unchanged. Use them independently in Cubase or connect a local MCP client for session reports and track-specific notes.

[Download 0.3.0 · Universal ZIP](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49834868763/artifacts/17018831567) · [Verified build](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49834868763) · [Installation](#installation) · [Kick and bass](#compare-a-kick-and-bass) · [MCP setup](#connect-an-mcp-client) · [Italian guide](LEGGIMI.md)

## Cubase Bridge Manager

**macOS download** · [Apple Silicon](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50044059733/artifacts/17110608394) · [Intel](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50044059733/artifacts/17111700176) · [Build and test results](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50044059733)

![Cubase Bridge Manager](docs/Cubase-Bridge-Manager.png)

1. Sign in to GitHub and download the archive for your Mac. Extract it, open the DMG and drag **Cubase Bridge** to **Applications**. The app includes the server and Python runtime. Install the VST3 plug-ins separately. The app has an ad hoc signature and is not notarized by Apple.
2. Quit any previous Bridge or terminal monitor using UDP port 48761. Open the app and click **Verifica connessione**. This checks the local MCP server and its tool list. It can pass with Cubase closed.
3. Choose **Configura client…** to select a compatible JSON file with an `mcpServers` object. Confirm to back up the file and update the `cubase-bridge` entry. Alternatively, use **Copia configurazione**. Restart the client.
4. Play a project with Monitor or Balance inserted and ask the client to call `meters`. Check for the expected bus names. The Manager disables MIDI commands.

Closing the window keeps the server running. Use the menu bar icon to reopen it or **Esci** to quit. Restarting clears in-memory snapshots. GitHub download links expire on 17 March 2027.

## Components

| Component | Placement | What you can check |
| --- | --- | --- |
| **Cubase Monitor** | One insert per selected track or group | Aligned spectra, relative phase and overlap from 20 to 300 Hz |
| **Cubase Balance** | Last insert on Stereo Out | Ten-band reference comparison, vectorscope, stereo balance, mono loss, LUFS and true peak |
| **Cubase Bridge** | Desktop Manager or standalone Python process | Compare captures, summarize master warnings and send notes to individual instances |

**Start with three inserts.** Add Monitor to Kick and Bass, then Balance to Stereo Out. Play a drop. Compare the two tracks once they align, then check the master in stereo and mono. No Python setup is needed for either plug-in display.

![Two Cubase Monitor instances compare bass and kick in the DAW. Meter readings travel to a local bridge and an MCP client. A note returns to the selected instance.](docs/signal-flow.svg)

*Signal flow for a kick and bass comparison. The curves are illustrative.*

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
3. Start playback. In the bass window, select **Kick** under **Reference**. Look for **Aligned** before interpreting the comparison.

Only the tracks you want to inspect need an insert. The first three views work without Python or an AI client.

| View | What to look for |
| --- | --- |
| **Spectrum** | Follow the mint bus curve and amber reference curve from 20 to 300 Hz. Check where their peaks fall relative to each other. |
| **Phase** | Read the angle of the bus relative to the reference at each frequency. The plot omits points where either mono signal falls below −60 dBFS. |
| **Masking** | Find frequencies where both tracks carry energy. The curve shows the lower of the two levels at each frequency. A peak is a cue to listen, not proof of audible masking. |
| **AI Analysis** | Read the latest note sent by your MCP client to this instance. The note leaves the mix unchanged. |

**Try it in a session.** Loop a section where the bass sustains through a kick hit. Compare the overlap with bass ducking enabled and bypassed. If the overlap drops, listen for whether the kick comes through more clearly and whether the bass still carries the groove.

## Installation

### VST3 plug-ins

1. Sign in to GitHub and open [build 0.3.0](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49834868763). Download **Cubase-Bridge-Universal** under **Artifacts**. The workflow verified both architectures, ad hoc signatures, installer contents and package checksums.
2. Extract the archive. Run `shasum -a 256 -c SHA256SUMS` in the extracted folder. Check both files report `OK`.
3. Quit Cubase and install `Cubase-Bridge-Universal.pkg`. It places **Cubase Monitor.vst3** and **Cubase Balance.vst3** in `/Library/Audio/Plug-Ins/VST3`. Check for duplicate copies in your user plug-in folder.
4. Reopen Cubase. Search for each plug-in in the insert menu. Play a short passage and compare with bypass engaged.

> **Development build** — Both plug-ins have ad hoc signatures. The installer is unsigned and has no Apple notarization. macOS may block installation. Test on a copy of your session.

### Alternative setup for the standalone Python bridge

Extract `Cubase-Bridge.zip` to a permanent location. Install Python 3.12, then run the following from the extracted `Bridge` folder. Setup creates a local virtual environment and downloads the dependencies.

```bash
bash Setup.command
bash Monitor.command
```

Play the project to see readings in Terminal. **Stop the terminal monitor with Ctrl+C before using MCP.** Only one reader can listen on the local UDP port at a time.

## Connect an MCP client

If you installed Manager, use its built-in configuration above and skip the JSON example. For the standalone Python bridge, use a client that supports local Model Context Protocol (MCP) servers over standard input and output. Replace the example path with the absolute path to your copy of `Bridge.command`.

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
| `mix_review` | Compare 2–12 IDs in one project. Returns the strongest common bin for each pair, the median shared peak and phase when available. Matches require the same project sample and rate, received within 500 ms. Very short loops can repeat positions. |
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

Each instance passes audio through unchanged. A background thread analyzes 8,192-sample Hann-windowed FFT frames. At 44.1 kHz, each frame covers about 186 ms. The five RMS bands span 20–60 Hz, 60–120 Hz, 120–300 Hz, 300 Hz–4 kHz and 4–20 kHz.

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

---

Independent project by [gio-dev-bio](https://github.com/gio-dev-bio). Unaffiliated with Steinberg. No project license has been selected. Review dependency licenses before redistributing binaries.


