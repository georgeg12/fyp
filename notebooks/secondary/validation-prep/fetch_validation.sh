#!/bin/bash
# Fetch 5 new passive anchor pairs for validation dataset
# All anchor mesh measurements, 10 days ending 2026-03-10
# Output: long-term-res/03-09-val/

cd "$(dirname "$0")/../.."

# Pair 1: PT-NO (Lisbon → Oslo) — Iberian to Scandinavian
# Anchor A: pt-lis-as62416 (probe 6328, ip 185.32.189.249, AS62416)
# Anchor B: no-osl-as207788 (probe 6868, ip 195.43.159.22, AS207788)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6328 --probe-b 6868 \
    --ip-a 185.32.189.249 --ip-b 195.43.159.22 \
    --days 10 --output-dir long-term-res/03-09-val \
    --name-fwd lios --name-rev oslo

# Pair 2: FI-PL (Helsinki → Warsaw) — Nordic east to central-east
# Anchor A: fi-hel-as203296 (probe 6330, ip 185.139.168.19, AS203296)
# Anchor B: pl-waw-as20555 (probe 7318, ip 213.135.49.134, AS20555)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6330 --probe-b 7318 \
    --ip-a 185.139.168.19 --ip-b 213.135.49.134 \
    --days 10 --output-dir long-term-res/03-09-val \
    --name-fwd hewa --name-rev wahe

# Pair 3: CH-RO (Zurich → Bucharest) — Alpine to southeast
# Anchor A: ch-zrh-as559 (probe 6317, ip 130.59.80.2, AS559 / SWITCH)
# Anchor B: ro-buh-as197357 (probe 6603, ip 91.220.63.87, AS197357)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6317 --probe-b 6603 \
    --ip-a 130.59.80.2 --ip-b 91.220.63.87 \
    --days 10 --output-dir long-term-res/03-09-val \
    --name-fwd zubu --name-rev buzu

# Pair 4: HU-LT (Budapest → Vilnius) — Central to Baltic
# Anchor A: hu-bud-as12303 (probe 7443, ip 5.28.0.17, AS12303)
# Anchor B: lt-vil-as15419 (probe 7170, ip 86.38.3.141, AS15419)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7443 --probe-b 7170 \
    --ip-a 5.28.0.17 --ip-b 86.38.3.141 \
    --days 10 --output-dir long-term-res/03-09-val \
    --name-fwd buvi --name-rev vibu

# Pair 5: PL-NO (Krakow → Bergen) — Central-east to Nordic west
# Anchor A: pl-krk-as204841 (probe 7431, ip 45.12.252.66, AS204841)
# Anchor B: no-bgo-as60163 (probe 7603, ip 185.54.28.231, AS60163)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7431 --probe-b 7603 \
    --ip-a 45.12.252.66 --ip-b 185.54.28.231 \
    --days 10 --output-dir long-term-res/03-09-val \
    --name-fwd krbe --name-rev bekr
