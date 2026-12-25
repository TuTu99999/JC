from test_accounts import client, sign_in  # noqa: F401


def test_audit_events_filter_and_page_on_the_server_with_actor_names(client):  # noqa: F811
    admin = sign_in(client, "admin")
    project = client.post("/projects", headers=admin, json={"name": "Audit filter"}).json()
    for _ in range(3):
        assert client.post("/auth/logout", headers=sign_in(client, "developer")).status_code == 204

    def events(**params):
        response = client.get("/audit-events", headers=admin, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    logins = events(prefix="auth.", query="developer")
    assert logins and {event["actor_username"] for event in logins} == {"developer"}
    assert {event["action"] for event in logins} <= {"auth.login", "auth.logout"}
    created = events(prefix=["auth.", "project."], project_id=project["id"])
    assert [event["action"] for event in created] == ["project.create"]
    assert created[0]["actor_username"] == "admin"
    first, second = events(limit=1), events(limit=1, offset=1)
    assert first[0]["id"] != second[0]["id"] and int(first[0]["id"]) > int(second[0]["id"])
    assert events(since=first[0]["created_at"] + 10) == []
    assert events(query="100%_") == []
