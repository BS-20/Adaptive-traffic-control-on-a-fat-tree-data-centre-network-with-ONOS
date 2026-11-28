"""Thin ONOS 2.7 REST client. Standard library only, so it runs inside the Mininet image."""
import base64, json, urllib.error, urllib.request

ONOS_URL = "http://127.0.0.1:8181/onos/v1"
AUTH = base64.b64encode(b"onos:rocks").decode()  # ONOS default login, as in Task 1


class OnosError(RuntimeError):
    pass


class Onos:
    def __init__(self, url=ONOS_URL, app_id="org.dcn.atc"):
        self.url, self.app_id = url, app_id
        self.rules_added = 0     # flow rules this client installed (TC12 scale metric)

    def _call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": "Basic " + AUTH, "Accept": "application/json"}
        if data:  # ONOS answers 415 to a GET that carries a Content-Type
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw, loc = r.read(), r.headers.get("Location", "")
        except urllib.error.HTTPError as e:
            raise OnosError(f"{method} {path}: {e.code} {e.read()[:300]!r}") from None
        return (json.loads(raw) if raw else {}), loc

    def get(self, path):
        return self._call("GET", path)[0]

    def post(self, path, body):
        return self._call("POST", path, body)

    def delete(self, path):
        return self._call("DELETE", path)[0]

    # Flows ---------------------------------------------------------------
    def add_flows(self, rules):
        """Installs rules in one batch. Returns [{'deviceId', 'flowId'}]."""
        if not rules:
            return []
        out = self.post("/flows?appId=" + self.app_id, {"flows": rules})[0]["flows"]
        self.rules_added += len(out)
        return out

    def delete_flow(self, device, flow_id):
        self.delete(f"/flows/{device}/{flow_id}")

    def own_flows(self):
        return [f for f in self.get("/flows")["flows"] if f.get("appId") == self.app_id]

    # Meters --------------------------------------------------------------
    def add_meter(self, device, kbps, burst_kb=None):
        """Creates a drop-band meter (token-bucket policer). Returns the meter id as a string."""
        # ONOS 2.7 rejects a band without burstSize. Default: 200 ms worth of traffic.
        burst = int(burst_kb or max(50, kbps // 5))
        band = {"type": "DROP", "rate": int(kbps), "burstSize": burst, "prec": 0}
        body = {"deviceId": device, "unit": "KB_PER_SEC", "burst": True, "bands": [band]}
        _, loc = self.post(f"/meters/{device}?appId={self.app_id}", body)
        return loc.rstrip("/").rsplit("/", 1)[-1]

    def delete_meter(self, device, meter_id):
        self.delete(f"/meters/{device}/{meter_id}")

    # Config --------------------------------------------------------------
    def set_component(self, component, props):
        self.post(f"/configuration/{component}", props)
