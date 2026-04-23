#!/bin/bash
# Fetch 3 additional passive anchor pairs for active_vs_passive comparison
# All anchor mesh measurements, 10 days ending 2026-03-10
# Output: long-term-res/03-09/

cd "$(dirname "$0")/../.."

# Pair 1: ES-SE (Madrid → Stockholm) — southwest to northeast
# Anchor A: es-mad-as15954 (probe 6604, ip 31.47.76.181, AS15954)
# Anchor B: se-sto-as12552 (probe 7189, ip 83.145.23.2, AS12552)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6604 --probe-b 7189 \
    --ip-a 31.47.76.181 --ip-b 83.145.23.2 \
    --days 10 --output-dir long-term-res/03-09 \
    --name-fwd mast --name-rev stma

# Pair 2: AT-IE (Vienna → Cork) — central to west Atlantic
# Anchor A: at-vie-as1853 (probe 6334, ip 193.170.114.242, AS1853 / ACOnet)
# Anchor B: ie-ork-as42953 (probe 7210, ip 185.6.39.132, AS42953)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6334 --probe-b 7210 \
    --ip-a 193.170.114.242 --ip-b 185.6.39.132 \
    --days 10 --output-dir long-term-res/03-09 \
    --name-fwd vico --name-rev covi

# Pair 3: GR-CZ (Athens → Prague) — southeast to central
# Anchor A: gr-ath-as199399 (probe 6841, ip 195.130.66.103, AS199399)
# Anchor B: cz-prg-as202297 (probe 6547, ip 109.248.43.37, AS202297)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6841 --probe-b 6547 \
    --ip-a 195.130.66.103 --ip-b 109.248.43.37 \
    --days 10 --output-dir long-term-res/03-09 \
    --name-fwd atpr --name-rev prat
