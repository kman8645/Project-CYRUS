from cyrus import config
from cyrus.plugins import load_plugin


def run(query="", workspace=""):
    if not query.strip():
        return "A video of what?"
    # The music tool already knows how to find and open the top result.
    return load_plugin(config.PLUGIN_DIR / "music").run(query=query, service="youtube", workspace=workspace)
