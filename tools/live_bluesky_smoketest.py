"""Live ingestion and quality-filter smoke test via public Bluesky AppView; no clinical classification."""
import hashlib
import json
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.quality_filter import filter_posts
from src.schema import Policy


def main():
    now = datetime.now(timezone.utc)
    salt = secrets.token_bytes(32)  # Ephemeral; never exported.
    posts, failures, seen = [], [], set()

    # Public news/civic feeds on Bluesky (no auth required)
    actors = ("npr.org", "apnews.com", "al.com")
    for actor in actors:
        params = urllib.parse.urlencode({"actor": actor, "limit": 40})
        url = f"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?{params}"
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "ISSRQualitySmokeTest/0.1", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                feed = json.load(response).get("feed", [])
            for item in feed:
                post = item.get("post", {})
                record = post.get("record", {})
                uri = post.get("uri")
                author = post.get("author", {}).get("did")
                text = record.get("text", "")
                created_raw = record.get("createdAt")
                if not uri or uri in seen or not author or not text.strip() or not created_raw:
                    continue
                timestamp = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
                if not (now - timedelta(hours=72) <= timestamp <= now):
                    continue
                seen.add(uri)
                posts.append(SimpleNamespace(
                    event_id=uri,
                    author_hash=hashlib.sha256(salt + author.encode()).hexdigest(),
                    timestamp=timestamp,
                    text=text,
                ))
        except urllib.error.HTTPError as error:
            failures.append(f"{actor}: HTTP {error.code} — {error.reason}")
        except urllib.error.URLError as error:
            failures.append(f"{actor}: connection error — {error.reason}")
        except (ValueError, KeyError) as error:
            failures.append(f"{actor}: invalid response — {error}")

    result = filter_posts(posts, Policy())
    print(json.dumps({
        "scope": "LIVE_INGESTION_AND_QUALITY_ONLY",
        "received_unique_posts_in_72h": len(posts),
        "duplicates_removed": len(result.duplicate_ids),
        "burst_contributions_capped": len(result.capped_ids),
        "retained_posts": len(result.retained),
        "feed_failures": failures,
        "county_assignment": "NOT_PERFORMED",
        "risk_classification": "NOT_PERFORMED",
    }, indent=2))
    return 2 if failures and not posts else 0


if __name__ == "__main__":
    raise SystemExit(main())