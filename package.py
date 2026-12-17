from pathlib import Path
import json, zipfile, plistlib

dest = Path("payload/Library/Application Support/CubaseBridge")
dest.mkdir(parents=True, exist_ok=True)
schema = "https://agent-plugins.org/schemas/1.0.0/"
name = "cubase-bridge"
plugin = {
    "$schema": schema + "plugin.schema.json",
    "name": name,
    "version": "1.2.0",
    "description": "Cubase Bridge per macOS. Analisi dei bus, Auto Mix e controllo VST3 tramite il Manager locale.",
}
mcp = {
    "$schema": schema + "mcp.schema.json",
    "mcpServers": {
        name: {
            "type": "stdio",
            "command": "/Applications/Cubase Bridge.app/Contents/MacOS/Cubase Bridge",
            "args": ["--client"],
        }
    },
}
with zipfile.ZipFile(dest / "Cubase-Bridge-Desktop.zip", "w") as z:
    for key, v in [("plugin", plugin), ("mcp", mcp)]:
        z.writestr(
            zipfile.ZipInfo(name + "/" + key + ".json"),
            json.dumps(v, indent=2).encode(),
        )
with zipfile.ZipFile(dest / "Cubase-Bridge-Desktop.zip") as z:
    assert z.testzip() is None and [json.loads(z.read(n)) for n in z.namelist()] == [
        plugin,
        mcp,
    ]
if Path("components.plist").is_file():
    path = Path("components.plist")
    data = plistlib.loads(path.read_bytes())
    for item in data:
        item["BundleIsRelocatable"] = False
        item["BundleOverwriteAction"] = "upgrade"
    path.write_bytes(plistlib.dumps(data))
