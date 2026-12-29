#!/bin/bash
# Start a release: check that everything is ready, then push the version tag.
#
#     ./packaging/release.sh
#
# GitHub Actions builds the packages for the tag and makes a draft release. Nobody sees
# the draft, or is offered the update, until you publish it. See DEVELOPMENT.md.
set -euo pipefail
cd "$(dirname "$0")/.."

fail() {
    echo "Error: $1" >&2
    exit 1
}

echo "==> Checking the repository"
[[ -z "$(git status --porcelain)" ]] || fail "Commit or stash all changes first."
[[ "$(git rev-parse --abbrev-ref HEAD)" == master ]] || fail "Releases are made from master."
git fetch --quiet --tags origin
[[ "$(git rev-parse HEAD)" == "$(git rev-parse origin/master)" ]] ||
    fail "HEAD differs from origin/master. Push or pull first."
[[ -f LICENSE ]] || fail "Choose a license and add LICENSE first (doc/tickets/0008)."

version=$(uv run python -c 'import kvmferry; print(kvmferry.__version__)')
tag="v${version}"
if git rev-parse --quiet --verify "refs/tags/${tag}" >/dev/null; then
    fail "${tag} exists already. Raise __version__ in src/kvmferry/__init__.py."
fi
notes=$(uv run python packaging/release_notes.py "${tag}")

echo "==> Running the checks"
uv run ruff check
uv run ruff format --check
uv run pytest -q

printf '\n==> Notes for %s\n\n%s\n\n' "${tag}" "${notes}"
read -r -p "Push the tag ${tag} for $(git rev-parse --short HEAD)? [y/N] " answer
[[ "${answer}" == [yY] ]] || fail "Stopped. Nothing was changed."
git tag "${tag}"
git push origin "refs/tags/${tag}"

cat <<END

GitHub builds the packages now (about 15 minutes):
  https://github.com/hayamiz/kvmferry/actions
Then check the draft and publish it:
  https://github.com/hayamiz/kvmferry/releases
END
