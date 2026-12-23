"""Read Python syntax groups from the server's Vim without executing the draft."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def highlight(source):
    if not isinstance(source, str):
        raise ValueError("Expected method text.")
    vim = shutil.which("vim")
    if not vim or len(source.encode()) > 131072:
        return None
    lines = source.split("\n")
    try:
        with TemporaryDirectory() as directory:
            output = Path(directory) / "groups.json"
            subprocess.run(
                [vim, "-Nu", "NONE", "-U", "NONE", "-i", "NONE", "-n", "-es", "-X",
                 "--noplugin", "-S", str(Path(__file__).with_suffix(".vim").resolve())],
                input=json.dumps(lines).encode(), stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=2, check=True,
                env={"LC_ALL": "en_US.UTF-8", "HOME": "/var/empty", "WEBJECTS_COLORS": str(output)})
            groups = json.loads(output.read_bytes())
        # Vim indexes UTF-8 bytes. Send runs of text so Safari needs no offset conversion.
        runs = []
        for i, (line, colors) in enumerate(zip(lines, groups, strict=True)):
            if i:
                runs.append(["", "\n"])
            raw = line.encode()
            if len(colors) != len(raw):
                return None
            start = 0
            for end in range(1, len(raw) + 1):
                if end == len(raw) or colors[start] != colors[end]:
                    runs.append([colors[start], raw[start:end].decode()])
                    start = end
        return runs
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
