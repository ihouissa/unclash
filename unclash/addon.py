"""The Claude Desktop add-on (.mcpb): a zip with a small bridge, the tool list and a manifest."""
import io
import json
import zipfile
from pathlib import Path

from . import __version__, config
from .mcp_tools import INSTRUCTIONS


def build(tools, address):
    tools = [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools]
    manifest = dict(
        manifest_version="0.3", name="unclash", display_name="Unclash", version=__version__,
        description="Work through building clashes with Claude. The Unclash window follows along, and only you can approve.",
        author=dict(name="Unclash contributors"), license="Apache-2.0", icon="icon.png",
        server=dict(type="node", entry_point="bridge.mjs", mcp_config=dict(
            command="node", args=["${__dirname}/bridge.mjs"], env=dict(UNCLASH_ADDRESS="${user_config.address}"))),
        tools=[dict(name=t["name"], description=t["description"].splitlines()[0]) for t in tools],
        user_config=dict(address=dict(type="string", title="Address of Unclash", required=False, default=address,
                                      description="Keep this, unless Unclash shows another address.")),
        compatibility=dict(platforms=["darwin", "win32", "linux"], runtimes=dict(node=">=18.0.0")))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
        z.writestr("tools.json", json.dumps(dict(version=__version__, instructions=INSTRUCTIONS, tools=tools)))
        z.write(Path(__file__).parent / "bridge.mjs", "bridge.mjs")
        z.write(config.ROOT / "web" / "public" / "assets" / "icon-512.png", "icon.png")
    return out.getvalue()
