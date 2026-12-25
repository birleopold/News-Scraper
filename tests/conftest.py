"""Fixtures: a fresh app and logged-in client on a temporary database."""
import pytest
from ugwatch.app import create_app


@pytest.fixture(autouse=True)
def no_award_download(monkeypatch):
    monkeypatch.setattr('ugwatch.service.refresh_awards',lambda path:0)      # tests never use the network
    monkeypatch.setattr('ugwatch.service.check_for_update',lambda path:None)


@pytest.fixture
def app(tmp_path):
    app=create_app(tmp_path/'test.sqlite3');app.config['TESTING']=True
    return app


@pytest.fixture
def client(app):
    c=app.test_client();c.get('/')
    with c.session_transaction() as s: c.csrf=s['csrf']
    return c
