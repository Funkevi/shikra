"""The skill dictionary: finds named skills in job posts, CVs and READMEs.

Grown from the author's own job-hunter project. A skill has a group and the ways people write it. Matching is on whole
words, the longest spelling first, so "React Native" is not also "React". Short names that are ordinary words (Go, C, R)
are found by patterns that need the right company around them.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

S = dict[str, tuple[str, list[str]]]
SKILLS: S = {
    # Languages
    "Python": ("Language", ["python", "python3"]),
    "Java": ("Language", ["java", "core java", "j2ee", "java ee"]),
    "JavaScript": ("Language", ["javascript", "ecmascript", "es6", "vanilla js"]),
    "TypeScript": ("Language", ["typescript"]),
    "C++": ("Language", ["c++", "cpp", "c++11", "c++14", "c++17", "c++20", "c/c++"]),
    "C#": ("Language", ["c#", "csharp"]),
    "C": ("Language", []),
    "Go": ("Language", ["golang"]),
    "Rust": ("Language", ["rust"]),
    "Kotlin": ("Language", ["kotlin"]),
    "Swift": ("Language", ["swiftui"]),
    "Ruby": ("Language", ["ruby"]),
    "PHP": ("Language", ["php"]),
    "Scala": ("Language", ["scala"]),
    "R": ("Language", ["rstudio", "r programming"]),
    "MATLAB": ("Language", ["matlab", "simulink"]),
    "Dart": ("Language", ["dart"]),
    "Perl": ("Language", ["perl"]),
    "Bash": ("Language", ["bash", "shell scripting", "shell scripts", "shell script", "bash scripting"]),
    "PowerShell": ("Language", ["powershell"]),
    "SQL": ("Language", ["sql", "sql queries"]),
    "Solidity": ("Language", ["solidity"]),
    # Frontend and mobile
    "React": ("Frontend", ["react", "react.js", "reactjs"]),
    "React Native": ("Mobile", ["react native", "react-native"]),
    "Next.js": ("Frontend", ["next.js", "nextjs"]),
    "Angular": ("Frontend", ["angular", "angularjs", "angular.js"]),
    "Vue": ("Frontend", ["vue", "vue.js", "vuejs", "nuxt", "nuxt.js"]),
    "Svelte": ("Frontend", ["svelte", "sveltekit"]),
    "Redux": ("Frontend", ["redux"]),
    "HTML": ("Frontend", ["html", "html5", "html/css"]),
    "CSS": ("Frontend", ["css", "css3", "scss", "sass"]),
    "Tailwind CSS": ("Frontend", ["tailwind", "tailwindcss", "tailwind css"]),
    "Bootstrap": ("Frontend", ["bootstrap"]),
    "jQuery": ("Frontend", ["jquery"]),
    "Vite": ("Frontend", ["vite", "webpack"]),
    "three.js": ("Frontend", ["three.js", "threejs", "webgl"]),
    "PWA": ("Frontend", ["pwa", "progressive web app", "progressive web apps"]),
    "Android": ("Mobile", ["android", "android studio", "jetpack compose"]),
    "iOS": ("Mobile", ["ios"]),
    "Flutter": ("Mobile", ["flutter"]),
    "Electron": ("Desktop", ["electron.js", "electronjs"]),
    "WPF": ("Desktop", ["wpf", "winforms", "winui"]),
    # Backend
    "Node.js": ("Backend", ["node.js", "nodejs", "node js"]),
    "Express": ("Backend", ["express.js", "expressjs", "node/express"]),
    "NestJS": ("Backend", ["nestjs", "nest.js"]),
    "Django": ("Backend", ["django", "django rest framework"]),
    "Flask": ("Backend", ["flask"]),
    "FastAPI": ("Backend", ["fastapi", "fast api"]),
    "Spring Boot": ("Backend", ["spring boot", "springboot", "spring framework", "spring mvc", "spring cloud"]),
    "Hibernate": ("Backend", ["hibernate", "jpa"]),
    ".NET": ("Backend", [".net", "dotnet", "asp.net", ".net core", "asp.net core", ".net framework"]),
    "Ruby on Rails": ("Backend", ["ruby on rails", "rails"]),
    "Laravel": ("Backend", ["laravel"]),
    "GraphQL": ("Backend", ["graphql"]),
    "REST APIs": ("Backend", ["rest api", "rest apis", "restful", "restful api", "restful apis", "restful services", "rest services", "rest", "api development", "web apis", "web services"]),
    "gRPC": ("Backend", ["grpc", "protobuf", "protocol buffers"]),
    "Microservices": ("Backend", ["microservices", "micro-services", "microservice", "microservices architecture"]),
    "WebSockets": ("Backend", ["websocket", "websockets", "socket.io", "server-sent events"]),
    "Message Queues": ("Backend", ["rabbitmq", "message queue", "message queues", "activemq", "celery", "redis streams", "sqs", "pub/sub"]),
    # Databases
    "PostgreSQL": ("Database", ["postgresql", "postgres", "postgis"]),
    "MySQL": ("Database", ["mysql", "mariadb"]),
    "MongoDB": ("Database", ["mongodb", "mongo"]),
    "Redis": ("Database", ["redis"]),
    "SQLite": ("Database", ["sqlite", "sqlite3"]),
    "Oracle DB": ("Database", ["oracle database", "oracle db", "pl/sql", "plsql", "oracle sql"]),
    "SQL Server": ("Database", ["sql server", "mssql", "t-sql", "ms sql"]),
    "NoSQL": ("Database", ["nosql", "no-sql"]),
    "Cassandra": ("Database", ["cassandra"]),
    "DynamoDB": ("Database", ["dynamodb"]),
    "Elasticsearch": ("Database", ["elasticsearch", "opensearch", "elk", "elk stack", "elastic stack", "kibana", "logstash"]),
    "Firebase": ("Database", ["firebase", "firestore"]),
    "Supabase": ("Database", ["supabase"]),
    "Neo4j": ("Database", ["neo4j", "graph database", "graph databases"]),
    "Databases": ("Database", ["dbms", "rdbms", "relational databases", "relational database", "database design", "data modeling", "data modelling", "databases"]),
    "Vector Databases": ("AI", ["vector database", "vector databases", "vector db", "vector store", "vector stores", "vector search", "pinecone", "weaviate", "chromadb", "faiss", "milvus", "qdrant", "pgvector"]),
    # AI and ML
    "Machine Learning": ("AI", ["machine learning", "ml", "ml models", "ml algorithms", "supervised learning", "unsupervised learning"]),
    "Deep Learning": ("AI", ["deep learning", "neural network", "neural networks", "cnn", "cnns", "lstm", "rnn"]),
    "NLP": ("AI", ["nlp", "natural language processing", "text classification"]),
    "Computer Vision": ("AI", ["computer vision", "image processing", "object detection", "image segmentation"]),
    "OpenCV": ("AI", ["opencv"]),
    "OCR": ("AI", ["ocr", "optical character recognition", "document understanding"]),
    "Generative AI": ("AI", ["generative ai", "genai", "gen ai", "gen-ai", "gen. ai"]),
    "LLMs": ("AI", ["llm", "llms", "large language model", "large language models", "foundation models"]),
    "RAG": ("AI", ["rag", "retrieval augmented generation", "retrieval-augmented generation"]),
    "Prompt Engineering": ("AI", ["prompt engineering", "prompting", "prompt design"]),
    "AI Agents": ("AI", ["ai agents", "ai agent", "agentic", "agentic ai", "autonomous agents", "multi-agent", "llm agents", "agentic workflows", "agent frameworks"]),
    "MCP": ("AI", ["model context protocol", "mcp", "mcp servers"]),
    "LLM Security": ("AI", ["prompt injection", "prompt-injection", "llm security", "ai security", "ai red teaming", "jailbreak"]),
    "Fine-tuning": ("AI", ["fine-tuning", "fine tuning", "finetuning", "lora", "qlora", "peft", "rlhf"]),
    "Transformers": ("AI", ["transformers", "transformer models", "bert"]),
    "PyTorch": ("AI", ["pytorch", "torch"]),
    "TensorFlow": ("AI", ["tensorflow", "tf2"]),
    "Keras": ("AI", ["keras"]),
    "scikit-learn": ("AI", ["scikit-learn", "sklearn", "scikit learn"]),
    "Gradient Boosting": ("AI", ["xgboost", "lightgbm", "catboost", "gradient boosting", "gradient-boosted", "histgradientboosting"]),
    "Hugging Face": ("AI", ["hugging face", "huggingface"]),
    "LangChain": ("AI", ["langchain", "langgraph", "llamaindex", "llama index", "crewai", "autogen"]),
    "OpenAI API": ("AI", ["openai", "chatgpt", "gpt-4", "gpt-4o", "gpt", "azure openai"]),
    "Claude API": ("AI", ["anthropic", "claude", "claude api"]),
    "Gemini": ("AI", ["gemini"]),
    "Ollama": ("AI", ["ollama", "llama", "llama.cpp", "vllm", "local llms"]),
    "ONNX": ("AI", ["onnx", "tensorrt", "onnx runtime", "onnxruntime"]),
    "MLOps": ("AI", ["mlops", "ml ops", "llmops", "mlflow", "kubeflow", "model deployment", "model serving"]),
    "SageMaker": ("AI", ["sagemaker", "vertex ai", "bedrock"]),
    "YOLO": ("AI", ["yolo", "yolov5", "yolov8", "yolo-world"]),
    "Reinforcement Learning": ("AI", ["reinforcement learning"]),
    "Recommender Systems": ("AI", ["recommender systems", "recommendation systems", "recommendation engine"]),
    "Time Series": ("AI", ["time series", "time-series", "forecasting"]),
    "Anomaly Detection": ("AI", ["anomaly detection", "isolation forest", "outlier detection"]),
    "Explainable AI": ("AI", ["shap", "explainable ai", "xai", "model interpretability"]),
    # Data
    "Statistics": ("Data", ["statistics", "statistical analysis", "statistical", "hypothesis testing", "a/b testing"]),
    "Data Analysis": ("Data", ["data analysis", "data analytics", "exploratory data analysis", "eda", "data mining"]),
    "Data Visualization": ("Data", ["data visualization", "data visualisation", "matplotlib", "seaborn", "plotly", "dashboards", "dashboarding"]),
    "Pandas": ("Data", ["pandas"]),
    "NumPy": ("Data", ["numpy", "scipy"]),
    "Jupyter": ("Data", ["jupyter", "jupyter notebook", "jupyter notebooks"]),
    "Apache Spark": ("Data", ["pyspark", "apache spark", "spark sql", "spark streaming", "spark"]),
    "Hadoop": ("Data", ["hadoop", "hdfs", "hive", "mapreduce"]),
    "Kafka": ("Data", ["kafka", "apache kafka"]),
    "Airflow": ("Data", ["airflow", "apache airflow"]),
    "dbt": ("Data", ["dbt"]),
    "ETL": ("Data", ["etl", "elt", "etl/elt", "data pipeline", "data pipelines", "data ingestion", "data engineering"]),
    "Data Warehousing": ("Data", ["data warehouse", "data warehousing", "data warehouses", "data lake", "lakehouse"]),
    "Snowflake": ("Data", ["snowflake"]),
    "BigQuery": ("Data", ["bigquery"]),
    "Databricks": ("Data", ["databricks"]),
    "Power BI": ("Data", ["power bi", "powerbi"]),
    "Tableau": ("Data", ["tableau"]),
    "Looker": ("Data", ["looker"]),
    "Excel": ("Data", ["ms excel", "microsoft excel", "advanced excel", "excel"]),
    "Geospatial": ("Data", ["gis", "geospatial", "remote sensing", "satellite imagery", "geotiff", "rasterio", "gdal", "sentinel-2", "qgis", "arcgis", "lidar", "earth observation"]),
    # Cloud and DevOps
    "AWS": ("Cloud", ["aws", "amazon web services", "ec2", "s3", "aws lambda", "cloudwatch"]),
    "Azure": ("Cloud", ["azure", "microsoft azure"]),
    "GCP": ("Cloud", ["gcp", "google cloud", "google cloud platform"]),
    "Cloud": ("Cloud", ["cloud platforms", "cloud computing", "public cloud", "cloud services", "cloud infrastructure", "cloud-native", "cloud native"]),
    "Serverless": ("Cloud", ["serverless", "cloud functions", "cloudflare workers"]),
    "Docker": ("DevOps", ["docker", "docker compose", "docker-compose", "dockerfile"]),
    "Containers": ("DevOps", ["containers", "containerization", "containerisation", "containerized", "container orchestration", "podman"]),
    "Kubernetes": ("DevOps", ["kubernetes", "k8s", "eks", "aks", "gke", "openshift"]),
    "Helm": ("DevOps", ["helm charts", "helm chart"]),
    "Terraform": ("DevOps", ["terraform", "opentofu", "pulumi", "cloudformation", "infrastructure as code", "iac"]),
    "Ansible": ("DevOps", ["ansible", "puppet", "chef"]),
    "Jenkins": ("DevOps", ["jenkins"]),
    "GitHub Actions": ("DevOps", ["github actions"]),
    "GitLab CI": ("DevOps", ["gitlab ci", "gitlab-ci", "gitlab ci/cd"]),
    "CI/CD": ("DevOps", ["ci/cd", "ci cd", "cicd", "ci/cd pipelines", "continuous integration", "continuous delivery", "continuous deployment", "ci/cd pipeline"]),
    "Argo CD": ("DevOps", ["argocd", "argo cd", "gitops"]),
    "Prometheus": ("DevOps", ["prometheus"]),
    "Grafana": ("DevOps", ["grafana"]),
    "Observability": ("DevOps", ["observability", "datadog", "new relic", "opentelemetry", "monitoring tools", "application monitoring"]),
    "Linux": ("Systems", ["linux", "unix", "ubuntu", "centos", "rhel", "linux/unix", "unix/linux"]),
    "Nginx": ("DevOps", ["nginx"]),
    "SRE": ("DevOps", ["site reliability", "site reliability engineering", "sre"]),
    # Systems and networks
    "Networking": ("Systems", ["tcp/ip", "dns", "computer networks", "networking", "network protocols", "networking concepts", "http/https", "load balancing", "load balancer", "osi model"]),
    "Operating Systems": ("Systems", ["operating systems", "operating system", "os internals", "windows internals", "linux internals", "kernel"]),
    "eBPF": ("Systems", ["ebpf", "bpf", "bpftrace"]),
    "Embedded Systems": ("Systems", ["embedded systems", "embedded c", "firmware", "rtos", "microcontroller", "microcontrollers"]),
    "Multithreading": ("Systems", ["multithreading", "multi-threading", "concurrency", "concurrent programming"]),
    "Distributed Systems": ("Systems", ["distributed systems", "distributed computing", "distributed system"]),
    "Virtualization": ("Systems", ["vmware", "hyper-v", "virtualization", "virtual machines", "kvm"]),
    # Security
    "SIEM": ("Security", ["siem", "splunk", "qradar", "arcsight", "microsoft sentinel", "azure sentinel", "elastic siem", "elastic security", "logrhythm", "chronicle"]),
    "SOC": ("Security", ["soc", "soc analyst", "security operations", "security operations center", "security operations centre", "security monitoring", "alert triage"]),
    "Incident Response": ("Security", ["incident response", "incident handling", "dfir", "security incidents", "incident management"]),
    "EDR": ("Security", ["edr", "xdr", "endpoint detection", "endpoint security", "crowdstrike", "sentinelone", "microsoft defender", "wazuh", "carbon black", "etw"]),
    "IDS/IPS": ("Security", ["ids/ips", "ids", "ips", "intrusion detection", "intrusion prevention", "snort", "suricata", "zeek"]),
    "Threat Intelligence": ("Security", ["threat intelligence", "threat intel", "cti", "stix", "taxii", "opencti", "misp", "iocs"]),
    "Threat Detection": ("Security", ["threat detection", "threat hunting", "detection engineering", "sigma rules", "yara", "detection rules"]),
    "MITRE ATT&CK": ("Security", ["mitre att&ck", "mitre attack", "mitre", "att&ck", "atomic red team"]),
    "Malware Analysis": ("Security", ["malware analysis", "malware", "reverse engineering", "ida pro", "ghidra", "sandboxing", "sandbox"]),
    "Digital Forensics": ("Security", ["digital forensics", "forensics", "forensic analysis", "autopsy", "volatility", "ftk"]),
    "Penetration Testing": ("Security", ["penetration testing", "pentesting", "pen testing", "penetration tests", "vapt", "ethical hacking", "red team", "red teaming", "metasploit", "kali linux", "ctf", "offensive security"]),
    "Vulnerability Management": ("Security", ["vulnerability assessment", "vulnerability assessments", "vulnerability management", "vulnerability scanning", "vulnerabilities", "nessus", "qualys", "openvas", "cve", "cvss"]),
    "Application Security": ("Security", ["application security", "appsec", "owasp", "owasp top 10", "secure coding", "web security", "web application security", "sast", "dast", "devsecops", "secure sdlc", "product security", "codeql", "semgrep"]),
    "Burp Suite": ("Security", ["burp suite", "burpsuite", "burp", "owasp zap"]),
    "Wireshark": ("Security", ["wireshark", "tcpdump", "npcap", "packet analysis", "packet capture", "network traffic analysis"]),
    "Nmap": ("Security", ["nmap"]),
    "Network Security": ("Security", ["network security", "firewall", "firewalls", "vpn", "waf", "zero trust"]),
    "Cloud Security": ("Security", ["cloud security", "cspm", "cnapp", "container security", "kubernetes security"]),
    "Supply-Chain Security": ("Security", ["supply chain security", "software supply chain", "supply-chain security", "supply-chain", "sbom", "sigstore", "slsa", "dependency scanning", "sca", "typosquatting", "dependency confusion"]),
    "Cryptography": ("Security", ["cryptography", "encryption", "cryptographic", "aes", "rsa", "pki", "tls", "ssl/tls", "post-quantum", "ml-kem", "hashing"]),
    "IAM": ("Security", ["iam", "identity and access management", "active directory", "okta", "sso", "oauth", "oauth2", "jwt", "authentication", "saml"]),
    "GRC": ("Security", ["grc", "iso 27001", "nist", "soc 2", "pci dss", "gdpr", "risk assessment", "security compliance", "hipaa"]),
    # Testing
    "Selenium": ("Testing", ["selenium", "webdriver", "appium"]),
    "Playwright": ("Testing", ["playwright", "cypress", "puppeteer"]),
    "PyTest": ("Testing", ["pytest"]),
    "JUnit": ("Testing", ["junit", "testng", "mockito"]),
    "Jest": ("Testing", ["jest", "vitest", "mocha"]),
    "Postman": ("Testing", ["postman", "api testing"]),
    "Performance Testing": ("Testing", ["jmeter", "load testing", "performance testing", "k6", "locust"]),
    "Test Automation": ("Testing", ["test automation", "automation testing", "automated testing", "automated tests", "automation frameworks"]),
    "Manual Testing": ("Testing", ["manual testing", "test cases", "test plans", "test case"]),
    "Unit Testing": ("Testing", ["unit testing", "unit tests", "tdd", "test-driven development", "unit test"]),
    # Foundations and tools
    "Git": ("Tools", ["git", "github", "gitlab", "bitbucket", "version control"]),
    "Jira": ("Tools", ["jira", "confluence"]),
    "Agile": ("Tools", ["agile", "scrum", "kanban", "agile methodologies"]),
    "Data Structures & Algorithms": ("Foundations", ["data structures", "algorithms", "dsa", "data structures and algorithms", "data structures & algorithms", "problem solving", "problem-solving"]),
    "OOP": ("Foundations", ["oop", "oops", "object-oriented", "object oriented", "object-oriented programming", "object oriented programming"]),
    "System Design": ("Foundations", ["system design", "scalable systems", "software architecture", "high-level design", "low-level design"]),
    "Design Patterns": ("Foundations", ["design patterns", "solid principles", "clean code"]),
    "Blockchain": ("Foundations", ["blockchain", "web3", "ethereum", "smart contracts"]),
    "Game Development": ("Foundations", ["unity3d", "unity engine", "unreal engine", "godot", "game development"]),
}

# Names that are also ordinary words or single letters: found only in the right surroundings, in their own case.
SPECIAL: dict[str, list[re.Pattern[str]]] = {
    "C": [re.compile(r"(?<![\w+#.&/-])C(?=\s*(?:,|/\s?C\+\+|\)|and C\+\+|or C\+\+|programming|language))"), re.compile(r"(?<=[,/(] )C(?=[,)])"), re.compile(r"(?<![\w+#.])C/C\+\+")],
    "Go": [re.compile(r"(?<![\w.])Go(?=\s*(?:,|/|\)|\(|lang|programming|developer|engineer|and Python|or Python|or Java|or Rust|and Rust|microservices))"), re.compile(r"(?<=[,/(] )Go(?=\s*(?:[,/).;]|or\b|and\b|$))", re.M)],
    "R": [re.compile(r"(?<![\w.&])R(?=\s*(?:,|/|\)|programming|language|or Python|and Python|and SQL))"), re.compile(r"(?<=[,/(] )R(?=[,/).])"), re.compile(r"\b(?:Python|SQL) (?:or|and) R\b")],
    "Swift": [re.compile(r"\bSwift\b(?=\s*(?:[,/).;]|$|and\b|or\b|programming|language|developer|engineer|\d|UI\b))", re.M)],
    "Electron": [re.compile(r"\bElectron\b(?=\s*(?:,|/|\)|app|desktop|and\b))")],
    "Express": [re.compile(r"(?<=[,/(] )Express\b(?=\s*(?:[,/).;]|and\b|$))", re.M)],
    "Helm": [re.compile(r"\bHelm\b(?! of)")],
    "Chef": [],
}

# Words the dictionary knows that also mean something else in a job post. They count only when written this way.
CASED = {
    "rest": re.compile(r"\bREST\b"),
    "rag": re.compile(r"\bRAG\b"),
    "soc": re.compile(r"\bSOC\b(?!\s*(?:2|1|II|I)\b)"),
    "ids": re.compile(r"\bIDS\b"),
    "ips": re.compile(r"\bIPS\b"),
    "sca": re.compile(r"\bSCA\b"),
    "iam": re.compile(r"\bIAM\b"),
    "chef": re.compile(r"\bChef\b(?=\s*[,/)])"),
    "puppet": re.compile(r"\bPuppet\b(?=\s*[,/)])"),
    "excel": re.compile(r"\bExcel\b(?!\s+(?:in|at|as|by)\b)"),
    "spark": re.compile(r"\bSpark\b"),
    "hive": re.compile(r"(?:Hadoop|Spark|HDFS|Pig|Presto)[\s,/&a-z]{1,8}Hive\b|\bHive\b(?=.{0,60}(?:Hadoop|Spark|HDFS|Presto|HBase|warehous))"),
    "rails": re.compile(r"\bRails\b"),
    "rust": re.compile(r"\bRust\b"),
    "dart": re.compile(r"\bDart\b"),
    "gemini": re.compile(r"\bGemini\b"),
    "claude": re.compile(r"\bClaude\b"),
    "chronicle": re.compile(r"\bChronicle\b(?=\s*[,/)])"),
    "etw": re.compile(r"\bETW\b"),
    "ml": re.compile(r"\bML\b(?!-(?:KEM|DSA))"),
    "dsa": re.compile(r"(?<![\w-])DSA\b(?!-)"),
    "cti": re.compile(r"\bCTI\b"),
    "ctf": re.compile(r"\bCTFs?\b"),
    "aes": re.compile(r"\bAES\b"),
    "rsa": re.compile(r"\bRSA\b"),
    "sandbox": re.compile(r"\b[Ss]andbox(?:ing)?\b(?=.{0,40}(?:malware|detonat|gVisor|untrusted))"),
    "kernel": re.compile(r"\b(?:[Ll]inux|OS|[Ww]indows|eBPF)\s+[Kk]ernel\b|\b[Kk]ernel (?:module|driver|development|programming)"),
    "authentication": re.compile(r"\b[Aa]uthentication\b(?=.{0,30}(?:authori[sz]ation|OAuth|JWT|SSO))"),
    "encryption": re.compile(r"\b[Ee]ncryption\b"),
    "malware": re.compile(r"\b[Mm]alware\b(?=.{0,20}(?:analysis|detect|research|reverse))"),
    "hashing": re.compile(r"\b[Hh]ashing\b(?=.{0,40}(?:SHA|crypt|encrypt))"),
    "transformers": re.compile(r"\b[Tt]ransformers?\b(?=.{0,60}(?:BERT|GPT|LLM|NLP|model|Hugging|attention))"),
    "containers": re.compile(r"\b[Cc]ontainers?\b(?=.{0,60}(?:Docker|Kubernetes|k8s|orchestrat|cloud))"),
    "vite": re.compile(r"\bVite\b"),
    "vue": re.compile(r"\bVue\b"),
    "chatgpt": re.compile(r"\bChatGPT\b"),
}

IMPLIES: dict[str, list[str]] = {
    "Java": ["OOP"], "C++": ["OOP"], "C#": ["OOP"], "Kotlin": ["OOP"], "Dart": ["OOP"],
    "FastAPI": ["Python", "REST APIs"], "Django": ["Python"], "Flask": ["Python"], "PyTest": ["Python", "Unit Testing"],
    "Pandas": ["Python"], "NumPy": ["Python"], "PyTorch": ["Python", "Deep Learning", "Machine Learning"], "scikit-learn": ["Python", "Machine Learning"],
    "TensorFlow": ["Deep Learning", "Machine Learning"], "Keras": ["Deep Learning"], "Deep Learning": ["Machine Learning"], "Gradient Boosting": ["Machine Learning"],
    "YOLO": ["Computer Vision", "Deep Learning"], "OpenCV": ["Computer Vision"], "OCR": ["Computer Vision"], "Anomaly Detection": ["Machine Learning"],
    "RAG": ["LLMs"], "AI Agents": ["LLMs", "Generative AI"], "MCP": ["AI Agents", "LLMs"], "LLM Security": ["LLMs"], "LangChain": ["LLMs"], "Claude API": ["LLMs", "Generative AI"],
    "OpenAI API": ["LLMs", "Generative AI"], "Ollama": ["LLMs"], "LLMs": ["Generative AI"], "Prompt Engineering": ["Generative AI"], "Fine-tuning": ["Deep Learning"],
    "Next.js": ["React", "JavaScript"], "React": ["JavaScript"], "Angular": ["JavaScript"], "Vue": ["JavaScript"], "TypeScript": ["JavaScript"], "three.js": ["JavaScript"],
    "Node.js": ["JavaScript"], "Express": ["Node.js", "JavaScript", "REST APIs"], "NestJS": ["Node.js", "TypeScript"], "Redux": ["React"],
    "Spring Boot": ["Java"], "Hibernate": ["Java"], ".NET": ["C#"], "WPF": ["C#", ".NET"], "Flutter": ["Dart"], "Tailwind CSS": ["CSS"],
    "PostgreSQL": ["SQL", "Databases"], "MySQL": ["SQL", "Databases"], "SQLite": ["SQL", "Databases"], "SQL Server": ["SQL", "Databases"], "Oracle DB": ["SQL", "Databases"],
    "MongoDB": ["NoSQL", "Databases"], "Redis": ["NoSQL"], "Neo4j": ["NoSQL"], "Cassandra": ["NoSQL"], "DynamoDB": ["NoSQL", "AWS"],
    "Kubernetes": ["Containers"], "Docker": ["Containers"], "Helm": ["Kubernetes", "Containers"], "GitHub Actions": ["CI/CD", "Git"], "Jenkins": ["CI/CD"], "GitLab CI": ["CI/CD", "Git"],
    "Argo CD": ["CI/CD", "Kubernetes"], "Prometheus": ["Observability"], "Grafana": ["Observability"], "AWS": ["Cloud"], "Azure": ["Cloud"], "GCP": ["Cloud"],
    "eBPF": ["Linux", "Operating Systems"], "SIEM": ["SOC"], "Burp Suite": ["Application Security"], "Wireshark": ["Networking"], "Nmap": ["Networking"],
    "IDS/IPS": ["Network Security"], "Threat Intelligence": ["Threat Detection"], "MITRE ATT&CK": ["Threat Detection"], "Apache Spark": ["ETL"], "Airflow": ["ETL", "Python"],
    "Jest": ["JavaScript", "Unit Testing"], "JUnit": ["Java", "Unit Testing"], "Selenium": ["Test Automation"], "Playwright": ["Test Automation"], "Bash": ["Linux"],
    "Data Visualization": ["Data Analysis"], "Power BI": ["Data Visualization"], "Tableau": ["Data Visualization"], "Supply-Chain Security": ["Application Security"],
}

# Not the same thing, but someone who knows one learns the other quickly: worth part of the credit, and said plainly.
CLOSE: dict[str, list[str]] = {
    "AWS": ["GCP", "Azure", "Cloud", "Kubernetes"], "Azure": ["AWS", "GCP", "Kubernetes"], "GCP": ["AWS", "Azure", "Kubernetes"], "Cloud": ["Kubernetes", "Docker"],
    "Angular": ["React", "Vue"], "Vue": ["React", "Angular"], "React": ["Next.js", "Vue", "Angular"], "React Native": ["Flutter", "React"], "Flutter": ["React Native"],
    "TensorFlow": ["PyTorch", "Keras"], "Keras": ["PyTorch", "TensorFlow"], "PyTorch": ["TensorFlow"], "MySQL": ["PostgreSQL", "SQLite"], "PostgreSQL": ["MySQL"],
    "SQL Server": ["PostgreSQL", "MySQL"], "Oracle DB": ["PostgreSQL", "MySQL"], "NoSQL": ["MongoDB", "Redis"], "DynamoDB": ["MongoDB"], "Cassandra": ["MongoDB"],
    "Django": ["FastAPI", "Flask"], "Flask": ["FastAPI", "Django"], "FastAPI": ["Flask", "Django"], "Express": ["Node.js", "FastAPI"], "Spring Boot": ["Java", "FastAPI"],
    "GitLab CI": ["GitHub Actions", "Jenkins"], "Jenkins": ["GitHub Actions"], "GitHub Actions": ["Jenkins"], "Argo CD": ["Jenkins", "GitHub Actions"], "Terraform": ["Helm", "Kubernetes"],
    "Ansible": ["Jenkins", "Helm"], "Kafka": ["Message Queues", "Redis"], "Message Queues": ["Kafka", "Redis"], "Grafana": ["Prometheus"], "Observability": ["Prometheus", "SIEM"],
    "Kotlin": ["Java"], "C#": ["Java", "C++"], "C": ["C++"], "C++": ["C"], "Rust": ["C++", "Go"], "Scala": ["Java"], "Go": ["C++", "Rust"], "Java": ["C#", "C++"],
    "IDS/IPS": ["SIEM", "Network Security"], "EDR": ["SIEM", "Threat Detection"], "SOC": ["SIEM", "Threat Detection"], "Incident Response": ["SOC", "SIEM"], "Malware Analysis": ["Supply-Chain Security", "Digital Forensics"],
    "Vulnerability Management": ["Application Security", "Penetration Testing"], "Penetration Testing": ["Application Security", "Burp Suite"], "Cloud Security": ["Network Security", "Kubernetes"],
    "LangChain": ["LLMs", "AI Agents"], "Hugging Face": ["PyTorch", "Transformers"], "Transformers": ["PyTorch", "NLP"], "NLP": ["LLMs", "Transformers"], "MLOps": ["Docker", "Machine Learning"],
    "Tableau": ["Power BI", "Data Visualization"], "Power BI": ["Tableau", "Data Visualization"], "Selenium": ["Playwright"], "JUnit": ["PyTest"], "Test Automation": ["PyTest", "Unit Testing"],
    "Apache Spark": ["Pandas"], "Airflow": ["ETL"], "Snowflake": ["PostgreSQL", "BigQuery"], "BigQuery": ["PostgreSQL", "Snowflake"], "GraphQL": ["REST APIs"], "gRPC": ["REST APIs"],
}

# Too common to say much about a job: they count a little, and are never the reason to choose one.
GENERIC = {"Agile", "Jira", "Git", "Excel", "Data Structures & Algorithms", "OOP", "Databases", "Statistics", "Data Analysis", "Operating Systems", "HTML", "CSS", "Data Visualization", "Networking", "Manual Testing"}

GROUP = {name: group for name, (group, _) in SKILLS.items()}
ALL = list(SKILLS)
_ALIAS = {alias.lower(): name for name, (_, aliases) in SKILLS.items() for alias in aliases}
_MASTER = re.compile(
    r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(a) for a in sorted(_ALIAS, key=len, reverse=True)) + r")(?![A-Za-z0-9+#])", re.IGNORECASE
)


@lru_cache(maxsize=4096)
def count(text: str) -> dict[str, int]:
    """Each skill the text names, and how many times."""
    found: Counter[str] = Counter()
    for match in _MASTER.finditer(text):
        alias = match.group(0).lower()
        rule = CASED.get(alias)
        if rule and not rule.match(text, match.start()) and not rule.search(text, max(0, match.start() - 12), match.end() + 70):
            continue
        found[_ALIAS[alias]] += 1
    for name, patterns in SPECIAL.items():
        hits = sum(len(p.findall(text)) for p in patterns)
        if hits and name in SKILLS:
            found[name] += hits
    return dict(found)


def find(text: str) -> list[str]:
    """The skills a text names, in the dictionary's order."""
    have = count(text or "")
    return [name for name in ALL if name in have]


def without(text: str) -> str:
    """The text with every skill's name cut out: what else it asks for."""
    text = _MASTER.sub(" ", text)
    for patterns in SPECIAL.values():
        for pattern in patterns:
            text = pattern.sub(" ", text)
    return text


def with_implied(names) -> set[str]:
    """A person who knows FastAPI knows Python: the names, and everything they carry with them."""
    out, todo = set(), list(names)
    while todo:
        name = todo.pop()
        if name not in out:
            out.add(name)
            todo.extend(IMPLIES.get(name, ()))
    return out


def closest(name: str, have: set[str]) -> str | None:
    """The nearest skill you do have to one you do not, or None."""
    return next((other for other in CLOSE.get(name, ()) if other in have), None)
