# Cubase Bridge

[![macOS Universal build](https://github.com/gio-dev-bio/cubase-bridge/actions/workflows/mac.yml/badge.svg?branch=main)](https://github.com/gio-dev-bio/cubase-bridge/actions/workflows/mac.yml)
**v0.2.0** · Development preview · macOS · Apple Silicon & Intel

Compare two tracks in Cubase while the mix plays. **Cubase Monitor** is a VST3 analyzer that shows where a kick and bass share energy and how their phase differs across the low end. **Cubase Bridge** lets an optional AI client read meter values and send a short mix note back to a specific track.

[Get the macOS build](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49816217209#artifacts) · [Installation](#installation) · [MCP setup](#connect-an-mcp-client) · [Guida in italiano](LEGGIMI.md)

![Two Cubase Monitor instances compare bass and kick in the DAW. Meter readings travel to a local bridge and an MCP client. A note returns to the selected instance.](docs/signal-flow.svg)

*Signal flow for a kick and bass comparison. The curves are illustrative.*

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

### VST3 plug-in

1. Open the [v0.2.0 build](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/49816217209) and download **Cubase-Bridge-Universal** under **Artifacts**. If the artifact has expired, use the [latest successful build](https://github.com/gio-dev-bio/cubase-bridge/actions/workflows/mac.yml).
2. Extract the archive. From the extracted folder, run `shasum -a 256 -c SHA256SUMS` before unpacking the inner ZIP.
3. Quit Cubase and install `Cubase-Bridge-Universal.pkg`. It installs **Cubase Monitor.vst3** in `/Library/Audio/Plug-Ins/VST3` for all users. Check for duplicate copies in your user plug-in folder.
4. Reopen Cubase and search for **Cubase Monitor** in the insert menu.

> **Development build** — The plug-in has an ad hoc signature. The installer is unsigned and has no Apple notarization. macOS may block installation. Test on a copy of your session.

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

The AI model runs through your client. It receives numerical summaries, not the plug-in’s detailed spectrum or phase plots. The bridge cannot infer an exact phase offset from those summaries.

<details>
<summary><strong>Optional MIDI Remote mapping</strong></summary>

Create a dedicated IAC bus in macOS Audio MIDI Setup. Run `.venv/bin/python bridge.py ports` and set `CUBASE_BRIDGE_PORT` in the server environment to the exact output name. In Cubase, use that bus as the MIDI Remote input. Exclude it from All MIDI Inputs and avoid routing MIDI back to the same bus.

Map momentary buttons on MIDI channel 16. Trigger only on press (127), ignoring release (0).

| CC | 20 | 21 | 22 | 23 | 24 |
| --- | --- | --- | --- | --- | --- |
| Action | Play | Stop | Toggle cycle | Toggle selected channel mute | Toggle selected channel solo |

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

Meter packets go to `127.0.0.1:48761` over unauthenticated UDP. Other local processes can read or imitate packets. The client may send measurements to its model provider. No audio samples are sent to the bridge.

The status line reports whether the bridge received measurements in the last ten seconds. Notes and receipt markers persist in `~/Library/Application Support/CubaseBridge`. Avoid sensitive content. You can remove these files after closing the plug-in and bridge.

</details>

## Build from source

On macOS with Xcode Command Line Tools and Python 3.12, run `bash Installa.command` from the repository root. The script runs the tests, downloads JUCE 8.0.6 with a pinned SHA-256 checksum, builds both architectures and installs the plug-in in `~/Library/Audio/Plug-Ins/VST3` unless a copy already exists there.

[Audio processor](Monitor.cpp) · [Comparison math](Compare.h) · [Editor](Panel.h) · [MCP server](bridge.py) · [Build workflow](.github/workflows/mac.yml)

CI checks synthetic DSP signals, MCP communication and simulated MIDI output. It does not test a live Cubase session.

---

Independent project by [gio-dev-bio](https://github.com/gio-dev-bio). Unaffiliated with Steinberg. No project license has been selected. Review dependency licenses before redistributing binaries.
