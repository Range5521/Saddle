import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from saddle.scanner import report, scan
from saddle.store import connect, run


class ScannerTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "repo"
        self.root.mkdir()
        env = patch.dict(os.environ, SADDLE_HOME=tmp.name+"/state", SADDLE_EXCLUDE="private")
        env.start()
        self.addCleanup(env.stop)

    def file(self, name, source):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf8")

    def test_python_uses_and_test_imports(self):
        self.file("api/pyproject.toml", """[project]
requires-python=">=3.12"
dependencies=["fastapi>=0.115", "psycopg[binary]==3.2.0"]
[project.optional-dependencies]
test=["redis==5"]
""")
        self.file("api/main.py", """from fastapi import FastAPI as App
app = App()
import psycopg
psycopg.connect("do-not-send")
# import django
""")
        self.file("api/tests/test_cache.py","from redis import Redis")
        self.file("web/requirements.txt","Django==5.1\nmysqlclient==2.2.4")
        self.file("web/settings.py",'ENGINE = "django.db.backends.mysql"\nimport django')
        facts=scan(self.root)
        self.assertEqual(facts["Python"]["versions"],[">=3.12"])
        self.assertEqual(facts["FastAPI"]["versions"],[">=0.115"])
        self.assertIn("usage",facts["FastAPI"]["modules"]["api"]["kinds"])
        self.assertEqual(list(facts["Django"]["modules"]),["web"])
        self.assertFalse(facts["Redis"]["used"])
        for service in ("PostgreSQL","MySQL"):
            self.assertEqual(facts[service]["versions"],[])
            self.assertTrue(facts[service]["used"])
        self.assertNotIn("do-not-send",json.dumps(facts))

    def test_monorepo(self):
        self.file("package.json",'{"workspaces":["apps/*"],"engines":{"node":">=20"}}')
        self.file("apps/ui/package.json",'{"dependencies":{"vue":"^3.5.0"},"devDependencies":{"typescript":"~5.6"}}')
        self.file("apps/ui/Form.vue",'<script setup lang="ts">import { ref } from "vue"</script>')
        self.file("apps/admin/package.json",'{"dependencies":{"react":"^19","vue":"^2.7"}}')
        self.file("apps/admin/main.tsx",'import React from "react"')
        self.file("apps/backend/package.json",'{"dependencies":{"pg":"8.0.0"}}')
        self.file("apps/backend/app.js",'const db=require("pg"); import fs from "node:fs"')
        self.file("apps/backend/package-lock.json",'{"packages":{"node_modules/ioredis":{"version":"5.0.0"}}}')
        snapshot=lambda:{p.relative_to(self.root):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        before=snapshot()
        facts=scan(self.root)
        self.assertEqual(before,snapshot())
        for name in ("Vue","React","JavaScript","TypeScript","Node.js","PostgreSQL"):
            self.assertTrue(facts[name]["used"],name)
        self.assertFalse(facts["Redis"]["used"])
        self.assertFalse(facts["Vue"]["modules"]["apps/admin"]["used"])
        self.assertEqual(facts["Vue"]["modules"]["apps/ui"]["versions"],["^3.5.0"])
        self.assertEqual(facts,scan(self.root))

    def test_maven(self):
        self.file("pom.xml", """<project xmlns="urn:example">
<groupId>org.demo</groupId><artifactId>parent</artifactId>
<properties><java.version>21</java.version><pg.version>42.7</pg.version></properties>
</project>""")
        self.file("orders/pom.xml", """<project>
<parent><groupId>org.demo</groupId><artifactId>parent</artifactId></parent>
<dependencies><dependency><groupId>org.springframework.boot</groupId>
<artifactId>spring-boot-starter-web</artifactId><version>3.4</version></dependency>
<dependency><artifactId>postgresql</artifactId><version>${pg.version}</version></dependency></dependencies>
</project>""")
        self.file("orders/src/App.java","@SpringBootApplication class App { StringRedisTemplate t; /* RabbitTemplate */ }")
        self.file("orders/src/application.yml","url: jdbc:postgresql://private.company/db?password=secret")
        facts=scan(self.root)
        self.assertEqual(facts["Java"]["modules"]["orders"]["versions"],["21"])
        self.assertEqual(facts["Spring Boot"]["versions"],["3.4"])
        self.assertEqual(facts["PostgreSQL"]["evidence"][0]["clientVersion"],"42.7")
        self.assertNotIn("private.company",json.dumps(facts))
        self.assertNotIn("RabbitMQ",facts)

    def test_partial_and_excluded(self):
        self.file("bad/pom.xml","<project>")
        self.file("bad/package.json","{")
        self.file("broken.py","import ?")
        self.file("good/example.js", """const example = "require('redis')";""")
        for directory in ("node_modules",".venv","private","target","build"):
            self.file(directory+"/ignored.py","import redis")
        self.file("good/main.js",'// require("ioredis")\nimport db from "mysql2/promise"')
        result=report(self.root)
        self.assertEqual(len(result["warnings"]),3)
        self.assertNotIn("Redis",result["facts"])
        self.assertTrue(result["facts"]["MySQL"]["used"])

    def test_model_boundary_and_module_change(self):
        self.file("backend/requirements.txt","fastapi==0.111\nredis @ https://secret.invalid/redis")
        self.file("backend/main.py",'import fastapi\npassword="unrelated"')
        db=connect()
        self.addCleanup(db.close)
        run(db,"scan",str(self.root))
        with patch("saddle.store.model",return_value={}) as mock:
            run(db,"recommend",str(self.root))
            payload=json.dumps(mock.call_args.args[1])
            self.assertNotIn("secret.invalid",payload)
            self.assertNotIn("unrelated",payload)
        self.file("backend/requirements.txt","fastapi==0.112")
        self.assertIn("FastAPI",run(db,"check",str(self.root)))
        self.assertEqual(run(db,"show",str(self.root))["facts"]["FastAPI"]["versions"],["==0.111"])
