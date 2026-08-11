import os
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = os.getenv(
    "FLEETPULSE_URL",
    "http://3.145.132.13:8000"
)

URL = f"{BASE_URL}/vehicles"
TOTAL_REQUESTS = 10


def request_api():
    start = time.perf_counter()

    try:
        with urllib.request.urlopen(URL, timeout=10) as response:
            response.read()

            elapsed_ms = (
                time.perf_counter() - start
            ) * 1000

            return response.status, elapsed_ms

    except urllib.error.HTTPError as error:
        elapsed_ms = (
            time.perf_counter() - start
        ) * 1000

        return error.code, elapsed_ms


start_test = time.perf_counter()

results = []

with ThreadPoolExecutor(
    max_workers=TOTAL_REQUESTS
) as executor:

    futures = [
        executor.submit(request_api)
        for _ in range(TOTAL_REQUESTS)
    ]

    for future in as_completed(futures):
        results.append(future.result())


total_time = time.perf_counter() - start_test

successful = [
    latency
    for status, latency in results
    if status == 200
]

failed = [
    status
    for status, _ in results
    if status != 200
]

if successful:
    successful.sort()

    average = sum(successful) / len(successful)

    p95_index = max(
        0,
        int(len(successful) * 0.95) - 1
    )

    p95 = successful[p95_index]

    print("\nFleetPulse API Load Test")
    print("------------------------")
    print(f"Requests: {TOTAL_REQUESTS}")
    print(f"Successful: {len(successful)}")
    print(f"Failed: {len(failed)}")
    print(f"Average latency: {average:.2f} ms")
    print(f"P95 latency: {p95:.2f} ms")
    print(f"Total duration: {total_time:.2f} sec")
    print(
        f"Throughput: "
        f"{len(successful) / total_time:.2f} req/sec"
    )

else:
    print("No successful requests.")
    print(results)
