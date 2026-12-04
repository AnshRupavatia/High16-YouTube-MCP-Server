"""YouTube adapter contract tests using only mocked transport."""

import json

import httpx
import pytest

from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.provider import AuthorizedSession, YouTubeDataProvider
from youtube_mcp.quota import QuotaCost, QuotaLedger
from youtube_mcp.schemas import (
    Account,
    PlaylistConstraints,
    QuotaEstimate,
    ToolError,
    YouTubeProvider,
)
from youtube_mcp.storage import ApiCache, Storage

CHANNEL_ID = "UC" + "a" * 22
VIDEO_ID = "00000000001"
DATE = "2026-01-02T00:00:00Z"


CATEGORIES = {"items": [{"id": "27", "snippet": {"title": "Education"}}]}


def video_record(video_id=VIDEO_ID):
    return {
        "id": video_id,
        "snippet": {
            "title": "Synthetic video", "channelId": CHANNEL_ID, "defaultAudioLanguage": "en-US",
            "categoryId": "27", "publishedAt": DATE,
        },
        "contentDetails": {"duration": "PT1H2M3S"},
        "status": {"privacyStatus": "public"},
    }


@pytest.fixture
def adapter(tmp_path):
    providers = []

    def build(
        handler, *, identity=Account("fixture", CHANNEL_ID, False), token="synthetic-token", wait=None,
        daily=QuotaCost(10000, 100, 10000), clock=None,
    ):
        requests = []
        waits = []

        def dispatch(request):
            requests.append(request)
            assert request.url.scheme == "https"
            assert request.url.host == "www.googleapis.com"
            assert request.headers["Authorization"] == "Bearer synthetic-token"
            return handler(request)

        storage = Storage(tmp_path / f"state-{len(providers)}.sqlite")
        provider = YouTubeDataProvider(
            lambda: AuthorizedSession(identity, token),
            quota=QuotaLedger(storage, daily=daily, course_reserve=0),
            cache=ApiCache(storage, **({"clock": clock} if clock else {})),
            transport=httpx.MockTransport(dispatch),
            wait=wait or waits.append,
        )
        providers.append(provider)
        return provider, requests, waits

    yield build
    for provider in providers:
        provider.close()


def test_search_handle_uploads_and_category_lookup(adapter):
    channel = {
        "id": CHANNEL_ID, "snippet": {"title": "Synthetic", "customUrl": "@synthetic"},
        "brandingSettings": {"channel": {"keywords": 'python "data science"'}},
        "contentDetails": {"relatedPlaylists": {"uploads": "UUfixture"}},
    }

    def handler(request):
        params = request.url.params
        match request.url.path.rsplit("/", 1)[-1]:
            case "search":
                kind = params["type"]
                assert params["maxResults"] == "3"
                record = {"id": {f"{kind}Id": VIDEO_ID if kind == "video" else CHANNEL_ID}}
                return httpx.Response(200, json={"items": [record, record], "nextPageToken": "unused"})
            case "channels":
                assert params["forHandle"] == "@synthetic"
                return httpx.Response(200, json={"items": [channel]})
            case "playlistItems":
                assert params["playlistId"] == "UUfixture"
                return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": VIDEO_ID}}]})
            case "videos":
                assert params["id"] == VIDEO_ID
                return httpx.Response(200, json={"items": [video_record()]})
            case "videoCategories":
                assert params["regionCode"] == "US"
                return httpx.Response(200, json={"items": [{"id": "27", "snippet": {"title": "Education"}}]})
        pytest.fail("Unexpected endpoint")

    adapter_instance, requests, _ = adapter(handler)
    provider: YouTubeProvider = adapter_instance
    assert provider.account().id == "fixture"
    assert not requests
    assert provider.search_videos("data science", 3) == [VIDEO_ID]
    assert provider.search_channels("data science", 3) == [CHANNEL_ID]
    result = provider.channel("@synthetic")
    assert result.handle == "@synthetic"
    assert result.keywords == ("python", "data science")
    upload, = provider.uploads(result, 5)
    assert (upload.duration_seconds, upload.language, upload.tags) == (3723, "en-US", ())
    assert provider.category_names("us") == {"27": "Education"}
    assert len(requests) == 6


def test_videos_batch_and_skip_missing_ids_in_request_order(adapter):
    ids = [f"{number:011d}" for number in range(1, 54)]
    missing = ids[0]

    def handler(request):
        batch = request.url.params["id"].split(",")
        items = [video_record(video_id) for video_id in reversed(batch) if video_id != missing]
        items[0]["status"].update(privacyStatus="private", uploadStatus="failed")
        items[0]["snippet"].update(liveBroadcastContent="upcoming", defaultAudioLanguage="unknown")
        return httpx.Response(200, json={"items": items})

    provider, requests, _ = adapter(handler)
    assert provider.videos([]) == []
    videos = provider.videos([*ids, ids[-1]])
    assert [video.id for video in videos] == ids[1:]
    assert [len(req.url.params["id"].split(",")) for req in requests] == [50, 3]
    assert videos[-1].private and not videos[-1].available and videos[-1].live
    assert videos[-1].language is None


def test_library_bounds_and_date_provenance(adapter):
    def handler(request):
        params = request.url.params
        match request.url.path.rsplit("/", 1)[-1]:
            case "videos" if "myRating" in params:
                assert params["myRating"] == "like"
                suffix = "2" if "pageToken" in params else "1"
                return httpx.Response(200, json={
                    "items": [video_record("0000000000" + suffix)], "nextPageToken": "page" + suffix,
                })
            case "subscriptions":
                assert params["mine"] == "true"
                return httpx.Response(200, json={"items": [{"snippet": {
                    "resourceId": {"channelId": CHANNEL_ID}, "title": "Synthetic", "publishedAt": DATE,
                }}]})
            case "playlists":
                assert params["mine"] == "true"
                assert params["maxResults"] == "5"
                return httpx.Response(200, json={"items": [{"id": "PLfixture"}]})
            case "playlistItems":
                assert params["playlistId"] == "PLfixture"
                return httpx.Response(200, json={"items": [{
                    "contentDetails": {"videoId": VIDEO_ID}, "snippet": {"publishedAt": DATE},
                }]})
            case "videos":
                return httpx.Response(200, json={"items": [video_record()]})
        pytest.fail("Unexpected endpoint")

    provider, requests, _ = adapter(handler)
    library = provider.library()
    assert len(library.likes) == 2
    assert all(entry.added_at is None for entry in library.likes)
    assert library.likes[0].video.published_at == DATE
    assert library.subscriptions[0].subscribed_at == DATE
    assert library.playlist_items[0].added_at == DATE
    assert library.truncated
    assert len(requests) == 6
    assert provider.quota.status()["used"]["general_units"] == 6
    assert provider.library() == library
    assert len(requests) == 6


@pytest.mark.parametrize(
    ("status", "reason", "expected"),
    [
        (403, "quotaExceeded", "QUOTA_EXCEEDED"),
        (403, "userRateLimitExceeded", "RATE_LIMITED"),
        (429, "", "RATE_LIMITED"),
        (401, "", "REAUTH_REQUIRED"),
        (401, "youtubeSignupRequired", "NO_YOUTUBE_CHANNEL"),
        (404, "videoNotFound", "VIDEO_UNAVAILABLE"),
    ],
)
def test_api_errors_are_mapped_without_retry_or_response_text(adapter, status, reason, expected):
    provider, requests, waits = adapter(lambda _: httpx.Response(status, json={
        "error": {"message": "synthetic-token", "errors": [{"reason": reason}]},
    }))
    with pytest.raises(ToolError) as exc:
        provider.videos([VIDEO_ID])
    assert exc.value.code == expected
    assert "synthetic-token" not in str(exc.value.as_dict())
    assert len(requests) == 1
    assert waits == []
    assert provider.quota.status()["used"]["general_units"] == 1


@pytest.mark.parametrize("success", [True, False])
def test_read_transport_retries_are_bounded(adapter, success):
    def handler(request):
        if len(requests) == 1 or not success:
            raise httpx.ReadTimeout("synthetic-token", request=request)
        return httpx.Response(200, json={"items": [video_record()]})

    provider, requests, waits = adapter(handler)
    if success:
        assert provider.videos([VIDEO_ID])[0].id == VIDEO_ID
    else:
        with pytest.raises(ToolError) as exc:
            provider.videos([VIDEO_ID])
        assert exc.value.code == "UPSTREAM_TIMEOUT"
        assert "synthetic-token" not in str(exc.value)
    assert len(requests) == 2
    assert waits == [0.25]
    assert provider.quota.status()["used"]["general_units"] == 2


def test_playlist_request_bodies(adapter):
    provider, requests, _ = adapter(
        lambda _: httpx.Response(200, json={"id": "PLfixture"}),
        identity=Account("fixture", CHANNEL_ID, True),
    )
    assert provider.create_playlist("Synthetic", "private") == "PLfixture"
    provider.insert_item("PLfixture", VIDEO_ID)
    assert [req.method for req in requests] == ["POST", "POST"]
    assert [req.url.params["part"] for req in requests] == ["id,snippet,status", "id,snippet"]
    assert [json.loads(req.content) for req in requests] == [
        {"snippet": {"title": "Synthetic"}, "status": {"privacyStatus": "private"}},
        {"snippet": {"playlistId": "PLfixture", "resourceId": {"kind": "youtube#video", "videoId": VIDEO_ID}}},
    ]


@pytest.mark.parametrize(
    ("status", "payload", "code"),
    [
        (503, {}, "NETWORK_ERROR"),
        (200, {}, "NETWORK_ERROR"),
        (403, {"error": {"errors": [{"reason": "videoNotAllowed"}]}}, "ITEM_FORBIDDEN"),
    ],
)
def test_write_failures_are_never_retried(adapter, status, payload, code):
    provider, requests, waits = adapter(
        lambda _: httpx.Response(status, json=payload), identity=Account("fixture", CHANNEL_ID, True),
    )
    with pytest.raises(ToolError) as exc:
        provider.insert_item("PLfixture", VIDEO_ID)
    assert exc.value.code == code
    assert len(requests) == 1
    assert waits == []


@pytest.mark.parametrize(
    ("account", "token", "code"),
    [
        (Account("fixture", CHANNEL_ID, False), "synthetic-token", "REAUTH_REQUIRED"),
        (Account("fixture", None, True), "synthetic-token", "NO_YOUTUBE_CHANNEL"),
        (Account("fixture", CHANNEL_ID, True), "", "REAUTH_REQUIRED"),
    ],
)
def test_writes_require_local_channel_and_authorization(adapter, account, token, code):
    provider, requests, _ = adapter(lambda _: pytest.fail("Unexpected call"), identity=account, token=token)
    with pytest.raises(ToolError) as exc:
        provider.create_playlist("Synthetic", "private")
    assert exc.value.code == code
    assert requests == []


def test_invalid_inputs_never_reach_transport(adapter):
    provider, requests, _ = adapter(lambda _: pytest.fail("Unexpected call"))
    for operation in (
        lambda: provider.videos(["bad-video-id-here"]),
        lambda: provider.search_videos("topic", 51),
        lambda: provider.channel("http://invalid"),
        lambda: provider.insert_item("invalid/playlist", VIDEO_ID),
    ):
        with pytest.raises(ToolError):
            operation()
    assert requests == []


def test_read_retries_temporary_http_failure(adapter):
    responses = iter([httpx.Response(503), httpx.Response(200, json={"items": []})])
    provider, requests, waits = adapter(lambda _: next(responses))
    assert provider.videos([VIDEO_ID]) == []
    assert len(requests) == 2
    assert waits == [0.25]


def test_malformed_video_response_returns_structured_error(adapter):
    provider, requests, waits = adapter(lambda _: httpx.Response(200, json={"items": [{"id": VIDEO_ID}]}))
    with pytest.raises(ToolError) as exc:
        provider.videos([VIDEO_ID])
    assert exc.value.code == "UPSTREAM_ERROR"
    assert len(requests) == 1
    assert waits == []


def test_cache_hits_and_expiry_are_account_and_channel_scoped(adapter):
    now = 10
    provider, requests, _ = adapter(
        lambda _: httpx.Response(200, json={"items": [video_record()]}), clock=lambda: now,
    )
    first = provider.videos([VIDEO_ID])
    assert provider.videos([VIDEO_ID]) == first
    assert len(requests) == 1
    assert provider.quota.status()["used"]["general_units"] == 1
    for identity in (Account("another", CHANNEL_ID, False), Account("fixture", "UC" + "b" * 22, False)):
        provider.get_session = lambda: AuthorizedSession(identity, "synthetic-token")
        assert provider.videos([VIDEO_ID]) == first
    assert len(requests) == 3
    provider.get_session = lambda: AuthorizedSession(Account("fixture", CHANNEL_ID, False), "synthetic-token")
    assert provider.videos([VIDEO_ID]) == first
    assert len(requests) == 3
    now += 86400
    assert provider.videos([VIDEO_ID]) == first
    assert len(requests) == 4


def test_library_preflight_rejects_entire_cold_operation(adapter):
    provider, requests, _ = adapter(
        lambda _: pytest.fail("Unexpected API call"), daily=QuotaCost(10000, 100, 49),
    )
    with pytest.raises(ToolError) as exc:
        provider.library()
    assert exc.value.code == "QUOTA_BUDGET_EXCEEDED"
    assert requests == []


def test_playlist_proposal_preflight_includes_retries_and_inserts(adapter):
    provider, requests, _ = adapter(
        lambda _: pytest.fail("Unexpected API call"), daily=QuotaCost(301, 2, 102),
    )
    service = PlaylistService(provider, provider.quota, ProposalStore(provider.quota.storage.path))
    with pytest.raises(ToolError) as exc:
        service.propose(PlaylistConstraints(topic="synthetic", max_seconds=4000, count=1))
    assert exc.value.code == "QUOTA_BUDGET_EXCEEDED"
    assert requests == []


def test_playlist_preview_can_spend_its_reserved_read_retries(adapter):
    def handler(request):
        if len(requests) in {1, 3, 5}:
            return httpx.Response(503)
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": VIDEO_ID}}]})
        if request.url.path.endswith("/videoCategories"):
            return httpx.Response(200, json=CATEGORIES)
        return httpx.Response(200, json={"items": [video_record()]})

    # Exactly the preview's reservation: 2 searches, 2 video reads and 2 category reads, plus 2 inserts.
    provider, requests, waits = adapter(handler, daily=QuotaCost(304, 2, 104))
    quota = provider.quota
    service = PlaylistService(provider, quota, ProposalStore(quota.storage.path))
    preview = service.propose(PlaylistConstraints(topic="synthetic", max_seconds=4000, count=1))
    assert preview["insertion_units"] == 100
    assert preview["videos"][0]["category_name"] == "Education"
    assert [request.method for request in requests] == ["GET"] * 6
    assert waits == [0.25, 0.25, 0.25]
    assert quota.status()["used"] == {"course_units": 204, "search_calls": 2, "general_units": 4}
    assert quota.status()["remaining"]["course_units"] == 100


def test_playlist_write_rechecks_budget_before_committing_claim(adapter):
    def handler(request):
        path = request.url.path
        if request.method == "POST":
            assert store.get(proposal_id).state == "writing"
            return httpx.Response(200, json={"id": "PLfixture"})
        if path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": VIDEO_ID}}]})
        if path.endswith("/videoCategories"):
            return httpx.Response(200, json=CATEGORIES)
        return httpx.Response(200, json={"items": [video_record()]})

    provider, requests, _ = adapter(
        handler, identity=Account("fixture", CHANNEL_ID, True), daily=QuotaCost(304, 2, 104),
    )
    quota = provider.quota
    store = ProposalStore(quota.storage.path)
    service = PlaylistService(provider, quota, store)
    proposal_id = service.propose(PlaylistConstraints(topic="synthetic", max_seconds=4000, count=1))["proposal_id"]
    assert store.approve(store.get(proposal_id))
    blocker = QuotaLedger(quota.storage, daily=quota.daily, course_reserve=0)
    with blocker.reserve(QuotaEstimate(inserts=1, reads=2)):
        with pytest.raises(ToolError) as exc:
            service.create(proposal_id)
        assert exc.value.code == "QUOTA_BUDGET_EXCEEDED"
        assert store.get(proposal_id).state == "pending"
        assert len(requests) == 3
    created = service.create(proposal_id)
    assert created["state"] == "complete"
    assert created["analysis"]["categories"] == {"Education": 1}
    assert service.create(proposal_id) == created
    assert [request.method for request in requests] == ["GET", "GET", "GET", "POST", "POST"]
    assert quota.status()["used"] == {"course_units": 202, "search_calls": 1, "general_units": 102}


def test_account_switch_before_write_leaves_approved_proposal_pending(adapter):
    def handler(request):
        assert request.method == "GET"
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": VIDEO_ID}}]})
        return httpx.Response(200, json={"items": [video_record()]})

    account = Account("fixture", CHANNEL_ID, True)
    provider, requests, _ = adapter(handler, identity=account)
    quota = provider.quota
    store = ProposalStore(quota.storage.path)
    service = PlaylistService(provider, quota, store)
    proposal_id = service.propose(PlaylistConstraints(topic="synthetic", max_seconds=4000, count=1))["proposal_id"]
    assert store.approve(store.get(proposal_id))
    accounts = iter((account, Account("different", CHANNEL_ID, True)))
    provider.get_session = lambda: AuthorizedSession(next(accounts), "synthetic-token")
    with pytest.raises(ToolError) as exc:
        service.create(proposal_id)
    assert exc.value.code == "ACCOUNT_CHANGED"
    assert store.get(proposal_id).state == "pending"
    assert len(requests) == 3  # Search, video details and category names; no write.


def test_quota_exceeded_stops_further_calls_until_reset(adapter):
    """FR-7.4: after quotaExceeded no further YouTube call is made that day (#20)."""
    exhausted = {"on": False}

    def handler(request):
        if exhausted["on"]:
            return httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})
        return httpx.Response(200, json={"items": [video_record(request.url.params["id"])]})

    provider, requests, _ = adapter(handler)
    assert provider.videos([VIDEO_ID])[0].id == VIDEO_ID
    exhausted["on"] = True
    with pytest.raises(ToolError) as first:
        provider.videos(["00000000002"])
    assert first.value.code == "QUOTA_EXCEEDED"
    assert len(requests) == 2
    assert provider.quota.status()["youtube_quota_exhausted"] is True

    # Fresh data, a write, and whole workflows are refused without any network attempt.
    for call in (
        lambda: provider.videos(["00000000003"]),
        lambda: provider.search_videos("optics", 5),
        lambda: provider.quota.check(QuotaEstimate(reads=1)),
        lambda: provider.quota.reserve(QuotaEstimate(reads=1)).__enter__(),
    ):
        with pytest.raises(ToolError) as exc:
            call()
        assert exc.value.code == "QUOTA_EXCEEDED"
    assert len(requests) == 2
    # Cached responses are still served.
    assert provider.videos([VIDEO_ID])[0].id == VIDEO_ID
    assert len(requests) == 2


def test_quota_exhaustion_clears_at_the_pacific_reset(tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    pacific = ZoneInfo("America/Los_Angeles")
    now = datetime(2026, 12, 4, 23, 59, tzinfo=pacific).timestamp()
    quota = QuotaLedger(Storage(tmp_path / "state.sqlite"), clock=lambda: now)
    quota.mark_exhausted()
    quota.mark_exhausted()  # Repeated reports are harmless.
    with pytest.raises(ToolError) as exc:
        quota.debit("videos.list")
    assert exc.value.code == "QUOTA_EXCEEDED"
    assert quota.status()["used"]["course_units"] == 0
    now = datetime(2026, 12, 5, 0, 0, 1, tzinfo=pacific).timestamp()
    assert quota.status()["youtube_quota_exhausted"] is False
    quota.debit("videos.list")
    assert quota.status()["used"]["course_units"] == 1
