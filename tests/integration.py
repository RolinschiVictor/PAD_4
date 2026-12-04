"""Run HTTP tests against the Lab 3 services and fresh MongoDB/Redis instances."""

import argparse
import http.client
import json
import os
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from urllib.parse import urlencode
from uuid import uuid4
from xml.etree import ElementTree

from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://localhost:4173"
HOST = "127.0.0.1"
SNAPSHOT = "1.0.0-SNAPSHOT"


def mongo_precision(document):
    created_at = datetime.fromisoformat(document["createdAt"])
    return {**document, "createdAt": created_at.isoformat(timespec="milliseconds")}


def request(port, method, path, body=None, headers=None):
    connection = http.client.HTTPConnection(HOST, port, timeout=15)
    headers = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body)
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        try:
            data = json.loads(payload) if payload else None
        except ValueError:
            data = payload.decode(errors="replace")
        return response.status, data, {k.lower(): v for k, v in response.getheaders()}
    finally:
        connection.close()


class WorkflowTests(unittest.TestCase):
    def api(self, method, path, body=None, headers=None):
        return request(self.proxy, method, path, body, headers)

    def fixture(self, user_id, text):
        status, post, _ = self.api("POST", "/api/posts", {"userId": user_id, "text": text})
        self.assertEqual(201, status, post)
        return post

    def test_creates_author_and_refreshes_the_users_list(self):
        status, _, headers = self.api("OPTIONS", "/api/users", headers={
            "Origin": ORIGIN, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        self.assertEqual(200, status)
        self.assertEqual(ORIGIN, headers.get("access-control-allow-origin"))
        denied, _, _ = self.api("OPTIONS", "/api/users", headers={
            "Origin": "https://other.example", "Access-Control-Request-Method": "POST",
        })
        self.assertEqual(403, denied)
        self.assertEqual((200, []), self.api("GET", "/api/users")[:2])

        status, user, headers = self.api("POST", "/api/users",
            {"username": "Autor PAD", "email": "autor@example.test"}, {"Origin": ORIGIN})
        self.assertEqual(201, status, user)
        self.assertEqual(ORIGIN, headers.get("access-control-allow-origin"))
        self.assertEqual("Autor PAD", user["username"])
        self.assertEqual("autor@example.test", user["email"])
        status, users, _ = self.api("GET", "/api/users")
        self.assertEqual(200, status)
        self.assertEqual([mongo_precision(user)], [mongo_precision(item) for item in users])
        status, read_user, _ = self.api("GET", f"/api/users/{user['id']}")
        self.assertEqual(200, status)
        self.assertEqual(mongo_precision(user), mongo_precision(read_user))
        matches = [db.users.find_one({"_id": ObjectId(user["id"])}) for db in self.databases]
        self.assertEqual(["autor@example.test"], [doc["email"] for doc in matches if doc])
        self.assertEqual(["Autor PAD"], [doc["username"] for doc in matches if doc])

    def test_rejects_incomplete_author_without_writing_to_mongodb(self):
        status, error, _ = self.api("POST", "/api/users", {"username": "Autor incomplet"})
        self.assertEqual(400, status, error)
        self.assertEqual("username and email required", error["error"])
        for database in self.databases:
            self.assertIsNone(database.users.find_one({"username": "Autor incomplet"}))

    def test_publishes_post_on_the_expected_shard_and_records_changelog(self):
        status, instances, _ = request(self.discovery, "GET", "/registry/services/dw")
        self.assertEqual(200, status, instances)
        self.assertEqual({"1", "2", "3"}, {instance["blocId"] for instance in instances})

        post = self.fixture("a", "Mesaj din testul PAD")
        self.assertEqual(("a", "Mesaj din testul PAD", 0), (post["userId"], post["text"], post["likesCount"]))
        post_id = ObjectId(post["id"])
        shard_one, shard_two, shard_three = self.databases
        stored = shard_two.posts.find_one({"_id": post_id})
        self.assertIsNotNone(stored)
        self.assertEqual(("a", post["text"], 0), (stored["userId"], stored["text"], stored["likesCount"]))
        self.assertIsNone(shard_one.posts.find_one({"_id": post_id}))
        self.assertIsNone(shard_three.posts.find_one({"_id": post_id}))

        status, changes, _ = request(self.dw_ports[1], "GET", "/sync/updates/post?since=1970-01-01T00%3A00%3A00Z")
        self.assertEqual(200, status, changes)
        change = next(entry for entry in changes["updates"] if entry["entityId"] == post["id"])
        self.assertEqual("CREATE", change["operation"])
        self.assertEqual(post["text"], json.loads(change["data"])["text"])

    def test_filters_posts_by_author_and_preserves_pagination(self):
        # Both authors are on bloc 2. Shard routing alone cannot filter the result.
        author = "a +"
        self.fixture(author, "Prima postare")
        second = self.fixture(author, "A doua postare")
        self.fixture("g", "Postarea celuilalt autor")
        path = "/api/posts?" + urlencode({"page": 0, "size": 1, "userId": author})
        status, feed, _ = self.api("GET", path)
        self.assertEqual(200, status, feed)
        self.assertEqual([second["id"]], [post["id"] for post in feed])
        xml_headers = {"Accept": "application/xml"}
        status, feed, headers = self.api("GET", path, headers=xml_headers)
        self.assertEqual(200, status, feed)
        self.assertEqual("application/xml", headers["content-type"].split(";")[0])
        self.assertEqual(second["id"], ElementTree.fromstring(feed).findtext("item/id"))
        path = "/api/posts?" + urlencode({"page": 2, "size": 1, "userId": author})
        self.assertEqual((200, []), self.api("GET", path)[:2])
        status, feed, _ = self.api("GET", path, headers=xml_headers)
        self.assertEqual(200, status, feed)
        self.assertEqual([], ElementTree.fromstring(feed).findall("item"))

    def test_reads_and_likes_a_post_by_id_and_checks_for_missing_posts(self):
        post = self.fixture("b", "Postare pe blocul trei")
        path = f"/api/posts/{post['id']}"
        status, read_post, _ = self.api("GET", path)
        self.assertEqual(200, status)
        self.assertEqual(mongo_precision(post), mongo_precision(read_post))
        like_path = path + "/like?" + urlencode({"userId": post["userId"]})
        status, _, headers = self.api("OPTIONS", like_path, headers={
            "Origin": ORIGIN, "Access-Control-Request-Method": "PATCH",
        })
        self.assertEqual(200, status)
        self.assertEqual(ORIGIN, headers.get("access-control-allow-origin"))
        self.assertEqual((204, None), self.api("PATCH", like_path, headers={"Origin": ORIGIN})[:2])
        status, updated, _ = self.api("GET", path)
        self.assertEqual(200, status)
        self.assertEqual(1, updated["likesCount"])
        stored = self.databases[2].posts.find_one({"_id": ObjectId(post["id"])})
        self.assertEqual(1, stored["likesCount"])
        self.assertEqual(404, self.api("GET", "/api/posts/000000000000000000000000")[0])


def wait_for(description, probe, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if probe():
                return
        except (OSError, ValueError, http.client.HTTPException, PyMongoError):
            pass
        time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for {description}")


def reserve_ports(count):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for sock in sockets:
            sock.bind((HOST, 0))
        return [sock.getsockname()[1] for sock in sockets]


@contextmanager
def run_process(command, logs, name, env=None):
    with (logs / f"{name}.log").open("wb") as output:
        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT, env=env)
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


@contextmanager
def compose_dependencies():
    project = "pad4-test-" + uuid4().hex[:12]
    compose = ["docker", "compose", "-f", str(ROOT / "tests/compose.yml"), "-p", project]
    try:
        subprocess.run([*compose, "up", "-d"], check=True)
        yield tuple(
            int(subprocess.check_output([*compose, "port", service, str(port)], text=True).strip().rsplit(":", 1)[1])
            for service, port in [("mongo", 27017), ("redis", 6379)]
        )
    finally:
        subprocess.run([*compose, "down", "--volumes"], check=True)


def redis_ready(port):
    with socket.create_connection((HOST, port), timeout=2) as client:
        client.sendall(b"*1\r\n$4\r\nPING\r\n")
        return client.recv(64).startswith(b"+PONG")


def run(args, logs):
    with ExitStack() as stack:
        if args.mongod:
            mongo_port, redis_port, *ports = reserve_ports(7)
            data = logs / "mongo-data"
            data.mkdir()
            stack.enter_context(run_process(
                [args.mongod, "--dbpath", str(data), "--bind_ip", HOST, "--port", str(mongo_port)], logs, "mongo"))
            stack.enter_context(run_process(
                [args.redis_server, "--bind", HOST, "--port", str(redis_port), "--save", "", "--appendonly", "no"],
                logs, "redis"))
        else:
            mongo_port, redis_port = stack.enter_context(compose_dependencies())
            ports = reserve_ports(5)

        mongo_uri = f"mongodb://{HOST}:{mongo_port}"
        mongo = stack.enter_context(MongoClient(mongo_uri, serverSelectionTimeoutMS=1000))
        wait_for("MongoDB", lambda: mongo.admin.command("ping")["ok"] == 1)
        wait_for("Redis", lambda: redis_ready(redis_port))
        discovery, proxy, *dw_ports = ports
        database_names = [f"lab4_test_shard_{n}" for n in range(1, 4)]

        def start(module, name, port, **settings):
            jar = ROOT / module / "target" / f"{module}-{SNAPSHOT}.jar"
            if not jar.is_file():
                raise RuntimeError(f"Missing {jar}. Run mvn package -DskipTests first.")
            env = {**os.environ, **settings, "SERVER_PORT": str(port), "SERVER_ADDRESS": HOST}
            stack.enter_context(run_process([args.java, "-Xmx256m", "-jar", str(jar)], logs, name, env))

        start("discovery-service", "discovery", discovery)
        wait_for("Discovery", lambda: request(discovery, "GET", "/health")[0] == 200)
        discovery_url = f"http://{HOST}:{discovery}"
        for index, (port, database) in enumerate(zip(dw_ports, database_names), start=1):
            start("dw-service", f"dw-{index}", port,
                  INSTANCE_ID=f"dw-{index}", BLOC_ID=str(index), ROLE="primary", K8S_SERVICE_NAME=HOST,
                  MONGO_URI=f"{mongo_uri}/{database}", DISCOVERY_URL=discovery_url)
        start("smart-proxy", "proxy", proxy, REDIS_HOST=HOST, REDIS_PORT=str(redis_port),
              DISCOVERY_URL=discovery_url, LAB4_CORS_ORIGIN=ORIGIN)

        def services_ready():
            status, health, _ = request(proxy, "GET", "/health")
            return status == 200 and health["healthyBackends"] == 3 and all(
                request(port, "GET", "/ready")[0] == 200 for port in dw_ports
            )

        wait_for("Smart Proxy and the three DW instances", services_ready)
        WorkflowTests.proxy = proxy
        WorkflowTests.discovery = discovery
        WorkflowTests.dw_ports = dw_ports
        WorkflowTests.databases = [mongo[name] for name in database_names]
        suite = (unittest.TestSuite([WorkflowTests(args.test)]) if args.test
                 else unittest.defaultTestLoader.loadTestsFromTestCase(WorkflowTests))
        passed = unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
        if passed and args.demo_mcp:
            env = {**os.environ, "PYTHONIOENCODING": "utf-8",
                   "MCP_PROXY_URL": f"http://{HOST}:{proxy}",
                   "MCP_DISCOVERY_URL": f"http://{HOST}:{discovery}",
                   "MCP_DW_URL": f"http://{HOST}:{dw_ports[0]}"}
            subprocess.run([sys.executable, str(ROOT / "mcp-server/demo.py")], env=env, check=True)
        return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="java")
    parser.add_argument("--mongod", help="Path to a local MongoDB executable")
    parser.add_argument("--redis-server", help="Path to a local Redis executable")
    parser.add_argument("--test", choices=unittest.defaultTestLoader.getTestCaseNames(WorkflowTests),
                        help="Run one HTTP integration test.")
    parser.add_argument("--demo-mcp", action="store_true", help="Run the MCP demo before tearing down the test API")
    args = parser.parse_args()
    if bool(args.mongod) != bool(args.redis_server):
        parser.error("--mongod and --redis-server must be specified together")
    with TemporaryDirectory(prefix="pad4-integration-") as directory:
        logs = Path(directory)
        success = False
        try:
            success = run(args, logs)
        finally:
            if not success:
                for file in sorted(logs.glob("*.log")):
                    print(f"\n--- {file.name} ---\n" + file.read_text(errors="replace")[-6000:], flush=True)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
