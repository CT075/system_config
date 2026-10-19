#!/usr/bin/env python3
"""Install the shared Codex settings without replacing host-local settings."""

import argparse
import hashlib
import os
import re
import shutil
import tempfile
import tomllib
from pathlib import Path


BEGIN = "# BEGIN sys_base Codex config\n"
END = "# END sys_base Codex config\n"
HASH = "# shared-sha256: "
TABLE = re.compile(r"^\s*(\[\[?)(.+?)(\]\]?)\s*(?:#.*)?$")


def local_table(header: str) -> bool:
    return (
        header.startswith("projects.")
        or header.startswith("marketplaces.")
        or header == "mcp_servers.node_repl"
        or header.startswith("mcp_servers.node_repl.")
        or header == "skills.config"
    )


def split_tables(content: str) -> tuple[str, str]:
    shared = []
    local = []
    target = shared
    for line in content.splitlines(keepends=True):
        match = TABLE.match(line)
        if match and len(match.group(1)) == len(match.group(3)):
            target = local if local_table(match.group(2)) else shared
        target.append(line)
    return "".join(shared), "".join(local)


def install(source: Path, dest: Path, backup: Path) -> None:
    base = source.read_text()
    shared, defaults = split_tables(base)
    managed = shared.rstrip() + "\n"
    if dest.exists() or dest.is_symlink():
        current = dest.read_text()
        if BEGIN in current and END in current:
            installed = current.split(BEGIN, 1)[1].split(END, 1)[0]
            if installed.startswith(HASH):
                checksum, installed = installed.split("\n", 1)
                expected = checksum.removeprefix(HASH)
                if hashlib.sha256(installed.encode()).hexdigest() != expected:
                    raise ValueError(
                        f"{dest}: shared settings changed locally; review them "
                        f"and copy intended changes into {source} before rerunning setup"
                    )
            elif installed != managed:
                raise ValueError(
                    f"{dest}: shared settings changed locally; review them "
                    f"and copy intended changes into {source} before rerunning setup"
                )
            local = current.split(END, 1)[1]
        else:
            _, local = split_tables(current)
            if dest.is_file() and not dest.is_symlink():
                backup.parent.mkdir(parents=True, exist_ok=True)
                candidate = backup
                number = 1
                while candidate.exists():
                    candidate = backup.with_name(f"{backup.name}.{number}")
                    number += 1
                shutil.copy2(dest, candidate)
    else:
        local = defaults

    # On first install, move local tables out of the shared template.
    if not local:
        local = defaults
    unexpected, _ = split_tables(local)
    if any(line.strip() and not line.lstrip().startswith("#") for line in unexpected.splitlines()):
        raise ValueError(
            f"{dest}: new settings appeared outside host-local tables; "
            f"review them and copy shared settings into {source} before rerunning setup"
        )
    checksum = hashlib.sha256(managed.encode()).hexdigest()
    result = BEGIN + HASH + checksum + "\n" + managed + END + local
    tomllib.loads(result)

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".config.toml.", dir=dest.parent)
    try:
        with os.fdopen(fd, "w") as output:
            output.write(result)
        os.chmod(temporary, 0o600)
        os.replace(temporary, dest)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    install(args.source, args.destination, args.backup)
