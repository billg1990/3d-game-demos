# shellcheck shell=bash
# shellcheck disable=SC2034  # the variables are used by the scripts that source this file
# Settings of the Mac builds, sourced by build.sh and the tests. This is the only place that knows the
# repository, the branch and the address; install.sh, catalog.txt and README.md get them from here.

REPO_SLUG="billg1990/3d-game-demos"
BUILDS_REF="main"            # the branch whose builds/mac/ folder the Mac downloads from
BUILDS_DIR="builds/mac"      # folder inside the repository
INSTALL_DIR_NAME="3D Game Demos"   # folder in the owner's home folder

# A file up to WHOLE_MAX_BYTES is stored whole, a larger one in parts of at most PART_BYTES
# (GitHub refuses files over 100 MB). The tests lower both through the environment.
WHOLE_MAX_BYTES="${WHOLE_MAX_BYTES:-95000000}"
PART_BYTES="${PART_BYTES:-45000000}"

BUILDS_BASE_URL="https://raw.githubusercontent.com/$REPO_SLUG/$BUILDS_REF/$BUILDS_DIR"
