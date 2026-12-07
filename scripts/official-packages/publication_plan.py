# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Create reviewable local GitHub publication instructions without performing network operations."""
import json
from pathlib import Path
import shutil
import tarfile


def snapshot(archive, destination):
    destination.mkdir(parents=True)
    with tarfile.open(archive) as tar:
        for member in tar:
            relative = Path(member.name).parts[1:]
            if not relative or relative[0] not in ("source", "reproduction", "README.md", "LICENSE", "ExternalLicenses.experimental.json", "manifest.json"):
                continue
            if not member.isfile() or any(p in (".", "..") for p in relative):
                raise ValueError("unexpected historical source entry")
            target = destination.joinpath(*relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                shutil.copyfileobj(tar.extractfile(member), stream)
            target.chmod(0o755 if member.mode & 0o111 else 0o644)


def prepare(root, owner, central_name, index, hash_file):
    central = root / "repositories" / central_name
    config = json.loads((central / "clythp.config.example.json").read_bytes())
    origin = config["sources"][0]["index"]
    plan = {"schemaVersion":1, "owner":owner, "centralRepository":central_name, "indexUrl":origin, "releases":[]}
    for repo in sorted((root / "release-assets").iterdir()):
        tags = sorted(repo.iterdir(), key=lambda p:tuple(map(int,p.name[1:].split("."))))
        for tag in tags:
            source = root / "repositories" / repo.name
            if tag != tags[-1]:
                # The corresponding source is in the immutable earlier binary-source tar.
                archives = list(tag.glob("*.tar.gz"))
                if len(archives) != 1:
                    raise ValueError("no unique tagged source archive for "+str(tag))
                source = root / "tag-sources" / repo.name / tag.name
                snapshot(archives[0], source)
            source_row = next((r for r in index["packages"] if r["repositoryName"] == repo.name and "v"+r["version"] == tag.name), None)
            plan["releases"].append({
                "repository": owner + "/" + repo.name, "tag":tag.name,
                "sourceTree":source.relative_to(root).as_posix(),
                "sourcePackage":source_row["name"] if source_row else None,
                "assets":[{"name":p.name, "path":p.relative_to(root).as_posix(), "sha256":hash_file(p)}
                          for p in sorted(tag.iterdir()) if p.is_file()]})
    (root/"publication-plan.json").write_text(json.dumps(plan,sort_keys=True,indent=2)+"\n")
    lines = [
        "# Reviewed GitHub publication commands", "",
        f"The central registry is [{owner}/{central_name}](https://github.com/{owner}/{central_name}). The published client index will be [clyth-repo-store.json]("+origin+").",
        "", "Run the commands from the extracted handoff using Bash, git, GitHub CLI, rsync, Python 3.11+ and the installed Clyth SDK. The staging command never runs these publication commands. Place clones in a new checkout directory outside the handoff. Review existing public content and commit identities before executing any remote action.", "",
        "```bash", 'HANDOFF="$PWD"', 'mkdir -p ../clyth-publication-checkouts', 'CHECKOUTS="$(cd ../clyth-publication-checkouts && pwd)"', 'cd "$HANDOFF"', "sha256sum --strict --check SHA256SUMS", "gh auth status", "```", "",
        "## Review and create repositories", "",
        "Use the following read-only checks. For a missing package repository, the adjacent commented command creates a public repository with an initial README on its default branch. Run a creation command only after confirming the repository is absent and the name is available. Authentication, rate limits and network errors also cause GitHub CLI to fail.", "",
        "```bash",
    ]
    repo_names = sorted({r["repository"] for r in plan["releases"]})
    for repo in repo_names:
        lines.extend((f"gh repo view {repo} --json nameWithOwner,defaultBranchRef", f"# gh repo create {repo} --public --add-readme"))
    lines.extend(("```", "", "## Review source and release assets", "",
      "Start each block separately. Preserve the tag order when a repository has several releases. The commands place that tag's exact contents under source/ on a review branch based on the current default branch. Review the proposed changes. Each block includes a suggested pull request command and a separate tag/release command to use after merge. Confirm the resulting source subtree agrees byte-for-byte with the staged tag. If the release exists, download and compare its assets. Never overwrite a published release.", ""))
    for row in plan["releases"]:
        repo=row["repository"]; tag=row["tag"]; name=repo.split("/")[1]; branch="prepare-"+tag
        lines.extend((f"### {repo} {tag}", "", "```bash", f'cd "$HANDOFF"', f'REPO={repo}', f'TAG={tag}', f'TREE="$HANDOFF/{row["sourceTree"]}"', f'CHECKOUT="$CHECKOUTS/{name}"', f'ASSETS="$HANDOFF/release-assets/{name}/{tag}"',
          '(cd "$ASSETS" && sha256sum --strict --check SHA256SUMS)',
          'test -d "$CHECKOUT/.git" || gh repo clone "$REPO" "$CHECKOUT"',
          'cd "$CHECKOUT"', 'test -z "$(git status --porcelain)"', 'git fetch origin', 'BASE=$(gh repo view "$REPO" --json defaultBranchRef --jq .defaultBranchRef.name)', f'git switch -c {branch} "origin/$BASE"',
          # The source tree is scoped to its own package/tag; avoid destructive sync.
          'git rm -rq --ignore-unmatch -- source/', 'mkdir -p source','rsync -a "$TREE/" source/', 'diff -qr "$TREE" source',
          "git add -- source", "git diff --cached --stat", f'git commit -m "Prepare {name} {tag}"',f'git push origin {branch}',f'PR_URL=$(gh pr create --repo "$REPO" --base "$BASE" --head {branch} --title "Review {name} {tag}" --body "Verify source, attribution and sealed asset checksums before releasing.")',
          "```", "", "After the reviewed pull request is merged, record the merge commit and verify the checkout before release.", "",
          "```bash",'cd "$CHECKOUT"',f'COMMIT=$(gh pr view "$PR_URL" --repo "$REPO" --json state,mergeCommit --jq \'select(.state == "MERGED") | .mergeCommit.oid\')','test -n "$COMMIT"','git fetch origin','git switch --detach "$COMMIT"','diff -qr "$TREE" source'))
        if row["sourcePackage"]:
            lines.extend((f'REBUILT="$CHECKOUTS/rebuilt-{name}-{tag}"','python3 source/build-release.py --out "$REBUILT"',
                'for file in "$REBUILT"/*.zip "$REBUILT"/*.licenses.json; do cmp "$file" "$ASSETS/${file##*/}"; done'))
        lines.extend(('gh release create "$TAG" "$ASSETS"/* --repo "$REPO" --target "$COMMIT" --title "$TAG" --notes "Sources, notices and qualified release assets."',
          f'CHECK="$CHECKOUTS/downloaded-{name}-{tag}"','gh release download "$TAG" --repo "$REPO" --dir "$CHECK"', '(cd "$CHECK" && sha256sum --strict --check "$ASSETS/SHA256SUMS")',
          "```",""))
    lines.extend(("## Submit the central registry", "",
        "The existing central project keeps its README and LICENSE. The prepared overlay adds the index, locks, per-release metadata and configuration example. Submit this change once the release assets above have been verified.", "",
        "```bash", f'REPO={owner}/{central_name}',f'gh repo clone "$REPO" "$CHECKOUTS/{central_name}"',f'cd "$CHECKOUTS/{central_name}"',
        'BASE=$(gh repo view "$REPO" --json defaultBranchRef --jq .defaultBranchRef.name)','git switch -c register-clyth-v1-packages "origin/$BASE"',f'rsync -a "$HANDOFF/repositories/{central_name}/" ./',
        "git add -- REGISTRY.md clyth-repo-store.json qualified-packages.json clythp.config.example.json locks release-metadata","git diff --cached --stat",
        'git commit -m "Register qualified Clyth V1.0.0 official packages"','git push origin register-clyth-v1-packages',
        'gh pr create --repo "$REPO" --base "$BASE" --head register-clyth-v1-packages --title "Register Clyth V1.0.0 official packages" --body "Review compatibility, notices, download checksums and locks."',
        "```","", "## Verify the merged index", "",
        'Use a fresh project-local directory for this end-user check. The absolute SDK paths ensure changing HOME does not affect tool discovery. These commands leave the real user configuration intact.',"", "```bash",
        'cd "$CHECKOUTS"', 'mkdir public-registry-check && cd public-registry-check', 'SDK_CLYTHP=$(command -v clythp)', 'SDK_CLYTHC=$(command -v clythc)', 'mkdir home',
        f'cp "$HANDOFF/repositories/{central_name}/clythp.config.example.json" home/.clythp.json',
        'env -u CLYTHP_REGISTRY HOME="$PWD/home" "$SDK_CLYTHP" search', 'env -u CLYTHP_REGISTRY HOME="$PWD/home" "$SDK_CLYTHP" lock web@0.1.0 -o web.lock',
        'env -u CLYTHP_REGISTRY HOME="$PWD/home" "$SDK_CLYTHP" sync web.lock --dest installed',
        '"$SDK_CLYTHC" build-module installed/current/h2wire@0.1.0 --name h2wire -o h2wire.cmod',
        '"$SDK_CLYTHC" build-module installed/current/web@0.1.0 --name web --module h2wire=h2wire.cmod -o web.cmod', "```",""))
    (root/"RELEASE-COMMANDS.md").write_text("\n".join(lines))
