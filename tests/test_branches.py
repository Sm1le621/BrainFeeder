"""Chat branches: edited questions and second answers live next to the old ones."""

import pytest
from sqlalchemy import inspect, text

from brainfeeder.api_client import ApiClient
from brainfeeder.db.local import open_local_db
from brainfeeder.local_backend import LocalApi
from brainfeeder.services import ServiceError
from test_guest import guest_env  # noqa: F401  (fixture)


@pytest.fixture(params=["local", "server"])
def api(request):
    """Guest database and the real server: the same behaviour."""
    if request.param == "local":
        return LocalApi(request.getfixturevalue("guest_env") / "b.db")
    request.getfixturevalue("db")
    client = ApiClient(request.getfixturevalue("live_server"))
    client.token = client.register("brancher", "b@example.com", "password123")[0]
    return client


def shown(messages):
    return [m.content for m in messages]


def test_branches(api):
    c = api.create_chat().id
    q1 = api.add_message(c, "user", "q1")
    a1 = api.add_message(c, "assistant", "a1", "echo", "e", 1, 10, 5, 0.25)
    api.add_message(c, "user", "q2")
    # another answer to q1: the old one and what followed stay in the other branch
    a1b = api.add_message(c, "assistant", "a1b", "echo", "e", 1, 20, 5, 0.5, parent_id=q1.id)
    assert a1b.siblings == [a1.id, a1b.id]
    assert shown(api.get_messages(c)) == ["q1", "a1b"]
    assert api.get_messages(c)[1].siblings == [a1.id, a1b.id]
    # back to the first answer, down to the end of its branch; a new message continues it
    assert shown(api.select_branch(c, a1.id)) == ["q1", "a1", "q2"]
    api.add_message(c, "assistant", "a2")
    assert shown(api.get_messages(c)) == ["q1", "a1", "q2", "a2"]
    # an edited first message starts a new root
    edited = api.add_message(c, "user", "q1 edited", parent_id=0)
    assert edited.siblings == [q1.id, edited.id] and shown(api.get_messages(c)) == ["q1 edited"]
    assert shown(api.select_branch(c, q1.id)) == ["q1", "a1b"]      # the newest answer of q1
    # spending counts every branch
    info = api.get_chat(c)
    assert (info.tokens, info.cost_usd, info.title) == (40, 0.75, "q1")
    other = api.create_chat().id
    for call in (lambda: api.select_branch(other, q1.id), lambda: api.add_message(other, "user", "x", parent_id=q1.id)):
        with pytest.raises(ServiceError) as e:
            call()
        assert e.value.code == "not_found"
    api.delete_chat(c)
    assert [x.id for x in api.list_chats()] == [other]


def test_old_guest_chats_become_one_branch(guest_env):  # noqa: F811
    path = guest_env / "old.db"
    api = LocalApi(path)
    first, second = api.create_chat().id, api.create_chat().id
    for c, t in ((first, "1"), (second, "x"), (first, "2"), (first, "3"), (second, "y")):
        api.add_message(c, "user", t)
    engine = open_local_db(path)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE messages DROP COLUMN parent_id"))
        conn.execute(text("ALTER TABLE chats DROP COLUMN active_leaf_id"))
    api = LocalApi(path)
    assert "parent_id" in {c["name"] for c in inspect(open_local_db(path)).get_columns("messages")}
    assert shown(api.get_messages(first)) == ["1", "2", "3"] and shown(api.get_messages(second)) == ["x", "y"]
    assert all(m.siblings == [m.id] for m in api.get_messages(first))
