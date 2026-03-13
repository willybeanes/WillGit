#!/usr/bin/env python3
"""
Check for pending DM requests on Bluesky via the AT Protocol API.

Usage:
    python check_dm_requests.py

Environment variables (or you'll be prompted):
    BSKY_HANDLE   - Your Bluesky handle (e.g. yourname.bsky.social)
    BSKY_APP_PASSWORD - An App Password with chat/DM permissions
                        (Create one at: https://bsky.app/settings/app-passwords)

IMPORTANT: When creating your App Password, make sure to enable
"Allow access to your direct messages" — otherwise you'll get a
"Bad token scope" error.
"""

import json
import os
import sys
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime, timezone


BSKY_PUBLIC_API = "https://bsky.social"
BSKY_CHAT_PROXY_DID = "did:web:api.bsky.chat#bsky_chat"


def create_session(handle: str, app_password: str) -> dict:
    """Authenticate and create a session."""
    url = f"{BSKY_PUBLIC_API}/xrpc/com.atproto.server.createSession"
    payload = json.dumps({"identifier": handle, "password": app_password}).encode()

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"Authentication failed ({e.code}): {body}", file=sys.stderr)
        sys.exit(1)


def list_convos(access_token: str, pds_url: str, status: str = "request") -> dict:
    """
    List conversations filtered by status.

    Args:
        status: "request" for pending DM requests, "accepted" for accepted convos.
    """
    params = urllib.parse.urlencode({"status": status, "limit": 100})
    url = f"{pds_url}/xrpc/chat.bsky.convo.listConvos?{params}"

    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "atproto-proxy": BSKY_CHAT_PROXY_DID,
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"Failed to list convos ({e.code}): {body}", file=sys.stderr)
        sys.exit(1)


def format_time(iso_str: str) -> str:
    """Format an ISO timestamp to a readable string."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (ValueError, AttributeError):
        return iso_str or "unknown"


def display_convos(convos: list, label: str):
    """Display a list of conversations."""
    if not convos:
        print(f"\nNo {label} conversations found.")
        return

    print(f"\n{'=' * 60}")
    print(f" {label}: {len(convos)} conversation(s)")
    print(f"{'=' * 60}")

    for i, convo in enumerate(convos, 1):
        members = convo.get("members", [])
        member_names = []
        for m in members:
            display = m.get("displayName") or m.get("handle", "unknown")
            handle = m.get("handle", "")
            if display != handle:
                member_names.append(f"{display} (@{handle})")
            else:
                member_names.append(f"@{handle}")

        unread = convo.get("unreadCount", 0)
        muted = convo.get("muted", False)
        status = convo.get("status", "unknown")

        print(f"\n  [{i}] Conversation with: {', '.join(member_names)}")
        print(f"      Status: {status} | Unread: {unread} | Muted: {muted}")

        last_msg = convo.get("lastMessage")
        if last_msg and last_msg.get("$type") != "chat.bsky.convo.defs#deletedMessageView":
            sender = last_msg.get("sender", {})
            sender_did = sender.get("did", "unknown")
            # Match sender DID to member names
            sender_name = sender_did
            for m in members:
                if m.get("did") == sender_did:
                    sender_name = m.get("displayName") or m.get("handle", sender_did)
                    break

            text = last_msg.get("text", "(no text)")
            sent_at = format_time(last_msg.get("sentAt", ""))
            # Truncate long messages
            if len(text) > 200:
                text = text[:200] + "..."
            print(f"      Last message from {sender_name} ({sent_at}):")
            print(f"        \"{text}\"")

    print()


def main():
    print("Bluesky DM Request Checker")
    print("-" * 40)

    handle = os.environ.get("BSKY_HANDLE")
    app_password = os.environ.get("BSKY_APP_PASSWORD")

    if not handle:
        handle = input("Enter your Bluesky handle (e.g. yourname.bsky.social): ").strip()
    if not app_password:
        app_password = input("Enter your App Password (with DM access enabled): ").strip()

    if not handle or not app_password:
        print("Error: Both handle and app password are required.", file=sys.stderr)
        sys.exit(1)

    print(f"\nAuthenticating as {handle}...")
    session = create_session(handle, app_password)
    access_token = session["accessJwt"]
    pds_url = session.get("didDoc", {}).get("service", [{}])[0].get("serviceEndpoint", BSKY_PUBLIC_API)

    print(f"Authenticated successfully. PDS: {pds_url}")

    # Fetch pending DM requests
    print("\nFetching pending DM requests...")
    request_data = list_convos(access_token, pds_url, status="request")
    request_convos = request_data.get("convos", [])

    display_convos(request_convos, "Pending DM Requests")

    # Also fetch accepted convos for comparison
    print("Fetching accepted conversations...")
    accepted_data = list_convos(access_token, pds_url, status="accepted")
    accepted_convos = accepted_data.get("convos", [])

    display_convos(accepted_convos, "Accepted Conversations")

    # Summary
    print("=" * 60)
    print(f" Summary: {len(request_convos)} pending request(s), "
          f"{len(accepted_convos)} accepted conversation(s)")
    print("=" * 60)

    if request_convos:
        print("\nYou DO have pending DM requests that may not be showing in your app.")
        print("You can accept them via the API using chat.bsky.convo.acceptConvo")
        print("or try updating your Bluesky app to the latest version (v1.99+).")
    else:
        print("\nNo pending DM requests found via the API.")


if __name__ == "__main__":
    main()
