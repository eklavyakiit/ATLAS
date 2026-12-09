
import subprocess
from pathlib import Path


def clone_repository(
    repo_url: str,
    destination: Path
) -> Path:

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    try:
        subprocess.run(
            [
                "git",
                "clone",
                "--depth", "1",
                "--",
                repo_url,
                str(destination)
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=120
        )

    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Repository cloning failed:\n{e.stderr}"
        ) from e

    return destination
