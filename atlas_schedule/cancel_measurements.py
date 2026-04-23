import requests
import json
from dotenv import load_dotenv
import os


load_dotenv()

RIPE_API_KEY = os.getenv('RIPE_API_KEY')
if not RIPE_API_KEY:
    raise ValueError("RIPE_API_KEY not found in .env file")

if __name__ == "__main__":
    with open("./measurement_responses.txt", "r") as f:
        lines = f.readlines()
    
    for i, line in enumerate(lines):
        data = json.loads(line.strip())
        measurement_ids = data["measurements"]

        for m_id in measurement_ids:
            url = f"https://atlas.ripe.net/api/v2/measurements/{m_id}"

            headers = {
                "Authorization": f"Key {RIPE_API_KEY}",
                "Content-Type": "application/json"
            }
            response = requests.delete(url, headers=headers)

            if response.status_code != 204:
                print(
                    f"Failed to delete measurement {m_id}: HTTP {response.status_code}, {response.text}")
