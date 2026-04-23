import os
import requests
import time
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

RIPE_API_KEY = os.getenv('RIPE_API_KEY')
if not RIPE_API_KEY:
    raise ValueError("RIPE_API_KEY not found in .env file")

RIPE_BILL_TO = os.getenv('RIPE_BILL_TO')
if not RIPE_BILL_TO:
    raise ValueError("RIPE_BILL_TO not found in .env file")


def schedule_measurements(target_ip, probe_id, start_time, end_time, tag):
    base_definition = {
        "type": "traceroute",
        "af": 4,
        "resolve_on_probe": False,
        "response_timeout": 4000,
        "protocol": "UDP",
        "packets": 3,
        "size": 48,
        "first_hop": 1,
        "max_hops": 32,
        "paris": 16,
        "destination_option_size": 0,
        "hop_by_hop_option_size": 0,
        "dont_fragment": False,
        "skip_dns_check": True,
        "target": target_ip,
        "spread": 1,
        "tags": [tag],
        "interval": 60,
        "auto_topup": False,
        "auto_topup_prb_days_off": 7,
        "auto_topup_prb_similarity": 0.5
    }

    definitions = []
    MEASUREMENTS = 5
    for i in range(1, MEASUREMENTS + 1):
        definition = base_definition.copy()
        definition["description"] = f"{tag}{i}"
        definitions.append(definition)

    payload = {
        "definitions": definitions,
        "probes": [
            {
                "type": "probes",
                "value": probe_id,
                "requested": 1
            }
        ],
        "is_oneoff": False,
        "bill_to": RIPE_BILL_TO,
        "start_time": start_time,
        "stop_time": end_time
    }

    url = "https://atlas.ripe.net/api/v2/measurements/"
    headers = {
        "Authorization": f"Key {RIPE_API_KEY}",
        "Content-Type": "application/json"
    }

    response = requests.post(url, json=payload, headers=headers)

    # print(f"Status Code: {response.status_code}")
    # print(f"Response: {response.json()}")

    return response.json()


if __name__ == "__main__":
    probes = [("195.253.76.130", "7412", "2202dobb"), ("91.221.4.240", "7305", "2202bbdo")]  # NOTE: DO NOT MIX, SINGULAR PROBE DATA
    measurements = [
        {
            "target_ip": probes[1][0],
            "probe_id": probes[0][1],
            "tag": probes[0][2]
        },
        {
            "target_ip": probes[0][0],
            "probe_id": probes[1][1],
            "tag": probes[1][2]
        }
    ]

    HOURS = 1
    MINUTES = 5

    start_datetime = datetime(2026, 2, 22, 17, 53, 0)
    # start_datetime = datetime.now() + timedelta(minutes=5)

    log_filename = f"measurement_responses.txt"

    for hour_offset in range(HOURS):
        current_start = start_datetime + timedelta(hours=hour_offset)
        current_end = current_start + timedelta(minutes=MINUTES)

        # Format as ISO 8601 strings
        start_time_str = current_start.strftime("%Y-%m-%dT%H:%M:%SZ")
        end_time_str = current_end.strftime("%Y-%m-%dT%H:%M:%SZ")

        for measurement in measurements:
            print(f"\nScheduling {measurement['tag']} measurement...")
            try:
                result = schedule_measurements(
                    target_ip=measurement['target_ip'],
                    probe_id=measurement['probe_id'],
                    start_time=start_time_str,
                    end_time=end_time_str,
                    tag=measurement['tag']
                )

                with open(log_filename, 'a') as log_file:
                    log_file.write(
                        f"{json.dumps(result)}\n")

            except Exception as e:
                error_msg = f"Error scheduling {measurement['tag']}: {e}"
                print(error_msg)

                with open(log_filename, 'a') as log_file:
                    log_file.write(
                        f"ERROR - Measurement: {measurement['tag']}\n")
                    log_file.write(f"Start Time: {start_time_str}\n")
                    log_file.write(f"Error: {str(e)}\n")
                    log_file.write(f"{'-'*80}\n\n")

        time.sleep(0.5)

    print(f"\n{'='*60}")
    print(f"Responses logged to: {log_filename}")
    print(f"{'='*60}")
