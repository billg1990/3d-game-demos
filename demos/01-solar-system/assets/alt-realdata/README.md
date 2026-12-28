# Alternative real-data textures

Real NASA maps in the same format as the demo's agent-made textures. They are not committed: run
`tools/asset-pipeline/realdata/fetch_realdata.py` to download and convert them into this folder.
Sources, licences and swap-in steps are in `tools/asset-pipeline/realdata/README.md`.

`.gitignore` keeps the fetched files out of git, and the empty `.gdignore` stops Godot from importing this folder.
