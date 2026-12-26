import os
import pytest
from documind import security

@pytest.fixture
def sec_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMIND_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DOCUMIND_ADMIN_PASSWORD", raising=False)
    security.init_security()
    admin = security.create_user("rootadmin", "StrongPass123!", "admin", "test")
    member = security.create_user("member_one", "MemberPass123!", "member", "rootadmin")
    return admin, member

def test_password_login_and_invalid_password(sec_db):
    assert security.login("member_one", "MemberPass123!")["role"] == "member"
    assert security.login("member_one", "wrong-password") is None

def test_deactivated_account_cannot_login(sec_db):
    admin, member = sec_db
    security.set_user_active(member["username"], False, admin)
    assert security.login("member_one", "MemberPass123!") is None

def test_role_enforcement(sec_db):
    _, member = sec_db
    with pytest.raises(PermissionError):
        security.list_users(member)

def test_document_share_and_revoke(sec_db):
    admin, member = sec_db
    doc = {"id":"doc-1", "owner":"someone_else"}
    assert not security.can_access(doc, member)
    security.grant_document("doc-1", member["username"], "viewer", admin)
    assert security.can_access(doc, member)
    assert security.document_permission("doc-1", member) == "viewer"
    security.revoke_document("doc-1", member["username"], admin)
    assert not security.can_access(doc, member)

def test_audit_records_security_events(sec_db):
    admin, member = sec_db
    security.login(member["username"], "MemberPass123!")
    events = security.audit_events(admin)
    assert any(e["action"] == "login_success" for e in events)
    assert any(e["action"] == "account_created" for e in events)

def test_document_store_filters_shared_and_private_documents(tmp_path, monkeypatch):
    from documind.store import DocumentStore
    monkeypatch.setenv("DOCUMIND_DATA_DIR", str(tmp_path / "security"))
    security.init_security()
    admin = security.create_user("storeadmin", "AdminPass123!", "admin", "test")
    owner = security.create_user("owner_user", "OwnerPass123!", "member", "storeadmin")
    reader = security.create_user("reader_user", "ReaderPass123!", "member", "storeadmin")
    store = DocumentStore(tmp_path / "store")
    store._save([
        {"id":"private1","name":"private.pdf","owner":"owner_user","chunks":1,"chunk_data":[{"page":1,"text":"secret project alpha"}]},
        {"id":"shared1","name":"shared.pdf","owner":"owner_user","chunks":1,"chunk_data":[{"page":1,"text":"shared project beta"}]},
    ])
    assert [d["id"] for d in store.list_documents(reader)] == []
    security.grant_document("shared1", "reader_user", "viewer", admin)
    assert [d["id"] for d in store.list_documents(reader)] == ["shared1"]
    results = store.retrieve("shared project", reader)
    assert results and all(r["document"] == "shared.pdf" for r in results)
    secret_query_results = store.retrieve("secret project", reader)
    assert all(r["document"] == "shared.pdf" and "secret" not in r["text"] for r in secret_query_results)

def test_empty_document_selection_does_not_search_everything(tmp_path, monkeypatch):
    from documind.store import DocumentStore
    monkeypatch.setenv("DOCUMIND_DATA_DIR", str(tmp_path / "security-empty"))
    security.init_security()
    user = security.create_user("empty_user", "EmptyPass123!", "member", "test")
    store = DocumentStore(tmp_path / "store-empty")
    store._save([{"id":"d1","name":"doc.pdf","owner":"empty_user","chunks":1,"chunk_data":[{"page":1,"text":"unique evidence token"}]}])
    assert store.retrieve("unique evidence", user, names=[]) == []

def test_admin_can_reset_password_and_old_password_stops_working(sec_db):
    admin, member = sec_db
    security.reset_password(member["username"], "NewMemberPass123!", admin)
    assert security.login(member["username"], "MemberPass123!") is None
    assert security.login(member["username"], "NewMemberPass123!") is not None
