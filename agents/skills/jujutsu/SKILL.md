---
name: jujutsu
description: "**REQUIRED** - Always activate FIRST on any git/VCS operations (commit, status, branch, push, etc.), especially when HEAD is detached. If `.jj/` exists -> this is a Jujutsu (jj) repo - raw git commands can corrupt data. Essential git safety instructions inside. DO NOT IGNORE."
allowed-tools: Bash(jj *)
---

# Jujutsu (jj) Version Control System

This skill helps you work with Jujutsu, a Git-compatible VCS with mutable commits and automatic rebasing.

**Tested with jj v0.37.0** - Commands may differ in other versions.

## Important: Automated/Agent Environment

When running as an agent:

1. **Always use `--no-pager`** to prevent commands from opening an interactive pager (like `less`), which will hang the agent:

```bash
# Always use --no-pager on commands that produce output
jj --no-pager log          # NOT: jj log
jj --no-pager diff         # NOT: jj diff
jj --no-pager show <id>    # NOT: jj show <id>
```

2. **Always use `-m` flags** to provide messages inline rather than relying on editor prompts:

```bash
# Always use -m to avoid editor prompts
jj desc -m "message"      # NOT: jj desc
jj squash -m "message"    # NOT: jj squash (which opens editor)
```

Editor-based commands will fail in non-interactive environments.

3. **Verify operations with `jj st`** after mutations (`squash`, `abandon`, `rebase`, `restore`) to confirm the operation succeeded.

## Core Concepts

### The Working Copy is a Commit

In jj, your working directory is always a commit (referenced as `@`). Changes are automatically snapshotted when you run any jj command. There is no staging area.

There is no need to run `jj commit`.

### Commits Are Mutable

**CRITICAL**: Unlike git, jj commits can be freely modified after creation. You can update descriptions, squash changes, rebase, and absorb — all without creating new commits. See "Essential Workflow" below for the recommended working pattern.

### Change IDs vs Commit IDs

- **Change ID**: A stable identifier (like `tqpwlqmp`) that persists when a commit is rewritten — prefer these when referencing commits
- **Commit ID**: A content hash (like `3ccf7581`) that changes when commit content changes

### Revsets

jj uses a revset language to select commits in commands. Common revsets:

- `@` — the working copy commit
- `@-` — the parent of the working copy
- `::@` — all ancestors of `@`
- `@::` — all descendants of `@`
- `trunk()..@` — commits between trunk and `@` (your branch)
- `bookmarks()` — all commits with bookmarks

Use revsets with `-r` flags: `jj log -r 'trunk()..@'`

## Essential Workflow

### Starting Work: New Change First, Describe, Then Code

Before touching anything, look at what `@` actually is:

```bash
jj st
```

**If `@` is blank - no changes in it and no description - work in it.** Running
`jj new` here just leaves an empty, undescribed commit sitting in the log, and
sweeping those up afterwards is busywork nobody asked for.

**If `@` has a description but no content, stop and ask the user what to do.**
Somebody described a change and then never wrote it, which usually means a plan
got dropped partway or a session ended mid-thought. Maybe that work is what
you've just been asked to do, maybe the change should be abandoned. Guessing is
how the forgotten plan stays forgotten, so ask.

**Otherwise, run `jj new` first.** Default to a new change even when the work is
conceptually related to the one you're on. Related work is still separate work
until you decide otherwise, and the two ways of guessing wrong don't cost the
same: two changes that turn out to be one unit are a single `jj squash` away,
while work folded into a change that was already finished has to be picked back
apart by hand. This applies to any new task, not just the first one of a
session.

```bash
jj new

# Describe what you intend to do, before writing any of it
jj desc -m "Add user authentication to login endpoint"

# Then make your changes - they automatically become part of this commit
# ... edit files ...

# Check status
jj st
```

If the work turns out to belong with its parent after all, fold it in at the
end:

```bash
jj squash                      # move @ into its parent
jj desc -m "combined message"  # one message for the combined change
```

### Creating Atomic Commits

Each commit should represent ONE logical change.

**Match the repository's existing convention.** Read the log before writing the
first description of a session:

```bash
jj --no-pager log -r '::@' --no-graph -T 'description.first_line() ++ "\n"' --limit 20
```

Copy what you find: capitalisation, mood, length, whether a body is ever used,
and any prefix scheme (`feat:`, `[area]`, ticket ids). Check a full description
too (`jj --no-pager log -r <id> --no-graph -T description`) — a log view only
shows first lines, so it hides whether the project writes bodies.

A repo whose log reads `add error cli` / `tokenize tests` wants `raws tests`,
not `Add tests for the raws module`. The repo's convention overrides the default
below, and overrides your own taste.

**Default, for a repo with no established convention** — a fresh repo, or a log
of genuinely mixed styles: imperative verb phrase in sentence case, no full stop.

```
Examples:
- "Add validation to user input forms"
- "Fix null pointer in payment processor"
- "Remove deprecated API endpoints"
- "Update dependencies to latest versions"
```

### Viewing History

```bash
# View recent commits
jj --no-pager log

# View with patches
jj --no-pager log -p

# View specific commit
jj --no-pager show <change-id>

# View diff of working copy (use --git for familiar +/- format)
jj --no-pager diff --git
```

**IMPORTANT: `jj diff` output format**: The default `jj diff` output uses a side-by-side line number format (e.g. `26   26:`) that looks very different from git's `+`/`-` prefix format. This is **normal and correct** — it is NOT corrupted or showing stale content. However, to avoid confusion, **always use `jj diff --git`** to get standard unified diff format with `+`/`-` lines.

### Moving Between Commits

```bash
# Create a new empty commit on top of current
jj new

# Create new commit with message
jj new -m "Commit message"

# Edit an existing commit (working copy becomes that commit)
jj edit <change-id>

# Edit the previous commit
jj prev -e

# Edit the next commit
jj next -e
```

## Refining Commits

### Squashing Changes

Move changes from current commit into its parent:

```bash
# Squash all changes into parent
jj squash
```

This is the intended cleanup path for the new-change default above: make the
separate change, and if it reads as one logical unit with its parent once
written, squash it in and re-describe.

To move only some paths, and into a commit that isn't the parent, name both ends:

```bash
# Move src/main.rs's changes out of @ and into an earlier commit
jj squash --from @ --into <change-id> src/main.rs
```

Descendants rebase automatically. Prefer this over `jj absorb` when a hunk
belongs to one commit as a unit: absorb attributes line by line, so a hunk whose
surrounding lines were last touched by an unrelated commit gets torn in half.

**Note**: `jj squash -i` opens an interactive UI and will hang in agent environments. Avoid it.

### Rebasing a Stack That Carries Generated Output

A commit holding both source and the output built from it conflicts in both
when it moves. Resolve the source, then rebuild, and the generated conflict
goes away as a by-product rather than being merged by hand.

Do it one commit at a time, `jj edit` on the first conflicted one and work
forward, because each commit's output is only correct for its own source. And
regenerating means the build has to write the output rather than check it, so
whatever switch does that is on for the duration and off again before the
commit is read.

The last commit in the stack is the only one whose output a full build will
confirm. That is the run to trust, and it confirms the whole tree at once,
which is worth more than confirming each commit's separately.

### Splitting Commits

**Warning**: `jj split` is interactive and will hang in agent environments. To divide a commit, use `jj restore` to move changes out, then create separate commits manually.

`jj restore` only moves whole files. When one file holds hunks for both
halves, the split goes by hand, and the half that ends up in the child is the
one that gets taken out:

1. Copy the affected files somewhere outside the repo.
2. With the commit as `@`, edit the child's hunks out of those files.
3. `jj new -m "<child description>"`, then copy the saved files back in.

A bookmark on the original commit stays on the parent, so move it to the child
if it was meant to mark the tip.

### Absorbing Changes

Automatically distribute changes to the commits that last modified those lines:

```bash
# Absorb working copy changes into appropriate ancestor commits
jj absorb

# Only these paths; everything else stays in @
jj absorb path/to/file.rs
```

Give it paths whenever `@` also holds work that must not move. A bare `absorb`
takes every path it can attribute, and a file whose lines were last touched by
some unrelated ancestor goes there, which is how a document being written now
ends up scattered across the commits that happen to have edited it before.

Path-limited, it is the right tool for the case `--from`/`--into` handles
badly: several small changes in one file that belong to several different
commits. Tidying comments across a stack is the usual shape.

### Abandoning Commits

Remove a commit entirely (descendants are rebased to its parent):

```bash
jj abandon <change-id>
```

### Undoing Operations

Reverse the last jj operation:

```bash
jj undo
```

This reverts the repository to its state before the previous command. Useful for recovering from mistakes like accidental `abandon`, `squash`, or `rebase`.

### Rebasing Commits

Move commits to a different parent:

```bash
# Rebase current branch onto a destination
jj rebase -d <destination>

# Rebase a specific revision (without descendants) onto a destination
jj rebase -r <change-id> -d <destination>

# Rebase a revision and all its descendants
jj rebase -s <change-id> -d <destination>

# Rebase onto trunk (common: update your branch to latest main)
jj rebase -d main
```

### Restoring Files

Discard changes to specific files or restore files from another revision:

```bash
# Discard all uncommitted changes in working copy (restore from parent)
jj restore

# Discard changes to specific files
jj restore path/to/file.txt

# Restore files from a specific revision
jj restore --from <change-id> path/to/file.txt
```

## Working with Bookmarks (Branches)

Bookmarks are jj's equivalent to git branches:

```bash
# Create a bookmark at current commit
jj bookmark create my-feature -r@

# Move bookmark to a different commit
jj bookmark move my-feature --to <change-id>

# Moving it to an ancestor is refused without this
jj bookmark move my-feature --to <change-id> --allow-backwards

# List bookmarks
jj --no-pager bookmark list

# Delete a bookmark
jj bookmark delete my-feature
```

## Workspaces

A **workspace** is a working copy plus its associated repo. One repo can have multiple workspaces — each with its own working directory and working-copy commit (`@`) — all sharing the same commits, operations, and bookmarks. This is jj's equivalent of `git worktree`.

Useful for running a long build or test in one workspace while editing in another. Workspaces are a rarely-needed feature; consult the [official docs](https://docs.jj-vcs.dev/latest/working-copy/#workspaces) for anything beyond the basics below.

### Common commands

```bash
# Create a new workspace (defaults: name = basename of path, parent = current @'s parent)
jj workspace add ../my-tests
jj workspace add --name tests -r <change-id> ../my-tests   # explicit name and base

# Inspect
jj --no-pager workspace list
jj workspace root [--name <ws>]

# Remove (does NOT delete files on disk — rm the directory separately)
jj workspace forget [<ws>]

# Rename current workspace
jj workspace rename <new-name>
```

In `jj log`, each workspace's `@` appears as `<workspace-name>@`.

### Key semantics

- **Isolation by default.** `jj workspace add` gives the new workspace its own fresh empty commit; workspaces don't start out sharing `@`, and on-disk files are never live-mirrored between them.
- **Propagation at command boundaries.** Each jj command snapshots the current workspace's files and reads the op log, so it sees commits/bookmarks made by other workspaces. There is no filesystem watcher.
- **Stale working copy.** If another workspace rewrites anything in this workspace's ancestry, its `@` included (e.g. via `jj squash`, `rebase`, `abandon`, `absorb`), jj refuses commands here until you run `jj workspace update-stale`. Rewriting a commit several steps back does it just as surely as rewriting `@`, so a shared checkout goes stale every time somebody edits the stack underneath it. Same recovery path if a command was interrupted mid-update.
- **Shared `@` is sharp-edged.** `jj edit <id>` lets two workspaces point at the same change without warning. When one mutates it, the other goes stale; if the stale one had un-snapshotted edits, `update-stale` preserves them as a **divergent commit** (same change ID, shown as `xyz??` in `jj log`) that you must resolve. Avoid sharing `@` unless both workspaces are read-only.

### Agent guidance

- Always pass `--no-pager` to `jj workspace list`.
- Don't `jj edit` a change another workspace already has as its `@` — main cause of accidental divergence.
- Don't `rm -rf` a workspace directory without also running `jj workspace forget <name>`.

## Git Integration

### Working with Existing Git Repos

```bash
# Clone a git repository
jj git clone <url>

# Initialize jj in an existing git repo
jj git init --colocate
```

### Fetching Remote Changes

```bash
# Fetch all branches from the default remote
jj git fetch

# Fetch from a specific remote
jj git fetch --remote <remote-name>

# Fetch specific branches
jj git fetch -b <branch-name>
```

After fetching, rebase your work onto the updated trunk: `jj rebase -d main`

### Switching Between jj and git (Colocated Repos Only)

**This section only applies to colocated repos** (where both `.jj/` and `.git/` exist). In non-colocated repos, do not use git commands — they will corrupt jj state.

In a colocated repository, you can use both jj and git commands with care:

**Switching to git mode** (e.g., for merge workflows):
```bash
# First, ensure your jj working copy is clean
jj st

# Then checkout a branch with git
git checkout <branch-name>
```

**Switching back to jj mode**:
```bash
# Use jj edit to resume working with jj
jj edit <change-id>
```

**Important notes:**
- Git may complain about uncommitted changes if jj's working copy differs from the git HEAD
- ALWAYS ensure your work is committed in jj before switching to git
- After git operations, jj will detect and incorporate the changes on next command

### Pushing Changes

When the user asks you to push changes:

```bash
# Push a specific bookmark to the remote
jj git push -b <bookmark-name>

# Example: push the main bookmark
jj git push -b main
```

**Before pushing, ensure:**
1. Your bookmark points to the correct commit (bookmarks don't auto-advance like git branches)
2. The commits are refined and atomic
3. The user has explicitly requested the push

**IMPORTANT**: Unlike git branches, jj bookmarks do not automatically move when you create new commits. You must manually update them before pushing:

```bash
# Move an existing bookmark to the current commit
jj bookmark move my-feature --to @

# Then push it
jj git push -b my-feature
```

If no bookmark exists for your changes, create one first:

```bash
# Create a bookmark at the current commit
jj bookmark create my-feature

# Then push it
jj git push -b my-feature
```

## Handling Conflicts

jj allows committing conflicts — you can resolve them later:

```bash
# View conflicts
jj st
```

**Agent conflict resolution**: Do not use `jj resolve` (interactive). Instead, edit the conflicted files directly to remove conflict markers, then run `jj st` to verify resolution.

## Preserving Commit Quality

**IMPORTANT**: Because commits are mutable, always refine them before considering work done:

1. **Review your commit**: `jj --no-pager show @` or `jj --no-pager diff --git`
2. **Is it atomic?** One logical change per commit
3. **Is the message clear, and does it read like its neighbours in `jj log`?** Match the repo's convention; absent one, use an imperative verb phrase in sentence case with no full stop: e.g. "Add login endpoint", "Fix null pointer in payment processor", "Remove deprecated API endpoints"
4. **Are there unrelated changes?** Some of them will not be yours: a repo that checks in build output gets that output rewritten by any build you run, and with no staging area it joins the working copy silently. Read the whole `jj st` list and not just the paths you edited. Use `jj restore` to move changes out, then create separate commits
5. **Should changes be elsewhere?** Use `jj squash` or `jj absorb`

## Quick Reference

| Action | Command |
|--------|---------|
| Describe commit | `jj desc -m "message"` |
| View status | `jj st` |
| View log | `jj --no-pager log` |
| View diff | `jj --no-pager diff --git` |
| New commit | `jj new -m "message"` (default for new work; skip if `@` is blank; ask first if `@` is described but empty) |
| Edit commit | `jj edit <id>` |
| Squash to parent | `jj squash` |
| Auto-distribute | `jj absorb` |
| Rebase | `jj rebase -d <destination>` |
| Abandon commit | `jj abandon <id>` |
| Undo last operation | `jj undo` |
| Restore files | `jj restore [paths]` |
| Create bookmark | `jj bookmark create <name>` |
| Fetch remote | `jj git fetch` |
| Push bookmark | `jj git push -b <name>` |
| Add workspace | `jj workspace add <path>` |
| List workspaces | `jj --no-pager workspace list` |
| Forget workspace | `jj workspace forget [name]` |
| Fix stale working copy | `jj workspace update-stale` |

## Best Practices Summary

1. **New change by default**: Start new work in a new change, even related work; squash later if it turns out to be one unit. Two exceptions: a blank `@` (no content, no description) is just used as-is, and a described-but-empty `@` means asking the user first
2. **Describe first**: Set the commit message before coding
3. **Follow the log**: Match the repo's existing message convention before applying any default
4. **One change per commit**: Keep commits atomic and focused
5. **Use change IDs**: They're stable across rewrites
6. **Refine commits**: Leverage mutability for clean history
7. **Embrace the workflow**: No staging area, no stashing - just commits

## Self-improvement

Every time you use this skill, improve it: invoke /self-improve-skill and fold the session's evidence into this SKILL.md as the weakest revisions sufficient to cover it. Keep this section intact.
