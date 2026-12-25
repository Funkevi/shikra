"""Your GitHub, read as evidence: what each project really uses, and how well it shows.

A skill is only as good as its proof. Three levels, after career-ops (MIT):
  3  in the code: an import, a language with real files, a Dockerfile, a workflow
  2  declared, or what the project says it is about (its description, topics, title)
  1  mentioned somewhere in the README
Forks are never evidence, and private repositories are read only if you switch that on.

The connection is the GitHub CLI you are already signed in to, so no token is ever seen or stored here. Without it, or for
another account, an ID or a link is enough to read public repositories. Nothing is run: files are only read as text.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import httpx

from . import config, skills
from .textutil import days_since, now_iso, tidy

READER = 5  # raised when this file learns to see more, so stored readings are done again
_lock = threading.Lock()


class NotConnected(Exception):
    pass


# ------------------------------------------------------------------ the connection
def _gh(*args: str, timeout: int = 60) -> str:
    exe = shutil.which("gh")
    if not exe:
        raise NotConnected("The GitHub command line tool is not installed.")
    done = subprocess.run([exe, *args], capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise NotConnected((done.stderr or done.stdout).strip()[:300] or "gh failed")
    return done.stdout


def connection() -> dict[str, Any]:
    """Whose projects are read, and how: the account you entered, else the one the GitHub CLI is signed in to. Only that one's private work can be seen."""
    user = config.settings()["github"]["user"]
    try:
        login = _gh("api", "user", "--jq", ".login", timeout=20).strip()
    except (NotConnected, subprocess.TimeoutExpired) as error:
        return {"way": "public" if user else "none", "user": user, "private": False, "signed_in": "", "why": str(error)}
    if user and user.lower() != login.lower():
        return {"way": "public", "user": user, "private": False, "signed_in": login}
    return {"way": "gh", "user": login, "private": True, "signed_in": login}


def name_in(text: str) -> str:
    """The account in what someone typed: Funkevi, @Funkevi, github.com/Funkevi, or the address of one of its projects."""
    said = text.strip().strip("<>\"'").strip()
    link = re.match(r"(?:https?://)?(?:www\.)?github\.com/([^/?#\s]*)", said, re.I)
    name = link[1] if link else said.removeprefix("@")
    if not re.fullmatch(r"[A-Za-z0-9](?:-?[A-Za-z0-9])*", name) or len(name) > 39:
        raise ValueError("That is not a GitHub ID or link. It looks like Funkevi or github.com/Funkevi.")
    return name


def look_up(name: str) -> dict[str, Any]:
    """Asks GitHub whether the account is there, and how it writes its name."""
    try:
        said = json.loads(_gh("api", f"users/{quote(name)}", timeout=20))
    except (NotConnected, subprocess.TimeoutExpired):  # not signed in, or not known: the open door says which
        with httpx.Client(timeout=20, headers={"User-Agent": "shikra"}) as http:
            try:
                answer = http.get(f"https://api.github.com/users/{quote(name)}")
            except httpx.HTTPError:
                raise NotConnected("GitHub cannot be reached. Check the internet connection and try again.") from None
        if answer.status_code == 404:
            raise NotConnected(f"GitHub has no account called {name}. Check the spelling.") from None
        if answer.status_code != 200:
            raise NotConnected("GitHub does not answer right now, or too many questions were asked in the last hour. Try again later.") from None
        said = answer.json()
    return {"user": said["login"], "public": said.get("public_repos") or 0}


class Reader:
    def __init__(self, link: dict[str, Any]):
        self.link = link
        self.http = httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "shikra"})

    def api(self, path: str) -> Any:
        if self.link.get("signed_in"):  # public work of another account is read this way too, for the higher limit
            return json.loads(_gh("api", path))
        answer = self.http.get(f"https://api.github.com/{path}", headers={"Accept": "application/vnd.github+json"})
        if answer.status_code in (403, 429):
            raise NotConnected("GitHub allows 60 anonymous requests an hour and they are used up. Sign in with the GitHub CLI (gh auth login), or wait an hour.")
        answer.raise_for_status()
        return answer.json()

    def file(self, repo: dict, sha: str, path: str) -> str:
        if repo["private"]:
            return _gh("api", f"repos/{repo['full_name']}/contents/{quote(path)}?ref={sha}", "-H", "Accept: application/vnd.github.raw")
        answer = self.http.get(f"https://raw.githubusercontent.com/{repo['full_name']}/{sha}/{quote(path)}")
        return answer.text if answer.status_code == 200 else ""


# ------------------------------------------------------------------ which files matter
SKIP_DIRS = re.compile(
    r"(?:^|/)(?:node_modules|vendor|third[_-]?party|dist|build|out|target|\.venv|venv|env|site-packages|__pycache__|\.dart_tool|Pods|\.gradle|\.idea|\.next|coverage|generated|migrations|"
    r"bower_components|static/lib|libs?/vendor|fixtures|testdata|samples?|datasets?|data|reports?|assets|docs?/(?:build|_build)|site)(?:/|$)",
    re.I,
)
FLUTTER_SHELL = re.compile(r"(?:^|/)(?:windows|linux|macos|ios|android)/")
MINIFIED = re.compile(r"\.min\.(?:js|css)$|(?:^|/)(?:package-lock\.json|yarn\.lock|poetry\.lock|pnpm-lock\.yaml|go\.sum|Cargo\.lock)$", re.I)
EXTENSIONS = {
    ".py": "Python", ".ipynb": "Python", ".java": "Java", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".cpp": "C++", ".cc": "C++",
    ".cxx": "C++", ".hpp": "C++", ".cs": "C#", ".c": "C", ".go": "Go", ".rs": "Rust", ".kt": "Kotlin", ".swift": "Swift", ".rb": "Ruby", ".php": "PHP", ".scala": "Scala", ".r": "R", ".m": "MATLAB",
    ".dart": "Dart", ".pl": "Perl", ".sh": "Bash", ".ps1": "PowerShell", ".sql": "SQL", ".sol": "Solidity", ".html": "HTML", ".css": "CSS", ".scss": "CSS",
}  # fmt: skip
MANIFEST = re.compile(
    r"(?:^|/)(?:requirements[\w.-]*\.txt|pyproject\.toml|setup\.py|setup\.cfg|environment\.ya?ml|package\.json|go\.mod|Cargo\.toml|pubspec\.yaml|pom\.xml|build\.gradle(?:\.kts)?|[\w.-]+\.csproj|Gemfile|composer\.json|"
    r"CMakeLists\.txt|(?:[\w.-]+\.)?Dockerfile(?:\.[\w-]+)?|docker-compose[\w.-]*\.ya?ml|compose\.ya?ml|Chart\.yaml|prometheus\.ya?ml|Jenkinsfile|\.gitlab-ci\.yml)$",
    re.I,
)
WORKFLOW = re.compile(r"^\.github/workflows/[\w.-]+\.ya?ml$")
TEST_FILE = re.compile(r"(?:^|/)(?:tests?|__tests__|spec)/.+\.\w+$|(?:^|/)test_[\w-]+\.py$|_test\.(?:go|py|dart)$|\.(?:test|spec)\.[jt]sx?$", re.I)

# What an import proves. The longest prefix wins.
PY = {
    "fastapi": "FastAPI", "starlette": "REST APIs", "django": "Django", "flask": "Flask", "torch": "PyTorch", "torchvision": "PyTorch", "tensorflow": "TensorFlow", "keras": "Keras", "sklearn": "scikit-learn", "xgboost": "Gradient Boosting",
    "lightgbm": "Gradient Boosting", "catboost": "Gradient Boosting", "pandas": "Pandas", "numpy": "NumPy", "cv2": "OpenCV", "transformers": "Transformers", "huggingface_hub": "Hugging Face", "datasets": "Hugging Face",
    "sentence_transformers": "Transformers", "langchain": "LangChain", "langgraph": "AI Agents", "anthropic": "Claude API", "openai": "OpenAI API", "google.generativeai": "Gemini", "google.genai": "Gemini", "ollama": "Ollama",
    "onnxruntime": "ONNX", "onnx": "ONNX", "ultralytics": "YOLO", "pytesseract": "OCR", "easyocr": "OCR", "paddleocr": "OCR", "rapidocr_onnxruntime": "OCR", "faiss": "Vector Databases", "chromadb": "Vector Databases", "qdrant_client": "Vector Databases",
    "shap": "Explainable AI", "gymnasium": "Reinforcement Learning", "stable_baselines3": "Reinforcement Learning", "prophet": "Time Series", "statsmodels": "Statistics", "scipy": "Statistics", "matplotlib": "Data Visualization",
    "plotly": "Data Visualization", "seaborn": "Data Visualization", "pyspark": "Apache Spark", "airflow": "Airflow", "kafka": "Kafka", "confluent_kafka": "Kafka", "psycopg": "PostgreSQL", "psycopg2": "PostgreSQL", "asyncpg": "PostgreSQL",
    "mysql": "MySQL", "pymysql": "MySQL", "sqlite3": "SQLite", "pymongo": "MongoDB", "motor": "MongoDB", "redis": "Redis", "elasticsearch": "Elasticsearch", "neo4j": "Neo4j", "firebase_admin": "Firebase", "sqlalchemy": "SQL", "duckdb": "SQL",
    "boto3": "AWS", "google.cloud": "GCP", "azure": "Azure", "kubernetes": "Kubernetes", "docker": "Docker", "prometheus_client": "Prometheus", "opentelemetry": "Observability", "celery": "Message Queues", "pika": "Message Queues",
    "websockets": "WebSockets", "grpc": "gRPC", "strawberry": "GraphQL", "graphene": "GraphQL", "requests": "REST APIs", "scapy": "Network Security", "nmap": "Nmap", "yara": "Malware Analysis", "pefile": "Malware Analysis", "volatility3": "Digital Forensics",
    "cryptography": "Cryptography", "Crypto": "Cryptography", "oqs": "Cryptography", "nacl": "Cryptography", "bcc": "eBPF", "pytest": "PyTest", "unittest": "Unit Testing", "hypothesis": "Unit Testing", "selenium": "Selenium", "playwright": "Playwright",
    "locust": "Performance Testing", "mcp": "MCP", "rasterio": "Geospatial", "geopandas": "Geospatial", "shapely": "Geospatial", "pyproj": "Geospatial", "ee": "Geospatial", "pystac_client": "Geospatial", "threading": "Multithreading",
    "multiprocessing": "Multithreading", "concurrent.futures": "Multithreading", "mlflow": "MLOps", "optuna": "Machine Learning", "pygame": "Game Development", "stix2": "Threat Intelligence", "taxii2client": "Threat Intelligence",
}  # fmt: skip
JS = {
    "react": "React", "react-dom": "React", "next": "Next.js", "vue": "Vue", "@angular/core": "Angular", "svelte": "Svelte", "redux": "Redux", "@reduxjs/toolkit": "Redux", "tailwindcss": "Tailwind CSS", "bootstrap": "Bootstrap", "jquery": "jQuery",
    "vite": "Vite", "three": "three.js", "react-native": "React Native", "electron": "Electron", "express": "Express", "@nestjs/core": "NestJS", "graphql": "GraphQL", "apollo-server": "GraphQL", "socket.io": "WebSockets", "ws": "WebSockets", "pg": "PostgreSQL",
    "mysql2": "MySQL", "mongoose": "MongoDB", "mongodb": "MongoDB", "redis": "Redis", "ioredis": "Redis", "better-sqlite3": "SQLite", "node:sqlite": "SQLite", "sqlite3": "SQLite", "firebase": "Firebase", "firebase-admin": "Firebase", "@supabase/supabase-js": "Supabase",
    "@anthropic-ai/sdk": "Claude API", "openai": "OpenAI API", "@google/generative-ai": "Gemini", "langchain": "LangChain", "@modelcontextprotocol/sdk": "MCP", "@tensorflow/tfjs": "TensorFlow", "onnxruntime-web": "ONNX", "jest": "Jest", "vitest": "Unit Testing",
    "@playwright/test": "Playwright", "playwright": "Playwright", "cypress": "Test Automation", "aws-sdk": "AWS", "@aws-sdk": "AWS", "d3": "Data Visualization", "chart.js": "Data Visualization", "recharts": "Data Visualization", "leaflet": "Geospatial",
    "maplibre-gl": "Geospatial", "kafkajs": "Kafka", "solc": "Blockchain", "ethers": "Blockchain", "web3": "Blockchain", "node:crypto": "Cryptography", "node:http": "Node.js", "node:fs": "Node.js", "http": "Node.js", "fs": "Node.js",
}  # fmt: skip
GO = {
    "github.com/cilium/ebpf": "eBPF", "k8s.io/": "Kubernetes", "github.com/prometheus/": "Prometheus", "google.golang.org/grpc": "gRPC", "net/http": "REST APIs", "github.com/gin-gonic/gin": "REST APIs", "crypto/tls": "Cryptography", "crypto/x509": "Cryptography", "crypto/rsa": "Cryptography", "crypto/ecdsa": "Cryptography", "crypto/ed25519": "Cryptography", "crypto/ecdh": "Cryptography", "crypto/aes": "Cryptography", "crypto/cipher": "Cryptography", "crypto/mlkem": "Cryptography", "github.com/cloudflare/circl": "Cryptography",
    "sync": "Multithreading", "testing": "Unit Testing", "github.com/lib/pq": "PostgreSQL", "github.com/jackc/pgx": "PostgreSQL", "github.com/redis/": "Redis", "github.com/segmentio/kafka-go": "Kafka", "github.com/docker/": "Docker", "github.com/gorilla/websocket": "WebSockets",
}  # fmt: skip
DART = {"flutter": "Flutter", "firebase_core": "Firebase", "cloud_firestore": "Firebase", "firebase_auth": "Firebase", "sqflite": "SQLite", "sqlite3": "SQLite", "drift": "SQLite", "tflite_flutter": "TensorFlow", "onnxruntime": "ONNX", "google_mlkit_text_recognition": "OCR",
        "flutter_test": "Unit Testing", "test": "Unit Testing", "http": "REST APIs", "dio": "REST APIs", "web_socket_channel": "WebSockets", "crypto": "Cryptography", "pointycastle": "Cryptography"}  # fmt: skip
INCLUDE = {"vmlinux.h": "eBPF", "bpf/": "eBPF", "linux/bpf.h": "eBPF", "opencv2/": "OpenCV", "openssl/": "Cryptography", "oqs/": "Cryptography", "thread": "Multithreading", "pthread.h": "Multithreading", "evntrace.h": "Threat Detection", "evntcons.h": "Threat Detection", "windows.h": "Operating Systems",
           "sys/socket.h": "Networking", "winsock2.h": "Networking", "gtest/gtest.h": "Unit Testing", "onnxruntime_cxx_api.h": "ONNX", "fltkernel.h": "Operating Systems"}  # fmt: skip
DOTNET = {"System.Windows": "WPF", "Microsoft.AspNetCore": ".NET", "System.Threading": "Multithreading", "Microsoft.EntityFrameworkCore": ".NET", "System": ".NET", "Xunit": "Unit Testing"}
JVM = {"org.springframework": "Spring Boot", "org.hibernate": "Hibernate", "javax.persistence": "Hibernate", "jakarta.persistence": "Hibernate", "org.junit": "JUnit", "java.util.concurrent": "Multithreading", "org.apache.kafka": "Kafka", "org.apache.spark": "Apache Spark", "android.": "Android", "androidx.": "Android", "java.sql": "SQL"}

IMPORT_RULES: list[tuple[re.Pattern[str], re.Pattern[str], dict[str, str], str]] = [
    (re.compile(r"\.(?:py|ipynb)$"), re.compile(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", re.M), PY, "."),
    (re.compile(r"\.(?:[cm]?js|jsx|tsx?)$"), re.compile(r"""(?:\bfrom\s+|\brequire\(\s*|\bimport\(\s*|^\s*import\s+)['"]([^'"]+)['"]""", re.M), JS, "/"),
    (re.compile(r"\.go$"), re.compile(r'^\s*(?:import\s+)?(?:[\w.]+\s+)?"([\w./-]+)"\s*$', re.M), GO, ""),
    (re.compile(r"\.dart$"), re.compile(r"""^\s*import\s+['"]package:(\w+)/""", re.M), DART, ""),
    (re.compile(r"\.(?:c|cc|cpp|cxx|h|hpp)$"), re.compile(r"""^\s*#\s*include\s+[<"]([^>"]+)[>"]""", re.M), INCLUDE, ""),
    (re.compile(r"\.cs$"), re.compile(r"^\s*using\s+([\w.]+)\s*;", re.M), DOTNET, "."),
    (re.compile(r"\.(?:java|kt|scala)$"), re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)", re.M), JVM, ""),
]
# Signs in the text of a file that no import shows.
SIGNS: list[tuple[str, re.Pattern[str], re.Pattern[str]]] = [
    ("REST APIs", re.compile(r"\.(?:py|[jt]sx?|go)$"), re.compile(r"@(?:app|router|api)\.(?:get|post|put|delete|patch)\(|\b(?:app|router)\.(?:get|post|put|delete)\(\s*['\"]/|http\.HandleFunc\(|export async function (?:GET|POST)\b")),
    ("WebSockets", re.compile(r"\.(?:py|[jt]sx?|dart)$"), re.compile(r"\bWebSocket\b")),
    ("SQL", re.compile(r"\.(?:py|[jt]sx?|go|java|cs|dart|sql)$"), re.compile(r"\bSELECT\s+.{1,200}?\s+FROM\s+\w|\bCREATE TABLE\b", re.S)),
    ("SQLite", re.compile(r"\.(?:py|[jt]sx?|dart|cpp)$"), re.compile(r"sqlite3?\.connect\(|DatabaseSync\(|sqlite3_open")),
    ("Kubernetes", re.compile(r"\.ya?ml$"), re.compile(r"^kind:\s*(?:Deployment|DaemonSet|StatefulSet|Service|Job|CronJob|HorizontalPodAutoscaler)\b", re.M)),
    ("MITRE ATT&CK", re.compile(r"\.(?:py|go|cpp|cs|ya?ml|json|ts)$"), re.compile(r"\bT1\d{3}(?:\.\d{3})?\b")),
    ("Explainable AI", re.compile(r"\.(?:py|ipynb)$"), re.compile(r"\bshap\b|permutation_importance")),
    ("Anomaly Detection", re.compile(r"\.(?:py|ipynb)$"), re.compile(r"IsolationForest|OneClassSVM|LocalOutlierFactor")),
    ("Gradient Boosting", re.compile(r"\.(?:py|ipynb)$"), re.compile(r"GradientBoosting(?:Classifier|Regressor)|XGB(?:Classifier|Regressor)|LGBM")),
    ("Deep Learning", re.compile(r"\.(?:py|ipynb)$"), re.compile(r"nn\.Module|MLP(?:Classifier|Regressor)|Sequential\(")),
    ("three.js", re.compile(r"\.(?:html|[jt]sx?)$"), re.compile(r"\bTHREE\.\w+|three(?:\.module)?(?:\.min)?\.js")),
    ("Prompt Engineering", re.compile(r"\.(?:py|[jt]sx?)$"), re.compile(r"system_prompt|SYSTEM_PROMPT|system:\s*['\"`]")),
]
WEAK_NAME = re.compile(r"\blab\b|(?:^|[-_ ])labs?(?:$|[-_ \d])|speedrun|assignment|homework|practice|tutorial|hello[-_ ]?world|\btest\b|\bdemo\b|clone|^\d+$|boilerplate|starter|template|playground|simulator$", re.I)


def _ext(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    return "." + name.rsplit(".", 1)[-1].lower() if "." in name[1:] else ""


def _choose(tree: list[dict], shells: bool) -> tuple[list[str], dict[str, int], bool, int]:
    """The files worth reading, the size of each language in them, whether there are tests, and how much code there is."""
    sizes: Counter[str] = Counter()
    sources: list[tuple[int, str]] = []
    wanted: list[str] = []
    tests = False
    for item in tree:
        path, size = item.get("path", ""), item.get("size") or 0
        if item.get("type") != "blob" or MINIFIED.search(path):
            continue
        if WORKFLOW.match(path) or (MANIFEST.search(path) and not SKIP_DIRS.search(path) and not (shells and FLUTTER_SHELL.search(path))):
            wanted.append(path)
            continue
        if SKIP_DIRS.search(path) or (shells and FLUTTER_SHELL.search(path)):
            continue
        tests = tests or bool(TEST_FILE.search(path))
        language = EXTENSIONS.get(_ext(path))
        if language and not (language in ("HTML", "CSS") and size > 400_000):
            sizes[language] += size if _ext(path) != ".ipynb" else min(size, 40_000)
            if 200 < size < (3_000_000 if _ext(path) == ".ipynb" else 200_000):
                sources.append((size, path))
        elif _ext(path) in (".yaml", ".yml") and re.search(r"k8s|kube|deploy|helm|manifests?|infra", path, re.I) and size < 60_000:
            sources.append((size + 10_000, path))
        elif path.endswith(".tf"):
            sources.append((size + 10_000, path))
    # The biggest files first, but no more than five of one folder, so that every part of the project is seen.
    folders: Counter[str] = Counter()
    picked: list[str] = []
    for size, path in sorted(sources, reverse=True):
        folder = path.rpartition("/")[0]
        if folders[folder] < 5:
            folders[folder] += 1
            picked.append(path)
        if len(picked) >= 26:
            break
    code = sum(v for k, v in sizes.items() if k not in ("HTML", "CSS"))
    return wanted[:14] + picked, dict(sizes), tests, code


def _notebook(text: str) -> str:
    try:
        cells = json.loads(text).get("cells", [])
    except ValueError:
        return text
    return "\n".join("".join(c.get("source", [])) for c in cells if c.get("cell_type") == "code")


def _look_up(name: str, table: dict[str, str], joint: str) -> str | None:
    if name in table:
        return table[name]
    for prefix in sorted(table, key=len, reverse=True):
        if joint and name.startswith(prefix + joint):
            return table[prefix]
        if not joint and name.startswith(prefix) and (prefix.endswith(("/", ".")) or name[len(prefix) :][:1] in ("/", ".", "")):
            return table[prefix]
    return None


def _in_file(path: str, text: str) -> set[str]:
    found: set[str] = set()
    if path.endswith(".ipynb"):
        text = _notebook(text)
        found.add("Jupyter")
    for files, rule, table, joint in IMPORT_RULES:
        if files.search(path):
            for name in rule.findall(text):
                skill = _look_up(name, table, joint)
                if skill:
                    found.add(skill)
    for skill, files, sign in SIGNS:
        if files.search(path) and sign.search(text):
            found.add(skill)
    if path.endswith(".tf"):
        found.add("Terraform")
    return found


def _declared(path: str, text: str) -> tuple[set[str], set[str]]:
    """What a manifest proves (a Dockerfile is Docker in use) and what it only names (a dependency may sit unused)."""
    sure: set[str] = set()
    maybe: set[str] = set()
    name = path.rsplit("/", 1)[-1].lower()
    if WORKFLOW.match(path):
        sure |= {"GitHub Actions", "CI/CD"}
    elif "dockerfile" in name or "compose" in name:
        sure.add("Docker")
        for image, skill in (("postgres", "PostgreSQL"), ("redis", "Redis"), ("mongo", "MongoDB"), ("kafka", "Kafka"), ("nginx", "Nginx"), ("prometheus", "Prometheus"), ("grafana", "Grafana"), ("elasticsearch", "Elasticsearch")):
            if re.search(rf"\b(?:image:\s*|FROM\s+)[\w./-]*{image}", text):
                sure.add(skill)
    elif name == "chart.yaml":
        sure |= {"Helm", "Kubernetes"}
    elif name.startswith("prometheus"):
        sure.add("Prometheus")
    elif name == "jenkinsfile":
        sure |= {"Jenkins", "CI/CD"}
    elif name == ".gitlab-ci.yml":
        sure |= {"GitLab CI", "CI/CD"}
    elif name == "package.json":
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        for dep in {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})}:
            skill = _look_up(dep, JS, "/")
            if skill:
                maybe.add(skill)
    elif name == "pubspec.yaml":
        maybe |= {skill for dep, skill in DART.items() if re.search(rf"^\s+{dep}:", text, re.M)}
    elif name == "go.mod":
        maybe |= {s for s in (_look_up(x, GO, "") for x in re.findall(r"^\s*(?:require\s+)?([\w./-]+\.[\w./-]+)\s+v", text, re.M)) if s}
    elif name.endswith((".txt", ".toml", ".cfg", ".py", ".yml", ".yaml")):
        names = {"scikit-learn": "scikit-learn", "opencv-python": "OpenCV", "opencv-python-headless": "OpenCV", "psycopg2-binary": "PostgreSQL", "pyyaml": None, "pillow": None}
        for dep in re.findall(r"^[\s\"']*([A-Za-z][\w.-]+)\s*(?:\[[^\]]*\])?\s*(?:[=<>~!]=?|\"|'|,|;|$)", text, re.M):
            skill = names.get(dep.lower(), PY.get(dep.lower().replace("-", "_")))
            if skill:
                maybe.add(skill)
    return sure, maybe


def _readme_path(tree: list[dict]) -> str | None:
    return next((i["path"] for i in tree if re.fullmatch(r"readme(?:\.\w+)?", i.get("path", ""), re.I)), None)


def clean_readme(text: str) -> str:
    """A README as words: no code blocks, badges, pictures, tables' lines or links' addresses."""
    text = re.sub(r"```.*?```|~~~.*?~~~", "\n", text or "", flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"^\s*\|?[\s:|-]+\|?\s*$", "", text, flags=re.M)
    return tidy(re.sub(r"[`*_]{1,3}", "", text))


NOT_A_NAME = re.compile(r"^(?:react \+ |vite\b|getting started|a new flutter|welcome\b|read ?me\b|project title|your project|table of contents|contents$|(?:quick )?start$|install|overview$|introduction$|about$|features$|usage$|\d+[.)] )", re.I)


def _title(readme: str, name: str) -> str:
    """The project's own name for itself when its README starts with one, not a template's heading or a comment in a piece of code."""
    text = re.sub(r"```.*?```|~~~.*?~~~|<!--.*?-->", "\n", readme or "", flags=re.S)
    for found in re.finditer(r"^ {0,3}#[ \t]+([^\n]+)$|<h1\b[^>]*>(.*?)</h1>|^([^\s#<|>=-][^\n]*)\n=+[ \t]*$", "\n".join(text.split("\n")[:60]), re.M | re.S | re.I):
        said = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", "", next(filter(None, found.groups()))))
        said = re.sub(r"\s+", " ", re.sub(r"[`*]|(?<!\w)_+|_+(?!\w)|[^\x00-\u024f\u2013\u2014]", "", said)).strip(" -–—:#")
        if NOT_A_NAME.match(said):
            break
        if len(said) > 2:
            return said[:90]
    words = re.sub(r"[-_]+", " ", name).strip()
    return words.title() if words == words.lower() and " " in words else words


def _quality(repo: dict, facts: dict[str, Any], readme: str) -> tuple[float, list[str]]:
    points, why = 0.0, []

    def add(amount: float, reason: str) -> None:
        nonlocal points
        points += amount
        why.append(reason)

    size = len(readme)
    if size >= 6000:
        add(0.22, "a full README")
    elif size >= 1500:
        add(0.14, "a README that explains it")
    elif size >= 400:
        add(0.05, "a short README")
    else:
        why.append("no real README")
    if facts["tests"]:
        add(0.16, "tests")
    if facts["ci"]:
        add(0.08, "checks that run on every push")
    if facts["code"] >= 60_000:
        add(0.18, "a substantial amount of code")
    elif facts["code"] >= 15_000:
        add(0.12, "a fair amount of code")
    elif facts["code"] >= 4_000:
        add(0.05, "a small amount of code")
    if repo.get("description"):
        add(0.06, "a description")
    if re.search(r"^#+\s.*\b(?:results?|benchmarks?|evaluation|accuracy|measured|performance|numbers)\b", readme, re.I | re.M):
        add(0.14, "measured results")
    if repo.get("homepage"):
        add(0.05, "a live page")
    elif re.search(r"!\[[^\]]*\]\([^)]*\.(?:png|jpe?g|gif|webp|svg)|<img", readme, re.I):
        add(0.04, "pictures")
    if repo.get("stargazers_count"):
        add(min(0.05, 0.01 * repo["stargazers_count"]), f"{repo['stargazers_count']} stars")
    age = days_since(repo.get("pushed_at"))
    if age is not None and age < 365:
        add(0.07, "recent work")
    if WEAK_NAME.search(repo["name"]) or WEAK_NAME.search(repo["name"].replace("-", " ").replace("_", " ")):
        points *= 0.35
        why.append("the name reads like an exercise")
    if size < 200:
        points *= 0.5
    if repo.get("archived"):
        points *= 0.8
    return round(min(1.0, points), 3), why


def _read_repo(reader: Reader, repo: dict) -> dict[str, Any]:
    branch = repo.get("default_branch") or "HEAD"
    listing = reader.api(f"repos/{repo['full_name']}/git/trees/{quote(branch, safe='')}?recursive=1")
    tree, sha = listing.get("tree", []), listing.get("sha", branch)
    flutter = any(i.get("path", "").endswith("pubspec.yaml") for i in tree)
    files, sizes, tests, code = _choose(tree, flutter)
    readme_path = _readme_path(tree)
    at = branch
    with ThreadPoolExecutor(6) as pool:
        texts = dict(zip(files, pool.map(lambda p: reader.file(repo, at, p), files)))
        readme = reader.file(repo, at, readme_path) if readme_path else ""

    proof: dict[str, dict[str, Any]] = {}

    def note(skill: str, level: int, where: str) -> None:
        have = proof.get(skill)
        if have is None or level > have["level"]:
            proof[skill] = {"level": level, "where": [where]}
        elif level == have["level"] and where not in have["where"] and len(have["where"]) < 3:
            have["where"].append(where)

    total = sum(sizes.values()) or 1
    for language, size in sizes.items():
        # A few lines of another language are not a skill shown.
        if size >= 2500 and (size / total >= 0.04 or size >= 12_000):
            note(language, 3, f"{size // 1024 or 1} KB of {language}")
    for path, text in texts.items():
        if MANIFEST.search(path) or WORKFLOW.match(path):
            sure, maybe = _declared(path, text)
            for skill in sure:
                note(skill, 3, path)
            for skill in maybe:
                note(skill, 2, path)
        else:
            for skill in _in_file(path, text):
                note(skill, 3, path)
    if tests:
        note("Unit Testing", 3, "tests")
    for skill, seen in list(proof.items()):
        for more in skills.with_implied([skill]) - {skill}:
            note(more, seen["level"], f"through {skill}")
    words = clean_readme(readme)
    about = " . ".join([repo.get("description") or "", " , ".join(repo.get("topics") or []), _title(readme, repo["name"]), "\n".join(words.split("\n")[:12])[:900]])
    for skill in skills.find(about):
        note(skill, 2, "what the project says it is")
    for skill, times in skills.count(words[:60_000]).items():
        note(skill, 2 if times >= 4 else 1, "README")
    facts = {"tests": tests, "ci": any(WORKFLOW.match(i.get("path", "")) for i in tree), "code": code}
    quality, why = _quality(repo, facts, readme)
    return {
        "name": repo["name"], "full_name": repo["full_name"], "url": repo["html_url"], "title": _title(readme, repo["name"]), "description": repo.get("description") or "", "topics": repo.get("topics") or [],
        "private": repo["private"], "homepage": repo.get("homepage") or "", "pushed_at": repo.get("pushed_at"), "created_at": repo.get("created_at"), "stars": repo.get("stargazers_count") or 0, "sha": sha,
        "languages": sizes, "skills": proof, "quality": quality, "quality_why": why, **facts, "readme": words[:24_000], "files_read": len(texts) + bool(readme), "read_at": now_iso(), "reader": READER,
    }  # fmt: skip


def stored() -> dict[str, Any]:
    return config.read_json(config.GITHUB_FILE, {"user": "", "way": "none", "synced_at": None, "repos": {}, "skipped": []})


def repos(everything: bool = False) -> list[dict[str, Any]]:
    """The projects that may be used: yours, not hidden, private only if you said so."""
    chosen = config.settings()["github"]
    hidden = {h.lower() for h in chosen["hide"]}
    out = [r for r in stored()["repos"].values() if everything or (r["name"].lower() not in hidden and (not r["private"] or chosen["include_private"]))]
    return sorted(out, key=lambda r: -r["quality"])


def sync(progress: Callable[[int, int], None] = lambda done, of: None, again: bool = False) -> dict[str, Any]:
    """Reads what changed since the last time."""
    with _lock:
        link = connection()
        if link["way"] == "none":
            raise NotConnected("Sign in with the GitHub CLI (gh auth login), or enter your GitHub ID or link to use your public projects.")
        reader = Reader(link)
        listed: list[dict] = []
        for page in range(1, 6):
            path = f"user/repos?affiliation=owner&per_page=100&page={page}" if link["way"] == "gh" else f"users/{quote(link['user'])}/repos?per_page=100&page={page}"
            part = reader.api(path)
            listed += part
            if len(part) < 100:
                break
        private = config.settings()["github"]["include_private"]
        skipped = [{"name": r["name"], "why": "a fork, so not your own work to show"} for r in listed if r["fork"]]
        skipped += [{"name": r["name"], "why": "private, and private projects are switched off"} for r in listed if not r["fork"] and r["private"] and not private]
        mine = [r for r in listed if not r["fork"] and (private or not r["private"])]
        before = stored()
        have = before["repos"] if before.get("user") == link["user"] else {}
        out: dict[str, Any] = {}
        todo = []
        for repo in mine:
            old = have.get(repo["name"])
            if old and not again and old.get("reader") == READER and old.get("pushed_at") == repo.get("pushed_at"):
                out[repo["name"]] = {**old, "description": repo.get("description") or "", "topics": repo.get("topics") or [], "stars": repo.get("stargazers_count") or 0}
            elif not repo.get("size"):
                skipped.append({"name": repo["name"], "why": "empty"})
            else:
                todo.append(repo)
        progress(0, len(todo))
        with ThreadPoolExecutor(5) as pool:
            for done, (repo, reading) in enumerate(zip(todo, pool.map(lambda r: _try(reader, r), todo)), 1):
                if isinstance(reading, str):
                    skipped.append({"name": repo["name"], "why": reading})
                    if repo["name"] in have:
                        out[repo["name"]] = have[repo["name"]]
                else:
                    out[repo["name"]] = reading
                progress(done, len(todo))
        result = {"user": link["user"], "way": link["way"], "synced_at": now_iso(), "repos": out, "skipped": skipped}
        config.write_json(config.GITHUB_FILE, result)
        return {"user": link["user"], "way": link["way"], "read": len(todo), "kept": len(out) - len(todo), "total": len(out), "skipped": skipped}


def _try(reader: Reader, repo: dict) -> dict[str, Any] | str:
    try:
        return _read_repo(reader, repo)
    except NotConnected as error:
        return "empty" if "409" in str(error) or "empty" in str(error).lower() else str(error)[:160]
    except (httpx.HTTPError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        return f"could not be read ({type(error).__name__})"


def skills_shown(at_least: int = 2) -> dict[str, dict[str, Any]]:
    """Every skill your projects show: the best proof level, and the projects behind it."""
    out: dict[str, dict[str, Any]] = {}
    for repo in repos():
        if repo["quality"] < 0.15:
            continue
        for name, proof in repo["skills"].items():
            if proof["level"] < at_least:
                continue
            seen = out.setdefault(name, {"level": 0, "projects": []})
            seen["level"] = max(seen["level"], proof["level"])
            seen["projects"].append((proof["level"], repo["name"]))
    for seen in out.values():
        seen["projects"] = [name for _, name in sorted(seen["projects"], key=lambda x: -x[0])]
    return out
