# Rack verification notes

The Linux harness used JUCE 8.0.6 and a separately compiled CB Probe VST3. This test effect applies a fixed gain and 37 samples of delay and can add an auxiliary input. None of the measurements below are from commercial FabFilter plug-ins.

| Test | Result |
|---|---|
| RackCheck | Three instances reported 111 samples. Impulse, single-slot bypass, state recall and stereo sidechain passed. |
| NullCheck | Maximum absolute error 0 over 10,254,720 scalar samples. Active cases compare the same effect hosted directly and inside the rack. Bypass cases compare with a delayed dry signal. |
| NestedCheck | Loaded the compiled rack VST3 in another host and restored three nested effects twice. A 0.75 impulse produced 0.09375 at sample 111 before and after recall. |
| Integration | Local MCP client, Manager server, rack class and compiled test effect. For constant input 1, output progressed from 0.5 to 0.5 on preview, 0.25 after edit, 0.5 after undo, 1 during bypass and 0.5 after undo. A stale write and a write in Monitor mode were rejected. |

The null test runs 32 configurations across 44.1, 48, 96 and 192 kHz, mono and stereo, float and double, processed and bypassed. Blocks vary from 1 to 512 samples. It does not evaluate real-time deadlines, commercial plug-in behavior, latency changes while playing or listening quality. The tests in the tests directory are developer harnesses. Compile from that directory with the source root on the include path. Use the same JUCE modules as RackCheck. Run the integration script with the driver binary and probe path from a temporary working directory and include the source root in PYTHONPATH.

Before release, verify Pro-Q 4 and Pro-C 2 with licensed installs inside Cubase, parameter names and unit conversions, native editor resizing, routing, sidechain, latency after lookahead and linear-phase changes, reopening a project, offline export and CPU at the intended audio buffer.

HeapCheck instrumented C++ operator new calls on the local processing thread after warm-up with three CB Probe instances. Result was zero over 2,000 blocks each at 32, 64, 128, 256 and 512 samples with bypass toggled every 200 blocks. The result excludes other allocators, external libraries with private allocators and other threads.
