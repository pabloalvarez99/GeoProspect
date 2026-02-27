from geoprospect.api.database import engine, Base
from geoprospect.api.models import Job, User
from sqlalchemy.orm import Session


def test_tables_created(tmp_path, monkeypatch):
    # Use a temp DB for isolation
    import geoprospect.api.database as db_module
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    test_engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(test_engine)
    Session_ = sessionmaker(bind=test_engine)
    with Session_() as s:
        user = User(username="geo1", hashed_password="x")
        s.add(user)
        s.commit()
        assert s.query(User).count() == 1


def test_job_defaults():
    job = Job(
        name="test run",
        config='{"project": {}}',
        data_dir="/tmp/jobs/abc",
    )
    assert job.status == "pending"
    assert job.error is None


def test_config_dict_with_invalid_json_returns_empty(tmp_path):
    """Job._config_dict returns {} when config is invalid JSON (lines 57-59)."""
    job = Job(name="bad", config="NOT_JSON", data_dir="/tmp/x")
    # Accessing any property that calls _config_dict must not raise
    assert job.bbox is None
    assert job.tile is None
    assert job.date is None
