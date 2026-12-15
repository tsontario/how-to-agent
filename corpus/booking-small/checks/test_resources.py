import pytest

from helpers import ID, refused, unique


@pytest.mark.req("R-001")
def test_a_created_resource_is_returned_with_an_id(api):
    name = unique("Projector")
    response = api.post("/resources", json={"name": name})
    assert response.status_code == 201
    assert response.json()["name"] == name
    assert ID.match(response.json()["id"])


@pytest.mark.req("R-001")
def test_resource_ids_are_never_reused(api):
    ids = [api.resource()["id"] for _ in range(5)]
    assert len(set(ids)) == 5


@pytest.mark.req("R-001")
def test_whitespace_around_a_name_is_removed(api):
    name = unique("Atrium")
    response = api.post("/resources", json={"name": f"  \t{name}  "})
    assert response.status_code == 201
    assert response.json()["name"] == name


@pytest.mark.req("R-001")
def test_a_name_may_be_100_characters_once_trimmed(api):
    name = unique("x").ljust(100, "x")
    response = api.post("/resources", json={"name": f"   {name}   "})
    assert response.status_code == 201
    assert response.json()["name"] == name


@pytest.mark.req("R-001")
@pytest.mark.parametrize("name", ["", "    ", "long"], ids=["empty", "blank", "101 characters"])
def test_a_name_of_the_wrong_length_is_refused(api, name):
    if name == "long":
        name = unique("y").ljust(101, "y")
    refused(api.post("/resources", json={"name": name}), 422, "invalid_name")


@pytest.mark.req("R-001")
def test_fields_the_interface_does_not_define_are_ignored(api):
    name = unique("Lab")
    response = api.post("/resources", json={"name": name, "id": "mine", "colour": "green"})
    assert response.status_code == 201
    assert response.json()["name"] == name
    assert response.json()["id"] != "mine"


@pytest.mark.req("R-002")
@pytest.mark.parametrize("change", [str, str.upper, str.lower, lambda name: f"  {name} "],
                         ids=["same", "upper case", "lower case", "with whitespace"])
def test_a_name_in_use_is_refused(api, change):
    name = api.resource("Board Room")["name"]
    refused(api.post("/resources", json={"name": change(name)}), 409, "name_taken")


@pytest.mark.req("R-003")
def test_a_resource_can_be_fetched_by_id(api):
    resource = api.resource()
    assert api.see_resource(resource) == resource


@pytest.mark.req("R-003")
def test_resources_are_listed_by_name_ignoring_case(api):
    token = unique("").strip()
    for label in ("bravo", "Alpha", "Charlie", "alpha two"):
        assert api.post("/resources", json={"name": f"{token} {label}"}).status_code == 201
    names = [resource["name"] for resource in api.resources()]
    assert [name for name in names if name.startswith(token)] == [
        f"{token} Alpha", f"{token} alpha two", f"{token} bravo", f"{token} Charlie"]
    assert names == sorted(names, key=str.lower)


@pytest.mark.req("R-003")
def test_the_list_holds_each_resource_as_it_is_fetched(api):
    resource = api.resource()
    assert resource in api.resources()
