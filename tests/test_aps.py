"""Tests for the programming plugin's APS CLI (aps.py), against a fake APS server."""

from __future__ import annotations

import base64
import csv
import io
import json
import urllib.parse
from pathlib import Path

import pytest
from conftest import load_script

aps = load_script("plugins/programming/skills/aps-api/scripts/aps.py")
BASE = "https://developer.api.autodesk.com"


class FakeAps:
    """Routes (method, path) to queued responses and records every request."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], list[tuple[int, dict, object]]] = {}
        self.requests: list = []

    def on(self, method: str, path: str, *responses: tuple[int, object] | tuple[int, object, dict]) -> None:
        queue = self.routes.setdefault((method, path), [])
        for resp in responses:
            status, body, *headers = resp
            queue.append((status, headers[0] if headers else {}, body))

    def __call__(self, request, timeout: float = 120):
        self.requests.append(request)
        url = request.full_url
        path = url[len(BASE) :] if url.startswith(BASE) else url
        path = path.split("?")[0]
        queue = self.routes.get((request.get_method(), path))
        assert queue, f"unexpected {request.get_method()} {path}"
        status, headers, body = queue.pop(0) if len(queue) > 1 else queue[0]
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return status, headers, raw

    def sent(self, method: str, path: str) -> list:
        return [r for r in self.requests if r.get_method() == method and path in r.full_url]


@pytest.fixture()
def server(monkeypatch: pytest.MonkeyPatch) -> FakeAps:
    fake = FakeAps()
    monkeypatch.setattr(aps, "_send", fake)
    fake.on("POST", "/authentication/v2/token", (200, {"access_token": "T2", "expires_in": 3599}))
    return fake


def client(**kwargs) -> object:
    kwargs.setdefault("client_id", "id")
    kwargs.setdefault("client_secret", "secret")
    return aps.Client(sleep=lambda s: None, **kwargs)


def test_urn_round_trip(capsys: pytest.CaptureFixture[str]) -> None:
    object_id = "urn:adsk.objects:os.object:my-bucket/model.rvt"
    urn = aps.urn_of(object_id)
    assert "=" not in urn and "+" not in urn and "/" not in urn
    assert aps.id_of(urn) == object_id
    assert aps.main(["urn", object_id, "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["urn"] == urn


def test_two_legged_token_uses_basic_header_and_is_cached(server: FakeAps) -> None:
    server.on("GET", "/project/v1/hubs", (200, {"data": [], "links": {}}))
    c = client()
    assert aps.main(["hubs"], client=c) == 0
    assert aps.main(["hubs"], client=c) == 0
    token_calls = server.sent("POST", "/authentication/v2/token")
    assert len(token_calls) == 1
    assert token_calls[0].headers["Authorization"] == "Basic " + base64.b64encode(b"id:secret").decode()
    form = urllib.parse.parse_qs(token_calls[0].data.decode())
    assert form == {"grant_type": ["client_credentials"], "scope": ["data:read"]}
    assert server.sent("GET", "/project/v1/hubs")[0].headers["Authorization"] == "Bearer T2"


def test_hubs_follow_pages_and_retry_429(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    waits: list[float] = []
    page2 = f"{BASE}/project/v1/hubs?page[number]=1"
    server.on(
        "GET",
        "/project/v1/hubs",
        (429, {"reason": "quota"}, {"Retry-After": "7"}),
        (
            200,
            {
                "data": [{"id": "b.1", "type": "hubs", "attributes": {"name": "One", "region": "US"}}],
                "links": {"next": {"href": page2}},
            },
        ),
        (
            200,
            {
                "data": [{"id": "b.2", "type": "hubs", "attributes": {"name": "Two", "region": "EMEA"}}],
                "links": {},
            },
        ),
    )
    c = aps.Client(token="USER", sleep=waits.append)
    assert aps.main(["hubs", "--format", "json"], client=c) == 0
    assert [h["name"] for h in json.loads(capsys.readouterr().out)] == ["One", "Two"]
    assert waits == [7.0]
    assert not server.sent("POST", "/authentication/v2/token")  # fixed token used as is


def test_upload_signed_s3_flow(server: FakeAps, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    model = tmp_path / "model.rvt"
    model.write_bytes(b"revit bytes")
    s3 = "https://s3.example.com/part1?sig=abc"
    server.on("POST", "/oss/v2/buckets", (409, {"reason": "exists"}))
    server.on(
        "GET", "/oss/v2/buckets/my-bucket/details", (200, {"bucketKey": "my-bucket", "bucketOwner": "id"})
    )
    key_path = "/oss/v2/buckets/my-bucket/objects/model.rvt/signeds3upload"
    server.on("GET", key_path, (200, {"uploadKey": "UK", "urls": [s3]}))
    server.on("PUT", s3.split("?")[0], (200, b""))
    server.on("POST", key_path, (200, {"objectId": "urn:adsk.objects:os.object:my-bucket/model.rvt"}))

    assert aps.main(["upload", str(model), "--bucket", "my-bucket", "--format", "json"], client=client()) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["urn"] == aps.urn_of("urn:adsk.objects:os.object:my-bucket/model.rvt")
    put = server.sent("PUT", "s3.example.com")[0]
    assert put.data == b"revit bytes" and "Authorization" not in put.headers
    assert "parts=1" in server.sent("GET", key_path)[0].full_url
    assert json.loads(server.sent("POST", key_path)[0].data) == {"uploadKey": "UK"}


def test_upload_requests_signed_urls_in_batches(
    server: FakeAps, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(aps, "PART_SIZE", 1)  # one byte per part: 60 parts -> batches of 25, 25, 10
    payload = bytes(range(60))
    (tmp_path / "big.rvt").write_bytes(payload)
    server.on("POST", "/oss/v2/buckets", (409, {"reason": "exists"}))
    server.on("GET", "/oss/v2/buckets/b/details", (200, {"bucketKey": "b", "bucketOwner": "id"}))
    key_path = "/oss/v2/buckets/b/objects/big.rvt/signeds3upload"
    urls = [f"https://s3.example.com/p{n}" for n in range(1, 61)]
    server.on(
        "GET",
        key_path,
        (200, {"uploadKey": "UK", "urls": urls[:25]}),
        (200, {"uploadKey": "UK", "urls": urls[25:40]}),  # fewer than asked: ask again for the rest
        (200, {"uploadKey": "UK", "urls": urls[40:50]}),
        (200, {"urls": urls[50:]}),
    )
    for url in urls:
        server.on("PUT", url, (200, b""))
    server.on("POST", key_path, (200, {"objectId": "urn:adsk.objects:os.object:b/big.rvt"}))

    assert aps.main(["upload", str(tmp_path / "big.rvt"), "--bucket", "b"], client=client()) == 0
    queries = [
        urllib.parse.parse_qs(urllib.parse.urlsplit(r.full_url).query) for r in server.sent("GET", key_path)
    ]
    assert [(q["firstPart"][0], q["parts"][0]) for q in queries] == [
        ("1", "25"),
        ("26", "25"),
        ("41", "20"),
        ("51", "10"),
    ]
    assert "uploadKey" not in queries[0] and all(q["uploadKey"] == ["UK"] for q in queries[1:])
    puts = server.sent("PUT", "s3.example.com")
    assert [p.full_url for p in puts] == urls
    assert b"".join(p.data for p in puts) == payload
    assert json.loads(server.sent("POST", key_path)[0].data) == {"uploadKey": "UK"}


def test_upload_is_not_completed_without_all_urls(server: FakeAps, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(aps, "PART_SIZE", 1)
    (tmp_path / "big.rvt").write_bytes(b"abc")
    server.on("POST", "/oss/v2/buckets", (409, {"reason": "exists"}))
    server.on("GET", "/oss/v2/buckets/b/details", (200, {"bucketKey": "b", "bucketOwner": "id"}))
    key_path = "/oss/v2/buckets/b/objects/big.rvt/signeds3upload"
    server.on(
        "GET",
        key_path,
        (200, {"uploadKey": "UK", "urls": ["https://s3.example.com/p1"]}),
        (200, {"urls": []}),
    )
    server.on("PUT", "https://s3.example.com/p1", (200, b""))
    assert aps.main(["upload", str(tmp_path / "big.rvt"), "--bucket", "b"], client=client()) == 2
    assert not server.sent("POST", key_path)


@pytest.mark.parametrize(
    ("details", "message"),
    [
        ((403, {"reason": "forbidden"}), "taken by another app"),
        ((200, {"bucketKey": "b", "bucketOwner": "other-app"}), "belongs to app other-app"),
        ((200, {"bucketKey": "b", "bucketOwner": "id", "region": "EMEA"}), "region EMEA"),
    ],
)
def test_upload_stops_when_existing_bucket_is_not_ours(
    server: FakeAps, tmp_path: Path, capsys: pytest.CaptureFixture[str], details, message: str
) -> None:
    (tmp_path / "a.ifc").write_text("x")
    server.on("POST", "/oss/v2/buckets", (409, {"reason": "exists"}))
    server.on("GET", "/oss/v2/buckets/b/details", details)
    assert aps.main(["upload", str(tmp_path / "a.ifc"), "--bucket", "b"], client=client()) == 2
    assert message in capsys.readouterr().err
    assert not server.sent("GET", "signeds3upload")


def test_upload_reports_other_bucket_errors(server: FakeAps, tmp_path: Path) -> None:
    (tmp_path / "a.ifc").write_text("x")
    server.on("POST", "/oss/v2/buckets", (400, {"reason": "invalid bucket key"}))
    assert aps.main(["upload", str(tmp_path / "a.ifc"), "--bucket", "BAD"], client=client()) == 2


def test_translate_emea_region_header_and_wait(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    urn = aps.urn_of("urn:adsk.objects:os.object:b/k.rvt")
    md = "/modelderivative/v2/designdata"
    server.on("POST", f"{md}/job", (200, {"result": "created"}))
    server.on(
        "GET",
        f"{md}/{urn}/manifest",
        (200, {"status": "inprogress", "progress": "40%", "derivatives": []}),
        (200, {"status": "success", "progress": "complete", "derivatives": []}),
    )
    c = client(region="EMEA")
    assert aps.main(["translate", urn, "--wait", "--force"], client=c) == 0
    job = server.sent("POST", f"{md}/job")[0]
    assert json.loads(job.data)["output"]["formats"] == [{"type": "svf2", "views": ["2d", "3d"]}]
    assert job.headers["X-ads-force"] == "true"
    assert job.headers["Region"] == "EMEA"
    assert all(r.headers["Region"] == "EMEA" for r in server.sent("GET", f"{md}/{urn}/manifest"))
    assert "success" in capsys.readouterr().out


def test_forced_translate_does_not_return_on_the_old_manifest(server: FakeAps) -> None:
    md = "/modelderivative/v2/designdata"
    server.on("POST", f"{md}/job", (200, {"result": "created"}))
    server.on(
        "GET",
        f"{md}/URN/manifest",
        (200, {"status": "success", "progress": "complete", "derivatives": []}),  # old result
        (200, {"status": "inprogress", "progress": "10%", "derivatives": []}),
        (200, {"status": "failed", "progress": "complete", "derivatives": []}),
    )
    sleeps: list[float] = []
    c = aps.Client(client_id="id", client_secret="secret", sleep=sleeps.append)
    assert aps.main(["translate", "URN", "--wait", "--force"], client=c) == 1
    assert len(server.sent("GET", "/manifest")) == 3
    assert sleeps and sleeps[0] == 5.0  # one interval before the first read


def test_forced_translate_accepts_success_after_a_few_polls(server: FakeAps) -> None:
    md = "/modelderivative/v2/designdata"
    server.on("POST", f"{md}/job", (200, {"result": "created"}))
    server.on("GET", f"{md}/URN/manifest", (200, {"status": "success", "derivatives": []}))
    assert aps.main(["translate", "URN", "--wait", "--force"], client=client()) == 0
    assert len(server.sent("GET", "/manifest")) == aps.FRESH_POLLS


def test_translate_aus_sends_region_header_everywhere(server: FakeAps) -> None:
    """Regression: AUS used to fall through to the US route with no region at all."""
    md = "/modelderivative/v2/designdata"
    server.on("POST", f"{md}/job", (200, {"result": "created"}))
    server.on("GET", f"{md}/URN/manifest", (200, {"status": "success", "derivatives": []}))
    server.on("GET", f"{md}/URN/metadata", (200, {"data": {"metadata": [{"guid": "g", "role": "3d"}]}}))
    server.on("GET", f"{md}/URN/metadata/g/properties", (200, {"data": {"collection": []}}))
    c = client(region="aus")
    assert aps.main(["translate", "URN", "--wait"], client=c) == 0
    assert aps.main(["properties", "URN"], client=c) == 0
    md_calls = [r for r in server.requests if "/modelderivative/" in r.full_url]
    assert len(md_calls) == 4 and all(r.headers.get("Region") == "AUS" for r in md_calls)


def test_us_sends_no_region_header(server: FakeAps) -> None:
    server.on(
        "GET", "/modelderivative/v2/designdata/URN/manifest", (200, {"status": "success", "derivatives": []})
    )
    assert aps.main(["manifest", "URN"], client=client()) == 0
    assert "Region" not in server.sent("GET", "/manifest")[0].headers


def test_unknown_region_exits_2_without_calling_model_derivative(
    server: FakeAps, capsys: pytest.CaptureFixture[str]
) -> None:
    assert aps.main(["translate", "URN"], client=client(region="MARS")) == 2
    assert "region MARS is not supported" in capsys.readouterr().err
    assert not [r for r in server.requests if "/modelderivative/" in r.full_url]


def test_non_json_response_exits_2(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    server.on("GET", "/project/v1/hubs", (200, b"<html>502 Bad Gateway</html>"))
    assert aps.main(["hubs"], client=client()) == 2
    assert "not JSON" in capsys.readouterr().err


def test_contents_finds_hub_of_project(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    server.on(
        "GET",
        "/project/v1/hubs",
        (200, {"data": [{"id": "b.h1", "type": "hubs"}, {"id": "b.h2", "type": "hubs"}], "links": {}}),
    )
    server.on("GET", "/project/v1/hubs/b.h1/projects", (200, {"data": [{"id": "b.other"}], "links": {}}))
    server.on("GET", "/project/v1/hubs/b.h2/projects", (200, {"data": [{"id": "b.p1"}], "links": {}}))
    folder = {"id": "urn:f1", "type": "folders", "attributes": {"displayName": "Project Files"}}
    server.on("GET", "/project/v1/hubs/b.h2/projects/b.p1/topFolders", (200, {"data": [folder], "links": {}}))
    assert aps.main(["contents", "b.p1", "--format", "json"], client=client()) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows == [
        {"id": "urn:f1", "type": "folders", "displayName": "Project Files", "lastModifiedTime": None}
    ]


def test_contents_without_hub_exits_2(server: FakeAps) -> None:
    server.on("GET", "/project/v1/hubs", (200, {"data": [], "links": {}}))
    assert aps.main(["contents", "b.unknown"], client=client()) == 2


def test_contents_of_folder_and_versions(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    item = {"id": "urn:item", "type": "items", "attributes": {"displayName": "arch.rvt"}}
    server.on("GET", "/data/v1/projects/b.p1/folders/urn%3Af1/contents", (200, {"data": [item], "links": {}}))
    assert aps.main(["contents", "b.p1", "urn:f1", "--format", "json"], client=client()) == 0
    assert json.loads(capsys.readouterr().out)[0]["displayName"] == "arch.rvt"
    version = {
        "id": "urn:v2",
        "type": "versions",
        "attributes": {"versionNumber": 2, "displayName": "arch.rvt"},
        "relationships": {"derivatives": {"data": {"id": "dXJuOnYy"}}},
    }
    server.on(
        "GET", "/data/v1/projects/b.p1/items/urn%3Aitem/versions", (200, {"data": [version], "links": {}})
    )
    assert aps.main(["versions", "b.p1", "urn:item", "--format", "json"], client=client()) == 0
    row = json.loads(capsys.readouterr().out)[0]
    assert row["versionNumber"] == 2 and row["urn"] == "dXJuOnYy"


def test_manifest_failed_exits_1(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    failed = {
        "status": "failed",
        "derivatives": [{"messages": [{"type": "error", "message": ["Missing linked file"]}]}],
    }
    server.on("GET", "/modelderivative/v2/designdata/URN/manifest", (200, failed))
    assert aps.main(["manifest", "URN", "--wait"], client=client()) == 1
    assert "Missing linked file" in capsys.readouterr().err


def test_properties_waits_for_202_and_writes_csv(server: FakeAps, tmp_path: Path) -> None:
    md = "/modelderivative/v2/designdata/URN"
    server.on(
        "GET",
        f"{md}/metadata",
        (200, {"data": {"metadata": [{"guid": "g2d", "role": "2d"}, {"guid": "g3d", "role": "3d"}]}}),
    )
    props = {
        "data": {
            "collection": [
                {
                    "objectid": 5,
                    "name": "Basic Wall [101]",
                    "externalId": "abc-101",
                    "properties": {
                        "Constraints": {"Base Constraint": "Level 1"},
                        "Dimensions": {"Length": "5000 mm"},
                    },
                }
            ]
        }
    }
    server.on("GET", f"{md}/metadata/g3d/properties", (202, {"result": "processing"}), (200, props))
    out = tmp_path / "props.csv"
    assert aps.main(["properties", "URN", "--format", "csv", "--output", str(out)], client=client()) == 0
    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8"))))
    assert rows == [
        {
            "objectid": "5",
            "name": "Basic Wall [101]",
            "externalId": "abc-101",
            "Constraints/Base Constraint": "Level 1",
            "Dimensions/Length": "5000 mm",
        }
    ]


def test_issues_strip_b_prefix_and_page(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    path = "/construction/issues/v1/projects/p-1/issues"
    first = [{"displayId": i, "title": f"Issue {i}", "status": "open"} for i in range(100)]
    server.on(
        "GET",
        path,
        (200, {"results": first, "pagination": {"totalResults": 101}}),
        (
            200,
            {
                "results": [{"displayId": 100, "title": "Last", "status": "open"}],
                "pagination": {"totalResults": 101},
            },
        ),
    )
    assert aps.main(["issues", "b.p-1", "--status", "open", "--format", "json"], client=client()) == 0
    assert len(json.loads(capsys.readouterr().out)) == 101
    urls = [r.full_url for r in server.sent("GET", path)]
    assert "offset=100" in urls[1] and "filter[status]=open" in urls[0]


def test_graphql_region_header_and_errors(server: FakeAps, tmp_path: Path) -> None:
    query = tmp_path / "q.graphql"
    query.write_text("query($id: ID!) { elementGroupAtTip(elementGroupId: $id) { id } }")
    server.on("POST", "/aec/graphql", (200, {"data": None, "errors": [{"message": "Unauthorized"}]}))
    c = aps.Client(token="USER", region="AUS", sleep=lambda s: None)
    assert aps.main(["graphql", str(query), "--var", "id=EG1"], client=c) == 1
    sent = server.sent("POST", "/aec/graphql")[0]
    assert sent.headers["Region"] == "AUS"
    assert json.loads(sent.data)["variables"] == {"id": "EG1"}


def test_graphql_variables_keep_json_types(server: FakeAps, tmp_path: Path) -> None:
    """Regression: --var limit=100 used to send the string "100" to an Int argument."""
    server.on("POST", "/aec/graphql", (200, {"data": {}}))
    extra = tmp_path / "vars.json"
    extra.write_text('{"filter": {"name": "Walls"}}', encoding="utf-8")
    c = aps.Client(token="USER", sleep=lambda s: None)
    argv = ["graphql", "query { x }", "--var", "limit=100", "--var", "flag=true", "--var", "id=EG1"]
    assert aps.main([*argv, "--vars-json", str(extra)], client=c) == 0
    variables = json.loads(server.sent("POST", "/aec/graphql")[0].data)["variables"]
    assert variables == {"limit": 100, "flag": True, "id": "EG1", "filter": {"name": "Walls"}}
    assert aps.main(["graphql", "query { x }", "--var", "novalue"], client=c) == 2


def test_graphql_long_inline_query(server: FakeAps) -> None:
    query = (
        "query { hubs { results { id name "
        + "alternativeIdentifiers { dataManagementAPIHubId } " * 10
        + "} } }"
    )
    assert len(query) > 255  # longer than a file name may be
    server.on("POST", "/aec/graphql", (200, {"data": {"hubs": {"results": []}}}))
    assert aps.main(["graphql", query], client=aps.Client(token="USER", sleep=lambda s: None)) == 0
    assert json.loads(server.sent("POST", "/aec/graphql")[0].data)["query"] == query


def test_missing_credentials_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("APS_TOKEN", "APS_CLIENT_ID", "APS_CLIENT_SECRET"):
        monkeypatch.delenv(name, raising=False)
    assert aps.main(["hubs"]) == 2
    assert "APS_CLIENT_ID" in capsys.readouterr().err


# ---------------------------------------------------------------- v0.9.2 review fixes


def test_unknown_region_exits_2_for_every_command(
    server: FakeAps, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("APS_CLIENT_ID", "id")
    monkeypatch.setenv("APS_CLIENT_SECRET", "secret")
    assert aps.main(["--region", "XX", "hubs"]) == 2
    assert "region XX" in capsys.readouterr().err
    assert server.requests == []


def test_lower_case_region_is_accepted(server: FakeAps, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APS_CLIENT_ID", "id")
    monkeypatch.setenv("APS_CLIENT_SECRET", "secret")
    server.on(
        "GET", "/modelderivative/v2/designdata/URN/manifest", (200, {"status": "success", "derivatives": []})
    )
    assert aps.main(["--region", "emea", "manifest", "URN"]) == 0
    assert server.sent("GET", "/manifest")[0].headers.get("Region") == "EMEA"


def test_workitem_status_and_failed_exit_1(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    server.on(
        "GET",
        "/da/us-east/v3/workitems/W1",
        (200, {"id": "W1", "status": "inprogress"}),
        (200, {"id": "W1", "status": "failedInstructions", "reportUrl": "https://s3.example/report.txt"}),
    )
    server.on("GET", "https://s3.example/report.txt", (200, b"[01/01] Revit crashed: missing font\n"))
    assert aps.main(["workitem", "W1", "--wait", "--report", "--format", "json"], client=client()) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "failedInstructions"
    assert "missing font" in out["report_tail"]
    # the signed report URL must not receive the APS bearer token
    report_call = [r for r in server.requests if "s3.example" in r.full_url][0]
    assert "Authorization" not in report_call.headers
    assert server.sent("GET", "/workitems/W1")[0].headers["Authorization"] == "Bearer T2"


def test_workitem_success_exit_0(server: FakeAps) -> None:
    server.on("GET", "/da/us-east/v3/workitems/W2", (200, {"id": "W2", "status": "success"}))
    assert aps.main(["workitem", "W2"], client=client()) == 0


def test_webhooks_list_create_delete(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    server.on(
        "GET",
        "/webhooks/v1/hooks",
        (
            200,
            {
                "data": [
                    {
                        "hookId": "H1",
                        "system": "data",
                        "event": "dm.version.added",
                        "status": "active",
                        "callbackUrl": "https://example.org/cb",
                        "scope": {"folder": "urn:f"},
                    }
                ],
                "links": {"next": None},
            },
        ),
    )
    assert aps.main(["webhooks", "list"], client=client()) == 0
    assert "H1" in capsys.readouterr().out

    server.on(
        "POST",
        "/webhooks/v1/systems/data/events/dm.version.added/hooks",
        (201, b"", {"Location": f"{BASE}/webhooks/v1/systems/data/events/dm.version.added/hooks/H2"}),
    )
    assert (
        aps.main(
            [
                "webhooks",
                "create",
                "--event",
                "dm.version.added",
                "--callback",
                "https://example.org/cb",
                "--folder",
                "urn:f",
                "--format",
                "json",
            ],
            client=client(region="EMEA"),
        )
        == 0
    )
    created = json.loads(capsys.readouterr().out)
    assert created["hookId"] == "H2"
    post = server.sent("POST", "/hooks")[0]
    assert json.loads(post.data) == {"callbackUrl": "https://example.org/cb", "scope": {"folder": "urn:f"}}
    assert post.headers.get("X-ads-region") == "EMEA"

    server.on("DELETE", "/webhooks/v1/systems/data/events/dm.version.added/hooks/H2", (204, b""))
    assert aps.main(["webhooks", "delete", "H2", "--event", "dm.version.added"], client=client()) == 0
    scopes = [
        urllib.parse.parse_qs(request.data.decode())["scope"][0]
        for request in server.sent("POST", "/authentication/v2/token")
    ]
    assert scopes.count("data:read data:write") == 2  # create and delete need data:write


def test_webhooks_list_follows_relative_next(server: FakeAps, capsys: pytest.CaptureFixture[str]) -> None:
    def hook(hook_id: str) -> dict:
        return {
            "hookId": hook_id,
            "system": "data",
            "event": "dm.version.added",
            "status": "active",
            "callbackUrl": "https://example.org/cb",
            "scope": {"folder": "urn:f"},
        }

    server.on(
        "GET",
        "/webhooks/v1/hooks",
        (200, {"data": [hook("H1")], "links": {"next": "/hooks?pageState=abc"}}),
        (200, {"data": [hook("H2")], "links": {}}),
    )
    assert aps.main(["webhooks", "list", "--format", "json"], client=client()) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [r["hookId"] for r in rows] == ["H1", "H2"]
    urls = [request.full_url for request in server.sent("GET", "/webhooks/v1/hooks")]
    assert len(urls) == 2 and urls[1] == f"{BASE}/webhooks/v1/hooks?pageState=abc"


def test_webhooks_create_bad_attribute_json_is_input_error(
    server: FakeAps, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert (
        aps.main(
            [
                "webhooks",
                "create",
                "--event",
                "dm.version.added",
                "--callback",
                "https://example.org/cb",
                "--folder",
                "urn:f",
                "--attribute",
                str(bad),
            ],
            client=client(),
        )
        == 2
    )
    assert "not valid JSON" in capsys.readouterr().err


def test_webhooks_create_rejects_non_https_callback(
    server: FakeAps, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        aps.main(
            [
                "webhooks",
                "create",
                "--event",
                "dm.version.added",
                "--callback",
                "http://x/cb",
                "--folder",
                "urn:f",
            ],
            client=client(),
        )
        == 2
    )
    assert "https" in capsys.readouterr().err


def test_webhook_signature_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import hashlib
    import hmac

    body = tmp_path / "payload.json"
    body.write_bytes(b'{"hook":{"event":"dm.version.added"}}')
    good = "sha1hash=" + hmac.new(b"s3cret", body.read_bytes(), hashlib.sha1).hexdigest()
    assert aps.main(["webhooks", "verify", str(body), "--secret", "s3cret", "--signature", good]) == 0
    assert aps.main(["webhooks", "verify", str(body), "--secret", "wrong", "--signature", good]) == 1
    assert "does not match" in capsys.readouterr().err
