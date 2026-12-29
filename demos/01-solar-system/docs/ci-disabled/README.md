# Disabled CI (kept for reference)

The repository owner asked for **no GitHub Actions** on this repo, so the workflow that exported
demo 01 on Linux and launch-tested it on a hosted Apple Silicon runner was moved here and no longer
runs. It is kept because it documents a working way to verify a Mac build without owning a Mac.

To use it again, move the `.disabled` file back to `.github/workflows/` (dropping the suffix) and
`scripts/` back to `.github/scripts/`. Other documents in this demo may still refer to those
original paths.
