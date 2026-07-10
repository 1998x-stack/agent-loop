"""Dashboard server startup."""

import webbrowser
from pathlib import Path

from dashboard.api import create_app


def run_server(project_root: Path, port: int, auto_open: bool):
    """Start the Loop Visualization Studio server.

    Detects project root: checks for feature_list.json in project_root.
    Shows setup page if no project found.
    """
    # Validate project
    feature_file = project_root / "feature_list.json"
    if not feature_file.exists():
        print(
            f"Warning: No feature_list.json found in {project_root}.\n"
            "Dashboard will show 'No project found' state."
        )

    app = create_app(project_root)

    # Print startup info
    import socket
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    url = f"http://{local_ip}:{port}"
    print(f"\n  Loop Visualization Studio")
    print(f"  Local:   http://localhost:{port}")
    print(f"  Network: {url}")
    print(f"  Project: {project_root}")
    print(f"  Press Ctrl+C to stop\n")

    if auto_open:
        webbrowser.open(url)

    app.run(host="0.0.0.0", port=port, debug=False)
