from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from geoprospect.api.main import app
from geoprospect.api.database import Base
from geoprospect.api.models import User
from geoprospect.api import auth as auth_module
import geoprospect.api.deps as deps_module

# Test DB setup
TEST_DB = "sqlite:///./test_auth.db"
test_engine = create_engine(TEST_DB, connect_args={"check_same_thread": False})
TestSession = sessionmaker(bind=test_engine)


def setup_module():
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    with TestSession() as s:
        user = User(username="geo1", hashed_password=auth_module.hash_password("secret"))
        s.add(user)
        s.commit()
    # Override DB dependency
    app.dependency_overrides[deps_module.get_db] = lambda: TestSession()


def teardown_module():
    import os
    test_engine.dispose()
    app.dependency_overrides.pop(deps_module.get_db, None)
    for fname in ("test_auth.db", "test_auth.db-shm", "test_auth.db-wal"):
        try:
            if os.path.exists(fname):
                os.remove(fname)
        except PermissionError:
            pass


client = TestClient(app)


def test_login_success():
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password():
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "wrong"})
    assert r.status_code == 401


def test_me_requires_token():
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_me_with_token():
    r = client.post("/api/auth/login", data={"username": "geo1", "password": "secret"})
    token = r.json()["access_token"]
    r2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200
    assert r2.json()["username"] == "geo1"
