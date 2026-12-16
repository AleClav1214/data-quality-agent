"""Start the review app on this computer, with the AI agent available.

    python start_app.py

Only this computer can open it, so nobody else can spend your API credit.
(`streamlit run app.py` starts the public version instead: no agent, and
nothing is saved. That is what a hosting service runs.)
"""

import os
import sys
from pathlib import Path


def main() -> int:
    try:
        from streamlit.web import cli
    except ImportError:
        print("Streamlit isn't installed yet. Run this first:\n\n    pip install -r requirements.txt")
        return 1
    root = Path(__file__).resolve().parent
    os.chdir(root)  # so Streamlit finds .streamlit/config.toml
    sys.argv = ["streamlit", "run", str(root / "app.py"), "--server.address", "localhost", *sys.argv[1:]]
    return cli.main()


if __name__ == "__main__":
    sys.exit(main())
