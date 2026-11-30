#!/usr/bin/env python3
"""
Builds the normalized, verified Microsoft AZ-900 question dataset
(az-900/az900_questions.json) from open-source GitHub AZ-900 repositories
(Jamonygr MIT, SiteQ8 MIT, and curated Ditectrev multi-choice/CLI scenarios)
enriched with official Microsoft Learn documentation references,
option-by-option architectural explanations, Memory Mode discriminators,
and monospaced Azure CLI / PowerShell / ARM JSON code blocks.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

BASE_DIR = Path(__file__).resolve().parent
GITHUB_DIR = BASE_DIR / "github_sources"
OUTPUT_JSON = BASE_DIR / "az900_questions.json"

DOMAIN_MAP = {
    "C": "cloud-concepts",
    "A": "architecture-services",
    "M": "management-governance",
}

OBJECTIVE_META: Dict[str, Dict[str, str]] = {
    "C01": {
        "summary": "Cloud computing delivers on-demand compute, storage, networking, and managed platform services over the network so teams provision resources dynamically instead of procuring physical hardware upfront.",
        "code": "",
    },
    "C02": {
        "summary": "Under Microsoft's shared responsibility model, the customer always owns data, endpoints, accounts, and identities across IaaS, PaaS, and SaaS, while Microsoft always manages physical datacenters, physical hosts, and physical networking.",
        "code": "",
    },
    "C03": {
        "summary": "Cloud deployment models balance control, compliance, and elasticity: public cloud runs on shared multi-tenant provider infrastructure, private cloud dedicates infrastructure to one organization, and hybrid cloud connects both.",
        "code": "",
    },
    "C04": {
        "summary": "Selecting between public, private, and hybrid cloud depends on regulatory data-residency boundaries, legacy hardware dependencies, latency requirements, and burst capacity needs.",
        "code": "",
    },
    "C05": {
        "summary": "Azure's consumption-based model shifts spending from upfront Capital Expenditure (CapEx) to Operational Expenditure (OpEx), billing per metered resource consumption such as compute runtime, storage capacity, and outbound egress.",
        "code": "",
    },
    "C06": {
        "summary": "Comparing pay-as-you-go, Azure Reservations (1-year or 3-year commitments), Azure Savings Plans for compute, and Spot VMs aligns pricing tiers with predictable steady-state versus interruptible workloads.",
        "code": "",
    },
    "C07": {
        "summary": "Serverless computing (such as Azure Functions and Azure Logic Apps) abstracts server management and scales event-driven execution automatically while charging only for active execution time and invocations.",
        "code": "",
    },
    "C08": {
        "summary": "High availability maximizes uptime with redundant components, vertical scaling (scaling up/down) resizes an existing instance, and horizontal scaling (scaling out/in) adds or removes instances automatically (elasticity).",
        "code": "",
    },
    "C09": {
        "summary": "Cloud reliability relies on resilient architecture across fault boundaries, while predictability covers both predictable performance (autoscaling, load balancing) and predictable cost (budgets, pricing tools, reservations).",
        "code": "",
    },
    "C10": {
        "summary": "Cloud security and governance standardize compliance through centralized identity controls, policy guardrails, encryption, and security posture tooling rather than assuming cloud migration removes customer security duties.",
        "code": "",
    },
    "C11": {
        "summary": "Cloud manageability streamlines operations via unified control planes (Azure Resource Manager), browser-based portals, repeatable CLI/PowerShell/IaC automation, and centralized monitoring.",
        "code": "",
    },
    "C12": {
        "summary": "Infrastructure as a Service (IaaS) provides virtualized compute, networking, and storage where the customer retains full OS patching, middleware, runtime, and application control.",
        "code": "",
    },
    "C13": {
        "summary": "Platform as a Service (PaaS) such as Azure App Service or Azure SQL Database manages the OS and runtime patching so teams focus on deploying and securing application code and data.",
        "code": "",
    },
    "C14": {
        "summary": "Software as a Service (SaaS) delivers finished multi-tenant applications (such as Microsoft 365 or Dynamics 365) while customers configure tenant access, policies, and business data.",
        "code": "",
    },
    "C15": {
        "summary": "Choosing IaaS, PaaS, or SaaS trades off low-level OS control (IaaS) against reduced operational overhead (PaaS) and turnkey software delivery (SaaS).",
        "code": "",
    },
    "A01": {
        "summary": "Azure regions group datacenters within a latency perimeter; some regions use paired-region disaster recovery designs while newer regions use zone-redundant architectures, and sovereign clouds like Azure Government maintain isolated compliance boundaries.",
        "code": "```bash\naz account list-locations --output table\n```",
    },
    "A02": {
        "summary": "Availability Zones are physically separate datacenter locations within a single Azure region with independent power, cooling, and networking to protect workloads against datacenter-level failures.",
        "code": "",
    },
    "A03": {
        "summary": "Azure physical datacenters are facilities managed exclusively by Microsoft; customers select regions and zones via Azure Resource Manager rather than accessing physical server hardware directly.",
        "code": "",
    },
    "A04": {
        "summary": "A Resource Group is a logical lifecycle and RBAC boundary inside one subscription; resources inside the same group can reside in different Azure regions.",
        "code": "```bash\naz group create --name rg-app-prod --location eastus\naz resource list --resource-group rg-app-prod --output table\n```",
    },
    "A05": {
        "summary": "An Azure subscription is an administrative, billing, and quota boundary linked to exactly one Microsoft Entra tenant at a time, while one tenant can trust multiple subscriptions.",
        "code": "```bash\naz account show --output json\n```",
    },
    "A06": {
        "summary": "Management Groups sit above subscriptions (up to 6 levels deep excluding root) to apply Azure Policy and RBAC governance uniformly across multiple subscriptions.",
        "code": "```bash\naz account management-group list --output table\n```",
    },
    "A07": {
        "summary": "Azure's governance hierarchy flows top-down from Management Groups -> Subscriptions -> Resource Groups -> Resources, inheriting RBAC and Azure Policy scopes down the tree.",
        "code": "",
    },
    "A08": {
        "summary": "Azure Compute spans IaaS Virtual Machines (full OS control), Containers via ACI or AKS (portable microservices and orchestration), and Serverless Azure Functions (event-driven code).",
        "code": "```bash\naz vm list-usage --location eastus --output table\n```",
    },
    "A09": {
        "summary": "VM deployment options include Availability Sets (fault/update domains in one datacenter), Availability Zones (datacenter isolation), Virtual Machine Scale Sets (elastic identical VMs), and Azure Virtual Desktop.",
        "code": "",
    },
    "A10": {
        "summary": "Every Azure VM relies on supporting resources including OS/data managed disks, a virtual network (VNet) and subnet, and a network interface (NIC), with an optional Public IP and NSG.",
        "code": "```bash\naz vm create --resource-group rg-app --name vm-web01 --image Ubuntu2204 --generate-ssh-keys\n```",
    },
    "A11": {
        "summary": "Application hosting options range from VMs (full OS control) to Containers (ACI for single pods, AKS for orchestrated Kubernetes clusters) to App Service (managed PaaS web/API hosting).",
        "code": "",
    },
    "A12": {
        "summary": "Azure Virtual Networks provide private IP isolation and subnets; VNet peering links VNets over Microsoft's backbone, VPN Gateway builds encrypted tunnels over the public internet, and ExpressRoute provides dedicated private connectivity.",
        "code": "",
    },
    "A13": {
        "summary": "Public endpoints expose services via publicly routable IPs (still protected by authentication/firewalls), whereas Azure Private Endpoint assigns a private IP inside your VNet over Azure Private Link.",
        "code": "",
    },
    "A14": {
        "summary": "Azure Storage offers Blob Storage (unstructured objects), Azure Files (managed SMB/NFS shares), Queue Storage (asynchronous messaging), Table Storage (NoSQL key/attribute), and Managed Disks (VM block storage).",
        "code": "",
    },
    "A15": {
        "summary": "Blob Storage access tiers optimize cost by access frequency: Hot (frequent access), Cool (infrequent, >=30 days), Cold (rare, >=90 days), and Archive (offline, >=180 days, requiring rehydration before reading).",
        "code": "",
    },
    "A16": {
        "summary": "Azure Storage redundancy balances durability and scope: LRS (3 local copies), ZRS (3 availability zones), GRS (paired region async copy), GZRS (ZRS + paired region), plus RA-GRS/RA-GZRS for secondary read access.",
        "code": "",
    },
    "A17": {
        "summary": "Standard general-purpose v2 (StorageV2) accounts support blobs, files, queues, and tables on HDD/SDD tiers, whereas Premium accounts deliver low-latency SSD storage for specialized workloads.",
        "code": "```bash\naz storage account create --name stappprod01 --resource-group rg-app --location eastus --sku Standard_LRS --kind StorageV2\n```",
    },
    "A18": {
        "summary": "File movement tools match different scenarios: AzCopy (high-performance CLI transfer), Azure Storage Explorer (cross-platform GUI), and Azure File Sync (caching Azure Files on on-premises Windows Servers).",
        "code": "",
    },
    "A19": {
        "summary": "Azure Migrate serves as the central hub to discover, assess, and migrate on-premises servers, databases, and web apps, while Azure Data Box ships ruggedized physical appliances when network transfer is impractical.",
        "code": "",
    },
    "A20": {
        "summary": "Microsoft Entra ID (formerly Azure AD) is a cloud identity and access management service using OAuth/OIDC/SAML, whereas Microsoft Entra Domain Services provides managed Kerberos/NTLM domain join and Group Policy.",
        "code": "",
    },
    "A21": {
        "summary": "Single Sign-On (SSO) authenticates once across apps, Multifactor Authentication (MFA) combines >=2 verification factors, and passwordless authentication uses biometrics, FIDO2 keys, or Microsoft Authenticator without passwords.",
        "code": "",
    },
    "A22": {
        "summary": "Microsoft Entra External ID supports B2B collaboration (inviting partner guest accounts) and customer-facing identity scenarios (B2C) without duplicating internal workforce directories.",
        "code": "",
    },
    "A23": {
        "summary": "Conditional Access acts as an identity policy engine evaluating real-time signals (user, group, device compliance, location, sign-in risk) to allow, block, or require MFA/password changes.",
        "code": "",
    },
    "A24": {
        "summary": "Azure RBAC enforces least-privilege authorization by assigning a Role Definition (e.g., Reader, Contributor, Owner) to a security principal at a Scope (Management Group, Subscription, Resource Group, or Resource).",
        "code": "```bash\naz role definition list --name Reader --output json\n```",
    },
    "A25": {
        "summary": "Zero Trust security follows three core principles: Verify explicitly, Use least privilege access, and Assume breach across identities, devices, apps, infrastructure, and networks.",
        "code": "",
    },
    "A26": {
        "summary": "Defense in Depth applies independent layered controls—physical security, identity/access, perimeter, network, compute, application, and data—so a failure at one layer does not expose the asset.",
        "code": "",
    },
    "A27": {
        "summary": "Microsoft Defender for Cloud provides Cloud Security Posture Management (CSPM) with Secure Score recommendations alongside Cloud Workload Protection (CWP) across Azure and hybrid environments.",
        "code": "",
    },
    "M01": {
        "summary": "Azure costs are driven by resource type, SKU/tier, usage meters (runtime, transactions), region pricing differences, outbound data egress, and retained storage even when a VM is deallocated.",
        "code": "",
    },
    "M02": {
        "summary": "The Azure Pricing Calculator models estimated pre-deployment costs from expected SKUs, runtime hours, capacity, and redundancy, while the TCO Calculator compares on-premises infrastructure costs against Azure.",
        "code": "",
    },
    "M03": {
        "summary": "Microsoft Cost Management analyzes actual and forecasted spending, breaks down charges by service or tags, and triggers automated budget alerts before thresholds are exceeded.",
        "code": "",
    },
    "M04": {
        "summary": "Resource tags are key-value metadata labels used to organize resources and allocate billing costs; resource group tags are not inherited automatically by child resources unless enforced via Azure Policy or Cost Management settings.",
        "code": "",
    },
    "M05": {
        "summary": "Microsoft Purview provides unified data governance, automated data discovery, sensitivity classification, and data lineage across on-premises, multi-cloud, and SaaS estates.",
        "code": "",
    },
    "M06": {
        "summary": "Azure Policy evaluates resource properties against compliance definitions and initiatives, enforcing guardrails (such as allowed locations or required tags) and auditing non-compliant resources.",
        "code": "```bash\naz policy definition list --query \"[0:5].{Name:name,Mode:mode}\" --output table\n```",
    },
    "M07": {
        "summary": "Resource locks (CanNotDelete and ReadOnly) prevent accidental deletion or modification even by users with Owner or Contributor RBAC permissions until an authorized administrator removes the lock.",
        "code": "```bash\naz lock create --name LockProdRG --lock-type CanNotDelete --resource-group rg-app-prod\n```",
    },
    "M08": {
        "summary": "The Azure portal provides a unified browser-based graphical interface with customizable dashboards and search, enforcing the exact same RBAC, Policy, and Resource Lock checks as CLI or APIs.",
        "code": "",
    },
    "M09": {
        "summary": "Azure Cloud Shell provides a browser-accessible shell with both Azure CLI (az commands) and Azure PowerShell (Az module cmdlets like Get-AzResourceGroup) preinstalled for cross-platform automation.",
        "code": "```powershell\nGet-AzResourceGroup | Select-Object ResourceGroupName, Location\n```",
    },
    "M10": {
        "summary": "Azure Arc projects on-premises servers, Kubernetes clusters, and multi-cloud workloads into Azure Resource Manager so you can apply Azure Policy, tags, RBAC, and Defender for Cloud consistently.",
        "code": "",
    },
    "M11": {
        "summary": "Infrastructure as Code (IaC) captures desired infrastructure state in version-controlled declarative definitions, enabling code review, drift detection, and repeatable deployments without committing secrets.",
        "code": "",
    },
    "M12": {
        "summary": "Azure Resource Manager (ARM) evaluates JSON ARM templates and Bicep files (which transpile to ARM JSON) to deploy resources idempotently with dependency ordering and what-if change previews.",
        "code": "```bash\naz bicep build --file main.bicep\naz deployment group what-if --resource-group rg-app --template-file main.bicep\n```",
    },
    "M13": {
        "summary": "Azure Advisor analyzes telemetry and configuration across deployed resources to surface actionable recommendations across Cost, Security, Reliability, Operational Excellence, and Performance.",
        "code": "```bash\naz advisor recommendation list --output table\n```",
    },
    "M14": {
        "summary": "Azure Status shows global service health, Azure Service Health provides personalized alerts on outages and planned maintenance for your subscriptions, and Resource Health diagnoses individual resource availability.",
        "code": "",
    },
    "M15": {
        "summary": "Azure Monitor unifies metrics and logs (queried via KQL in Log Analytics), triggers automated alerts and action groups, and monitors live application performance and dependencies via Application Insights.",
        "code": "```text\nAzureActivity\n| where CategoryValue == \"Administrative\" and ActivityStatusValue == \"Failed\"\n| summarize Count = count() by OperationNameValue\n```",
    },
}

LEARN_TITLE_MAP = {
    "describe-cloud-compute": "Microsoft Learn: Describe cloud computing",
    "shared-responsibility": "Microsoft Learn: Shared responsibility in the cloud",
    "describe-cloud-service-types": "Microsoft Learn: Describe cloud service types",
    "describe-benefits-use-cloud-services": "Microsoft Learn: Benefits of using cloud services",
    "describe-core-architectural-components-of-azure": "Microsoft Learn: Core architectural components of Azure",
    "regions-overview": "Azure Documentation: Regions and Availability Zones",
    "availability-zones-overview": "Azure Documentation: Availability Zones",
    "manage-resource-groups": "Azure Documentation: Manage Azure resource groups",
    "management-groups": "Azure Governance: Management groups overview",
    "virtual-network": "Azure Networking: Virtual Network overview",
    "expressroute": "Azure Networking: ExpressRoute overview",
    "vpn-gateway": "Azure Networking: VPN Gateway overview",
    "private-endpoint": "Azure Private Link: Private Endpoint overview",
    "storage-account-overview": "Azure Storage: Storage account overview",
    "access-tiers-overview": "Azure Blob Storage: Hot, cool, cold, and archive tiers",
    "storage-redundancy": "Azure Storage: Redundancy options (LRS, ZRS, GRS, GZRS)",
    "storage-use-azcopy": "Azure Storage: Transfer data with AzCopy",
    "file-sync": "Azure Files: Azure File Sync introduction",
    "migrate-services-overview": "Azure Migrate: Overview",
    "data-box": "Azure Data Box: Overview",
    "entra": "Microsoft Entra ID Documentation",
    "conditional-access": "Microsoft Entra: Conditional Access overview",
    "role-based-access-control": "Azure RBAC: Overview and scopes",
    "zero-trust": "Microsoft Security: Zero Trust guidance",
    "defender-for-cloud": "Microsoft Defender for Cloud overview",
    "pricing-calculator": "Azure Pricing Calculator",
    "cost-management": "Microsoft Cost Management overview",
    "tag-resources": "Azure Resource Manager: Tagging resources",
    "purview": "Microsoft Purview governance overview",
    "policy/overview": "Azure Policy overview",
    "lock-resources": "Azure Resource Manager: Lock resources",
    "azure-portal-overview": "Azure Portal overview",
    "cloud-shell": "Azure Cloud Shell overview",
    "azure-arc": "Azure Arc overview",
    "bicep/overview": "Azure Bicep overview",
    "resource-manager/management/overview": "Azure Resource Manager overview",
    "advisor-overview": "Azure Advisor overview",
    "service-health": "Azure Service Health overview",
    "azure-monitor": "Azure Monitor documentation",
    "functions-overview": "Azure Functions overview",
    "app-service": "Azure App Service overview",
    "aks": "Azure Kubernetes Service (AKS) overview",
    "container-instances": "Azure Container Instances (ACI) overview",
    "virtual-machines": "Azure Virtual Machines overview",
    "reservations": "Azure Reservations overview",
    "spot-vms": "Azure Spot Virtual Machines",
}

GENERIC_KEYWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "only", "all",
    "both", "each", "every", "some", "any", "not", "yes", "no", "can", "may",
    "must", "will", "would", "could", "should", "azure", "cloud", "resource",
    "resources", "service", "services", "data", "using", "used", "use", "option",
    "correct", "incorrect", "allows", "provides", "requires", "supports",
    "creates", "manages", "ensures", "means", "based", "when", "where", "which",
    "what", "how", "more", "than", "one", "two", "three", "multiple", "single",
    "true", "false", "none", "other", "same", "different", "without", "always",
}


def url_to_title(url: str) -> str:
    lower = url.lower()
    for pat, title in LEARN_TITLE_MAP.items():
        if pat in lower:
            return title
    slug = url.rstrip("/").split("/")[-1].replace("-", " ").title()
    return f"Microsoft Learn: {slug}"


def extract_mnemonic(options: List[Dict[str, str]], correct: List[str], anchor_hint: str) -> Dict[str, Any]:
    keywords: List[str] = []
    correct_set = set(correct)
    for opt in options:
        if opt["letter"] not in correct_set:
            continue
        txt = opt["text"].strip().rstrip(".")
        # Pick crisp technical phrase or distinct nouns from the correct answer
        words = [w for w in re.split(r"\s+", txt) if w]
        if len(words) <= 5 and len(txt) >= 4:
            kw = txt
        else:
            # Find highest-signal 2-4 word span without leading stop words
            cleaned_words = [w.strip(",;:()\"'") for w in words]
            meaningful = [w for w in cleaned_words if len(w) > 2 and w.lower() not in GENERIC_KEYWORDS]
            if len(meaningful) >= 2:
                # Locate substring in original text spanning first two adjacent or meaningful words
                kw = " ".join(meaningful[:3])
                # Verify substring exists cleanly in opt text (case-insensitive) for highlighting
                m = re.search(r"\b" + re.escape(meaningful[0]) + r"(?:\s+\S+){0,2}", txt, re.I)
                if m:
                    kw = m.group(0).strip(".,;:()")
            else:
                kw = txt[:45]
        if kw and len(kw) > 2 and kw.lower() not in GENERIC_KEYWORDS and kw not in keywords:
            keywords.append(kw)

    anchor = anchor_hint.strip()
    if len(anchor) > 190:
        first_sentence = re.split(r"(?<=[.!?])\s+", anchor)[0]
        anchor = first_sentence if len(first_sentence) <= 190 else anchor[:187].rstrip() + "..."
    return {"keywords": keywords[:4], "anchor": anchor}


def format_stem_code_blocks(text: str) -> str:
    """
    Detect standalone Azure CLI, Azure PowerShell, ARM template, Bicep, or JSON snippets
    in question stems and wrap them in independent fenced code blocks so they render
    inside <pre class="code-block">.
    """
    t = text.strip()
    if "```" in t:
        return t

    # Extract inline backticked multi-word CLI / PowerShell commands when presented after ':' or '.'
    cmd_pattern = re.compile(
        r"(?::|\.)\s*`((?:az\s+[a-z0-9-]+|Get-Az\w+|New-Az\w+|Set-Az\w+|Connect-AzAccount)[^`\n]{10,})`\.?\s*",
        re.I,
    )
    m = cmd_pattern.search(t)
    if m:
        cmd = m.group(1).strip()
        lang = "powershell" if re.match(r"^(?:Get|New|Set|Connect)-Az", cmd, re.I) else "bash"
        replacement = f":\n\n```{lang}\n{cmd}\n```\n\n"
        t = t[: m.start()] + replacement + t[m.end() :]
        t = re.sub(r"\n{3,}", "\n\n", t).strip()
        return t

    # Also format standalone unbackticked CLI / Bicep phrases into fenced blocks where unambiguous
    snippet_patterns = [
        (r"\b(az\s+(?:resource\s+list|vm\s+list-usage|account\s+show|role\s+definition\s+list|policy\s+definition\s+list|bicep\s+build))\b", "bash"),
        (r"(targetScope\s*=\s*'resourceGroup')", "text"),
    ]
    for pat, lang in snippet_patterns:
        sm = re.search(pat, t)
        if sm:
            snippet = sm.group(1).strip()
            # Append a clean code block representation if not already fenced
            if "```" not in t:
                t = f"{t}\n\n```{lang}\n{snippet}\n```"
            break
    return t


def clean_lab_wording(text: str) -> str:
    """Replace residual repo-specific lab wording in kept explanations."""
    replacements = [
        (r"\bDeleting lab resources\b", "Deleting temporary resources"),
        (r"\bThe lab does not authorize broad paid activation\b", "Testing environments should avoid unintended broad paid plan activation"),
        (r"\bAn invented lab address range\b", "A non-secret private RFC 1918 address range"),
        (r"\bnor the safe lab intent\b", "nor standard ARM incremental safety"),
        (r"\ba harmless fixture\b", "a non-sensitive test file"),
        (r"\btransfer study artifacts\b", "transfer test artifacts"),
        (r"\bfor a learner\b", "for an Azure practitioner"),
        (r"\ba learner\b", "an administrator"),
        (r"\bA learner\b", "An administrator"),
        (r"\bthe learner\b", "the administrator"),
    ]
    out = text
    for pat, rep in replacements:
        out = re.sub(pat, rep, out)
    return out


def build_jamonygr_questions() -> Tuple[List[Dict[str, Any]], Set[str]]:
    j_root = GITHUB_DIR / "jamonygr" / "labs"
    lab_rx = re.compile(
        r"\b(this lab|the lab|in the lab|cleanup|tiny fixture|az900-project|az900-lab|az900-run|"
        r"this security lab|lab subscription|lab environment|live deployment is included|"
        r"local classification exercise|synthetic example|this fundamentals lab|az900-protection|"
        r"lab-owned|lab commands|this IaC lab|readme|disposable subscription|assigned exercise|"
        r"in this curriculum|the lesson|purview lesson|a lab calls)\b",
        re.I,
    )

    items: List[Dict[str, Any]] = []
    seen_stems: Set[str] = set()

    for qf in sorted(j_root.glob("*/questions.json")):
        raw_list = json.loads(qf.read_text(encoding="utf-8"))
        for q in raw_list:
            sc_blob = q["stem"] + " " + " ".join(q["choices"].values())
            if lab_rx.search(sc_blob):
                continue

            stem = clean_lab_wording(q["stem"].strip())
            norm_stem = re.sub(r"[^a-z0-9]+", " ", stem.lower()).strip()
            if norm_stem in seen_stems:
                continue
            seen_stems.add(norm_stem)

            oid = q["objective_id"]
            domain = DOMAIN_MAP[oid[0]]
            meta = OBJECTIVE_META[oid]

            options: List[Dict[str, str]] = []
            for letter in ["A", "B", "C", "D", "E", "F"]:
                if letter in q["choices"] and q["choices"][letter].strip():
                    opt_txt = clean_lab_wording(q["choices"][letter].strip())
                    options.append({"letter": letter, "key": letter, "text": opt_txt})

            ans_letter = q["answer"].strip().upper()
            correct = [ans_letter]

            # Build full architectural explanation from per-choice reasons + objective context
            correct_choice_text = next(o["text"] for o in options if o["letter"] == ans_letter)
            correct_reason = clean_lab_wording(q["explanations"].get(ans_letter, "").strip())

            incorrect_parts: List[str] = []
            for o in options:
                ltr = o["letter"]
                if ltr == ans_letter:
                    continue
                why_not = clean_lab_wording(q["explanations"].get(ltr, "").strip())
                incorrect_parts.append(f"Option {ltr} is incorrect: {why_not}")

            exp_paragraphs = [
                f"**Correct Answer: {ans_letter} ({correct_choice_text})**",
                f"Option {ans_letter} is correct: {correct_reason} {meta['summary']}",
                "\n".join(incorrect_parts),
            ]

            # Add relevant CLI/PowerShell/KQL code snippet when question touches tooling/IaC/CLI/PS/Monitor
            stem_lower = stem.lower()
            has_cli_topic = bool(
                re.search(
                    r"\b(az\s+[a-z]|powershell|cli|bicep|arm\s+template|resource\s+group|lock|policy|role\s+definition|kql|advisor|account\s+show|storage\s+account)\b",
                    stem_lower,
                )
            )
            if has_cli_topic and meta["code"]:
                exp_paragraphs.append("Practical Azure command reference:\n" + meta["code"])

            sources = [
                {"title": url_to_title(u), "url": u}
                for u in q.get("source_urls", [])
                if u.startswith("https://learn.microsoft.com/")
            ][:4]

            stem_formatted = format_stem_code_blocks(stem)
            items.append(
                {
                    "domain": domain,
                    "type": "single",
                    "select_count": 1,
                    "text": stem_formatted,
                    "options": options,
                    "correct": correct,
                    "explanation": "\n\n".join(exp_paragraphs),
                    "sources": sources,
                    "review_status": "verified",
                    "review_note": "",
                    "mnemonic": extract_mnemonic(options, correct, correct_reason or meta["summary"]),
                }
            )

    return items, seen_stems


SITEQ8_META: Dict[str, Tuple[str, str]] = {
    "cloud shell": ("management-governance", "https://learn.microsoft.com/en-us/azure/cloud-shell/overview"),
    "defender": ("architecture-services", "https://learn.microsoft.com/en-us/azure/defender-for-cloud/defender-for-cloud-introduction"),
    "azure arc": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-arc/overview"),
    "on-premises and in another cloud": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-arc/overview"),
    "hybrid benefit": ("management-governance", "https://learn.microsoft.com/en-us/windows-server/get-started/azure-hybrid-benefit"),
    "hybrid cloud": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"),
    "which model?": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"),
    "vertical scaling": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-benefits-use-cloud-services/"),
    "entra": ("architecture-services", "https://learn.microsoft.com/en-us/entra/fundamentals/whatis"),
    "active directory": ("architecture-services", "https://learn.microsoft.com/en-us/entra/fundamentals/whatis"),
    "app service": ("architecture-services", "https://learn.microsoft.com/en-us/azure/app-service/overview"),
    "web application": ("architecture-services", "https://learn.microsoft.com/en-us/azure/app-service/overview"),
    "web api": ("architecture-services", "https://learn.microsoft.com/en-us/azure/app-service/overview"),
    "passing score": ("management-governance", "https://learn.microsoft.com/en-us/credentials/certifications/exams/az-900/"),
    "hierarchy": ("architecture-services", "https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/ready/azure-setup-guide/organize-resources"),
    "management group": ("architecture-services", "https://learn.microsoft.com/en-us/azure/governance/management-groups/overview"),
    "availability zone": ("architecture-services", "https://learn.microsoft.com/en-us/azure/reliability/availability-zones-overview"),
    "availability set": ("architecture-services", "https://learn.microsoft.com/en-us/azure/virtual-machines/availability-set-overview"),
    "scale set": ("architecture-services", "https://learn.microsoft.com/en-us/azure/virtual-machine-scale-sets/overview"),
    "region pair": ("architecture-services", "https://learn.microsoft.com/en-us/azure/reliability/regions-overview"),
    "container": ("architecture-services", "https://learn.microsoft.com/en-us/azure/aks/intro-kubernetes"),
    "virtual desktop": ("architecture-services", "https://learn.microsoft.com/en-us/azure/virtual-desktop/overview"),
    "virtual machine": ("architecture-services", "https://learn.microsoft.com/en-us/azure/virtual-machines/overview"),
    "private, dedicated": ("architecture-services", "https://learn.microsoft.com/en-us/azure/expressroute/expressroute-introduction"),
    "private endpoint": ("architecture-services", "https://learn.microsoft.com/en-us/azure/private-link/private-endpoint-overview"),
    "blob": ("architecture-services", "https://learn.microsoft.com/en-us/azure/storage/blobs/access-tiers-overview"),
    "archive": ("architecture-services", "https://learn.microsoft.com/en-us/azure/storage/blobs/access-tiers-overview"),
    "redundancy": ("architecture-services", "https://learn.microsoft.com/en-us/azure/storage/common/storage-redundancy"),
    "solid state": ("architecture-services", "https://learn.microsoft.com/en-us/azure/virtual-machines/disks-types"),
    "shared drive": ("architecture-services", "https://learn.microsoft.com/en-us/azure/storage/files/storage-files-introduction"),
    "messages passed": ("architecture-services", "https://learn.microsoft.com/en-us/azure/storage/queues/storage-queues-introduction"),
    "data box": ("architecture-services", "https://learn.microsoft.com/en-us/azure/databox/data-box-overview"),
    "migrate": ("architecture-services", "https://learn.microsoft.com/en-us/azure/migrate/migrate-services-overview"),
    "authentication": ("architecture-services", "https://learn.microsoft.com/en-us/entra/fundamentals/whatis"),
    "conditional access": ("architecture-services", "https://learn.microsoft.com/en-us/entra/identity/conditional-access/overview"),
    "passwordless": ("architecture-services", "https://learn.microsoft.com/en-us/entra/identity/authentication/concept-authentication-passwordless"),
    "single sign on": ("architecture-services", "https://learn.microsoft.com/en-us/entra/identity/saas-apps/tutorial-list"),
    "external identity": ("architecture-services", "https://learn.microsoft.com/en-us/entra/external-id/external-identities-overview"),
    "rbac": ("architecture-services", "https://learn.microsoft.com/en-us/azure/role-based-access-control/overview"),
    "zero trust": ("architecture-services", "https://learn.microsoft.com/en-us/security/zero-trust/zero-trust-overview"),
    "defense in depth": ("architecture-services", "https://learn.microsoft.com/en-us/training/modules/describe-azure-identity-access-security/"),
    "pricing calculator": ("management-governance", "https://learn.microsoft.com/en-us/training/modules/describe-cost-management-azure/"),
    "tco": ("management-governance", "https://learn.microsoft.com/en-us/training/modules/describe-cost-management-azure/"),
    "reservation": ("management-governance", "https://learn.microsoft.com/en-us/azure/cost-management-billing/reservations/save-compute-costs-reservations"),
    "spot": ("management-governance", "https://learn.microsoft.com/en-us/azure/virtual-machines/spot-vms"),
    "budget": ("management-governance", "https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/cost-mgt-best-practices"),
    "tags": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/tag-resources"),
    "deleted": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/lock-resources"),
    "policy": ("management-governance", "https://learn.microsoft.com/en-us/azure/governance/policy/overview"),
    "advisor": ("management-governance", "https://learn.microsoft.com/en-us/azure/advisor/advisor-overview"),
    "outage": ("management-governance", "https://learn.microsoft.com/en-us/azure/service-health/service-health-overview"),
    "log data": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-monitor/logs/log-query-overview"),
    "application insights": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-monitor/app/app-insights-overview"),
    "purview": ("management-governance", "https://learn.microsoft.com/en-us/purview/purview"),
    "resource manager": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/overview"),
    "bicep": ("management-governance", "https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/overview"),
    "shared responsibility": ("cloud-concepts", "https://learn.microsoft.com/en-us/azure/security/fundamentals/shared-responsibility"),
    "scaling": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-benefits-use-cloud-services/"),
    "elasticity": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-benefits-use-cloud-services/"),
    "high availability": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-benefits-use-cloud-services/"),
    "capex": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"),
    "deployment model": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"),
    "hybrid": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"),
    "serverless": ("cloud-concepts", "https://learn.microsoft.com/en-us/azure/azure-functions/functions-overview"),
    "cloud": ("cloud-concepts", "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"),
}


def classify_siteq8(stem: str, summary: str) -> Tuple[str, str]:
    blob = (stem + " " + summary).lower()
    for kw, (dom, url) in SITEQ8_META.items():
        if kw in blob:
            return dom, url
    return "architecture-services", "https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/az-900"


def build_siteq8_questions(seen_stems: Set[str]) -> List[Dict[str, Any]]:
    quiz_path = GITHUB_DIR / "siteq8" / "content" / "quiz.md"
    raw = quiz_path.read_text(encoding="utf-8")
    blocks = [b for b in re.split(r"\n(?=##\s+)", raw) if b.startswith("## ")]

    items: List[Dict[str, Any]] = []
    for b in blocks:
        lines = b.splitlines()
        stem = lines[0].lstrip("# ").strip()
        norm_stem = re.sub(r"[^a-z0-9]+", " ", stem.lower()).strip()
        if norm_stem in seen_stems:
            continue
        seen_stems.add(norm_stem)

        parsed_opts = re.findall(r"^- \[(x| )\] (.+)$", b, re.M)
        exp_lines = [ln.lstrip("> ").strip() for ln in lines if ln.startswith("> ")]
        summary = " ".join(exp_lines).strip()
        if len(parsed_opts) < 2 or not summary:
            continue

        options: List[Dict[str, str]] = []
        correct: List[str] = []
        for idx, (flag, opt_text) in enumerate(parsed_opts):
            letter = chr(65 + idx)
            options.append({"letter": letter, "key": letter, "text": opt_text.strip()})
            if flag == "x":
                correct.append(letter)

        domain, doc_url = classify_siteq8(stem, summary)
        corr_str = ", ".join(correct)
        corr_texts = [o["text"] for o in options if o["letter"] in correct]
        other_letters = [o["letter"] for o in options if o["letter"] not in correct]

        explanation = (
            f"**Correct Answer: {corr_str} ({'; '.join(corr_texts)})**\n\n"
            f"Option {corr_str} is correct: {summary}\n\n"
            f"The remaining options ({', '.join(other_letters)}) do not satisfy the core requirement described in the scenario: "
            + "; ".join(
                f"Option {o['letter']} ({o['text']}) serves a different Azure scope or capability"
                for o in options
                if o["letter"] not in correct
            )
            + "."
        )

        items.append(
            {
                "domain": domain,
                "type": "single" if len(correct) == 1 else "multiple",
                "select_count": len(correct),
                "text": format_stem_code_blocks(stem),
                "options": options,
                "correct": correct,
                "explanation": explanation,
                "sources": [{"title": url_to_title(doc_url), "url": doc_url}],
                "review_status": "verified",
                "review_note": "",
                "mnemonic": extract_mnemonic(options, correct, summary),
            }
        )

    return items


def curated_multi_and_cli_questions() -> List[Dict[str, Any]]:
    """
    Verified multi-choice (Choose 2 / Choose 3) questions from Ditectrev (auditing
    and fixing OCR typos/errors) plus real Azure CLI, Azure PowerShell, and ARM
    template JSON scenarios grounded directly in Microsoft Learn documentation.
    """
    return [
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "Which two types of customers are eligible to use Azure Government to develop a cloud solution? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "A United States government entity"},
                {"letter": "B", "key": "B", "text": "A United States government contractor"},
                {"letter": "C", "key": "C", "text": "A European government entity"},
                {"letter": "D", "key": "D", "text": "A European government contractor"},
            ],
            "correct": ["A", "B"],
            "explanation": (
                "**Correct Answers: A and B**\n\n"
                "Azure Government is a physically and logically isolated sovereign cloud instance dedicated to U.S. federal, state, local, and tribal government customers and their authorized partners/contractors handling regulated workloads (such as FedRAMP High or DoD Impact Levels).\n\n"
                "Option A is correct: U.S. government entities directly qualify for Azure Government.\n"
                "Option B is correct: U.S. government contractors working on eligible U.S. public-sector solutions qualify via validated sponsorship/eligibility.\n"
                "Options C and D are incorrect: European government agencies and non-U.S. contractors are not eligible for Azure Government and instead use commercial Azure regions in Europe (or applicable national offerings)."
            ),
            "sources": [{"title": "Microsoft Learn: What is Azure Government?", "url": "https://learn.microsoft.com/en-us/azure/azure-government/documentation-government-overview"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["United States government entity", "United States government contractor"], "anchor": "Azure Government is an isolated sovereign cloud exclusively for U.S. government entities and authorized U.S. contractors."},
        },
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "Your company needs to store 10 TB of infrequently accessed data in Azure that must be visualized using Microsoft Power BI. Which two Azure data services can support this requirement? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Azure SQL Database"},
                {"letter": "B", "key": "B", "text": "Azure Synapse Analytics"},
                {"letter": "C", "key": "C", "text": "Azure Data Lake Storage"},
                {"letter": "D", "key": "D", "text": "Azure Cosmos DB"},
            ],
            "correct": ["B", "C"],
            "explanation": (
                "**Correct Answers: B and C**\n\n"
                "Large multi-terabyte analytical datasets accessed infrequently for BI reporting map to big-data lake storage and analytical warehousing rather than operational OLTP or low-latency NoSQL engines.\n\n"
                "Option B is correct: Azure Synapse Analytics is an enterprise analytics service supporting petabyte-scale querying and native Power BI integration.\n"
                "Option C is correct: Azure Data Lake Storage (built on Azure Blob Storage with hierarchical namespace) stores massive unstructured/semi-structured datasets cost-effectively (including Cool/Archive tiers) and connects directly as a Power BI data source.\n"
                "Option A is incorrect: Azure SQL Database is optimized for relational transactional (OLTP) workloads, not 10 TB cold analytical archives.\n"
                "Option D is incorrect: Azure Cosmos DB targets globally distributed, single-digit-millisecond NoSQL operational applications rather than infrequent archival BI reporting."
            ),
            "sources": [{"title": "Microsoft Learn: Azure Synapse Analytics", "url": "https://learn.microsoft.com/en-us/azure/synapse-analytics/overview-what-is"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Azure Synapse Analytics", "Azure Data Lake Storage"], "anchor": "Multi-TB infrequent analytics for Power BI pairs Data Lake Storage with Azure Synapse Analytics."},
        },
        {
            "domain": "cloud-concepts",
            "type": "multiple",
            "select_count": 2,
            "text": "What are two key characteristics of the public cloud model? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Dedicated single-tenant hardware owned by the customer"},
                {"letter": "B", "key": "B", "text": "Shared underlying infrastructure across multiple tenants"},
                {"letter": "C", "key": "C", "text": "Pay-as-you-go consumption pricing"},
                {"letter": "D", "key": "D", "text": "Mandatory on-premises hardware deployment"},
                {"letter": "E", "key": "E", "text": "Limited geographic availability in a single office"},
            ],
            "correct": ["B", "C"],
            "explanation": (
                "**Correct Answers: B and C**\n\n"
                "In a public cloud such as Microsoft Azure, cloud providers operate multi-tenant datacenters at global scale and expose resources on demand via metered billing.\n\n"
                "Option B is correct: compute, storage, and networking hardware are shared across tenants (with logical isolation) to achieve economies of scale.\n"
                "Option C is correct: customers typically pay on a consumption (pay-as-you-go) OpEx basis with no upfront capital hardware outlay.\n"
                "Options A and D are incorrect: dedicated customer-owned hardware and on-premises deployment describe private cloud.\n"
                "Option E is incorrect: public clouds operate global region networks rather than single-office footprints."
            ),
            "sources": [{"title": "Microsoft Learn: Describe cloud service types and models", "url": "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Shared underlying infrastructure", "Pay-as-you-go"], "anchor": "Public cloud shares provider-owned multi-tenant hardware and bills via pay-as-you-go OpEx."},
        },
        {
            "domain": "cloud-concepts",
            "type": "multiple",
            "select_count": 2,
            "text": "What are two additional defining characteristics of a public cloud service? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Dedicated physical racks reserved exclusively per user"},
                {"letter": "B", "key": "B", "text": "Unencrypted anonymous public network traffic only"},
                {"letter": "C", "key": "C", "text": "Fixed non-expandable storage quotas"},
                {"letter": "D", "key": "D", "text": "Metered consumption pricing"},
                {"letter": "E", "key": "E", "text": "Self-service resource management over the internet"},
            ],
            "correct": ["D", "E"],
            "explanation": (
                "**Correct Answers: D and E**\n\n"
                "Public cloud platforms combine self-service provisioning portals/APIs with metered usage billing.\n\n"
                "Option D is correct: usage is metered so organizations pay for the compute, storage, and networking consumed.\n"
                "Option E is correct: authorized administrators provision, scale, and deprovision resources self-service without waiting on manual hardware procurement.\n"
                "Option A is incorrect: dedicated hardware describes private cloud (unless specialized Azure Dedicated Host options are explicitly purchased).\n"
                "Option B is incorrect: public cloud supports TLS encryption, VPNs, ExpressRoute, and strict RBAC/Entra authentication.\n"
                "Option C is incorrect: public cloud storage scales elastically well beyond fixed local disk arrays."
            ),
            "sources": [{"title": "Microsoft Learn: Describe cloud computing", "url": "https://learn.microsoft.com/en-us/training/modules/describe-cloud-compute/"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Metered consumption", "Self-service resource management"], "anchor": "Public cloud relies on self-service provisioning and metered consumption pricing."},
        },
        {
            "domain": "management-governance",
            "type": "multiple",
            "select_count": 2,
            "text": "A support engineer installs the Azure CLI on a Windows workstation to run management tasks. Which two command-line shells on that computer can run Azure CLI commands? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Command Prompt (cmd.exe)"},
                {"letter": "B", "key": "B", "text": "Azure Resource Explorer"},
                {"letter": "C", "key": "C", "text": "Windows PowerShell"},
                {"letter": "D", "key": "D", "text": "Windows Defender Firewall"},
                {"letter": "E", "key": "E", "text": "Network and Sharing Center"},
            ],
            "correct": ["A", "C"],
            "explanation": (
                "**Correct Answers: A and C**\n\n"
                "Once Azure CLI is installed on Windows, the `az` executable is added to the system PATH and can be invoked from standard Windows command shells.\n\n"
                "Option A is correct: Windows Command Prompt (`cmd.exe`) directly executes `az` CLI commands.\n"
                "Option C is correct: Windows PowerShell (as well as PowerShell 7) can invoke external executables including `az`.\n"
                "Option B is incorrect: Azure Resource Explorer is a web-based ARM REST inspection UI, not a local Windows shell.\n"
                "Options D and E are incorrect: Windows Defender Firewall and Network and Sharing Center are Windows OS networking/security panels, not command interpreters.\n\n"
                "Example verification in either shell:\n"
                "```bash\naz version\naz account show\n```"
            ),
            "sources": [{"title": "Microsoft Learn: Install the Azure CLI on Windows", "url": "https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-windows"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Command Prompt", "Windows PowerShell"], "anchor": "Once installed on Windows, the az CLI binary runs natively inside Command Prompt and PowerShell."},
        },
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "You have an Azure environment with multiple Azure virtual machines in a virtual network. You need to implement a site-to-site VPN solution so on-premises client computers can communicate privately with the Azure VMs. Which two Azure resources must be created? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "A virtual network gateway"},
                {"letter": "B", "key": "B", "text": "An Azure Load Balancer"},
                {"letter": "C", "key": "C", "text": "An Azure Application Gateway"},
                {"letter": "D", "key": "D", "text": "An additional virtual network"},
                {"letter": "E", "key": "E", "text": "A gateway subnet (GatewaySubnet)"},
            ],
            "correct": ["A", "E"],
            "explanation": (
                "**Correct Answers: A and E**\n\n"
                "Deploying an Azure VPN Gateway inside an existing Virtual Network requires a dedicated subnet explicitly named `GatewaySubnet` alongside the Virtual Network Gateway resource itself (plus a Local Network Gateway representing the on-premises VPN device).\n\n"
                "Option A is correct: the Virtual Network Gateway terminates encrypted IPsec/IKE VPN tunnels between Azure and the on-premises network.\n"
                "Option E is correct: Azure requires a dedicated `GatewaySubnet` inside the target VNet to host the VPN Gateway instances.\n"
                "Options B and C are incorrect: Azure Load Balancer (Layer 4) and Application Gateway (Layer 7 HTTP/HTTPS) distribute traffic to backend pools rather than establishing cross-premises VPN tunnels.\n"
                "Option D is incorrect: the VPN Gateway deploys into the existing VNet hosting the VMs rather than needing an unrelated second VNet."
            ),
            "sources": [{"title": "Microsoft Learn: About Azure VPN Gateway", "url": "https://learn.microsoft.com/en-us/azure/vpn-gateway/vpn-gateway-about-vpngateways"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["virtual network gateway", "gateway subnet"], "anchor": "An Azure VPN Gateway always deploys into a dedicated GatewaySubnet inside the target VNet."},
        },
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "Your company plans to deploy several million IoT sensors that will continuously upload telemetry to Azure for large-scale analytics. Which two Azure resources should be included to ingest and store the telemetry? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Azure Data Lake Storage"},
                {"letter": "B", "key": "B", "text": "Azure Queue Storage"},
                {"letter": "C", "key": "C", "text": "Azure Files"},
                {"letter": "D", "key": "D", "text": "Azure IoT Hub"},
                {"letter": "E", "key": "E", "text": "Azure Notification Hubs"},
            ],
            "correct": ["A", "D"],
            "explanation": (
                "**Correct Answers: A and D**\n\n"
                "High-volume IoT telemetry pipelines pair a scalable bidirectional IoT ingestion broker with high-throughput analytical object storage.\n\n"
                "Option D is correct: Azure IoT Hub provides secure device-to-cloud ingestion and cloud-to-device control at millions-of-devices scale.\n"
                "Option A is correct: Azure Data Lake Storage stores massive structured and unstructured telemetry streams efficiently for downstream analytics.\n"
                "Option B is incorrect: Azure Queue Storage holds small 64 KB application decoupling messages rather than managing millions of authenticated IoT devices.\n"
                "Option C is incorrect: Azure Files provides SMB/NFS shared file systems, not high-scale IoT telemetry lakes.\n"
                "Option E is incorrect: Azure Notification Hubs sends mobile push notifications to client apps."
            ),
            "sources": [{"title": "Microsoft Learn: Azure IoT Hub overview", "url": "https://learn.microsoft.com/en-us/azure/iot-hub/iot-hub-what-is-iot-hub"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Azure Data Lake Storage", "Azure IoT Hub"], "anchor": "Million-sensor IoT pipelines ingest through Azure IoT Hub and land telemetry in Azure Data Lake Storage."},
        },
        {
            "domain": "management-governance",
            "type": "multiple",
            "select_count": 2,
            "text": "You have an Azure Web App and need to manage its settings remotely from an iPhone without installing desktop SDKs. Which two Azure management tools can you use? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Local Windows Azure CLI installation"},
                {"letter": "B", "key": "B", "text": "The Azure portal (browser or mobile app)"},
                {"letter": "C", "key": "C", "text": "Azure Cloud Shell"},
                {"letter": "D", "key": "D", "text": "Windows PowerShell"},
                {"letter": "E", "key": "E", "text": "Azure Storage Explorer desktop client"},
            ],
            "correct": ["B", "C"],
            "explanation": (
                "**Correct Answers: B and C**\n\n"
                "Because iOS cannot natively install local Windows/desktop CLI packages, browser-accessible and mobile-native Azure control planes are required.\n\n"
                "Option B is correct: the Azure portal works in mobile Safari or via the official Azure mobile app on iOS.\n"
                "Option C is correct: Azure Cloud Shell runs inside the browser (and inside the Azure mobile app), giving full access to Bash (`az`) and PowerShell (`Az`) remotely.\n"
                "Options A, D, and E are incorrect: local Azure CLI, Windows PowerShell, and desktop Azure Storage Explorer require desktop OS installations (Windows, macOS, or Linux), not iOS."
            ),
            "sources": [{"title": "Microsoft Learn: Azure Cloud Shell overview", "url": "https://learn.microsoft.com/en-us/azure/cloud-shell/overview"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Azure portal", "Azure Cloud Shell"], "anchor": "Mobile devices manage Azure via the Azure portal/app and browser-hosted Azure Cloud Shell."},
        },
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "Your company plans to migrate to Azure with several departments. All Azure resources used by each department will be managed by a separate department administrator. What are two valid techniques to segment Azure resources for those departments? Each correct answer presents a complete solution. (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Multiple Azure subscriptions"},
                {"letter": "B", "key": "B", "text": "Multiple Microsoft Entra ID tenants"},
                {"letter": "C", "key": "C", "text": "Multiple Azure regions"},
                {"letter": "D", "key": "D", "text": "Multiple resource groups"},
            ],
            "correct": ["A", "D"],
            "explanation": (
                "**Correct Answers: A and D**\n\n"
                "Azure segmentation for departmental administration and RBAC isolation is performed using organizational containers in the Azure Resource Manager hierarchy.\n\n"
                "Option A is correct: creating a separate subscription per department isolates billing, quotas, and subscription-level RBAC administration.\n"
                "Option D is correct: creating separate resource groups within a subscription allows assigning each department administrator RBAC permissions scoped exclusively to their department's resource group.\n"
                "Option B is incorrect: splitting workforce users across separate Microsoft Entra tenants fragments directory identity and collaboration unnecessarily instead of segmenting Azure resources.\n"
                "Option C is incorrect: Azure regions are physical deployment locations, not administrative RBAC segmentation boundaries (a resource group can hold resources in any region)."
            ),
            "sources": [{"title": "Microsoft Learn: Organize your Azure resources", "url": "https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/ready/azure-setup-guide/organize-resources"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Multiple Azure subscriptions", "Multiple resource groups"], "anchor": "Segment departments for admin delegation and billing via Subscriptions or Resource Groups—not separate Entra tenants or regions."},
        },
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "You plan to deploy several Azure virtual machines and must ensure that the services running on those VMs remain available if a single Azure datacenter fails. What are two possible solutions? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Deploy the virtual machines across two or more Availability Zones"},
                {"letter": "B", "key": "B", "text": "Deploy the virtual machines into two or more resource groups"},
                {"letter": "C", "key": "C", "text": "Deploy the virtual machines inside a single Availability Set"},
                {"letter": "D", "key": "D", "text": "Deploy the virtual machines across two or more Azure regions"},
            ],
            "correct": ["A", "D"],
            "explanation": (
                "**Correct Answers: A and D**\n\n"
                "Protecting against an entire datacenter outage requires distributing workloads across physically isolated power, cooling, and network facilities.\n\n"
                "Option A is correct: Availability Zones within a single Azure region represent physically separate datacenters, surviving a single datacenter failure.\n"
                "Option D is correct: deploying VMs across multiple Azure regions also guarantees physical datacenter isolation (with load balancing/traffic routing across regions).\n"
                "Option B is incorrect: Resource Groups are purely logical management containers and do not provide physical hardware isolation.\n"
                "Option C is incorrect: an Availability Set distributes VMs across fault and update domains *inside* a single datacenter, so it does not protect if the entire datacenter loses power or connectivity."
            ),
            "sources": [{"title": "Microsoft Learn: Availability options for Azure VMs", "url": "https://learn.microsoft.com/en-us/azure/virtual-machines/availability"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["two or more Availability Zones", "two or more Azure regions"], "anchor": "Surviving a full datacenter outage requires multi-zone or multi-region placement (Availability Sets only protect rack/host failures inside one datacenter)."},
        },
        {
            "domain": "management-governance",
            "type": "multiple",
            "select_count": 3,
            "text": "You need to create a new Azure virtual machine directly from a tablet running the Android operating system. What are three valid approaches? (Choose three.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Use Bash in Azure Cloud Shell"},
                {"letter": "B", "key": "B", "text": "Use PowerShell in Azure Cloud Shell"},
                {"letter": "C", "key": "C", "text": "Use the Power Apps portal"},
                {"letter": "D", "key": "D", "text": "Use the Microsoft Purview compliance portal"},
                {"letter": "E", "key": "E", "text": "Use the Azure portal"},
            ],
            "correct": ["A", "B", "E"],
            "explanation": (
                "**Correct Answers: A, B, and E**\n\n"
                "From any OS with a modern web browser (including Android tablets), Azure can be administered through browser-based interfaces.\n\n"
                "Option A is correct: Bash in Azure Cloud Shell includes the preinstalled `az` CLI (`az vm create`).\n"
                "Option B is correct: PowerShell in Azure Cloud Shell includes both the `Az` PowerShell module (`New-AzVm`) and the `az` CLI.\n"
                "Option E is correct: the Azure portal (`https://portal.azure.com`) provides full graphical VM deployment from a browser.\n"
                "Options C and D are incorrect: Power Apps builds low-code business apps, and Microsoft Purview compliance portal governs compliance/data policies—neither provisions Azure VMs."
            ),
            "sources": [{"title": "Microsoft Learn: Azure Cloud Shell overview", "url": "https://learn.microsoft.com/en-us/azure/cloud-shell/overview"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Bash in Azure Cloud Shell", "PowerShell in Azure Cloud Shell", "Azure portal"], "anchor": "From Android or ChromeOS tablets, use the Azure portal or Azure Cloud Shell (Bash or PowerShell)."},
        },
        {
            "domain": "architecture-services",
            "type": "multiple",
            "select_count": 2,
            "text": "Your Azure environment contains multiple virtual machines. You need to allow inbound HTTP traffic from the Internet to VM1. What are two Azure networking controls where you may need to permit that inbound rule? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Modify an Azure Traffic Manager profile"},
                {"letter": "B", "key": "B", "text": "Modify a Network Security Group (NSG)"},
                {"letter": "C", "key": "C", "text": "Modify an Azure DDoS Protection plan"},
                {"letter": "D", "key": "D", "text": "Modify an Azure Firewall"},
            ],
            "correct": ["B", "D"],
            "explanation": (
                "**Correct Answers: B and D**\n\n"
                "Controlling inbound Layer 3/4/7 network access to virtual machines in Azure VNets is enforced by stateful packet filters and managed firewalls.\n\n"
                "Option B is correct: a Network Security Group (NSG) attached to the VM's NIC or subnet uses inbound security rules (e.g., allowing TCP port 80) to permit or deny traffic.\n"
                "Option D is correct: if traffic traverses an Azure Firewall (using DNAT or network rules), an allow rule on Azure Firewall permits inbound HTTP to the target VM.\n"
                "Option A is incorrect: Azure Traffic Manager is a DNS-based global traffic router; it does not open firewall ports.\n"
                "Option C is incorrect: Azure DDoS Protection mitigates volumetric/protocol attacks rather than managing application port allowlists."
            ),
            "sources": [{"title": "Microsoft Learn: Network security groups overview", "url": "https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Network Security Group", "Azure Firewall"], "anchor": "NSGs and Azure Firewall control inbound port traffic; Traffic Manager (DNS) and DDoS Protection do not."},
        },
        {
            "domain": "cloud-concepts",
            "type": "multiple",
            "select_count": 2,
            "text": "Your company manages on-premises servers and plans to migrate several workloads to Azure Virtual Machines (IaaS). Which two administrative responsibilities will be eliminated after migrating to Azure VMs? (Choose two.)",
            "options": [
                {"letter": "A", "key": "A", "text": "Replacing failed physical server hardware"},
                {"letter": "B", "key": "B", "text": "Backing up application data"},
                {"letter": "C", "key": "C", "text": "Managing physical datacenter and server security"},
                {"letter": "D", "key": "D", "text": "Updating guest operating systems"},
                {"letter": "E", "key": "E", "text": "Managing user permissions to shared files"},
            ],
            "correct": ["A", "C"],
            "explanation": (
                "**Correct Answers: A and C**\n\n"
                "In Infrastructure as a Service (IaaS), Microsoft assumes full responsibility for physical facilities, physical security, and underlying server/host/storage hardware.\n\n"
                "Option A is correct: Microsoft replaces failed physical disks, power supplies, and host blades.\n"
                "Option C is correct: Microsoft secures physical datacenter access, perimeters, and host racks.\n"
                "Options B, D, and E are incorrect: with IaaS VMs, the customer remains responsible for OS patching, data backups, application configuration, and identity/access permissions."
            ),
            "sources": [{"title": "Microsoft Learn: Shared responsibility in the cloud", "url": "https://learn.microsoft.com/en-us/azure/security/fundamentals/shared-responsibility"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Replacing failed physical server hardware", "physical datacenter"], "anchor": "Moving to IaaS VMs eliminates physical hardware replacement and physical security—OS patching, backups, and access stay with the customer."},
        },
        {
            "domain": "management-governance",
            "type": "single",
            "select_count": 1,
            "text": "You have an Azure subscription named Subscription1 and a resource group named RG1. From Azure documentation, you copy the following Azure CLI command:\n\n```bash\naz vm create --resource-group RG1 --name VM1 --image Ubuntu2204 --generate-ssh-keys\n```\n\nSolution: From the Azure portal, you launch Azure Cloud Shell, select Bash, and run the command. Does this meet the goal?",
            "options": [
                {"letter": "A", "key": "A", "text": "Yes"},
                {"letter": "B", "key": "B", "text": "No"},
            ],
            "correct": ["A"],
            "explanation": (
                "**Correct Answer: A (Yes)**\n\n"
                "Azure Cloud Shell in Bash mode comes preconfigured with the latest Azure CLI (`az`) authenticated to your active Azure portal session.\n\n"
                "Option A is correct: executing `az vm create` inside Cloud Shell (Bash) provisions `VM1` in `RG1` within your active subscription.\n"
                "Option B is incorrect: Bash in Azure Cloud Shell natively supports `az` CLI commands without local installation."
            ),
            "sources": [{"title": "Microsoft Learn: Quickstart for Bash in Azure Cloud Shell", "url": "https://learn.microsoft.com/en-us/azure/cloud-shell/quickstart"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Yes"], "anchor": "Azure Cloud Shell (Bash) has Azure CLI preinstalled and signed in, so az vm create runs immediately."},
        },
        {
            "domain": "management-governance",
            "type": "single",
            "select_count": 1,
            "text": "You have an Azure subscription named Subscription1 and a resource group named RG1. You want to deploy VM1 using this command:\n\n```bash\naz vm create --resource-group RG1 --name VM1 --image Ubuntu2204 --generate-ssh-keys\n```\n\nSolution: From the Azure portal, you launch Azure Cloud Shell, select PowerShell, and run the command. Does this meet the goal?",
            "options": [
                {"letter": "A", "key": "A", "text": "Yes"},
                {"letter": "B", "key": "B", "text": "No"},
            ],
            "correct": ["A"],
            "explanation": (
                "**Correct Answer: A (Yes)**\n\n"
                "In modern Azure Cloud Shell, both the **PowerShell** and **Bash** experiences have the Azure CLI (`az`) preinstalled and available on the PATH alongside the `Az` PowerShell module.\n\n"
                "Option A is correct: running `az vm create` in Cloud Shell PowerShell executes the `az` executable and provisions `VM1` cleanly.\n"
                "Option B is incorrect: older legacy practice banks occasionally marked `No` assuming PowerShell Cloud Shell lacked `az`, but Microsoft Learn explicitly documents that `az` CLI is preinstalled in Cloud Shell for both Bash and PowerShell.\n\n"
                "Verification in Cloud Shell PowerShell:\n"
                "```powershell\nGet-Command az\naz vm list --resource-group RG1 --output table\n```"
            ),
            "sources": [{"title": "Microsoft Learn: Features & tools in Azure Cloud Shell", "url": "https://learn.microsoft.com/en-us/azure/cloud-shell/features"}],
            "review_status": "ambiguous",
            "review_note": "Some outdated community dumps mark B (No) assuming Cloud Shell PowerShell cannot execute az CLI. Current Microsoft Learn confirms Azure CLI is preinstalled in both Bash and PowerShell Cloud Shell.",
            "mnemonic": {"keywords": ["Yes"], "anchor": "Azure Cloud Shell PowerShell includes both Az cmdlets and the az CLI executable."},
        },
        {
            "domain": "management-governance",
            "type": "single",
            "select_count": 1,
            "text": "An administrator wants to create a resource group and inspect virtual machines using Azure PowerShell. Examine the script:\n\n```powershell\nNew-AzResourceGroup -Name 'rg-prod-eastus' -Location 'eastus'\nGet-AzVM -ResourceGroupName 'rg-prod-eastus'\n```\n\nWhich Azure management tool uses this verb-noun cmdlet syntax?",
            "options": [
                {"letter": "A", "key": "A", "text": "Azure CLI"},
                {"letter": "B", "key": "B", "text": "Azure PowerShell (Az module)"},
                {"letter": "C", "key": "C", "text": "Azure Resource Manager JSON template"},
                {"letter": "D", "key": "D", "text": "Kusto Query Language (KQL)"},
            ],
            "correct": ["B"],
            "explanation": (
                "**Correct Answer: B (Azure PowerShell (Az module))**\n\n"
                "Azure PowerShell cmdlets follow PowerShell's standard `Verb-AzNoun` naming convention (`New-AzResourceGroup`, `Get-AzVM`, `Set-AzStorageAccount`) and return structured .NET objects.\n\n"
                "Option B is correct: `New-AzResourceGroup` and `Get-AzVM` belong to the `Az` PowerShell module.\n"
                "Option A is incorrect: Azure CLI uses lowercase `az <group> <subcommand>` syntax (`az group create`, `az vm list`).\n"
                "Option C is incorrect: ARM templates use declarative JSON syntax (`$schema`, `contentVersion`, `resources`).\n"
                "Option D is incorrect: KQL uses piped query operators (`| where`, `| summarize`) inside Log Analytics."
            ),
            "sources": [{"title": "Microsoft Learn: Overview of Azure PowerShell", "url": "https://learn.microsoft.com/en-us/powershell/azure/what-is-azure-powershell"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Azure PowerShell"], "anchor": "Verb-AzNoun cmdlets like New-AzResourceGroup and Get-AzVM identify Azure PowerShell."},
        },
        {
            "domain": "management-governance",
            "type": "single",
            "select_count": 1,
            "text": "Examine the following Infrastructure as Code file snippet:\n\n```json\n{\n  \"$schema\": \"https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#\",\n  \"contentVersion\": \"1.0.0.0\",\n  \"parameters\": {\n    \"storageName\": { \"type\": \"string\" }\n  },\n  \"resources\": [\n    {\n      \"type\": \"Microsoft.Storage/storageAccounts\",\n      \"apiVersion\": \"2023-01-01\",\n      \"name\": \"[parameters('storageName')]\",\n      \"location\": \"eastus\",\n      \"sku\": { \"name\": \"Standard_LRS\" },\n      \"kind\": \"StorageV2\"\n    }\n  ]\n}\n```\n\nWhat type of Azure deployment artifact is shown?",
            "options": [
                {"letter": "A", "key": "A", "text": "An Azure Resource Manager (ARM) template"},
                {"letter": "B", "key": "B", "text": "A Kusto Query Language (KQL) alert rule"},
                {"letter": "C", "key": "C", "text": "An Azure PowerShell Az module script"},
                {"letter": "D", "key": "D", "text": "An Azure CLI Bash profile"},
            ],
            "correct": ["A"],
            "explanation": (
                "**Correct Answer: A (An Azure Resource Manager (ARM) template)**\n\n"
                "ARM templates are declarative JSON files featuring `$schema`, `contentVersion`, `parameters`, `variables`, `resources`, and `outputs` sections evaluated by Azure Resource Manager.\n\n"
                "Option A is correct: the `deploymentTemplate.json#` `$schema`, `contentVersion`, and `resources` array defining `Microsoft.Storage/storageAccounts` identify a declarative JSON ARM template.\n"
                "Option B is incorrect: KQL queries use pipe-delimited log analytics syntax, not JSON ARM schemas.\n"
                "Options C and D are incorrect: PowerShell (`New-Az...`) and Azure CLI (`az ...`) are imperative command interfaces rather than declarative JSON deployment schemas.\n\n"
                "Example deployment command:\n"
                "```bash\naz deployment group create --resource-group rg-storage --template-file azuredeploy.json --parameters storageName=stappprod01\n```"
            ),
            "sources": [{"title": "Microsoft Learn: Understand the structure and syntax of ARM templates", "url": "https://learn.microsoft.com/en-us/azure/azure-resource-manager/templates/syntax"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Azure Resource Manager (ARM) template"], "anchor": "$schema + contentVersion + resources in JSON define a declarative ARM template."},
        },
        {
            "domain": "architecture-services",
            "type": "single",
            "select_count": 1,
            "text": "Your company needs to deploy an application to Azure Virtual Machines with a guaranteed VM uptime SLA of 99.99%. What is the minimum configuration required to achieve the 99.99% VM SLA?",
            "options": [
                {"letter": "A", "key": "A", "text": "One virtual machine in one Availability Zone"},
                {"letter": "B", "key": "B", "text": "Two virtual machines in one Availability Set"},
                {"letter": "C", "key": "C", "text": "One virtual machine across two Availability Zones"},
                {"letter": "D", "key": "D", "text": "Two virtual machines across two Availability Zones"},
            ],
            "correct": ["D"],
            "explanation": (
                "**Correct Answer: D (Two virtual machines across two Availability Zones)**\n\n"
                "Microsoft's Virtual Machines SLA guarantees 99.99% connectivity uptime when two or more VM instances are deployed across two or more Availability Zones within the same Azure region.\n\n"
                "Option D is correct: >=2 VMs across >=2 Availability Zones qualifies for the 99.99% VM SLA.\n"
                "Option A is incorrect: a single VM relies on storage-tier SLA (up to 99.9% with Premium SSD/Ultra Disk), not 99.99%.\n"
                "Option B is incorrect: two or more VMs in an Availability Set within one datacenter qualify for a 99.95% SLA, not 99.99%.\n"
                "Option C is incorrect: a single VM cannot span multiple Availability Zones."
            ),
            "sources": [{"title": "Microsoft Learn: SLA for Virtual Machines", "url": "https://www.microsoft.com/licensing/docs/view/Service-Level-Agreements-SLA-for-Online-Services"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["Two virtual machines across two Availability Zones"], "anchor": "VM SLAs: Single Premium VM = 99.9% | Availability Set (>=2 VMs) = 99.95% | Availability Zones (>=2 VMs across >=2 zones) = 99.99%."},
        },
        {
            "domain": "cloud-concepts",
            "type": "single",
            "select_count": 1,
            "text": "An application consists of an Azure App Service Web App with an SLA of 99.95% and an Azure SQL Database with an SLA of 99.99%. Both components are required for the application to function. What is the composite SLA for the combined application?",
            "options": [
                {"letter": "A", "key": "A", "text": "99.99%"},
                {"letter": "B", "key": "B", "text": "99.97%"},
                {"letter": "C", "key": "C", "text": "99.95%"},
                {"letter": "D", "key": "D", "text": "99.94%"},
            ],
            "correct": ["D"],
            "explanation": (
                "**Correct Answer: D (99.94%)**\n\n"
                "When dependent services operate in series, the composite SLA equals the product of the individual SLAs: `0.9995 * 0.9999 = 0.99940005` (~99.94%).\n\n"
                "Option D is correct: multiplying dependent probabilities yields 99.94%, which is lower than the weakest individual component.\n"
                "Options A, B, and C are incorrect: composite SLAs for dependent serial components cannot exceed or average the individual SLAs; adding parallel redundancy or asynchronous fallback queues is required to raise composite availability."
            ),
            "sources": [{"title": "Microsoft Learn: Azure Well-Architected Reliability & Composite SLAs", "url": "https://learn.microsoft.com/en-us/azure/well-architected/reliability/metrics"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["99.94%"], "anchor": "Composite SLA for dependent services multiplies probabilities: 99.95% x 99.99% = 99.94%."},
        },
        {
            "domain": "architecture-services",
            "type": "single",
            "select_count": 1,
            "text": "Data stored in the Archive access tier of an Azure Blob Storage account must be read by an application. What must happen before the archived blob data can be accessed?",
            "options": [
                {"letter": "A", "key": "A", "text": "It can be downloaded immediately at any time with AzCopy"},
                {"letter": "B", "key": "B", "text": "It must be rehydrated to an online tier (Hot, Cool, or Cold)"},
                {"letter": "C", "key": "C", "text": "It must be migrated to Azure Files"},
                {"letter": "D", "key": "D", "text": "It can only be read through Azure Backup"},
            ],
            "correct": ["B"],
            "explanation": (
                "**Correct Answer: B (It must be rehydrated to an online tier (Hot, Cool, or Cold))**\n\n"
                "The Archive tier stores blobs offline with the lowest storage cost and highest retrieval latency; archived blobs cannot be read or modified directly while offline.\n\n"
                "Option B is correct: before reading an archived blob, you must rehydrate it by changing its tier (or copying it) to Hot, Cool, or Cold using standard or high-priority rehydration.\n"
                "Option A is incorrect: AzCopy cannot directly read an offline archived blob without rehydration.\n"
                "Options C and D are incorrect: Azure Files and Azure Backup are separate services and are not required to read a rehydrated blob.\n\n"
                "Example Azure CLI rehydration command:\n"
                "```bash\naz storage blob set-tier --account-name starchive01 --container-name logs --name app.log --tier Cool --rehydrate-priority Standard\n```"
            ),
            "sources": [{"title": "Microsoft Learn: Blob rehydration from the Archive tier", "url": "https://learn.microsoft.com/en-us/azure/storage/blobs/archive-rehydrate-overview"}],
            "review_status": "verified",
            "review_note": "",
            "mnemonic": {"keywords": ["rehydrated"], "anchor": "Archive tier is offline storage: blobs must be rehydrated to Hot, Cool, or Cold before reading."},
        },
    ]


def main() -> None:
    jamonygr_items, seen_stems = build_jamonygr_questions()
    siteq8_items = build_siteq8_questions(seen_stems)
    curated_items = curated_multi_and_cli_questions()

    # Deduplicate curated items by stem against seen_stems just in case
    final_curated: List[Dict[str, Any]] = []
    for item in curated_items:
        norm = re.sub(r"[^a-z0-9]+", " ", item["text"].lower()).strip()
        if norm not in seen_stems:
            seen_stems.add(norm)
            final_curated.append(item)

    combined = jamonygr_items + siteq8_items + final_curated

    # Assign sequential integer IDs 1..N
    for idx, q in enumerate(combined, 1):
        q["id"] = idx
        # Reorder keys cleanly to match 1z0-078 / 1z0-083 schema
        ordered = {
            "id": q["id"],
            "domain": q["domain"],
            "type": q["type"],
            "select_count": q["select_count"],
            "text": q["text"],
            "options": q["options"],
            "correct": q["correct"],
            "explanation": q["explanation"],
            "sources": q["sources"],
            "review_status": q["review_status"],
            "review_note": q["review_note"],
            "mnemonic": q["mnemonic"],
        }
        combined[idx - 1] = ordered

    OUTPUT_JSON.write_text(json.dumps(combined, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    domains: Dict[str, int] = {}
    types: Dict[str, int] = {}
    for q in combined:
        domains[q["domain"]] = domains.get(q["domain"], 0) + 1
        types[q["type"]] = types.get(q["type"], 0) + 1

    print(f"Generated {len(combined)} questions -> {OUTPUT_JSON}")
    print(f"  Jamonygr: {len(jamonygr_items)}, SiteQ8: {len(siteq8_items)}, Curated Multi/CLI/ARM: {len(final_curated)}")
    print(f"  Domains: {domains}")
    print(f"  Types: {types}")


if __name__ == "__main__":
    main()
