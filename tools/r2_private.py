#!/usr/bin/env python3
"""Copy folders to / from the PRIVATE R2 bucket `wayfarers-private` (game files we must not publish: Scarlet's romfs ...).

Public access is off on this bucket: nothing in it has a URL. It is reached through R2's S3 API with credentials derived from
the session's CLOUDFLARE_API_TOKEN (access key = the token's id, secret = sha256 of the token), multipart for big files.

    python3 tools/r2_private.py up   <local folder> <prefix>     e.g. up /tmp/sv/romfs scarlet/romfs
    python3 tools/r2_private.py up   <local file> <key>          e.g. up /tmp/x.tar legends_za/x.tar
    python3 tools/r2_private.py down <prefix> <local folder>     e.g. down scarlet/romfs /tmp/sv/romfs
    python3 tools/r2_private.py get <key> <local file>           e.g. get legends_za/za_romfs_v2.0.2.tar /tmp/za.tar
    python3 tools/r2_private.py ls   [prefix]
Needs `pip install boto3`.
"""
import hashlib
import json
import os
import sys
import urllib.request

BUCKET = "wayfarers-private"


def client():
    import boto3
    from botocore.config import Config
    tok, acct = os.environ["CLOUDFLARE_API_TOKEN"], os.environ["CLOUDFLARE_ACCOUNT_ID"]
    tid = None
    for url in ("https://api.cloudflare.com/client/v4/user/tokens/verify",
                "https://api.cloudflare.com/client/v4/accounts/%s/tokens/verify" % acct):
        try:
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
            tid = json.load(urllib.request.urlopen(req))["result"]["id"]
            break
        except Exception:
            pass
    if not tid:
        sys.exit("couldn't read the API token's id")
    return boto3.client("s3", endpoint_url="https://%s.r2.cloudflarestorage.com" % acct, aws_access_key_id=tid,
                        aws_secret_access_key=hashlib.sha256(tok.encode()).hexdigest(), region_name="auto",
                        config=Config(retries={"max_attempts": 10, "mode": "adaptive"}))


def transfer():
    from boto3.s3.transfer import TransferConfig
    return TransferConfig(multipart_threshold=64 << 20, multipart_chunksize=128 << 20, max_concurrency=8)


def objects(s3, prefix):
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix):
        for o in page.get("Contents", []):
            yield o


def main():
    cmd = sys.argv[1]
    s3 = client()
    if cmd == "up":
        src, prefix = sys.argv[2], sys.argv[3].strip("/")
        if os.path.isfile(src):                  # one file: the prefix is its key (it used to upload nothing, silently)
            have = {o["Key"]: o["Size"] for o in objects(s3, prefix)}
            if have.get(prefix) != os.path.getsize(src):
                print("up", prefix, os.path.getsize(src) >> 20, "MB", flush=True)
                s3.upload_file(src, BUCKET, prefix, Config=transfer())
            print("done")
            return
        if not os.path.isdir(src):
            sys.exit("no such file or folder: " + src)
        have = {o["Key"]: o["Size"] for o in objects(s3, prefix + "/")}
        if not any(files for _, _, files in os.walk(src)):
            sys.exit("nothing to upload in " + src)
        for root, _, files in os.walk(src):
            for f in sorted(files):
                p = os.path.join(root, f)
                key = prefix + "/" + os.path.relpath(p, src).replace(os.sep, "/")
                if have.get(key) == os.path.getsize(p):
                    continue                                  # already there (resumable)
                print("up", key, os.path.getsize(p) >> 20, "MB", flush=True)
                s3.upload_file(p, BUCKET, key, Config=transfer())
    elif cmd == "down":
        prefix, dst = sys.argv[2].strip("/"), sys.argv[3]
        for o in objects(s3, prefix + "/"):
            p = os.path.join(dst, o["Key"][len(prefix) + 1:])
            if os.path.exists(p) and os.path.getsize(p) == o["Size"]:
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            print("down", o["Key"], o["Size"] >> 20, "MB", flush=True)
            s3.download_file(BUCKET, o["Key"], p, Config=transfer())
    elif cmd == "get":                                    # one object: get <key> <local file>
        os.makedirs(os.path.dirname(os.path.abspath(sys.argv[3])), exist_ok=True)
        s3.download_file(BUCKET, sys.argv[2], sys.argv[3], Config=transfer())
        print("got", sys.argv[2])
    elif cmd == "rm":                                     # rm <prefix/>: clear a stage folder before re-staging into it
        prefix = sys.argv[2].strip("/") + "/"
        if prefix.count("/") < 3 or not prefix.startswith(("pokemon/release/", "wayfarer/release/")):
            sys.exit("rm only clears a release stage folder (pokemon/release/<name>/ or wayfarer/release/<name>/)")
        keys = [o["Key"] for o in objects(s3, prefix)]
        for i in range(0, len(keys), 1000):
            s3.delete_objects(Bucket=BUCKET, Delete={"Objects": [{"Key": k} for k in keys[i:i + 1000]]})
        print("removed", len(keys), "objects under", prefix)
    elif cmd == "ls":
        tot = 0
        for o in objects(s3, sys.argv[2] if len(sys.argv) > 2 else ""):
            tot += o["Size"]
            print("%12d  %s" % (o["Size"], o["Key"]))
        print("total %.2f GB" % (tot / 2 ** 30))
    print("done")


if __name__ == "__main__":
    main()
