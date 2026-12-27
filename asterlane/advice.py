"""Request one bounded recommendation from an explicitly selected local model."""

import argparse
import http.client
import json
import time
from pathlib import Path

from .operations import authorization, local_model

CATEGORIES = ("gpu", "cpu", "memory", "storage", "battery", "network", "disk")
REPLIES = {
    "OBSERVE": "Inspect recent trends before changing any workload.",
    "COMPARE": "Compare this reading with earlier samples and related resources.",
    "REVIEW": "Review active work and its dependencies before intervening.",
    "POWER": "Check the power source and charge trend.",
}


def request(port, category, key=None):
    if type(port) is not int or not 1 <= port <= 65535 or category not in CATEGORIES:
        raise ValueError("Invalid selection")
    inventory = local_model(port, key)
    if inventory["restricted"] or not inventory["names"]:
        raise ValueError("No accessible model")
    prompt = (
        "Choose a first diagnostic step for "
        + category
        + ". Reply with exactly one word. OBSERVE for trends, COMPARE for a baseline, "
        "REVIEW for running tasks, or POWER for charging."
    )
    body = json.dumps(
        {
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "max_tokens": 12,
            "temperature": 0,
        }
    )
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        client.request(
            "POST",
            "/v1/chat/completions",
            body,
            {"Content-Type": "application/json", **authorization(key)},
        )
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Local service declined the request")
        raw = response.read(16385)
        if len(raw) > 16384:
            raise ValueError("Oversize response")
        message = json.loads(raw)["choices"][0]["message"]
        code = message["content"]
        if message.get("tool_calls") or message.get("function_call") or not isinstance(code, str):
            raise ValueError("Unrecognized response")
        return REPLIES[code.strip()]
    finally:
        client.close()


def advise_event(port, directory, event, key=None):
    from .response import active

    if event["metric"] not in CATEGORIES or not active(directory, event):
        return None
    suggestion = request(port, event["metric"], key) if key else request(port, event["metric"])
    if active(directory, event):
        return {"seq": event["seq"], "category": event["metric"], "suggestion": suggestion}
    return None


def main():
    from .response import ERRORS, events

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("category", choices=CATEGORIES, nargs="?")
    parser.add_argument("--watch", type=Path, help="watch a private response channel")
    parser.add_argument("--model-key", type=Path)
    args = parser.parse_args()
    if bool(args.watch) == bool(args.category) or not 1 <= args.port <= 65535:
        parser.error("Choose one category or --watch DIRECTORY and a valid local port.")
    cursor = 0
    failures = (*ERRORS, IndexError, KeyError, RecursionError, http.client.HTTPException)
    try:
        if args.category:
            print("Unverified suggestion ·", request(args.port, args.category, args.model_key))
            return
        while True:
            for event in events(args.watch, cursor):
                cursor = event["seq"]
                try:
                    answer = advise_event(args.port, args.watch, event, args.model_key)
                except failures:
                    print("Suggestion unavailable.", flush=True)
                    continue
                if answer:
                    print(json.dumps(answer), flush=True)
            time.sleep(2)
    except KeyboardInterrupt:
        return
    except failures:
        parser.exit(1, "Local recommendation or incident channel unavailable. No action taken.\n")


if __name__ == "__main__":
    main()
