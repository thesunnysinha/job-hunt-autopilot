"""Read and update the private Codex Control Panel from a local task."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from urllib.parse import quote, urlencode, urlsplit

from guardlib import check_application_write


class SiteError(Exception):
    def __init__(self, status):
        super().__init__(f"Site HTTP {status}")
        self.status = status


class Site:
    def __init__(self):
        url = urlsplit(os.environ.get("JOBHUNT_SITE_URL", ""))
        if (url.scheme != "https" or not url.hostname or url.username or url.password
                or url.query or url.fragment or url.path not in {"", "/"}):
            raise ValueError("Set JOBHUNT_SITE_URL to the private Site HTTPS origin.")
        self.origin = url.geturl().rstrip("/")
        runner = os.environ.get("JOBHUNT_RUNNER_KEY")
        site = os.environ.get("JOBHUNT_SITE_TOKEN")
        if not runner or not site:
            raise ValueError("Set JOBHUNT_RUNNER_KEY and JOBHUNT_SITE_TOKEN in the local environment.")
        self.headers = {
            "Authorization": "Bearer " + runner,
            "OAI-Sites-Authorization": "Bearer " + site,
        }

    def call(self, method, path, data=None, conditions=None):
        headers = {**self.headers, **(conditions or {})}
        options = [("url", self.origin + path), ("request", method)]
        if data is not None:
            headers["Content-Type"] = "application/json"
            options.append(("data-binary", json.dumps(data, ensure_ascii=True)))
        options.extend(("header", f"{key}: {value}") for key, value in headers.items())
        # Read config from stdin so credentials and record contents stay out of process arguments.
        config = "\n".join(f"{name} = {json.dumps(value)}" for name, value in options)
        executable = "curl.exe" if os.name == "nt" else "curl"
        try:
            result = subprocess.run(
                [executable, "-q", "--silent", "--show-error", "--proto", "=https",
                 "--max-time", "30", "--write-out", "\n%{http_code}", "--config", "-"],
                input=config, capture_output=True, text=True, encoding="utf-8", timeout=35,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("Could not run curl to reach the private Site.") from error
        if result.returncode:
            raise RuntimeError("Could not reach the private Site over HTTPS.")
        body, _, code = result.stdout.rpartition("\n")
        status = int(code)
        if status >= 300:
            raise SiteError(status)
        return json.loads(body)


def claim_submission(site, data):
    fields = ("company", "role", "url", "runId")
    if not isinstance(data, dict) or any(
        not isinstance(data.get(field), str) or not data[field].strip() for field in fields
    ):
        raise ValueError("A claim needs a company, role, HTTPS URL, and run ID.")
    url = urlsplit(data["url"])
    if url.scheme != "https" or not url.hostname or any((url.username, url.password)):
        raise ValueError("Use the public HTTPS listing URL for the claim.")
    identity = [" ".join(data[field].casefold().split()) for field in ("company", "role")]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    record = {field: data[field].strip() for field in fields}
    record["state"] = "submit_pending"
    return site.call("PUT", f"/api/records/claims/{key}", record, {"If-None-Match": "*"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("list", "get", "create", "update", "patch"):
        sub = commands.add_parser(command)
        sub.add_argument("collection")
        if command != "list":
            sub.add_argument("id")
        if command in ("update", "patch"):
            sub.add_argument("revision")
    commands.add_parser("claim", help="Reserve a job across runs before submitting.")
    args = parser.parse_args()
    collection = quote(getattr(args, "collection", ""), safe="")
    path = f"/api/records/{collection}"
    try:
        client = Site()
        if args.command == "claim":
            result = claim_submission(client, json.load(sys.stdin))
        elif args.command == "list":
            records = []
            next_id = None
            while True:
                suffix = "?" + urlencode({"after": next_id}) if next_id is not None else ""
                response = client.call("GET", path + suffix)
                records.extend(response["records"])
                next_id = response["next"]
                if next_id is None:
                    break
            result = {"records": records}
        else:
            path += "/" + quote(args.id, safe="")
            if args.command == "get":
                result = client.call("GET", path)
            else:
                data = json.load(sys.stdin)
                refused = check_application_write(data) if args.collection == "applications" else None
                if refused:
                    raise ValueError(refused)
                if args.command == "create":
                    result = client.call("PUT", path, data, {"If-None-Match": "*"})
                else:
                    method = "PATCH" if args.command == "patch" else "PUT"
                    result = client.call(method, path, data, {"If-Match": args.revision})
    except SiteError as error:
        print(str(error), file=sys.stderr)
        return {403: 3, 404: 4, 409: 9}.get(error.status, 1)
    except (ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
