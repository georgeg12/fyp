#!/bin/bash
# Fetch 15 new European anchor pairs for scale-up experiment
# All anchor mesh measurements, 10 days
# Output: long-term-res/03-23/

cd "$(dirname "$0")/../.."
source .venv/bin/activate

# Pair 1: EE-BG (Tallinn -> Sofia) — Baltic to Southeast
# Anchor A: ee-tll-as51349 (probe 6722, ip 195.43.87.140, AS51349)
# Anchor B: bg-sof-as31287 (probe 6402, ip 85.187.20.236, AS31287)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6722 --probe-b 6402 \
    --ip-a 195.43.87.140 --ip-b 85.187.20.236 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd taso --name-rev sota

# Pair 2: RS-NO (Belgrade -> Bodo) — Balkans to Arctic Norway
# Anchor A: rs-beg-as13004 (probe 7090, ip 193.105.163.172, AS13004)
# Anchor B: no-bod-as29695 (probe 7591, ip 81.166.54.213, AS29695)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7090 --probe-b 7591 \
    --ip-a 193.105.163.172 --ip-b 81.166.54.213 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd bebo --name-rev bobe

# Pair 3: BA-DK (Sarajevo -> Kolding) — Balkans to Scandinavia
# Anchor A: ba-sjj-as8670 (probe 6366, ip 195.130.61.208, AS8670)
# Anchor B: dk-kol-as39642 (probe 6545, ip 212.10.11.213, AS39642)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6366 --probe-b 6545 \
    --ip-a 195.130.61.208 --ip-b 212.10.11.213 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd sako --name-rev kosa

# Pair 4: RO-NL (Timisoara -> Arnhem) — Southeast to West
# Anchor A: ro-tsr-as60149 (probe 6475, ip 93.113.126.132, AS60149)
# Anchor B: nl-arn-as1140 (probe 6567, ip 94.198.159.9, AS1140)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6475 --probe-b 6567 \
    --ip-a 93.113.126.132 --ip-b 94.198.159.9 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd tiar --name-rev arti

# Pair 5: PL-ES (Bialystok -> Barcelona) — East to Southwest
# Anchor A: pl-bia-as41931 (probe 7249, ip 77.46.127.110, AS41931)
# Anchor B: es-bcn-as13041 (probe 6352, ip 84.88.18.254, AS13041)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7249 --probe-b 6352 \
    --ip-a 77.46.127.110 --ip-b 84.88.18.254 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd biba --name-rev babi

# Pair 6: PT-EE (Barreiro -> Tallinn) — Southwest to Northeast (long-haul)
# Anchor A: pt-bar-as211772 (probe 7051, ip 5.182.48.97, AS211772)
# Anchor B: ee-tll-as8728 (probe 6749, ip 212.7.0.250, AS8728)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7051 --probe-b 6749 \
    --ip-a 5.182.48.97 --ip-b 212.7.0.250 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd bata --name-rev taba

# Pair 7: AT-NO (Salzburg -> Stjordal) — Central to Nordic
# Anchor A: at-szg-as30971 (probe 7013, ip 193.46.104.18, AS30971)
# Anchor B: no-stj-as49271 (probe 6864, ip 217.168.87.54, AS49271)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7013 --probe-b 6864 \
    --ip-a 193.46.104.18 --ip-b 217.168.87.54 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd sast --name-rev stsa

# Pair 8: BE-BG (Brussels -> Sofia) — West to Southeast
# Anchor A: be-bru-as204059 (probe 7005, ip 80.67.181.29, AS204059)
# Anchor B: bg-sof-as51430 (probe 7245, ip 79.142.70.56, AS51430)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7005 --probe-b 7245 \
    --ip-a 80.67.181.29 --ip-b 79.142.70.56 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd brso --name-rev sobr

# Pair 9: DE-RS (Wolfsburg -> Belgrade) — Central to Balkans
# Anchor A: de-wob-as9136 (probe 6787, ip 62.176.249.60, AS9136)
# Anchor B: rs-beg-as13004 (probe 7090, ip 193.105.163.172, AS13004)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6787 --probe-b 7090 \
    --ip-a 62.176.249.60 --ip-b 193.105.163.172 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd wobe --name-rev bewo

# Pair 10: DK-RO (Copenhagen -> Iasi) — Nordic to Southeast
# Anchor A: dk-cph-as59795 (probe 6426, ip 213.184.86.101, AS59795)
# Anchor B: ro-ias-as60149 (probe 6453, ip 86.107.73.26, AS60149)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6426 --probe-b 6453 \
    --ip-a 213.184.86.101 --ip-b 86.107.73.26 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd coia --name-rev iaco

# Pair 11: NL-PL (The Hague -> Katowice) — West to East
# Anchor A: nl-hag-as1103 (probe 6632, ip 195.169.128.156, AS1103)
# Anchor B: pl-ktw-as206186 (probe 6323, ip 188.241.28.37, AS206186)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6632 --probe-b 6323 \
    --ip-a 195.169.128.156 --ip-b 188.241.28.37 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd haka --name-rev kaha

# Pair 12: ES-BG (Barcelona -> Varna) — Southwest to Southeast
# Anchor A: es-bcn-as15699 (probe 7089, ip 94.24.115.154, AS15699)
# Anchor B: bg-var-as213093 (probe 7260, ip 185.184.62.4, AS213093)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7089 --probe-b 7260 \
    --ip-a 94.24.115.154 --ip-b 185.184.62.4 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd bava --name-rev vaba

# Pair 13: NO-PL (Forde -> Torun) — Norway to Poland
# Anchor A: no-fde-as35132 (probe 7171, ip 62.50.171.162, AS35132)
# Anchor B: pl-tor-as50599 (probe 7064, ip 91.236.55.69, AS50599)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7171 --probe-b 7064 \
    --ip-a 62.50.171.162 --ip-b 91.236.55.69 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd foto --name-rev tofo

# Pair 14: AT-EE (Klagenfurt -> Tallinn) — Central to Baltic
# Anchor A: at-klu-as1111 (probe 6827, ip 143.205.170.32, AS1111)
# Anchor B: ee-tll-as204671 (probe 6815, ip 95.47.236.146, AS204671)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6827 --probe-b 6815 \
    --ip-a 143.205.170.32 --ip-b 95.47.236.146 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd klta --name-rev takl

# Pair 15: DK-PT (Ballerup -> Lisbon) — Nordic to Iberian (long-haul)
# Anchor A: dk-bal-as62113 (probe 6340, ip 185.38.27.194, AS62113)
# Anchor B: pt-lis-as39384 (probe 6667, ip 185.118.112.5, AS39384)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6340 --probe-b 6667 \
    --ip-a 185.38.27.194 --ip-b 185.118.112.5 \
    --days 10 --output-dir long-term-res/03-23 \
    --name-fwd bali --name-rev liba
