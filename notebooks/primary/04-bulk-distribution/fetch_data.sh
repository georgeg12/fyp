#!/bin/bash
# Reproduce all 02-23 data fetches
# All anchor mesh measurements, 10 days (2026-02-14 to 2026-02-24)

cd "$(dirname "$0")/../.."

# Pair 1: FR-GB (Aubervilliers → London)
# Anchor A: fr-avs-as24776 (probe 7042, ip 217.25.179.62)
# Anchor B: uk-lon-as12008 (probe 6945, ip 156.154.80.254)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7042 --probe-b 6945 \
    --ip-a 217.25.179.62 --ip-b 156.154.80.254 \
    --msm-fwd 29786033 --msm-rev 33008005 \
    --days 10 --output-dir long-term-res/02-23 \
    --name-fwd aulo --name-rev loau

# Pair 2: DK-BE (Copenhagen → Antwerp)
# Anchor A: dk-blp-as39839 (probe 7419, ip 193.163.102.206)
# Anchor B: be-anr-as2611 (probe 7101, ip 143.129.80.132)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 7419 --probe-b 7101 \
    --ip-a 193.163.102.206 --ip-b 143.129.80.132 \
    --msm-fwd 41386077 --msm-rev 82183513 \
    --days 10 --output-dir long-term-res/02-23 \
    --name-fwd coan --name-rev anco

# Pair 3: IT-DK (Arezzo → Copenhagen)
# Anchor A: it-are-as31034 (probe 6509, ip 31.14.143.132)
# Anchor B: dk-blp-as39839 (probe 7419, ip 193.163.102.206)
python atlas_schedule/fetch_anchor_mesh.py \
    --probe-a 6509 --probe-b 7419 \
    --ip-a 31.14.143.132 --ip-b 193.163.102.206 \
    --msm-fwd 82183513 --msm-rev 19850039 \
    --days 10 --output-dir long-term-res/02-23 \
    --name-fwd arco --name-rev coar
