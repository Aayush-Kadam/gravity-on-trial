"""Reject nonofficial URLs, malicious manifest paths and redirects without network."""
import pytest
from urllib.request import Request
import benchmark_setup as b
from official_source import OFFICIAL_SOURCES, OfficialRedirectHandler, official_filename, open_official

@pytest.mark.parametrize("url",[
    "file:///etc/passwd", "http://astroweb.case.edu/SPARC/Rotmod_LTG.zip",
    "https://example.invalid/Rotmod_LTG.zip",
    "https://astroweb.case.edu@evil.invalid/SPARC/Rotmod_LTG.zip",
    "https://astroweb.case.edu/SPARC/../Rotmod_LTG.zip",
    "https://astroweb.case.edu/SPARC/Rotmod_LTG.zip?x=1",
])
def test_unapproved_rejected_before_open(url):
    with pytest.raises(RuntimeError, match="approved SPARC"):
        open_official(url)

@pytest.mark.parametrize("url", sorted(OFFICIAL_SOURCES))
def test_approved_filename(url):
    assert official_filename(url) == url.rsplit("/",1)[1]

def test_redirect_rejected_before_request():
    source=Request("https://astroweb.case.edu/SPARC/Rotmod_LTG.zip")
    with pytest.raises(RuntimeError,match="approved SPARC"):
        OfficialRedirectHandler().redirect_request(source,None,302,"Found",{},
                                                   "https://evil.invalid/Rotmod_LTG.zip")
    with pytest.raises(RuntimeError,match="Unexpected redirect"):
        OfficialRedirectHandler().redirect_request(source,None,302,"Found",{},
            "https://astroweb.case.edu/SPARC/SPARC_Lelli2016c.mrt")

def test_manifest_rejected_before_write(tmp_path):
    b.save(tmp_path/"data/manifests/acquisition.json",[
        {"url":"file:///etc/passwd","bytes":1,"sha256":"0"*64}])
    with pytest.raises(RuntimeError,match="approved SPARC"):
        b.acquire(tmp_path)
    assert not (tmp_path/"data/raw").exists()


def test_injected_fetcher_cannot_bypass_url_validation(tmp_path):
    b.save(tmp_path/"data/manifests/acquisition.json",[
        {"url":"file:///etc/passwd","bytes":1,"sha256":"0"*64}])
    called=[]
    def fake_fetch(url):
        called.append(url)
        return b"x",200,url
    with pytest.raises(RuntimeError,match="approved SPARC"):
        b.acquire(tmp_path,fake_fetch)
    assert not called
    assert not (tmp_path/"data/raw").exists()


def test_injected_fetcher_redirect_rejected_before_write(tmp_path):
    import hashlib
    url="https://astroweb.case.edu/SPARC/Rotmod_LTG.zip"
    b.save(tmp_path/"data/manifests/acquisition.json",[
        {"url":url,"bytes":1,"sha256":hashlib.sha256(b"x").hexdigest()}])
    with pytest.raises(RuntimeError,match="Unexpected redirect"):
        b.acquire(tmp_path,lambda _: (b"x",200,
              "https://astroweb.case.edu/SPARC/SPARC_Lelli2016c.mrt"))
    assert not list((tmp_path/"data/raw").iterdir())


def identity(files):
    import hashlib,json
    return {"schema":b.SCHEMA,"files":files,
        "revision":hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()}


def test_prior_receipt_explicitly_historical_and_unchanged(tmp_path):
    old=identity({"benchmark_setup.py":"old_sha"})
    current=identity({"benchmark_setup.py":"new_sha","official_source.py":"new_guard_sha"})
    receipt=tmp_path/"results/bootstrap/v1/receipt.json"
    stored=tmp_path/"bootstrap_identity.json"
    b.save(stored,old);b.save(receipt,{"source_revision":old["revision"]})
    original_bytes=receipt.read_bytes(),stored.read_bytes()
    p=b.receipt_provenance(tmp_path,current)
    assert p=={"receipt_source_revision":old["revision"],"current_source_revision":current["revision"],
               "matches_current_source":False,"status":"HISTORICAL_RECEIPT_INTEGRITY_VERIFIED"}
    assert (receipt.read_bytes(),stored.read_bytes())==original_bytes
    assert b.receipt_provenance(tmp_path,old)["status"]=="CURRENT_SOURCE_RECEIPT_VERIFIED"


def test_receipt_wrong_source_revision_rejected(tmp_path):
    old=identity({"benchmark_setup.py":"sha"})
    b.save(tmp_path/"bootstrap_identity.json",old)
    b.save(tmp_path/"results/bootstrap/v1/receipt.json",{"source_revision":"wrong"})
    with pytest.raises(RuntimeError,match="Receipt/source revision mismatch"):
        b.receipt_provenance(tmp_path,old)


def test_forged_stored_source_revision_rejected(tmp_path):
    old=identity({"benchmark_setup.py":"sha"})
    old["revision"]="wrong"
    b.save(tmp_path/"bootstrap_identity.json",old)
    b.save(tmp_path/"results/bootstrap/v1/receipt.json",{"source_revision":"wrong"})
    with pytest.raises(RuntimeError,match="Stored source revision digest mismatch"):
        b.receipt_provenance(tmp_path,old)


def test_current_source_identity_includes_guard_and_frozen_contract():
    actual=b.source_identity(b.ROOT)
    frozen=b.read(b.ROOT/"configs/r0r_source_contract.json")["files"]
    assert all(actual["files"][key]==value for key,value in frozen.items())
    assert actual["files"]["official_source.py"]==b.sha(b.ROOT/"official_source.py")
    assert actual["files"]["benchmark_setup.py"]==b.sha(b.ROOT/"benchmark_setup.py")


def test_verify_report_marks_historical_without_relabeling_metrics(tmp_path,monkeypatch):
    old=identity({"benchmark_setup.py":"older"})
    current=identity({"benchmark_setup.py":"newer"})
    receipt=tmp_path/"results/bootstrap/v1/receipt.json"
    stored=tmp_path/"bootstrap_identity.json"
    b.save(stored,old);b.save(receipt,{"source_revision":old["revision"]})
    before=receipt.read_bytes(),stored.read_bytes()
    monkeypatch.setattr(b,"state",lambda _: (True,"fixture integrity verified"))
    monkeypatch.setattr(b,"validate_results",lambda _: {"galaxies":1,"fixture":True})
    monkeypatch.setattr(b,"source_identity",lambda _: current)
    report=b.verify_report(tmp_path)
    assert report["galaxies"]==1 and report["fixture"] is True
    assert report["provenance"]["status"]=="HISTORICAL_RECEIPT_INTEGRITY_VERIFIED"
    assert (receipt.read_bytes(),stored.read_bytes())==before


def test_source_revision_delta_hashes_and_historical_manifest_preserved():
    from pathlib import Path
    delta=b.read(b.ROOT/"CURRENT_SOURCE_REVISION.json")
    hist=b.ROOT/"PUBLICATION_MANIFEST.json"
    assert delta["schema"]=="gravity-source-revision-delta-v1"
    assert delta["publication_status"]=="UNPUBLISHED_SOURCE_HARDENING_DELTA"
    assert len(b.read(hist)["files"])==delta["historical_publication_manifest"]["entries"]==313
    assert b.sha(hist)==delta["historical_publication_manifest"]["sha256"]
    assert delta["current_bootstrap_identity"]["revision"]==b.source_identity(b.ROOT)["revision"]
    for row in delta["changed_or_added_files"]:
        path=Path(row["path"])
        assert not path.is_absolute() and ".." not in path.parts
        actual=b.ROOT/path
        assert b.sha(actual)==row["after"]["sha256"]
        assert actual.stat().st_size==row["after"]["bytes"]
