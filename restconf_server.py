from getpass import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import json

from ncclient import manager

HOST = "127.0.0.1"
PORT = 8000
NETCONF_HOST = "127.0.0.1"
NETCONF_PORT = 830
USERNAME = "vinay"

NS = "urn:example:open5gs:management"
NETCONF_NS = "urn:ietf:params:xml:ns:netconf:base:1.0"

def xml_to_json(element):
    children = list(element)

    if not children:
        value = (element.text or "").strip()
        name = element.tag.split("}")[-1]

        if name in ("enabled", "snmp-enabled"):
            return value.lower() == "true"

        if name in ("tac", "poll-interval-seconds"):
            return int(value)

        return value

    result = {}

    for child in children:
        name = child.tag.split("}")[-1]
        value = xml_to_json(child)

        if name in result:
            if not isinstance(result[name], list):
                result[name] = [result[name]]
            result[name].append(value)
        else:
            result[name] = value

    return result


class RestconfHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def respond(self, status, payload):
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/yang-data+json"
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path

        if path == "/health":
            self.respond(200, {"status": "ok"})
            return

        expected = (
            "/restconf/data/open5gs-management:open5gs"
        )

        if path != expected:
            self.respond(404, {"error": "Resource not found"})
            return

        try:
            with manager.connect(
                host=NETCONF_HOST,
                port=NETCONF_PORT,
                username=USERNAME,
                password=NETCONF_PASSWORD,
                hostkey_verify=False,
                allow_agent=False,
                look_for_keys=False,
                timeout=15,
                device_params={"name": "default"}
            ) as session:

                reply = session.get_config(
                    source="running",
                    filter=(
                        "subtree",
                        f'<open5gs xmlns="{NS}"/>'
                    )
                )

            root = ET.fromstring(reply.data_xml)
            data_tag = f"{{{NETCONF_NS}}}data"
            data = root if root.tag == data_tag else root.find(data_tag)

            if data is None:
                self.respond(502, {"error": "Invalid NETCONF response"})
                return
            node = data.find(f"{{{NS}}}open5gs")

            if node is None:
                self.respond(404, {"error": "Configuration not found"})
                return

            result = {
                "open5gs-management:open5gs": xml_to_json(node)
            }
            self.respond(200, result)

        except Exception as exc:
            print(f"RESTCONF request failed: {type(exc).__name__}")
            self.respond(502, {"error": "NETCONF backend failed"})


if __name__ == "__main__":
    NETCONF_PASSWORD = getpass(
        "Ubuntu password for NETCONF user vinay: "
    )

    print(f"Starting local API at http://{HOST}:{PORT}")
    HTTPServer((HOST, PORT), RestconfHandler).serve_forever()
