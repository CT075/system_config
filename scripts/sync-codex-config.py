#!/usr/bin/env python3
"""Review pathless local Codex settings and copy selected blocks to the repo."""

import argparse
import difflib
import hashlib
import os
import re
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path


BEGIN = "# BEGIN sys_base Codex config\n"
END = "# END sys_base Codex config\n"
HASH = "# shared-sha256: "
TABLE = re.compile(r"^\s*(\[\[?)(.+?)(\]\]?)\s*(?:#.*)?$")


@dataclass
class Block:
    header: str | None
    text: str


def blocks(content: str) -> list[Block]:
    result = [Block(None, "")]
    for line in content.splitlines(keepends=True):
        match = TABLE.match(line)
        if match and len(match.group(1)) == len(match.group(3)):
            result.append(Block(match.group(2), line))
        else:
            result[-1].text += line
    return result


def indexed(items: list[Block]) -> dict[tuple[str | None, int], int]:
    counts: dict[str | None, int] = {}
    result = {}
    for index, block in enumerate(items):
        count = counts.get(block.header, 0)
        result[block.header, count] = index
        counts[block.header] = count + 1
    return result


def contains_path(block: Block) -> bool:
    def check(value, key="") -> bool:
        if "/" in key or "\\" in key or key.startswith("~"):
            return True
        if isinstance(value, dict):
            return any(check(child, name) for name, child in value.items())
        if isinstance(value, list):
            return any(check(child, key) for child in value)
        if isinstance(value, str):
            return (
                "path" in key.lower()
                or "/" in value
                or "\\" in value
                or value.startswith("~")
            )
        return False

    return check(tomllib.loads(block.text))


def same(left: Block, right: Block) -> bool:
    return tomllib.loads(left.text) == tomllib.loads(right.text)


def write_atomic(path: Path, content: str) -> None:
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as output:
            output.write(content)
        os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def sync(repo: Path, local: Path) -> None:
    source = repo.read_text()
    installed = local.read_text()
    if BEGIN not in installed or END not in installed:
        raise ValueError(f"{local}: run setup-codex.sh first")
    before, rest = installed.split(BEGIN, 1)
    managed_with_hash, tail = rest.split(END, 1)
    if managed_with_hash.startswith(HASH):
        checksum_line, managed = managed_with_hash.split("\n", 1)
        original_checksum = checksum_line.removeprefix(HASH)
    else:
        managed = managed_with_hash
        original_checksum = "needs-review"

    repo_blocks = blocks(source)
    managed_blocks = blocks(managed)
    tail_blocks = blocks(tail)
    current_index = indexed(repo_blocks)
    choices = 0
    moved: set[int] = set()

    for area, candidates in (("shared", managed_blocks), ("local", tail_blocks)):
        for key, position in indexed(candidates).items():
            candidate = candidates[position]
            if not tomllib.loads(candidate.text):
                continue
            old_position = current_index.get(key)
            previous = repo_blocks[old_position] if old_position is not None else None
            if previous is not None and same(candidate, previous):
                continue
            if contains_path(candidate) or (previous is not None and contains_path(previous)):
                continue

            label = candidate.header or "top-level settings"
            print(f"\n{area}: {label}")
            print("".join(difflib.unified_diff(
                (previous.text if previous else "").splitlines(keepends=True),
                candidate.text.splitlines(keepends=True),
                fromfile="repo" if previous else "repo (missing)",
                tofile="local",
            )), end="")
            try:
                answer = input("Copy this block to the repo? [y/N] ").strip().lower()
            except EOFError as error:
                raise SystemExit("Input ended; no files changed.") from error
            if answer not in ("y", "yes"):
                continue
            if old_position is None:
                current_index[key] = len(repo_blocks)
                repo_blocks.append(candidate)
            else:
                repo_blocks[old_position] = candidate
            if area == "local":
                moved.add(position)
            choices += 1

    if not choices:
        print("No settings copied.")
        return

    updated_source = "".join(block.text for block in repo_blocks)
    tomllib.loads(updated_source)
    remaining_tail = [block for index, block in enumerate(tail_blocks) if index not in moved]
    tail_text = "".join(block.text for block in remaining_tail)
    source_index = indexed(repo_blocks)
    managed_matches = all(
        key in source_index and same(managed_blocks[position], repo_blocks[source_index[key]])
        for key, position in indexed(managed_blocks).items()
        if tomllib.loads(managed_blocks[position].text)
    )
    if managed_matches:
        managed = updated_source.rstrip() + "\n"
        checksum = hashlib.sha256(managed.encode()).hexdigest()
    else:
        managed += "".join(tail_blocks[index].text for index in sorted(moved))
        checksum = "needs-review" if moved else original_checksum
    updated_local = before + BEGIN + HASH + checksum + "\n" + managed + END + tail_text
    tomllib.loads(updated_local)

    write_atomic(repo, updated_source)
    try:
        write_atomic(local, updated_local)
    except OSError:
        write_atomic(repo, source)
        raise
    print(f"Copied {choices} block(s) to {repo}.")
    if not managed_matches:
        print("Some shared settings still differ. Review them before running setup-codex.sh.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent / "codexConfig.toml")
    parser.add_argument("--local", type=Path, default=Path.home() / ".codex/config.toml")
    args = parser.parse_args()
    sync(args.repo, args.local)
