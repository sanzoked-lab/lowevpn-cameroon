import hashlib

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import config
from app.config import Settings, settings
from app.db import Base
from app.models import User
from app.security import hash_password
from app.seed import seed_database


def test_shared_auth_rejects_development_credentials():
    for environment in ("staging", "production", " prod "):
        conf = Settings(_env_file=None, app_env=environment, secret_key="short", dev_otp=False)
        with pytest.raises(RuntimeError, match="Shared deployments"):
            conf.validate_auth_startup()
        conf.secret_key = "test-only-signing-key-generated-for-regression"
        conf.dev_otp = True
        assert not conf.expose_dev_otp
        with pytest.raises(RuntimeError, match="Shared deployments"):
            conf.validate_auth_startup()
        conf.dev_otp = False
        conf.validate_auth_startup()


def test_no_implicit_staff_and_existing_demo_is_retired(monkeypatch):
    demo = "retired-demo@example.invalid"
    for name in ("admin_email", "admin_phone", "admin_password"):
        monkeypatch.setattr(settings, name, "")
    monkeypatch.setattr(config, "_RETIRED_DEMO_EMAIL", hashlib.sha256(demo.encode()).hexdigest())
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_database(db)
        assert list(db.scalars(select(User))) == []
        db.add_all([
            User(email=demo, phone="237600000010", role="super_admin", full_name="Demo", is_active=True,
                 password_hash=hash_password("fixture-only-1")),
            User(email="owner@example.invalid", phone="237600000011", role="super_admin", full_name="Owner",
                 is_active=True, password_hash=hash_password("fixture-only-2")),
        ])
        db.commit()
        seed_database(db)
        seed_database(db)
        active = dict(db.execute(select(User.email, User.is_active)).all())
        assert active == {demo: False, "owner@example.invalid": True}


def test_published_password_cannot_bootstrap_staff(monkeypatch):
    retired = "synthetic-retired-test-password"
    monkeypatch.setattr(config, "_RETIRED_DEMO_PASSWORDS", {hashlib.sha256(retired.encode()).hexdigest()})
    conf = Settings(_env_file=None, app_env="dev", admin_email="owner@example.invalid", admin_password=retired)
    with pytest.raises(RuntimeError, match="Retired demo staff credentials"):
        conf.validate_auth_startup()
    conf.admin_password = "unrelated-test-password"
    conf.validate_auth_startup()
