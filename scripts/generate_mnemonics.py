#!/usr/bin/env python3
"""
Unified Mnemonic Engine v2 for OracleDBA Certification Simulators (1Z0-078, 1Z0-083, AZ-900).

Generates:
  - Minimum Exclusive Technical Set-Cover `keywords` (0% leaks in wrong options, 100% coverage)
  - Optional `exclude_keywords` (⛔ EXCEPTO shortcut when shorter than positive keywords)
  - `stem_triggers` (1-2 high-signal triggers literally present in question stem)
  - `rule` (`Trigger ⇒ Keywords`) and clean `anchor`
  - Concept Clusters (`data/clusters.json`) and per-question `cluster_id` / `cluster_title`
  - Syncs `data/az-900.json` -> `az-900/az900_questions.json`
"""

import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
AZ_COPY_PATH = ROOT_DIR / "az-900" / "az900_questions.json"
CLUSTERS_PATH = DATA_DIR / "clusters.json"

# Pure grammatical glue words that must NEVER appear standalone or at the start/end of a phrase
BOUNDARY_STOPWORDS = {
    "a", "an", "the", "of", "to", "in", "on", "at", "for", "by", "with", "from",
    "into", "onto", "upon", "over", "under", "through", "between", "among", "during",
    "within", "about", "against", "across", "around",
    "as", "than", "then", "so", "such", "if", "unless", "until", "while", "when",
    "where", "which", "who", "whom", "whose", "what", "whether", "that", "this",
    "these", "those", "and", "or", "nor", "but", "yet",
    "is", "are", "was", "were", "be", "been", "being", "am",
    "have", "has", "had", "having", "do", "does", "did", "done", "doing",
    "it", "its", "they", "them", "their", "you", "your", "we", "our", "he", "she",
    "his", "her", "there", "here", "each", "every", "some", "any",
    "via", "per", "e.g", "i.e", "etc",
}

# Modal/quantifier words allowed inside 2-3 word technical clauses (e.g. "before installing", "log file only", "can be written")
# but strictly forbidden as 1-word standalone keywords.
CLAUSE_MODIFIERS = {
    "not", "no", "none", "only", "both", "either", "neither", "all", "always", "never",
    "before", "after", "without", "can", "cannot", "could", "may", "might", "must",
    "shall", "should", "will", "would", "also", "just", "even", "still", "already",
    "often", "very", "too", "more", "most", "less", "least", "many", "much", "few",
    "several", "other", "another", "same", "using", "used", "use", "uses",
}

# Empty filler words that should never be standalone 1-word keywords or carry a 2-word phrase alone
FILLER_WORDS = BOUNDARY_STOPWORDS | CLAUSE_MODIFIERS | {
    "yes", "true", "false", "correct", "incorrect", "right", "wrong",
    "option", "options", "answer", "answers", "statement", "statements", "question",
    "following", "below", "above", "one", "two", "three", "four", "five",
    "six", "seven", "eight", "first", "second", "third", "new", "old", "current",
    "way", "case", "part", "set", "sets", "list", "number", "count", "item", "items",
    "action", "actions", "task", "tasks", "step", "steps", "work", "need", "needs",
    "needed", "require", "requires", "required", "allow", "allows", "allowed",
    "help", "helps", "make", "makes", "ensure", "ensures", "keep", "keeps",
    "remain", "remains", "become", "becomes", "different", "specific", "certain",
    "available", "existing", "default", "provide", "provides", "provided",
    "support", "supports", "supported", "include", "includes", "included",
    "contain", "contains", "contained", "perform", "performs", "performed",
    "thing", "things", "result", "results",
}

# Generic words (not standalone 1-word technical discriminators in token mode)
GENERIC_WORDS = FILLER_WORDS | {
    "database", "databases", "system", "systems", "server", "servers", "service",
    "services", "resource", "resources", "account", "accounts", "user", "users",
    "group", "groups", "file", "files", "data", "table", "tables", "row", "rows",
    "column", "columns", "value", "values", "type", "types", "mode", "modes",
    "name", "names", "time", "date", "size", "state", "status", "level", "order",
    "enable", "enables", "enabled", "disable", "disables", "disabled",
    "create", "creates", "created", "creating", "delete", "deletes", "deleted",
    "update", "updates", "updated", "change", "changes", "changed", "manage",
    "manages", "managed", "configure", "configures", "configured", "run", "runs",
    "running", "start", "starts", "started", "stop", "stops", "stopped", "check",
    "checks", "checked", "access", "control", "management", "network", "storage",
    "compute", "cloud", "azure", "oracle", "cluster", "node", "nodes", "instance",
    "instances", "disk", "disks", "memory", "process", "processes", "session",
    "sessions", "command", "commands", "parameter", "parameters", "configuration",
    "setting", "settings", "feature", "features", "capability", "capabilities",
    "benefit", "benefits", "tool", "tools", "application", "applications",
    "workload", "workloads", "environment", "environments", "organization",
    "company", "team", "teams", "customer", "customers", "client", "clients",
    "host", "hosts", "region", "regions", "zone", "zones", "tier", "tiers",
    "plan", "plans", "cost", "costs", "price", "pricing", "automatically",
    "manually", "directly", "single", "multiple",
}

# Valid 1-word technical terms (Oracle 19c + Azure Fundamentals)
ALLOWED_TECHNICAL_SINGLE_WORDS = {
    # Oracle daemons, utilities, tools, commands
    "oclumon", "osysmond", "ologgerd", "crsd", "evmd", "cssd", "gimr", "ohasd",
    "srvctl", "asmcmd", "crsctl", "cluvfy", "cluvfy.sh", "ocrdump", "ocrcheck",
    "ocrconfig", "acfsutil", "advm", "acfs", "afd", "olfs", "oka", "dbca", "dbua",
    "oui", "roohctl", "appvipcfg", "orapwd", "adrci", "opatch", "opatchauto",
    "newtemplate", "ctssd", "runfixup.sh", "sbtio.log",
    "rman", "datapump", "expdp", "impdp", "orainstroot.sh", "root.sh", "rootcrs.pl",
    "lsnrctl", "tnsping", "sqlplus", "asmca", "emca", "emctl", "dgmgrl",
    # Oracle internals, views, modes, privileges, concepts
    "osasm", "osdba", "osoper", "osbkp", "osdgdba", "oskmdba", "osracdba", "oinstall",
    "scan", "gns", "vip", "vips", "ocr", "votedisk", "failgroup", "quorum",
    "spfile", "pfile", "fra", "sga", "pga", "uga", "awr", "addm", "ash", "statspack",
    "ckpt", "smon", "pmon", "lgwr", "dbwr", "arcn", "lmon", "lmd", "lms", "lck",
    "archivelog", "noarchivelog", "omf", "recyclebin", "autoupgrade", "preupgrade",
    "multisection", "sharding", "vpd", "qos", "grd", "rebalance", "quiesced",
    "flashback", "crosscheck", "duplexing", "keystore", "wallet", "tde",
    "unplug", "unplugged", "plug", "plugged", "sparse", "snapshot", "snapshots",
    "standby", "dataguard", "clusterware", "rac", "exadata", "flex", "hub", "leaf", "evict",
    "evicted", "eviction", "affinity", "cursors", "enqueues", "interconnect",
    "tnsnames.ora", "sqlnet.ora", "ocr.loc", "b*tree", "bitmap", "histogram",
    "histograms", "baseline", "baselines", "rat", "unicode", "al32utf8",
    "preinstallation", "rpm", "out-of-place", "in-place", "nonrolling", "rolling",
    "read-only", "read/write", "serially", "parallel", "undrop", "stateless",
    "stateful", "auxiliary", "duplex", "obsolete", "expired", "archival",
    "enqueued", "redo", "undo", "synergy", "ping", "pings", "skew", "latency",
    "multiplexing", "asynchronous", "synchronous", "bottleneck", "overhead",
    "compression", "encrypted", "encryption", "auditing", "replicated", "replication",
    "restart", "shutdown", "mount", "nomount", "restricted", "upgrade",
    "downgrade", "fixup", "fix-up", "prerequisite", "prerequisites", "silent",
    "response", "template", "pdb", "pdbs", "cdb", "cdbs", "proxy", "replica",
    "synchronization", "sync", "converts", "convert", "relocated", "relocate",
    "failover", "fallback", "load-balancing", "balancing", "disjoint",
    "deterministic", "estimation", "cardinality", "selectivity", "partitioned",
    "partitioning", "locally", "dictionary", "incremental", "cumulative",
    "differential", "consistent", "inconsistent", "self-contained", "trace",
    "binary", "bfile", "clob", "blob", "sysdba", "sysasm", "sysoper", "sysbackup",
    # Azure services, concepts, acronyms, SKUs, tiers, CLI/IaC
    "entra", "rbac", "abac", "policy", "policies", "blueprints", "blueprint",
    "locks", "lock", "canotdelete", "readonly", "advisor", "monitor", "sentinel",
    "defender", "bastion", "bicep", "arm", "nsg", "nsgs", "asg", "vnet", "vnets",
    "vpn", "expressroute", "cdn", "dns", "mfa", "sso", "sla", "slas", "tco",
    "capex", "opex", "iaas", "paas", "saas", "faas", "serverless", "kubernetes",
    "aks", "aci", "functions", "cosmos", "synapse", "databricks", "hdinsight",
    "iot", "arc", "lighthouse", "purview", "automanage", "keyvault", "vault",
    "rehydrated", "rehydration", "immutable", "immutability", "lrs", "zrs",
    "grs", "ra-grs", "gzrs", "ra-gzrs", "smb", "nfs", "rest", "blob", "blobs",
    "queues", "hot", "cool", "cold", "archive", "sovereign", "government",
    "pay-as-you-go", "on-demand", "self-service", "auto-scaling", "autoscaling",
    "elasticity", "scalability", "agility", "predictability", "reliability",
    "availability", "resiliency", "durability", "geo-redundant", "georedundant",
    "zone-redundant", "multifactor", "multi-factor", "passwordless", "biometric",
    "federated", "federation", "phishing", "ddos", "firewall", "peering",
    "subnet", "subnets", "cidr", "gateway", "gateways", "cmdlet", "cmdlets",
    "powershell", "bash", "cli", "json", "yaml", "terraform", "ansible",
    "ephemeral", "spot", "reserved", "reservations", "savings", "budgets",
    "budget", "tags", "tag", "tagging", "scope", "scopes", "tenant", "tenants",
    "subscription", "subscriptions", "hypervisor", "bare-metal", "geographies",
    "geography", "latency", "throughput", "bandwidth", "egress", "ingress",
    "meter", "metered", "metering", "amortized", "forecast", "forecasting",
    "telemetry", "metrics", "logs", "alerts", "alerting", "workbooks",
    "diagnostics", "kusto", "kql", "waf", "nat", "udr", "bgp", "ipsec",
    "ikev2", "s2s", "p2s", "private", "public", "hybrid", "multicloud",
    "multi-cloud", "deallocate", "deallocated", "stopped", "provision",
    "provisioning", "orchestration", "idempotent", "declarative", "imperative",
    "devops", "pipelines", "repos", "artifacts", "boards", "github", "docker",
    "container", "containers", "acr", "appservice", "logic", "eventgrid",
    "servicebus", "databox", "azcopy", "migrate", "asr", "backup", "vaults",
    "compliance", "gdpr", "iso", "hipaa", "soc", "nist", "privacy", "trust",
    "zero-trust", "defense-in-depth", "perimeter", "encryption", "cmk", "pmk",
    "tls", "https", "ssh", "rdp", "jit", "pim", "b2b", "b2c", "oauth", "oidc",
    "saml", "kerberos", "ntlm", "ldap", "domain", "ad", "kerberos", "vmss",
    "scaleset", "availabilityset", "fault", "update", "sku", "skus", "quota",
    "quotas", "vcpu", "vcpus", "iops", "nvme", "ssd", "hdd", "premium",
    "standard", "ultra", "consumption", "dedicated", "isolated", "shared",
    "multi-tenant", "single-tenant", "stateless", "stateful", "ephemeral",
    "replicated", "replication", "failover", "failback", "rto", "rpo",
    "unmanaged", "managed", "disk", "snapshot", "snapshots", "sas", "rbac",
    "portal", "cloudshell", "sandbox", "learn", "marketplace", "billing",
    "invoice", "invoices", "ea", "mca", "csp", "free", "preview", "ga",
    "deprecated", "legacy", "lifecycle", "retention", "soft-delete", "purge",
    "versioning", "hierarchical", "namespace", "adls", "parquet", "avro",
    "orc", "spark", "sql", "nosql", "gremlin", "cassandra", "mongodb",
    "postgresql", "mysql", "mariadb", "redis", "cache", "hdinsight",
    "machine", "cognitive", "openai", "bot", "speech", "vision", "translator",
    "quantum", "digital", "twins", "spatial", "sphere", "stack", "hci",
    "outpost", "outposts", "wavelength", "vmware", "avs", "citrix", "avd",
    "virtualdesktop", "wvd", "bastion", "frontdoor", "traffic", "appgw",
    "natgateway", "privateendpoint", "privatelink", "serviceendpoint",
    "custom", "built-in", "builtin", "exemptions", "exemption", "remediation",
    "initiative", "initiatives", "assignment", "assignments", "inheritance",
    "inherited", "override", "overrides", "precedence", "deny", "allow",
    "audit", "append", "modify", "deployifnotexists", "disabled",
    "child", "parent", "root", "hierarchy", "nested", "scoped", "scope",
}

# Meaningful content adjectives/verbs/nouns that combine well inside 2-3 word technical spans
MEANINGFUL_MODIFIERS = {
    "minimum", "maximum", "serially", "parallel", "automatically", "manually",
    "directly", "shared", "local", "global", "remote", "primary", "standby",
    "single", "multiple", "empty", "full", "sparse", "binary", "trace",
    "silent", "online", "offline", "active", "inactive", "consistent",
    "inconsistent", "optional", "mandatory", "required", "forbidden",
    "prohibited", "retained", "forever", "cleared", "purged", "relocated",
    "reconnected", "reassigned", "evicted", "stopped", "started", "mounted",
    "unmounted", "opened", "closed", "dropped", "undropped", "encrypted",
    "compressed", "replicated", "duplicated", "cloned", "upgraded", "patched",
    "rolling", "nonrolling", "out-of-place", "in-place", "read-only",
    "read/write", "pay-as-you-go", "capital", "operational", "physical",
    "logical", "virtual", "dedicated", "ephemeral", "stateless", "stateful",
    "dynamic", "static", "horizontal", "vertical", "elastic", "predictable",
    "redundant", "geo-redundant", "zone-redundant", "locally", "regional",
    "zonal", "global", "private", "public", "hybrid", "sovereign",
    "declarative", "imperative", "idempotent", "centralized", "granular",
    "hierarchical", "inherited", "explicit", "implicit", "conditional",
    "multifactor", "passwordless", "anonymous", "authenticated", "authorized",
    "encrypted", "decrypted", "rehydrated", "immutable", "archived",
    "cold", "cool", "hot", "lowered", "increased", "decreased", "reduced",
    "isolated", "serialized", "balanced", "routed", "tracked", "ignored",
    "overridden", "overrides", "prevents", "allows", "guarantees", "eliminates",
    "reduces", "requires", "exempt", "deny", "audit", "alert", "alerts",
    "not", "cannot", "never", "only", "without", "before", "after",
}

# Clean cluster definitions per exam: (cluster_id, domain, title, masterRule, match_patterns)
CLUSTER_SPECS: Dict[str, List[Tuple[str, str, str, str, List[str]]]] = {
    "1z0-078": [
        ("078-gi-patching", "rac", "GI Patching, ZDP & Rolling Updates",
         "Zero-downtime / out-of-place GI patching keeps 19c RAC running, relocates VIPs on patched node, updates root.sh, and leaves ACFS/AFD/OKA out-of-band.",
         [r"zero downtime patching", r"fleet patching", r"opatch", r"patchset", r"out-of-place", r"rolling patch", r"psu", r"ru\b"]),
        ("078-clusterware-ocr", "grid", "Clusterware, crsctl, OCR & Voting Disks",
         "crsctl manages CRS/resources/CSS/OCR/voting (query css votedisk, ocr.loc, ocrdump, cluvfy); voting disks follow 2N+1 redundancy.",
         [r"\bcrsctl\b", r"\bocr\b", r"ocrdump", r"ocrcheck", r"ocrconfig", r"votedisk", r"voting", r"rootcrs", r"cluvfy", r"\bcss\b", r"\bcrs\b"]),
        ("078-node-lifecycle", "rac", "Node Add/Delete & GI Upgrade",
         "Node deletion runs delete node on surviving node + rootcrs.pl -deconfig -force on removed node; GI upgrades run out-of-place with cluvfy fixups.",
         [r"delete node", r"add node", r"deconfig", r"host04", r"first cluster node", r"upgrade.*grid", r"one-node cluster"]),
        ("078-scan-vip-gns", "rac", "SCAN, VIPs, GNS & Connect-Time Load Balancing",
         "SCAN uses 3 VIPs/listeners across cluster; client-side/server-side connect-time balancing happens at initial connect; GNS delegates subdomain dynamically.",
         [r"\bscan\b", r"\bgns\b", r"\bvip\b", r"\bvips\b", r"load balancing", r"listener", r"appvipcfg"]),
        ("078-server-pools-qos", "rac", "Server Pools, Policy-Managed RAC & QoS",
         "Policy-managed DBs bind services to server pools via cardinality/importance; QoS manages policy sets (cannot edit policy set directly when QoS active).",
         [r"server pool", r"prod_pool", r"policy[- ]managed", r"administrator[- ]managed", r"\bqos\b", r"quality of service", r"category", r"cardinality"]),
        ("078-services-srvctl", "rac", "RAC Services, srvctl & Multitenant RAC",
         "srvctl manages RAC DBs/PDBs/services; UNIFORM services run on all pool instances, SINGLETON on one; local temp/undo per instance.",
         [r"\bsrvctl\b", r"uniform", r"singleton", r"preferred", r"available", r"fail back", r"multitenant", r"\bpdb", r"cdb1"]),
        ("078-rac-on-node", "rac", "RAC One Node, DBCA & Templates",
         "RAC One Node enables online conversion to multi-instance RAC, rolling patches, and Omotion failover; DBCA creates templates/PDBs/RAC clones.",
         [r"rac one node", r"\bdbca\b", r"template", r"omotion"]),
        ("078-cache-fusion-grd", "rac", "Cache Fusion, GRD, Affinity & Diagnostics",
         "GRD lives in shared pool of every instance; Cache Fusion coordinates block pings/waiters; CHM (osysmond/ologgerd/oclumon) collects OS metrics; ADDM/AWR inspect interconnect skew.",
         [r"\bgrd\b", r"cache fusion", r"affinity", r"block pings", r"oclumon", r"osysmond", r"ologgerd", r"waiters", r"library cache", r"sequence", r"interconnect", r"sga", r"undo"]),
        ("078-flex-asm", "asm", "Flex ASM, ASM Network & Client Failover",
         "Flex ASM allows DB clients to connect remotely over dedicated ASM network and fail over across ASM instances; password files reside in ASM disk group.",
         [r"flex asm", r"asm instance", r"asm client", r"asm_power_limit", r"asm_diskgroups", r"v\$fixed_table", r"password file"]),
        ("078-asm-diskgroups", "asm", "ASM Disk Groups, Redundancy, Mirroring & ADVM",
         "HIGH redundancy = 3-way mirror (3 AU copies), NORMAL = 2-way; quorum failgroups hold OCR/voting; ADVM/RDBMS compatibility attributes govern features.",
         [r"redundancy", r"failgroup", r"quorum", r"allocation unit", r"\badvm\b", r"compatible\.asm", r"compatible\.advm", r"disk group", r"asm disk"]),
        ("078-acfs", "acfs", "ACFS File Systems, Snapshots, Auditing & Encryption",
         "ACFS supports online snapshots (serialized clusterwide, same volume), acfsutil audit/encr commands, and storage for database files/executables.",
         [r"\bacfs\b", r"acfsutil", r"snapshot", r"olfs", r"oka"]),
    ],
    "1z0-083": [
        ("083-cdb-pdb-lifecycle", "multitenant", "CDB/PDB Lifecycle, Cloning, Snapshots & Unplug/Plug",
         "CREATE PLUGGABLE DATABASE / PDB_FILE_NAME_CONVERT / OMF / CREATE_FILE_DEST govern PDB creation; snapshot copy PDBs require sparse/storage snapshots; unplug produces XML/PDB archive.",
         [r"snapshot copy", r"sparse copy", r"unplug", r"plug", r"pdb_file_name_convert", r"create_file_dest", r"dbca", r"pdb\$seed", r"clon", r"relocate"]),
        ("083-app-containers", "multitenant", "Application Containers, Sync & Proxy PDBs",
         "Application root installs/upgrades/patches apps; SYNC propagates metadata/data/extended data links to APP PDBs; Proxy PDBs mirror remote PDBs locally.",
         [r"app_root", r"app1_root", r"application root", r"application container", r"application pdb", r"proxy pdb", r"hr_root", r"default_sharing", r"\bsync\b"]),
        ("083-undo-redo-multitenant", "multitenant", "Local vs Shared UNDO & CDB Modes",
         "Local UNDO mode is required for hot cloning/relocate/refreshable PDBs and gives each PDB its own UNDO tablespace; shared UNDO uses CDB$ROOT UNDO.",
         [r"local undo", r"shared undo", r"undo tablespace", r"mount state", r"read only", r"archivelog"]),
        ("083-security-users", "multitenant", "Common/Local Users, Roles, Privileges & Auditing",
         "Common users/roles start with C## (or common prefix) created in CDB$ROOT; local roles/users are prohibited in CDB$ROOT; Privilege Analysis & Schema-Only accounts need no Database Vault.",
         [r"common user", r"local user", r"local role", r"privilege analysis", r"schema only", r"unified audit", r"vpd", r"keystore", r"tde", r"encryption"]),
        ("083-rman-arch", "backup", "RMAN Architecture, Backup Sets, Image Copies & Multisection",
         "Backup sets contain backup pieces (1 piece -> 1 set, compressed, unused block compression); image copies are bit-for-bit; MULTISECTION splits large files serially or in parallel.",
         [r"multisection", r"backup set", r"backup piece", r"image cop", r"binary compression", r"duplex", r"configure.*backup"]),
        ("083-rman-archival-fra", "backup", "RMAN Archival Backups, Retention, Crosscheck & FRA",
         "KEEP FOREVER / archival backups override retention and include SPFILE + control file; CROSSCHECK updates repository status to EXPIRED; FRA holds recovery files.",
         [r"keep forever", r"archival", r"crosscheck", r"expired", r"obsolete", r"\bfra\b", r"fast recovery area", r"retention policy"]),
        ("083-rman-recovery", "backup", "RMAN Recovery, Block Media, Table PITR, Controlfile & SPFILE",
         "RECOVER BLOCK keeps datafile online while blocked blocks wait; RECOVER TABLE uses an auxiliary instance; SPFILE/controlfile autobackup protects metadata; CURRENT redo loss requires incomplete/special recovery.",
         [r"block", r"auxiliary instance", r"control file", r"controlfile", r"spfile", r"lost", r"losing", r"restore", r"recover table", r"redo log", r"orapwd"]),
        ("083-rman-catalog", "backup", "RMAN Recovery Catalog & Virtual Private Catalog",
         "Recovery catalog stores RMAN metadata + stored scripts + historical REPORT SCHEMA; Virtual Private Catalog (VPD-based) isolates target PDB/DB access.",
         [r"recovery catalog", r"virtual private catalog", r"base catalog", r"stored script", r"report schema", r"catalog"]),
        ("083-rman-duplicate", "backup", "RMAN Duplication & Active Database Clone",
         "DUPLICATE FROM ACTIVE DATABASE pushes/pulls without prior backups via auxiliary connection; backup-based duplication works without target connection.",
         [r"duplicate", r"duplication", r"standby", r"active database"]),
        ("083-flashback", "flashback", "Flashback Technologies (Table, Drop, Database, Query)",
         "FLASHBACK TABLE needs ROW MOVEMENT + undo + privilege; FLASHBACK DROP uses RECYCLEBIN (indexes keep system-generated names); FLASHBACK DATABASE uses flashback logs + clean restore point.",
         [r"flashback", r"recyclebin", r"recycle bin", r"row movement", r"restore point", r"undrop"]),
        ("083-upgrade-autoupgrade", "upgrade", "Oracle 19c Database Upgrades, AutoUpgrade & DBUA",
         "Preupgrade/AutoUpgrade checks prerequisites, empties recyclebin, extends tablespaces, and upgrades CDB$ROOT before PDBs; manual catalog/APEX/tnsnames checks may follow.",
         [r"upgrade", r"autoupgrade", r"preupgrade", r"\bdbua\b", r"12c", r"18c", r"19c"]),
        ("083-opatch-gi-restart", "upgrade", "OPatch, OUI, Gold Images, Oracle Restart & Installation",
         "Oracle Restart (GI Standalone) uses CSS/ASM/ACFS and roohctl -enable; Gold Images distribute software homes; oinstall owns Oracle Inventory; OSASM/OSDBA separate duties.",
         [r"opatch", r"gold image", r"oracle restart", r"roohctl", r"orainstroot", r"oinstall", r"osasm", r"osdba", r"preinstallation", r"response file", r"sudo"]),
        ("083-datapump-tts", "multitenant", "Data Pump, Transportable Tablespaces & External Tables",
         "Data Pump (expdp/impdp) migrates/converts conventional to PDBs or transports tablespaces (read-only during export); SQL Developer / CTAS move subsets.",
         [r"data pump", r"transportable", r"plugged-in", r"sql developer", r"ctas", r"create table as select"]),
        ("083-memory-advisors", "performance", "Memory Management (SGA/PGA/UGA), Pools & Advisors",
         "Shared server places UGA in SGA (Large Pool); Dedicated puts UGA in PGA; Memory Advisors size Shared/Buffer/PGA; PDB DB_CACHE_SIZE/SHARED_POOL_SIZE set minimums.",
         [r"\bsga\b", r"\bpga\b", r"\buga\b", r"shared_pool", r"db_cache_size", r"large pool", r"memory advisor", r"hash join", r"sorts"]),
        ("083-awr-addm-alerts", "performance", "AWR, ADDM, Metrics, Baselines & Server-Generated Alerts",
         "STATISTICS_LEVEL=TYPICAL/ALL enables AWR/ADDM; AWR runs in CDB$ROOT and PDBs; stateful alerts clear automatically (DBA_ALERT_HISTORY), stateless alerts require manual clear/purge.",
         [r"\bawr\b", r"\baddm\b", r"alert", r"dba_alert_history", r"statistics_level", r"metric", r"stateless", r"stateful", r"v\$session"]),
        ("083-sql-optimizer", "performance", "SQL Optimizer, Statistics Advisor, Plans & Globalization",
         "Optimizer uses B*Tree height/histograms/adaptive plans; Statistics Advisor inspects stale/missing stats; SQL Tuning Advisor balances single-statement vs workload impact; Unicode stores multi-language.",
         [r"optimizer", r"execution plan", r"statistics advisor", r"sql tuning", r"b\*tree", r"unicode", r"character set", r"where clause", r"checkpoint", r"ckpt", r"smon"]),
    ],
    "az-900": [
        ("az-shared-resp", "cloud-concepts", "Shared Responsibility Model",
         "Customer ALWAYS owns Data, Endpoints, Accounts, and Identity; Microsoft ALWAYS owns Physical Datacenter, Host, and Network; OS/Apps depend on IaaS vs PaaS vs SaaS.",
         [r"shared responsibility", r"physical", r"patching the os", r"operating system", r"responsible for", r"iaas.*paas.*saas"]),
        ("az-cloud-models", "cloud-concepts", "Cloud Models (Public, Private, Hybrid, Multi-Cloud)",
         "Public = multi-tenant shared provider hardware; Private = dedicated/on-prem self-hosted; Hybrid = connected on-prem + public cloud.",
         [r"public cloud", r"private cloud", r"hybrid cloud", r"multi-cloud", r"on-premises", r"sovereign", r"government entity", r"shared.*hardware", r"multiple customers"]),
        ("az-capex-opex", "cloud-concepts", "CapEx vs OpEx & Consumption Pricing",
         "Cloud shifts upfront CapEx (buying servers) to metered OpEx (pay-as-you-go operational expense per usage).",
         [r"capex", r"opex", r"capital expenditure", r"operational expenditure", r"consumption", r"pay-as-you-go", r"metered"]),
        ("az-cloud-benefits", "cloud-concepts", "Cloud Benefits: HA, Scalability, Elasticity, Agility & DR",
         "Scalability = grow capacity (vertical/horizontal); Elasticity = dynamic auto-scale up/down; HA = uptime; Fault Tolerance = zero single point of failure; Agility = rapid deployment.",
         [r"elasticity", r"scalability", r"agility", r"fault tolerance", r"high availability", r"disaster recovery", r"predictability", r"autoscale", r"autoscaling", r"on-demand", r"self-service", r"provision", r"quota"]),
        ("az-service-models", "cloud-concepts", "IaaS vs PaaS vs SaaS & Serverless",
         "IaaS = VMs/OS control; PaaS = managed runtime/App Service/Azure SQL without OS patching; SaaS = ready software (M365/Dynamics); Serverless = event-driven Functions.",
         [r"\biaas\b", r"\bpaas\b", r"\bsaas\b", r"serverless", r"infrastructure as a service", r"platform as a service", r"software as a service"]),
        ("az-regions-az", "architecture-services", "Regions, Availability Zones, Region Pairs & Geographies",
         "Availability Zones = physically separate datacenters in 1 region (99.99% SLA with 2+ VMs); Region Pairs = >=300 miles apart for geo-DR/sequential updates; Sovereign = isolated compliance.",
         [r"availability zone", r"region pair", r"paired region", r"geography", r"geographies", r"datacenter", r"composite sla", r"99\.\d+%"]),
        ("az-compute", "architecture-services", "Azure Compute: VMs, VMSS, Containers, AKS, Functions & AVD",
         "VMs = IaaS; VMSS = auto-scaling identical VMs; ACI = fast serverless containers; AKS = orchestrated Kubernetes; Functions = event serverless; App Service = PaaS web; AVD = virtual desktop.",
         [r"virtual machine", r"scale set", r"\bvmss\b", r"\baks\b", r"\baci\b", r"kubernetes", r"container", r"app service", r"azure functions", r"virtual desktop", r"deallocate"]),
        ("az-networking", "architecture-services", "Azure Networking: VNet, Subnets, NSG, VPN, ExpressRoute & DNS",
         "VNet/Subnets isolate IPs; NSG filters L3/L4 traffic; Azure Firewall = stateful L3-L7; VPN Gateway = encrypted over public Internet; ExpressRoute = private dedicated fiber; Bastion = browser RDP/SSH.",
         [r"\bvnet\b", r"virtual network", r"subnet", r"\bnsg\b", r"network security group", r"firewall", r"vpn", r"expressroute", r"peering", r"\bdns\b", r"load balancer", r"application gateway", r"bastion", r"ddos", r"private link", r"front door", r"cdn"]),
        ("az-storage", "architecture-services", "Azure Storage: Tiers (Hot/Cool/Cold/Archive), Redundancy & Services",
         "Archive is offline and must be rehydrated; Cool >=30d, Cold >=90d, Archive >=180d; LRS (3 copies 1 DC) < ZRS (3 AZs) < GRS (paired region) < GZRS; Blob/Files (SMB/NFS)/Disks/Queues.",
         [r"storage", r"blob", r"rehydrat", r"\blrs\b", r"\bzrs\b", r"\bgrs\b", r"gzrs", r"ra-grs", r"archive tier", r"cool tier", r"hot tier", r"cold tier", r"azure files", r"smb", r"databox", r"azcopy", r"redundancy"]),
        ("az-data-ai", "architecture-services", "Azure Data, Analytics, IoT & AI Services",
         "Cosmos DB = multi-region NoSQL; Synapse = analytics/warehouse; Data Lake (ADLS Gen2) = hierarchical big-data storage; IoT Hub = bi-directional device telemetry.",
         [r"synapse", r"cosmos", r"data lake", r"iot hub", r"sql database", r"databricks", r"machine learning", r"openai", r"ai "]),
        ("az-identity-entra", "architecture-services", "Identity & Security: Microsoft Entra ID, MFA, SSO, Conditional Access & Zero Trust",
         "Entra ID = cloud IAM/directory; MFA = 2+ factors; Conditional Access = signal-based allow/block; Zero Trust = Verify explicitly, Least privilege, Assume breach.",
         [r"entra", r"active directory", r"\bmfa\b", r"multi-factor", r"multifactor", r"single sign-on", r"\bsso\b", r"conditional access", r"zero trust", r"passwordless", r"external id", r"guest", r"b2b", r"b2c", r"tenant"]),
        ("az-security-tools", "architecture-services", "Azure Security: Defender for Cloud, Key Vault & Sentinel",
         "Key Vault stores secrets/keys/certs; Defender for Cloud = CSPM/Secure Score; Sentinel = cloud SIEM/SOAR; Defense in Depth = layered security.",
         [r"key vault", r"defender", r"sentinel", r"defense in depth", r"defense-in-depth", r"secure score", r"siem"]),
        ("az-governance-rbac", "management-governance", "Governance Hierarchy, RBAC, Policy & Resource Locks",
         "Scope hierarchy: Management Group -> Subscription -> Resource Group -> Resource (1 RG per resource); RBAC = who can do what; Policy = enforce compliance; Locks (CanNotDelete/ReadOnly) block deletes/edits.",
         [r"\brbac\b", r"role assignment", r"contributor", r"reader", r"owner", r"management group", r"resource group", r"azure policy", r"policy", r"lock", r"canotdelete", r"blueprint", r"tags", r"tag"]),
        ("az-cost-management", "management-governance", "Cost Management: Pricing Calculator, TCO, Reservations & Budgets",
         "Pricing Calculator = estimate future Azure spend; TCO Calculator = compare on-prem vs Azure; Cost Management/Budgets = track/alert actual spend; Reservations/Savings Plans = 1-3yr discounts; Spot = preemptible.",
         [r"pricing calculator", r"tco", r"total cost", r"cost management", r"budget", r"reserved", r"reservation", r"savings plan", r"spot vm", r"billing", r"spending", r"hybrid benefit"]),
        ("az-deploy-iac", "management-governance", "Deployment & IaC: ARM Templates, Bicep, CLI, PowerShell, Cloud Shell & Arc",
         "ARM (JSON) & Bicep = declarative IaC; Cloud Shell = browser Bash (CLI) + PowerShell; Azure Arc = manage hybrid/on-prem/multi-cloud resources from Azure.",
         [r"\barm\b", r"resource manager", r"bicep", r"cloud shell", r"powershell", r"azure cli", r"\baz\s+", r"azure arc", r"portal", r"devops", r"github", r"terraform", r"template"]),
        ("az-monitoring", "management-governance", "Monitoring & Compliance: Azure Monitor, Advisor, Service Health & Trust",
         "Azure Monitor = metrics/logs/alerts/App Insights; Advisor = personalized best-practice recommendations; Service Health = Azure incidents/maintenance; Resource Health = individual resource; Trust Center/Purview = compliance.",
         [r"azure monitor", r"advisor", r"service health", r"resource health", r"log analytics", r"application insights", r"kusto", r"compliance", r"purview", r"trust center", r"privacy", r"gdpr"]),
    ],
}

FALLBACK_CLUSTER = {
    "1z0-078": {
        "rac": ("078-services-srvctl", "RAC Services, srvctl & Multitenant RAC"),
        "grid": ("078-clusterware-ocr", "Clusterware, crsctl, OCR & Voting Disks"),
        "asm": ("078-asm-diskgroups", "ASM Disk Groups, Redundancy, Mirroring & ADVM"),
        "acfs": ("078-acfs", "ACFS File Systems, Snapshots, Auditing & Encryption"),
    },
    "1z0-083": {
        "multitenant": ("083-cdb-pdb-lifecycle", "CDB/PDB Lifecycle, Cloning, Snapshots & Unplug/Plug"),
        "backup": ("083-rman-arch", "RMAN Architecture, Backup Sets, Image Copies & Multisection"),
        "upgrade": ("083-upgrade-autoupgrade", "Oracle 19c Database Upgrades, AutoUpgrade & DBUA"),
        "performance": ("083-sql-optimizer", "SQL Optimizer, Statistics Advisor, Plans & Globalization"),
        "flashback": ("083-flashback", "Flashback Technologies (Table, Drop, Database, Query)"),
    },
    "az-900": {
        "cloud-concepts": ("az-cloud-benefits", "Cloud Benefits: HA, Scalability, Elasticity, Agility & DR"),
        "architecture-services": ("az-compute", "Azure Compute: VMs, VMSS, Containers, AKS, Functions & AVD"),
        "management-governance": ("az-governance-rbac", "Governance Hierarchy, RBAC, Policy & Resource Locks"),
    },
}


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def strip_punct(token: str) -> str:
    return token.strip(".,;:?!\"'()[]{}")


def is_structural_technical(token: str) -> bool:
    t = strip_punct(token)
    if not t or len(t) < 2:
        return False
    if "_" in t or "$" in t:
        return True
    if "/" in t and len(t) >= 3 and not t.startswith("http"):
        return True
    if "-" in t and len(t) >= 4 and not t.startswith("-"):
        return True
    if t.startswith("-") and len(t) >= 3 and t[1:].replace("-", "").isalnum():
        return True
    if "." in t and not t.endswith(".") and re.search(r"[A-Za-z0-9]\.[A-Za-z0-9]", t):
        return True
    if any(ch.isdigit() for ch in t) and len(t) >= 2:
        return True
    if len(t) >= 2 and t.isupper() and t.isalpha():
        return True
    if re.search(r"[a-z][A-Z]", t):  # CamelCase e.g. StorageV2, tenantId
        return True
    return False


def is_technical_single_word(word: str) -> bool:
    w = strip_punct(word)
    wl = w.lower()
    if not wl or len(wl) < 2:
        return False
    # Allow explicit ALL-CAPS Oracle/Azure keywords (e.g. ALL, TYPICAL, BASIC, HIGH, ORCL, DATA)
    if w.isupper() and w.isalpha() and len(w) >= 2 and wl not in {"is", "are", "was", "be", "to", "of", "in", "on", "at", "by", "or", "an", "as", "if", "so", "no", "it", "we", "do"}:
        return True
    if wl in GENERIC_WORDS:
        return False
    if wl in ALLOWED_TECHNICAL_SINGLE_WORDS:
        return True
    if is_structural_technical(w):
        return True
    return False


def is_valid_phrase(words: List[str], match_mode: str) -> bool:
    if not words:
        return False
    if match_mode == "exact":
        return True

    first_l = strip_punct(words[0]).lower()
    last_l = strip_punct(words[-1]).lower()
    if not first_l or not last_l:
        return False

    if len(words) == 1:
        return is_technical_single_word(words[0])

    # Multi-word lexical hygiene: no dangling stopwords at start or end
    # Exception: explicit ALL-CAPS literal at the end (e.g., "set to ALL", "to TYPICAL") or trailing "only"
    if first_l in BOUNDARY_STOPWORDS:
        return False
    last_stripped = strip_punct(words[-1])
    end_blocked = BOUNDARY_STOPWORDS | (CLAUSE_MODIFIERS - {"only"})
    if last_l in end_blocked and not (last_stripped.isupper() and len(last_stripped) >= 2):
        return False

    raw = " ".join(words)
    # Reject unmatched brackets/parentheses or quotes
    if raw.count("(") != raw.count(")") or raw.count("[") != raw.count("]"):
        return False
    if raw.count('"') % 2 != 0:
        return False

    # Reject phrases that cross sentence boundaries
    if any(re.search(r"[.?!]$", w) and not re.search(r"\.[a-z0-9]+\.$", w, re.I) for w in words[:-1]):
        return False

    # Must contain at least 1 technical term or strong modifier or 2 non-filler domain words
    has_tech = any(is_technical_single_word(w) for w in words)
    has_strong = any(strip_punct(w).lower() in MEANINGFUL_MODIFIERS for w in words)
    non_filler = sum(1 for w in words if strip_punct(w).lower() not in FILLER_WORDS)
    if not (has_tech or (has_strong and non_filler >= 2) or non_filler >= 2):
        return False

    return True


def detect_match_mode(options: List[Dict[str, Any]], correct_keys: Set[str]) -> str:
    texts = [clean_ws(o.get("text", "")).rstrip(".") for o in options]
    if all(re.match(r"^(?:[\d,\s]+(?:\band\s+\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)$", t, re.I) for t in texts):
        return "exact"
    if all(len(t.split()) == 1 for t in texts):
        return "exact"
    # If any correct option is a single generic word/number that would leak as a token substring inside a wrong option
    for o in options:
        k = o.get("letter") or o.get("key")
        if k in correct_keys:
            t = clean_ws(o.get("text", "")).rstrip(".")
            if len(t.split()) == 1 and not is_technical_single_word(t):
                return "exact"
    return "token"


def normalize_exact(text: str) -> str:
    return clean_ws(text).rstrip(".").lower()


def keyword_matches_text(kw: str, text: str, match_mode: str = "token") -> bool:
    if not kw or not text:
        return False
    if match_mode == "exact":
        return normalize_exact(kw) == normalize_exact(text)
    t_norm = clean_ws(text)
    k_norm = clean_ws(kw)
    # Use strict token boundaries allowing surrounding punctuation/parens
    pattern = r"(?<![A-Za-z0-9_$-])" + re.escape(k_norm) + r"(?![A-Za-z0-9_$-])"
    return bool(re.search(pattern, t_norm, re.IGNORECASE))


def candidate_score(words: List[str], covered_count: int, match_mode: str) -> int:
    n = len(words)
    raw = " ".join(words)
    tech_count = sum(1 for w in words if is_technical_single_word(w))
    dict_bonus = sum(45 for w in words if strip_punct(w).lower() in ALLOWED_TECHNICAL_SINGLE_WORDS)
    strong_count = sum(1 for w in words if strip_punct(w).lower() in MEANINGFUL_MODIFIERS)
    struct_bonus = sum(30 for w in words if is_structural_technical(w))
    score = covered_count * 250
    score += tech_count * 90 + dict_bonus + strong_count * 35 + struct_bonus
    # Strongly prefer shorter word count (1 > 2 > 3 > 4)
    score -= (n - 1) * 160
    if match_mode == "exact":
        score += 100
    # Slight preference for concise character length
    score -= min(len(raw), 50)
    return score


def extract_option_candidates(text: str, match_mode: str, max_n: int = 3) -> List[Tuple[int, str, int]]:
    cleaned = clean_ws(text)
    if match_mode == "exact":
        lit = cleaned.rstrip(".")
        return [(len(lit.split()), lit, 500)] if lit else []

    raw_words = cleaned.split(" ")
    results: List[Tuple[int, str, int]] = []
    seen: Set[str] = set()

    for n in range(1, min(max_n, len(raw_words)) + 1):
        for i in range(len(raw_words) - n + 1):
            slice_w = list(raw_words[i : i + n])
            # Trim outer light punctuation while keeping inner tokens intact (preserve e.g. root.sh, V$FIXED_TABLE)
            slice_w[0] = slice_w[0].lstrip("\"'([{")
            slice_w[-1] = slice_w[-1].rstrip(".,;:?!\"')]}")
            if not slice_w[0] or not slice_w[-1]:
                continue
            if not is_valid_phrase(slice_w, match_mode):
                continue
            phrase = " ".join(slice_w)
            if len(phrase) < 2:
                continue
            pl = phrase.lower()
            if pl in seen:
                continue
            seen.add(pl)
            sc = candidate_score(slice_w, 1, match_mode)
            results.append((n, phrase, sc))

    return results


def solve_exclusive_cover(
    target_opts: List[Dict[str, Any]],
    forbidden_opts: List[Dict[str, Any]],
    match_mode: str,
) -> List[str]:
    if not target_opts:
        return []

    target_keys = [o.get("letter") or o.get("key") for o in target_opts]
    target_key_set = set(target_keys)
    forbidden_texts = [o.get("text", "") for o in forbidden_opts]

    # Try max_n=3 first; expand to 4..10 ONLY for options that have zero exclusive shorter spans
    cand_map: Dict[str, Dict[str, Any]] = {}
    for max_n in (3, 4, 5, 8, 12):
        covered_so_far: Set[str] = set()
        for cinfo in cand_map.values():
            covered_so_far |= cinfo["covered"]
        missing_opts = [o for o in target_opts if (o.get("letter") or o.get("key")) not in covered_so_far]
        if not missing_opts:
            break

        for opt in missing_opts:
            for n, phrase, base_sc in extract_option_candidates(opt.get("text", ""), match_mode, max_n=max_n):
                key_l = phrase.lower()
                if key_l in cand_map:
                    continue
                if any(keyword_matches_text(phrase, ft, match_mode) for ft in forbidden_texts):
                    continue
                cov = {
                    (to.get("letter") or to.get("key"))
                    for to in target_opts
                    if keyword_matches_text(phrase, to.get("text", ""), match_mode)
                }
                if not cov:
                    continue
                words = phrase.split()
                total_sc = candidate_score(words, len(cov), match_mode)
                # Penalize 4+ word fallbacks heavily so 1-3 word candidates always win when available
                if n >= 4:
                    total_sc -= (n - 3) * 500
                cand_map[key_l] = {
                    "phrase": phrase,
                    "n": n,
                    "covered": cov,
                    "score": total_sc,
                }

    if not cand_map:
        return []

    # Prune candidate pool: keep top 6 candidates per target key + top shared multi-cover candidates
    selected_pool: Dict[str, Dict[str, Any]] = {}
    all_entries = sorted(cand_map.values(), key=lambda x: (-x["score"], x["n"], len(x["phrase"])))

    for e in all_entries:
        if len(e["covered"]) >= 2:
            selected_pool[e["phrase"].lower()] = e
        if len(selected_pool) >= 18:
            break

    for tk in target_keys:
        per_opt = [e for e in all_entries if tk in e["covered"]]
        for e in per_opt[:8]:
            selected_pool[e["phrase"].lower()] = e

    pool = sorted(selected_pool.values(), key=lambda x: (-x["score"], x["n"], len(x["phrase"])))

    # Exact minimum-weight set cover across r = 1 .. len(target_keys)
    best_cost: Optional[Tuple[int, int, int]] = None
    best_phrases: List[str] = []

    max_r = min(len(target_keys), len(pool))
    for r in range(1, max_r + 1):
        for combo in itertools.combinations(pool, r):
            union_cov: Set[str] = set()
            for item in combo:
                union_cov |= item["covered"]
            if not target_key_set.issubset(union_cov):
                continue
            total_words = sum(item["n"] for item in combo)
            neg_score = -sum(item["score"] for item in combo)
            cost = (total_words, len(combo), neg_score)
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_phrases = [item["phrase"] for item in combo]
        # Early exit: if we found an r-cover where every item is 1 word, no larger r can have fewer words
        if best_cost is not None and best_cost[0] <= r:
            break

    # Deduplicate while preserving option order
    ordered: List[str] = []
    seen_p: Set[str] = set()
    for p in best_phrases:
        if p.lower() not in seen_p:
            seen_p.add(p.lower())
            ordered.append(p)
    return ordered


def build_stem_idf(questions: List[Dict[str, Any]]) -> Dict[str, float]:
    df: Counter = Counter()
    total = max(1, len(questions))
    for q in questions:
        text = re.sub(r"```[\s\S]*?```", " ", q.get("text", ""))
        words = {strip_punct(w).lower() for w in clean_ws(text).split(" ") if strip_punct(w)}
        for w in words:
            df[w] += 1
    return {w: math.log((total + 1) / (cnt + 1)) + 1.0 for w, cnt in df.items()}


def extract_stem_triggers(q: Dict[str, Any], idf: Dict[str, float], keywords: List[str]) -> List[str]:
    raw_text = q.get("text", "")
    # Prefer prose outside fenced code blocks; fallback to full text if prose is too generic
    prose = re.sub(r"```[\s\S]*?```", " ", raw_text)
    kw_lowers = {k.lower() for k in keywords}

    def find_triggers_in(source: str) -> List[str]:
        cleaned = clean_ws(source)
        # Strip trailing instruction boilerplate like "(Choose two.)"
        cleaned = re.sub(r"\(Choose\s+\w+\.?\)\s*$", "", cleaned, flags=re.I).strip()
        words = cleaned.split(" ")
        scored: List[Tuple[float, str]] = []
        seen: Set[str] = set()

        for n in (2, 3, 1):
            for i in range(len(words) - n + 1):
                seg = list(words[i : i + n])
                seg[0] = seg[0].lstrip("\"'([{`")
                seg[-1] = seg[-1].rstrip(".,;:?!\"')]}`")
                if not seg[0] or not seg[-1]:
                    continue
                if any("`" in w for w in seg):
                    seg = [w.strip("`") for w in seg]
                phrase = " ".join(seg)
                pl = phrase.lower()
                if len(phrase) < 3 or pl in seen or pl in kw_lowers:
                    continue
                if phrase.count("(") != phrase.count(")") or phrase.count("[") != phrase.count("]") or phrase.count('"') % 2 != 0:
                    continue
                first_l = strip_punct(seg[0]).lower()
                last_l = strip_punct(seg[-1]).lower()
                trig_blocked = BOUNDARY_STOPWORDS | CLAUSE_MODIFIERS | {"concerning", "regarding", "following"}
                if first_l in trig_blocked or last_l in trig_blocked:
                    continue
                if n == 1 and not is_technical_single_word(seg[0]):
                    continue
                if n >= 2:
                    if not any(is_technical_single_word(w) or strip_punct(w).lower() not in GENERIC_WORDS for w in seg):
                        continue
                    if raw_text.lower().count(pl) == 0:
                        continue
                else:
                    if not re.search(r"(?<![A-Za-z0-9_$-])" + re.escape(phrase) + r"(?![A-Za-z0-9_$-])", raw_text, re.I):
                        continue

                # Score by IDF + technical specificity; avoid echoing exact answer keywords
                toks = [strip_punct(w).lower() for w in seg]
                if any(t in kw_lowers for t in toks) and n == 1:
                    continue
                tech_hits = sum(1 for w in seg if is_technical_single_word(w))
                if tech_hits == 0 and n == 1:
                    continue
                avg_idf = sum(idf.get(t, 1.5) for t in toks) / len(toks)
                sc = avg_idf * 20 + tech_hits * 25 + (15 if n == 2 else 8 if n == 3 else 0)
                if seg[0][0].isupper() and i > 0:
                    sc += 10
                seen.add(pl)
                scored.append((sc, phrase))

        scored.sort(key=lambda x: (-x[0], len(x[1])))
        chosen: List[str] = []
        chosen_tokens: Set[str] = set()
        for _, cand in scored:
            cl = cand.lower()
            ctoks = {strip_punct(t).lower() for t in cand.split() if strip_punct(t).lower() not in BOUNDARY_STOPWORDS}
            if any(cl in ex.lower() or ex.lower() in cl for ex in chosen):
                continue
            if ctoks and ctoks & chosen_tokens:
                continue
            chosen.append(cand)
            chosen_tokens |= ctoks
            if len(chosen) >= 2:
                break
        return chosen

    triggers = find_triggers_in(prose)
    if not triggers:
        triggers = find_triggers_in(raw_text)
    if not triggers:
        # Final safe fallback: pick the longest non-stopword token literally present in raw_text
        for tok in sorted(re.findall(r"[A-Za-z0-9_$-]{3,}", raw_text), key=len, reverse=True):
            if tok.lower() not in BOUNDARY_STOPWORDS:
                triggers = [tok]
                break
    return triggers


def build_rule_and_anchor(q: Dict[str, Any], triggers: List[str], keywords: List[str]) -> Tuple[str, str]:
    trig_part = " · ".join(triggers) if triggers else q.get("domain", "").upper()
    kw_part = " · ".join(keywords)
    rule = f"{trig_part} ⇒ {kw_part}"
    if len(rule) > 110 and len(triggers) > 1:
        rule = f"{triggers[0]} ⇒ {kw_part}"
    if len(rule) > 125:
        rule = rule[:122].rstrip() + "..."

    exp = q.get("explanation", "")
    exp_plain = re.sub(r"```[\s\S]*?```", " ", exp)
    exp_plain = re.sub(r"\*\*(.+?)\*\*", r"\1", exp_plain)
    exp_plain = re.sub(r"`([^`]+)`", r"\1", exp_plain)
    sentences = re.split(r"(?<=[.!?])\s+", exp_plain)

    best_note = ""
    for s in sentences:
        sc = clean_ws(s)
        sc = re.sub(r"^(?:The (?:defensible )?key is [A-H](?:,\s*[A-H])*(?:\s+and\s+[A-H])*\.?\s*)", "", sc, flags=re.I)
        sc = re.sub(r"^(?:Options?\s+[A-H](?:,\s*[A-H])*(?:\s+and\s+[A-H])*\s+(?:is|are)\s+(?:the\s+)?(?:correct|intended)(?:\s+answers?)?(?::| because|\.)?\s*)", "", sc, flags=re.I)
        sc = re.sub(r"^[A-H](?:,\s*[A-H])*(?:\s+and\s+[A-H])*\s+(?:is|are)\s+correct(?::| because|\.)?\s*", "", sc, flags=re.I)
        sc = clean_ws(sc)
        if not sc or len(sc) < 25:
            continue
        if re.search(r"\b(?:is false|is incorrect|are false|are incorrect|wrong option|distractor)\b", sc, re.I):
            continue
        if re.match(r"^(?:[A-H](?:,\s*[A-H])*\s+and\s+[A-H]\s+are\s+the\s+intended)", sc, re.I):
            continue
        best_note = sc if len(sc) <= 130 else sc[:127].rstrip() + "..."
        break

    anchor = f"{rule} — {best_note}" if best_note else rule
    return rule, anchor


def assign_cluster(q: Dict[str, Any], exam_id: str) -> Tuple[str, str]:
    specs = CLUSTER_SPECS[exam_id]
    domain = q.get("domain", "")
    stem_blob = q.get("text", "").lower()
    opt_blob = " ".join(
        o.get("text", "")
        for o in q.get("options", [])
        if (o.get("letter") or o.get("key")) in set(q.get("correct", []))
    ).lower()
    exp_blob = q.get("explanation", "").lower()

    best_score = -1
    best_cid = ""
    best_title = ""
    for cid, cdom, title, _, patterns in specs:
        score = 0
        if cdom == domain:
            score += 6
        hits = 0
        for pat in patterns:
            if re.search(pat, stem_blob, re.I):
                hits += 4
            elif re.search(pat, opt_blob, re.I):
                hits += 3
        if hits == 0:
            for pat in patterns:
                if re.search(pat, exp_blob, re.I):
                    hits += 1
        if hits == 0:
            continue
        score += hits * 5
        if score > best_score:
            best_score = score
            best_cid = cid
            best_title = title

    if not best_cid:
        fb = FALLBACK_CLUSTER[exam_id].get(domain)
        if fb:
            return fb
        return specs[0][0], specs[0][2]
    return best_cid, best_title


def process_exam(exam_id: str, json_path: Path, clusters_out: Dict[str, List[Dict[str, str]]]) -> Dict[str, Any]:
    questions = json.loads(json_path.read_text(encoding="utf-8"))
    idf = build_stem_idf(questions)

    cluster_counts: Counter = Counter()
    exclude_count = 0
    word_counts_q: List[int] = []
    kw_word_lens: List[int] = []

    for q in questions:
        correct_keys = set(q.get("correct", []))
        options = q.get("options", [])
        correct_opts = [o for o in options if (o.get("letter") or o.get("key")) in correct_keys]
        wrong_opts = [o for o in options if (o.get("letter") or o.get("key")) not in correct_keys]

        match_mode = detect_match_mode(options, correct_keys)
        kws = solve_exclusive_cover(correct_opts, wrong_opts, match_mode)

        # Fallback to exact mode if token mode could not find an exclusive cover (e.g. "One" vs "One per ...")
        if not kws and match_mode != "exact":
            match_mode = "exact"
            kws = solve_exclusive_cover(correct_opts, wrong_opts, match_mode)

        if not kws:
            raise RuntimeError(f"{exam_id} Q#{q['id']}: Could not compute exclusive mnemonic keywords.")

        # Compute optional inverse / exclusion shortcut when wrong options are fewer or equal (multi-select)
        exclude_kws: List[str] = []
        if len(wrong_opts) > 0 and (len(wrong_opts) < len(correct_opts) or (len(wrong_opts) == len(correct_opts) and len(correct_opts) >= 2)):
            cand_excl = solve_exclusive_cover(wrong_opts, correct_opts, match_mode)
            if cand_excl:
                pos_words = sum(len(k.split()) for k in kws)
                excl_words = sum(len(k.split()) for k in cand_excl)
                if excl_words < pos_words:
                    exclude_kws = cand_excl
                    exclude_count += 1

        triggers = extract_stem_triggers(q, idf, kws)
        rule, anchor = build_rule_and_anchor(q, triggers, kws)
        cid, ctitle = assign_cluster(q, exam_id)
        cluster_counts[cid] += 1

        mnemonic_obj: Dict[str, Any] = {
            "keywords": kws,
            "match_mode": match_mode,
            "stem_triggers": triggers,
            "rule": rule,
            "anchor": anchor,
            "cluster_id": cid,
            "cluster_title": ctitle,
        }
        if exclude_kws:
            mnemonic_obj["exclude_keywords"] = exclude_kws

        q["mnemonic"] = mnemonic_obj
        word_counts_q.append(sum(len(k.split()) for k in kws))
        kw_word_lens.extend(len(k.split()) for k in kws)

    json_path.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Save non-empty clusters for this exam
    clusters_out[exam_id] = [
        {
            "id": cid,
            "domain": cdom,
            "title": title,
            "masterRule": mrule,
            "questionCount": cluster_counts[cid],
        }
        for cid, cdom, title, mrule, _ in CLUSTER_SPECS[exam_id]
        if cluster_counts[cid] > 0
    ]

    avg_wq = sum(word_counts_q) / len(questions)
    gt3 = sum(1 for l in kw_word_lens if l > 3)
    pct1 = 100 * sum(1 for l in kw_word_lens if l == 1) / len(kw_word_lens)
    pct2 = 100 * sum(1 for l in kw_word_lens if l == 2) / len(kw_word_lens)
    pct3 = 100 * sum(1 for l in kw_word_lens if l == 3) / len(kw_word_lens)
    print(
        f"[OK] {exam_id}: {len(questions)} qs | avg_words/q={avg_wq:.2f} | "
        f"1w={pct1:.0f}% 2w={pct2:.0f}% 3w={pct3:.0f}% >3w={gt3}/{len(kw_word_lens)} | "
        f"exclude_shortcuts={exclude_count} | clusters={len(clusters_out[exam_id])}"
    )
    return {"total": len(questions), "avg_words_q": avg_wq, "gt3": gt3, "total_kws": len(kw_word_lens)}


def main() -> None:
    clusters_by_exam: Dict[str, List[Dict[str, str]]] = {}
    for exam_id in ("1z0-078", "1z0-083", "az-900"):
        process_exam(exam_id, DATA_DIR / f"{exam_id}.json", clusters_by_exam)

    clusters_payload = {
        "version": "1.0",
        "exams": clusters_by_exam,
    }
    CLUSTERS_PATH.write_text(json.dumps(clusters_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved concept clusters -> {CLUSTERS_PATH}")

    # Keep az-900/az900_questions.json byte-identical to data/az-900.json
    az_hub_bytes = (DATA_DIR / "az-900.json").read_bytes()
    AZ_COPY_PATH.write_bytes(az_hub_bytes)
    print(f"Synced {AZ_COPY_PATH} with data/az-900.json")


if __name__ == "__main__":
    main()
