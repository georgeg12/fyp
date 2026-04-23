import requests
import json
import os

if __name__ == "__main__":
    OUTPUT1 = "../controlled-attempts/02-22/dobb.ndjson"
    OUTPUT2 = "../controlled-attempts/02-22/bbdo.ndjson"
    INPUT_FILES = [
        "./measurement_responses.txt",
    ]

    lines = []
    for INPUT_FILE in INPUT_FILES:
        with open(INPUT_FILE, "r") as f:
            lines += f.readlines()
    
    fwd_full, rev_full = 0, 0

    os.makedirs(os.path.dirname(OUTPUT1), exist_ok=True)
    os.makedirs(os.path.dirname(OUTPUT2), exist_ok=True)

    with open(OUTPUT1, "w") as f1, open(OUTPUT2, "w") as f2:
        for i, line in enumerate(lines):
            data = json.loads(line.strip())
            measurement_ids = data["measurements"]
            
            out_f = f2 if i & 1 else f1

            for m_id in measurement_ids:
                url = f"https://atlas.ripe.net/api/v2/measurements/{m_id}/results/"
                
                response = requests.get(url, params={'format': 'txt'})

                if response.status_code == 200:
                    result_data = response.text
                    sp = result_data.splitlines()
                    
                    if len(sp) != 10:
                        print(len(sp), m_id, "rev" if i & 1 else "fwd")
                    else:
                        if i & 1:
                            rev_full += 1
                        else:
                            fwd_full += 1
                    
                    if result_data:
                        out_f.write(result_data)
                        out_f.write("\n")
                else:
                    print(f"Failed to fetch measurement {m_id}: HTTP {response.status_code}")

    print(f"{fwd_full=}, {rev_full=}")
