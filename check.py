"""DeepFakeShield liveness check. Run python check.py --help for usage."""
import argparse
import json
import os
import time
import uuid
from getpass import getpass
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

MODEL = "liveness"
BASE = "https://api.deepfakeshield.online/v1/"
TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("file", nargs="?", type=Path, help="Media to upload")
    group.add_argument("--job", help="Resume an existing job without uploading")
    args = parser.parse_args()
    if args.file:
        ext = args.file.suffix.lower()
        if not args.file.is_file() or ext not in TYPES:
            parser.error("Choose an existing file with extension " + ", ".join(TYPES))
        if not 0 < args.file.stat().st_size <= 20 * 1024**2:
            parser.error("File must be nonempty and at most 20 MiB")

    key = (os.getenv("DEEPFAKESHIELD_API_KEY") or getpass("API key (hidden): ")).strip()
    if not key or key == "YOUR_API_KEY":
        parser.error("Provide your own API key")
    opener = build_opener(NoRedirect())

    def call(route, data=None, **headers):
        headers["Authorization"] = "Bearer " + key
        with opener.open(Request(BASE + route, data, headers), timeout=120) as response:
            return json.load(response)

    job = args.job
    if args.file:
        boundary = uuid.uuid4().hex
        prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="media"; '
                  f'filename="sample{ext}"\r\nContent-Type: {TYPES[ext]}\r\n\r\n')
        body = prefix.encode() + args.file.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        request_id = str(uuid.uuid4())
        print("Request ID:", request_id, flush=True)
        job = call(MODEL + "/check", body, **{
            "Content-Type": "multipart/form-data; boundary=" + boundary,
            "Idempotency-Key": request_id,
        })["job_id"]

    print("Resume with: python check.py --job", job, flush=True)
    for attempt in range(60):
        time.sleep(min(2 + attempt, 5))
        result = call("jobs/" + quote(job, safe=""))
        if result["status"] in ("pending", "processing"):
            continue
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "completed" else 1
    raise SystemExit("Polling stopped. Resume with the job ID above.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except HTTPError as error:
        raise SystemExit(f"HTTP {error.code}: see README troubleshooting. Retry-After: "
                         + error.headers.get("Retry-After", "unspecified"))
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("File, network or response error. Check the job before resubmitting.")
