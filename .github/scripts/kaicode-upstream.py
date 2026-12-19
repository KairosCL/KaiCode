"""Report updates without checking out or running code from upstream."""

import html
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

UPSTREAM = "pingdotgg/t3code"
URL = f"https://github.com/{UPSTREAM}"
STABLE = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
# A path shortlist for review, not proof that no new data leaves the app.
SENSITIVE = re.compile(
    r"^\.github/|^patches/|^scripts/(build-|sign-|smoke-desktop)|"
    r"(^|/)(package\.json|pnpm-.*\.yaml|Cargo\.(lock|toml)|\.npmrc)$|"
    r"analytics|telemetry|tracking|diagnostic|posthog|sentry|otel|feedback|"
    r"relay|cloud/|auth|credential|secret|permissions?|security|policy|"
    r"shellenvironment|desktopbackend|desktopapp|preload|updates?/|brand|kaicode",
    re.IGNORECASE,
)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def release_commit(tag):
    if not STABLE.fullmatch(tag):
        raise ValueError("Expected a stable upstream tag in vX.Y.Z format")
    return output("git", "rev-parse", "--verify", "--quiet", f"refs/upstream-releases/{tag}^{{commit}}")


def changed_paths(base, target):
    changes = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", base, target]
    )
    return changes.rstrip(b"\0").split(b"\0") if changes else []


def merge_conflicts(target):
    # Exit 1 means a merge conflict. Other failures must never look like a clean merge.
    result = subprocess.run(
        ["git", "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", "HEAD", target],
        stdout=subprocess.PIPE,
    )
    if result.returncode == 0:
        return []
    if result.returncode != 1:
        result.check_returncode()
    paths = result.stdout.rstrip(b"\0").split(b"\0")[1:]
    if not paths:
        raise ValueError("Git reported a conflict without a path")
    return paths


def path_section(title, paths):
    if not paths:
        return [f"### {title} (0)", ""]
    # Leave room for all sections within GitHub's 1 MiB step summary limit.
    lines = [f"<details><summary>{title} ({len(paths)})</summary>", "", "<pre>"]
    remaining = 240_000
    for index, path in enumerate(paths):
        name = html.escape(json.dumps(os.fsdecode(path), ensure_ascii=True)[1:-1])
        remaining -= len(name) + 1
        if remaining < 0:
            lines.append(f"{len(paths) - index} more paths omitted. Inspect the Git diff.")
            break
        lines.append(name)
    return [*lines, "</pre>", "</details>", ""]


def report(current, latest, advisories):
    base, target = release_commit(current), release_commit(latest)
    fork = output("git", "rev-parse", "HEAD")
    subprocess.run(["git", "merge-base", "--is-ancestor", base, fork], check=True)
    ancestor = output("git", "merge-base", fork, target)
    pending = ancestor != target
    since = int(output("git", "show", "-s", "--format=%ct", base))
    notices = []
    for item in advisories:
        if not re.fullmatch(r"GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}", item["ghsa_id"]):
            raise ValueError("Unexpected advisory ID")
        if datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00")).timestamp() >= since:
            notices.append(item["ghsa_id"])

    lines = [
        "## KaiCode upstream review",
        f"Candidate `{fork[:12]}` includes [{current}]({URL}/releases/tag/{current}). "
        f"Latest stable release: [{latest}]({URL}/releases/tag/{latest}) (`{target[:12]}`).",
        "",
    ]
    if pending:
        paths = changed_paths(ancestor, target)
        patched = set(changed_paths(ancestor, fork))
        overlap = [p for p in paths if p in patched]
        sensitive = [p for p in paths if SENSITIVE.search(os.fsdecode(p))]
        conflicts = merge_conflicts(target)
        lines += [
            f"**Update available.** [Review {len(paths)} changed paths]({URL}/compare/{ancestor}...{target}).",
            "Simulated the merge into this candidate. Review privacy and run the fork tests before merging.",
            "",
            *path_section("Merge conflicts", conflicts),
            *path_section("Changed by both KaiCode and T3", overlap),
            *path_section("Sensitive paths by name", sensitive),
        ]
    else:
        lines.append("The fork includes the latest stable release.")
    lines += [
        "",
        f"### Public upstream advisories updated since the {current} commit ({len(notices)})",
        "Check affected versions and fixes before deciding whether KaiCode needs a patch.",
        *[f"- [{key}]({URL}/security/advisories/{key})" for key in notices],
    ]
    return "\n".join(lines) + "\n", pending or bool(notices)


if __name__ == "__main__":
    latest = output("gh", "api", f"repos/{UPSTREAM}/releases/latest", "--jq", ".tag_name")
    notices = output(
        "gh", "api", "--paginate", f"repos/{UPSTREAM}/security-advisories?per_page=100",
        "--jq", ".[] | {ghsa_id, updated_at} | @json",
    )
    summary, attention = report(sys.argv[1], latest, map(json.loads, notices.splitlines()))
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as stream:
        stream.write(summary)
    if attention:
        # A scheduled failure can notify the workflow subscriber even when Issues are disabled.
        if os.environ["GITHUB_EVENT_NAME"] == "schedule":
            sys.exit("Upstream changes need review. See the workflow summary.")
        print("::warning::Upstream changes need review. See the workflow summary.")
