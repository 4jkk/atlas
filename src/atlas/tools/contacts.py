"""Look up phone numbers in the connected Google Contacts account."""
import httpx2

from atlas.gmail import CONTACTS_SCOPE, GoogleConnection, MailError


SEARCH_URL = "https://people.googleapis.com/v1/people:searchContacts"


def search_phone_numbers(name: str):
    name = " ".join(name.split())
    if not name or len(name) > 120:
        return {"status": "invalid_query", "message": "Provide one person's name."}

    def search(client, credentials):
        headers = {"Authorization": f"Bearer {credentials.token}"}
        params = {"readMask": "names,phoneNumbers", "pageSize": 8}
        warmup = client.get(SEARCH_URL, headers=headers, params={**params, "query": ""})
        warmup.raise_for_status()
        response = client.get(SEARCH_URL, headers=headers, params={**params, "query": name})
        response.raise_for_status()
        matches = []
        for result in response.json().get("results", []):
            person = result.get("person", {})
            names = person.get("names", [])
            if not names:
                continue
            display_name = names[0].get("displayName")
            if display_name:
                matches.append((display_name, person.get("phoneNumbers", [])))

        exact = [match for match in matches if match[0].casefold() == name.casefold()]
        if exact:
            matches = exact
        if not matches:
            return {"status": "not_found"}
        if len(matches) > 1:
            return {"status": "ambiguous", "matches": [display_name for display_name, _ in matches]}
        display_name, numbers = matches[0]
        return {"status": "ok", "name": display_name, "phone_numbers": [
            {"number": number["value"], "type": number.get("formattedType") or number.get("type")}
            for number in numbers if number.get("value")
        ]}

    try:
        return GoogleConnection().fetch(CONTACTS_SCOPE, search)
    except MailError as exc:
        cause = exc.__cause__
        if isinstance(cause, httpx2.HTTPStatusError) and cause.response.status_code == 403:
            return {"status": "unavailable", "message": "Enable the Google People API and update Google access in /connect."}
        return {"status": "unavailable", "message": str(exc)}
