from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import urlopen
from urllib.error import URLError, HTTPError
import json
import os
import subprocess

HOST = "127.0.0.1"
PORT = 8080
API = "http://127.0.0.1:8000"

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>5G Core Management Dashboard</title>
<style>
* { box-sizing: border-box; }
body {
  margin: 0; font-family: Arial, sans-serif;
  background: #f3f6fb; color: #182338;
}
header {
  background: #142746; color: white;
  padding: 25px max(22px, calc((100% - 1100px)/2));
}
header h1 { margin: 0 0 8px; font-size: 25px; }
header p { margin: 0; color: #c8d6ec; }
main { max-width: 1100px; margin: 25px auto; padding: 0 18px; }
.toolbar {
  display: flex; align-items: center; justify-content: space-between;
  gap: 12px; flex-wrap: wrap; margin-bottom: 18px;
}
button {
  background: #1769d2; color: white; border: 0;
  border-radius: 8px; padding: 11px 16px; cursor: pointer;
}
button:hover { background: #1055ae; }
.grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 16px;
}
.card {
  background: white; border: 1px solid #e0e7f0;
  border-radius: 12px; padding: 20px;
  box-shadow: 0 3px 12px #152b4910;
}
.card h2 { font-size: 15px; color: #63718a; margin: 0 0 13px; }
.big { font-size: 25px; font-weight: bold; overflow-wrap: anywhere; }
.muted { color: #66758c; font-size: 13px; margin-top: 8px; }
.pill {
  display: inline-block; padding: 5px 10px; border-radius: 20px;
  font-size: 12px; font-weight: bold;
}
.good { background: #d9f7e7; color: #11683b; }
.bad { background: #ffe2e2; color: #a52323; }
.component {
  display: flex; justify-content: space-between; align-items: center;
  gap: 12px; padding: 14px 0; border-bottom: 1px solid #edf0f5;
}
.component:last-child { border-bottom: 0; }
.component strong { text-transform: uppercase; }
#message { color: #63718a; font-size: 13px; }
footer { text-align: center; color: #7b8798; padding: 25px; font-size: 12px; }
</style>
</head>
<body>
<header>
  <h1>5G Core Management</h1>
  <p>Open5GS lab · Configuration monitoring dashboard</p>
</header>
<main>
  <div class="toolbar">
    <div>
      <strong id="deployment">Loading deployment...</strong>
      <div id="message">Connecting to the local management API...</div>
    </div>
    <button onclick="refreshAll()">Refresh configuration and health</button>
  </div>

  <div class="grid">
    <section class="card">
      <h2>Management API</h2>
      <div id="apiStatus" class="pill">Checking...</div>
      <div class="muted">HTTP endpoint on port 8000</div>
    </section>
    <section class="card">
      <h2>Mobile Country Code (MCC)</h2>
      <div class="big" id="mcc">—</div>
    </section>
    <section class="card">
      <h2>Mobile Network Code (MNC)</h2>
      <div class="big" id="mnc">—</div>
    </section>
    <section class="card">
      <h2>Tracking Area Code (TAC)</h2>
      <div class="big" id="tac">—</div>
    </section>
    <section class="card">
      <h2>SNMP Monitoring</h2>
      <div class="big" id="snmp">—</div>
    </section>
    <section class="card">
      <h2>Polling Interval</h2>
      <div class="big" id="poll">—</div>
      <div class="muted">Configured interval in seconds</div>
    </section>
    <section class="card" style="grid-column: 1 / -1">
      <h2>Live SNMP Metrics</h2>
      <div id="snmpLiveStatus" class="pill">Checking...</div>
      <div class="component">
        <strong>System uptime</strong>
        <span id="snmpUptime">—</span>
      </div>
      <div class="component">
        <strong>Running processes</strong>
        <span id="snmpProcesses">—</span>
      </div>
      <div class="muted" id="snmpUpdated">Waiting for SNMP data...</div>
    </section>
    <section class="card" style="grid-column: 1 / -1">
      <h2>Live Open5GS Service Health</h2>
      <div id="healthSummary" class="muted">Checking systemd service status...</div>
      <div id="liveServices"></div>
      <div class="muted">Live status is read from systemd. It indicates whether a service is running, not whether every 5G network procedure is successful.</div>
    </section>
    <section class="card" style="grid-column: 1 / -1">
      <h2>Configured 5G Core Components</h2>
      <div id="components">Waiting for configuration...</div>
      <div class="muted">
        These are YANG configuration values, not live service-health checks.
      </div>
    </section>
  </div>
</main>
<footer>End-to-End 5G Core Management Prototype · Local lab dashboard</footer>

<script>
async function loadData() {
  const apiStatus = document.getElementById("apiStatus");
  const message = document.getElementById("message");
  apiStatus.textContent = "Checking...";
  apiStatus.className = "pill";
  message.textContent = "Reading configuration from NETCONF/Sysrepo...";

  try {
    const response = await fetch("/api/config", {cache: "no-store"});
    if (!response.ok) throw new Error("API returned HTTP " + response.status);

    const result = await response.json();
    const config = result["open5gs-management:open5gs"];
    if (!config) throw new Error("Expected configuration was not found");

    document.getElementById("deployment").textContent =
      config["deployment-name"] ?? "Unknown deployment";

    document.getElementById("mcc").textContent = config.network.mcc;
    document.getElementById("mnc").textContent = config.network.mnc;
    document.getElementById("tac").textContent = config.network.tac;
    document.getElementById("snmp").textContent =
      config.monitoring["snmp-enabled"] ? "Enabled" : "Disabled";
    document.getElementById("poll").textContent =
      config.monitoring["poll-interval-seconds"] + " s";

    const list = document.getElementById("components");
    list.replaceChildren();
    let components = config.components.component;
    if (!Array.isArray(components)) components = [components];

    for (const component of components) {
      const row = document.createElement("div");
      row.className = "component";

      const details = document.createElement("div");
      const name = document.createElement("strong");
      name.textContent = component.name;
      const description = document.createElement("div");
      description.className = "muted";
      description.textContent = component.description || "";

      details.append(name, description);

      const status = document.createElement("span");
      status.className = "pill " + (component.enabled ? "good" : "bad");
      status.textContent = component.enabled ? "Configured: Enabled" :
                                                "Configured: Disabled";
      row.append(details, status);
      list.append(row);
    }

    apiStatus.textContent = "Connected";
    apiStatus.className = "pill good";
    message.textContent = "Configuration loaded successfully.";
  } catch (error) {
    apiStatus.textContent = "Unavailable";
    apiStatus.className = "pill bad";
    message.textContent = "Could not load configuration: " + error.message;
  }
}
async function loadHealth() {
  const summary = document.getElementById("healthSummary");
  const list = document.getElementById("liveServices");

  summary.textContent = "Checking systemd service status...";
  try {
    const response = await fetch("/api/health", {cache: "no-store"});
    if (!response.ok) throw new Error("Health endpoint returned HTTP " + response.status);
    const result = await response.json();

    list.replaceChildren();
    let running = 0;

    for (const service of result.services) {
      if (service.active) running++;

      const row = document.createElement("div");
      row.className = "component";

      const name = document.createElement("strong");
      name.textContent = service.name.toUpperCase();

      const status = document.createElement("span");
      status.className = "pill " + (service.active ? "good" : "bad");
      status.textContent = service.status;

      row.append(name, status);
      list.append(row);
    }

    summary.textContent =
      running + " of " + result.services.length + " services active";
  } catch (error) {
    summary.textContent = "Could not retrieve live health: " + error.message;
  }
}

async function loadSnmp() {
  const status = document.getElementById("snmpLiveStatus");
  const uptime = document.getElementById("snmpUptime");
  const processes = document.getElementById("snmpProcesses");
  const updated = document.getElementById("snmpUpdated");

  try {
    const response = await fetch("/api/snmp", {cache: "no-store"});
    const result = await response.json();
    if (!response.ok || !result.ok) {
      throw new Error(result.error || "SNMP query failed");
    }

    status.textContent = "Connected";
    status.className = "pill good";
    uptime.textContent = result.uptime;
    processes.textContent = result.running_processes;
    updated.textContent = "SNMP query succeeded just now.";
  } catch (error) {
    status.textContent = "Unavailable";
    status.className = "pill bad";
    uptime.textContent = "—";
    processes.textContent = "—";
    updated.textContent = "SNMP query failed: " + error.message;
  }
}

function refreshAll() {
  loadData();
  loadHealth();
  loadSnmp();
}

loadData();
loadHealth();
loadSnmp();
</script>
</body>
</html>"""

class DashboardHandler(BaseHTTPRequestHandler):
    def respond(self, status, content_type, body):
        body = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/dashboard"):
            self.respond(200, "text/html; charset=utf-8", HTML)
            return

        if self.path == "/api/health":
            units = [
                ("amf", "open5gs-amfd.service"),
                ("ausf", "open5gs-ausfd.service"),
                ("bsf", "open5gs-bsfd.service"),
                ("hss", "open5gs-hssd.service"),
                ("mme", "open5gs-mmed.service"),
                ("nrf", "open5gs-nrfd.service"),
                ("nssf", "open5gs-nssfd.service"),
                ("pcf", "open5gs-pcfd.service"),
                ("pcrf", "open5gs-pcrfd.service"),
                ("scp", "open5gs-scpd.service"),
                ("sepp", "open5gs-seppd.service"),
                ("sgwc", "open5gs-sgwcd.service"),
                ("sgwu", "open5gs-sgwud.service"),
                ("smf", "open5gs-smfd.service"),
                ("udm", "open5gs-udmd.service"),
                ("udr", "open5gs-udrd.service"),
                ("upf", "open5gs-upfd.service"),
            ]
            services = []
            for name, unit in units:
                try:
                    check = subprocess.run(
                        ["systemctl", "is-active", unit],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        check=False
                    )
                    status = check.stdout.strip() or "unknown"
                    if check.returncode not in (0, 3, 4) and not status:
                        status = "unknown"
                except (subprocess.TimeoutExpired, OSError):
                    status = "unknown"

                services.append({
                    "name": name,
                    "unit": unit,
                    "status": status,
                    "active": status == "active"
                })

            body = json.dumps({"services": services})
            self.respond(200, "application/json", body)
            return

        if self.path == "/api/snmp":
            community_file = os.path.expanduser(
                "~/.config/5g-core-management/snmp-community"
            )
            try:
                with open(community_file, "r", encoding="utf-8") as f:
                    community = f.read().strip()
                if not community:
                    raise ValueError("SNMP community file is empty")

                def query_snmp(oid):
                    result = subprocess.run(
                        [
                            "snmpget", "-v2c", "-c", community,
                            "-Oqv", "-t", "2", "-r", "1",
                            "127.0.0.1", oid
                        ],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        check=False
                    )
                    if result.returncode != 0:
                        raise RuntimeError("SNMP query did not succeed")
                    return result.stdout.strip()

                uptime = query_snmp("1.3.6.1.2.1.1.3.0")
                processes = query_snmp("1.3.6.1.2.1.25.1.6.0")
                self.respond(200, "application/json", json.dumps({
                    "ok": True,
                    "uptime": uptime,
                    "running_processes": processes
                }))
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
                self.respond(503, "application/json", json.dumps({
                    "ok": False,
                    "error": "SNMP metrics unavailable; check agent and credentials"
                }))
            return

        if self.path == "/api/config":
            try:
                with urlopen(
                    API + "/restconf/data/open5gs-management:open5gs",
                    timeout=20
                ) as response:
                    body = response.read()
                self.respond(200, "application/yang-data+json", body)
            except (URLError, HTTPError, TimeoutError, OSError) as exc:
                print("Backend request failed:", type(exc).__name__)
                self.respond(
                    502, "application/json",
                    json.dumps({"error": "Management API unavailable"})
                )
            return

        self.respond(
            404, "application/json",
            json.dumps({"error": "Not found"})
        )

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

if __name__ == "__main__":
    print(f"Dashboard: http://{HOST}:{PORT}")
    print("Keep this terminal open while using the dashboard.")
    HTTPServer((HOST, PORT), DashboardHandler).serve_forever()
