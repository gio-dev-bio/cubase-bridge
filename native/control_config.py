"""Print a local MCP configuration without editing the client's settings."""
import json
from pathlib import Path

TOOLS = [
    'transport_status', 'transport_play', 'transport_stop', 'transport_pause', 'transport_loop', 'transport_locate', 'transport_analyze',
    "bridge_status", "rack_list", "rack_identify", "rack_set_label", "rack_parameters", "rack_edit",
    "rack_bypass", "rack_undo", "meters", "spectrum", "mix_review",
    "project_review", "rack_batch", "fabfilter_map", "session_cost",
    "compare_pass", "project_memory", "master_check", "mid_side", "mix_state", "auto_mix", "apply_preview",
]


def configuration():
    launcher = Path(__file__).resolve().with_name("launch.sh")
    if not launcher.is_file():
        raise FileNotFoundError(launcher)
    args = [str(launcher), "--control"]
    return "\n".join([
        "[mcp_servers.cubase_control]",
        'command = "/bin/sh"',
        "args = " + json.dumps(args, ensure_ascii=False),
        "enabled = true",
        "startup_timeout_sec = 20",
        "tool_timeout_sec = 60",
        "enabled_tools = " + json.dumps(TOOLS),
    ])


if __name__ == "__main__":
    print(configuration())

