"""Read declarations only. No package installation, interpolation of env, or build."""
import json
import re
import tomllib
import xml.etree.ElementTree as ET

PYTHON = {
    "fastapi":"FastAPI", "django":"Django", "redis":"Redis", "django-redis":"Redis",
    "pymysql":"MySQL", "mysqlclient":"MySQL", "mysql-connector-python":"MySQL",
    "psycopg":"PostgreSQL", "psycopg2":"PostgreSQL", "psycopg2-binary":"PostgreSQL",
    "asyncpg":"PostgreSQL", "pika":"RabbitMQ",
}
NODE = {
    "react":"React", "vue":"Vue", "typescript":"TypeScript",
    "mysql":"MySQL", "mysql2":"MySQL", "pg":"PostgreSQL", "postgres":"PostgreSQL",
    "redis":"Redis", "ioredis":"Redis", "amqplib":"RabbitMQ",
}
JVM = {
    "mysql-connector-java":"MySQL", "mysql-connector-j":"MySQL", "postgresql":"PostgreSQL",
    "spring-boot-starter-data-redis":"Redis", "spring-boot-starter-data-redis-reactive":"Redis",
    "jedis":"Redis", "lettuce-core":"Redis", "redisson":"Redis",
    "spring-rabbit":"RabbitMQ", "spring-boot-starter-amqp":"RabbitMQ", "amqp-client":"RabbitMQ",
}
SERVICES = {"Redis","MySQL","PostgreSQL","RabbitMQ"}


def version(value):
    # Drop dependency URLs, local paths, credentials and unresolved placeholders.
    if isinstance(value,str) and re.fullmatch(r"[v\d.*~^<>=!,| +\-x]{1,64}",value.strip()):
        return value.strip()
    return ""


def python_manifest(name, source, add):
    def requirement(spec, kind, line=None):
        if not isinstance(spec,str):
            return
        match=re.match(r"^\s*([\w.-]+)(?:\[[^\]]*\])?\s*([^;#]*)",spec)
        if match:
            dep=match[1].lower().replace("_","-")
            if dep in PYTHON:
                add(PYTHON[dep],kind,line,match[2],dep)

    if name!="pyproject.toml":
        for n,line in enumerate(source.splitlines(),1):
            requirement(line,"test" if "test" in name else "declared",n)
        return
    data=tomllib.loads(source)
    project=data.get("project",{})
    add("Python","declared",None,project.get("requires-python"))
    for dep in project.get("dependencies",[]):
        requirement(dep,"declared")
    for groups in (project.get("optional-dependencies",{}),data.get("dependency-groups",{})):
        for group,deps in groups.items():
            for dep in deps:
                requirement(dep,"test" if group in ("test","tests") else "optional")
    for dep,value in data.get("tool",{}).get("poetry",{}).get("dependencies",{}).items():
        tech="Python" if dep=="python" else PYTHON.get(dep.lower())
        if tech:
            add(tech,"declared",None,value.get("version") if isinstance(value,dict) else value,dep)


def node_manifest(name, source, add):
    data=json.loads(source)
    if name=="package-lock.json":
        for key,value in data.get("packages",{}).items():
            if not key.startswith("node_modules/"):
                continue
            dep=key.removeprefix("node_modules/")
            if dep in NODE:
                add(NODE[dep],"locked",None,value.get("version"),dep)
        return
    engine=data.get("engines",{}).get("node")
    if engine:
        add("Node.js","declared",None,engine)
    for section in ("dependencies","devDependencies","peerDependencies","optionalDependencies"):
        for dep,spec in data.get(section,{}).items():
            if dep in NODE:
                add(NODE[dep],"declared" if section=="dependencies" else "optional",None,spec,dep)


def maven(source, add, inherited):
    if "<!DOCTYPE" in source.upper():
        raise ValueError("DOCTYPE")
    xml=ET.fromstring(source)
    for tag in xml.iter():
        tag.tag=tag.tag.split("}")[-1]
    props={}
    parent=xml.find("parent")
    if parent is not None:
        coords=(parent.findtext("groupId"),parent.findtext("artifactId"))
        if coords==inherited.get("coords") and parent.findtext("relativePath","../pom.xml"):
            props.update(inherited["props"])
    props.update({p.tag:p.text or "" for p in xml.findall("properties/*")})

    def resolve(v):
        for _ in range(5):
            if not v or not v.startswith("$"+"{") or not v.endswith("}"):
                break
            v=props.get(v[2:-1],"")
        return v

    add("Maven","build")
    for key in ("java.version","maven.compiler.release","maven.compiler.source"):
        if props.get(key):
            add("Java","compiler",None,resolve(props[key]))
            break
    for dep in xml.findall(".//dependency")+xml.findall("parent"):
        lib=dep.findtext("artifactId","")
        if lib in JVM:
            tech=JVM[lib]
        elif lib.startswith("spring-boot") and dep.findtext("groupId")=="org.springframework.boot":
            tech="Spring Boot"
        else:
            continue
        kind="test" if dep.findtext("scope")=="test" else "declared"
        add(tech,kind,None,resolve(dep.findtext("version")),lib)
    return dict(coords=(xml.findtext("groupId") or xml.findtext("parent/groupId"),
                        xml.findtext("artifactId")),props=props)
