"""SeatRush architecture diagrams as code.

One master picture. Every phase diagram is the same picture: what earlier phases built is shown
normally, what this phase builds is outlined in orange, and what comes later is faded.

    python docs/diagrams/generate.py            # needs draw.io desktop
Writes docs/diagrams/*.drawio.png (the diagram XML is embedded, so each PNG opens in draw.io).
"""
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent
DRAWIO = shutil.which("drawio") or r"C:\Program Files\draw.io\draw.io.exe"

BLUE, GREEN, ORANGE, PURPLE, RED, GREY, K8S = "#1E6FD9", "#2E8B57", "#E8590C", "#7B42BC", "#D62828", "#6B7280", "#326CE5"
HIGHLIGHT = "#FF6D00"
AZ = "img/lib/azure2/"

# ---------------------------------------------------------------- the phases
PHASES = {
    1: ("Prepare your PC and subscription",
        ["Install Azure CLI, kubectl + kubelogin, Helm, Git, Docker",
         "Check Owner on the subscription and Global Administrator in Entra ID",
         "Register the resource providers (incl. Microsoft.ServiceBus)",
         "Check South India quota: 6 vCPUs of DALSv6, PostgreSQL B1ms"],
        "Azure has two separate kinds of rights: Azure roles for resources, Entra roles for users and apps.",
        "Every tool prints a version; quota and sizes are available."),
    2: ("Entra ID: groups and a test user",
        ["Security groups grp-seatrush-admins, -developers, -readers",
         "Test user seatrush.dev, member of developers",
         "You are a member of admins"],
        "Permissions go to groups, never to people: joining or leaving a team is one membership change.",
        "az ad group member list shows the right members."),
    3: ("Resource groups, policy and network",
        ["rg-seatrush-shared, rg-seatrush-landingzone, rg-seatrush-sandbox",
         "Azure Policy: allowed locations = South India",
         "vnet-seatrush 10.30.0.0/16",
         "snet-aks 10.30.0.0/22 with the Microsoft.KeyVault service endpoint",
         "snet-pg 10.30.4.0/28 delegated to PostgreSQL"],
        "Plan address ranges first. The pod (10.244.0.0/16) and service (10.0.0.0/16) ranges must not overlap the VNet.",
        "Two subnets, the delegation and the endpoint are listed."),
    4: ("Log Analytics workspace",
        ["log-seatrush-<sfx>, 30 days retention, 1 GB daily cap"],
        "Pod logs vanish with the pod. Container insights copies them here so you can search them with KQL.",
        "The Logs page runs: print now()"),
    5: ("Container registry",
        ["acrseatrush<sfx>, Basic, admin user OFF"],
        "Images are stored privately. Nobody gets a registry password: the cluster pulls with AcrPull, the pipeline pushes with AcrPush.",
        "az acr import of a test image works."),
    6: ("PostgreSQL, private access only",
        ["psql-seatrush-<sfx>, PostgreSQL 16, Burstable B1ms",
         "Private access in snet-pg + private DNS zone",
         "Databases seatrush_dev and seatrush_prod"],
        "The database has no public address at all. Only things inside the VNet can reach it.",
        "Public access shows Disabled; connecting from your PC fails."),
    7: ("Service Bus: the queues",
        ["Namespace sb-seatrush-<sfx>, Standard tier",
         "Queues payments-dev, tickets-dev, payments-prod, tickets-prod; max delivery count 5, then dead-letter",
         "Local (key) authentication disabled"],
        "The queue absorbs a ticket rush: bookings wait safely while workers catch up. With keys disabled, only Entra identities can use it.",
        "Both queues exist; Shared access policies cannot be used."),
    8: ("Key Vault and the secrets",
        ["kv-seatrush-<sfx>, Azure RBAC permission model",
         "Firewall: your IP and snet-aks only",
         "Secrets: db-password, grafana-admin-password, smtp-password"],
        "The only password in the system (the database's) lives here. Pods read it at start, it is never in Git.",
        "Secrets list from your PC; the vault refuses other networks."),
    9: ("AKS cluster",
        ["aks-seatrush: Standard_D2als_v6 nodes, cluster autoscaler min 2, max 3; Azure CNI Overlay",
         "Entra ID sign-in with Azure RBAC, local accounts disabled",
         "OIDC issuer + workload identity, Key Vault CSI driver, KEDA, app routing (NGINX)",
         "Container insights -> Log Analytics; ACR attached (AcrPull)"],
        "AKS also creates the MC_ resource group for the node VMs and load balancer. Never edit it by hand.",
        "kubectl get nodes works through kubelogin."),
    10: ("Access for people",
         ["Namespaces seatrush-dev and seatrush-prod",
          "admins: RBAC Cluster Admin",
          "developers: RBAC Writer on dev, RBAC Reader on prod",
          "readers: RBAC Reader; everyone: Cluster User (get credentials)"],
         "Azure RBAC = who (group) + what (role) + where (scope). The namespace is the scope.",
         "Your own kubectl works everywhere."),
    11: ("Workload identity for the services",
         ["Managed identities id-seatrush-dev and id-seatrush-prod",
          "Federated credential: system:serviceaccount:seatrush-<env>:seatrush",
          "Roles: Key Vault Secrets User (db-password), Service Bus Data Sender + Receiver"],
         "A pod proves who it is with a token signed by the cluster. Azure trusts that token, so there is no password for Service Bus or Key Vault.",
         "Role assignments are listed on the vault and the namespace."),
    12: ("GitHub repo and pipeline identity",
         ["Repository seatrush with the code and Helm chart",
          "App registration app-seatrush-github + its service principal",
          "Federated credentials for branch main and the environments; role AcrPush",
          "Environments dev and production (you are the required reviewer)"],
         "An app registration is the app's definition; its service principal is what gets roles. GitHub logs in with OIDC, so no client secret exists.",
         "The ci workflow passes on a pull request."),
    13: ("Argo CD (GitOps)",
         ["Argo CD installed with Helm in namespace argocd",
          "Applications seatrush-dev and seatrush-prod pointing at the repo"],
         "Argo CD pulls the desired state from Git and makes the cluster match. The pipeline never touches the cluster.",
         "Both applications appear (no images yet, so not healthy)."),
    14: ("Prometheus and Grafana",
         ["kube-prometheus-stack with Helm in namespace monitoring",
          "Grafana admin password from Key Vault (id-seatrush-monitoring)",
          "ServiceMonitors scrape every service's /metrics"],
         "PulseBoard-style uptime is not the goal: this watches SeatRush itself, inside the cluster.",
         "Grafana opens through port-forward."),
    15: ("Email alerts",
         ["Gmail app password stored in Key Vault (smtp-password)",
          "Alertmanager sends email",
          "Rules: pods not ready, payment failures, queue backlog, dead letters"],
         "Dashboards are for looking; alerts are for when nobody is looking.",
         "A test alert arrives as [FIRING] and then [RESOLVED]."),
    16: ("First release: dev, then prod",
         ["release workflow: test, scan, build once, push to ACR",
          "The image tag is committed to Git; Argo CD deploys dev",
          "You approve production; the same image goes to prod",
          "Book a seat on the dev and prod sites"],
         "Build once, promote the same image. Only configuration differs between environments.",
         "Both sites issue a ticket code."),
    17: ("Autoscaling: HPA and KEDA",
         ["HPA on booking-api and event-api: CPU above 70% adds pods (dev 1-3, prod 2-5)",
          "Identity id-seatrush-keda (Service Bus Data Owner, read queue length)",
          "KEDA ScaledObject on payment-worker: long queue adds pods (dev 1-10, prod 2-10)",
          "Cluster autoscaler adds a node (2 to 3) when new pods do not fit",
          "Run the rush load test and watch pods, queue and nodes in Grafana"],
         "HPA: add pods when CPU is high. KEDA: add pods when the queue is long. Cluster autoscaler: add servers when pods do not fit. KEDA creates its own HPA, so never add a second one to payment-worker.",
         "Pods and nodes go up during the rush and back down after."),
    18: ("Prove access and survive failures",
         ["Test user: allowed in dev, Forbidden in prod",
          "Stop payment-worker: bookings wait, then finish",
          "A broken message ends in the dead-letter queue and raises an alert",
          "Delete a pod: Kubernetes replaces it; delete a deployment: Argo CD restores it"],
         "Show, do not claim. Each drill is a story for an interview.",
         "Every drill behaves as predicted."),
    19: ("Day-2 work and troubleshooting",
         ["Roll back with git revert",
          "Rotate the database password (new Key Vault version, restart)",
          "Find problems with KQL and pod events; stop AKS and PostgreSQL when idle"],
         "Running a system is most of the work. These are the tasks you will do every week in a job.",
         "Rollback and rotation both end with the site working."),
    20: ("Clean up",
         ["Delete the landing zone, shared and sandbox groups (AKS removes MC_ itself)",
          "Purge the Key Vault and Log Analytics names",
          "Delete groups, test user, app registration; revoke the Gmail app password"],
         "Know exactly what you created, so you can remove it and stop every cost.",
         "az group list and Cost Management show nothing left."),
    21: ("Rebuild everything with Terraform",
         ["The same architecture as code, in two stages",
          "Remote state in a storage account",
          "terraform plan on pull requests"],
         "Now that you know every piece, code makes it repeatable and reviewable.",
         "terraform plan shows no changes after apply."),
}

# ---------------------------------------------------------------- the picture
# kind: box | icon | k8s | tile | text.  phase = when it is created.  also = phases where it is used again.
E = []  # elements
L = []  # links


def el(id, kind, x, y, w, h, label, phase, also=(), **kw):
    E.append(dict(id=id, kind=kind, x=x, y=y, w=w, h=h, label=label, phase=phase, also=set(also), **kw))


def link(id, s, t, label, phase, color, also=(), dashed=False, **kw):
    L.append(dict(id=id, s=s, t=t, label=label, phase=phase, also=set(also), color=color, dashed=dashed, **kw))


# containers (outer first)
el("sub", "box", 420, 50, 1890, 1125, "<b>Azure subscription</b> (Owner) &#183; region South India", 1, stroke="#0078D4", fill="#F7FBFF")
el("rg", "box", 435, 80, 1860, 1085, "<b>Resource groups</b>: <b>rg-seatrush-shared</b> (network, registry, logs) &#183; <b>rg-seatrush-landingzone</b> (AKS, PostgreSQL, Service Bus, Key Vault, identities) &#183; rg-seatrush-sandbox &#183; Policy: South India only", 3, stroke="#5C6B80", fill="#FFFFFF", dashed=True)
el("vnet", "box", 450, 110, 1150, 1045, "<b>vnet-seatrush</b> 10.30.0.0/16 &#183; rg-seatrush-shared", 3, stroke=GREEN, fill="#F4FBF6")
el("snetaks", "box", 465, 140, 1120, 820, "<b>snet-aks</b> 10.30.0.0/22 &#183; service endpoint Microsoft.KeyVault", 3, stroke=GREEN, fill="#FFFFFF", dashed=True)
el("aks", "box", 480, 170, 1090, 778,
   "<b>AKS aks-seatrush</b> (landing zone) &#183; D2als_v6 nodes, cluster autoscaler 2-3 &#183; CNI Overlay &#183; Entra ID + Azure RBAC &#183; local accounts off &#183; OIDC + workload identity",
   9, stroke=K8S, fill="#F3F7FF")
el("nsar", "box", 495, 205, 260, 130, "namespace <b>app-routing-system</b>", 9, stroke=K8S, fill="#FFFFFF", dashed=True)
el("nsks", "box", 495, 345, 260, 215, "namespace <b>kube-system</b> (AKS add-ons)", 9, stroke=K8S, fill="#FFFFFF", dashed=True)
el("nsargo", "box", 495, 570, 260, 140, "namespace <b>argocd</b>", 13, stroke=K8S, fill="#FFFFFF", dashed=True)
el("nsmon", "box", 495, 720, 260, 215, "namespace <b>monitoring</b>", 14, stroke=K8S, fill="#FFFFFF", dashed=True)
el("nsdev", "box", 800, 205, 755, 345, "namespace <b>seatrush-dev</b> &#183; developers may change it", 10, stroke=K8S, fill="#FFFFFF", dashed=True, also=(18,))
el("nsprod", "box", 800, 560, 755, 375, "namespace <b>seatrush-prod</b> &#183; developers read only &#183; release needs approval", 10,
   stroke=RED, fill="#FFFFFF", dashed=True, also=(18,))
el("snetpg", "box", 465, 975, 560, 170, "<b>snet-pg</b> 10.30.4.0/28 &#183; delegated to PostgreSQL", 3, stroke=GREEN, fill="#FFFFFF", dashed=True)

# left column: people, tools, GitHub
el("cust", "icon", 350, 62, 50, 50, "<b>Customers</b> (browser)<br>dev.&lt;IP&gt;.nip.io &#183; prod.&lt;IP&gt;.nip.io", 16,
   img="general/Browser.svg", left=True, lw=320)
el("pc", "box", 20, 150, 385, 150, "<b>Your PC</b> (Git Bash)", 1, stroke=GREY, fill="#FAFAFA")
el("pctools", "text", 35, 180, 360, 100,
   "Azure CLI &#183; kubectl + kubelogin &#183; Helm &#183; Git &#183; Docker<br>runs the load test <b>rush.py</b>", 1, also=(17,))
el("entra", "box", 20, 320, 385, 375, "<b>Microsoft Entra ID</b> (your tenant)", 2, stroke="#0078D4", fill="#F7FBFF")
el("gadm", "icon", 40, 360, 44, 44, "<b>grp-seatrush-admins</b> (you)<br>cluster admin", 2, img="identity/Groups.svg", also=(10,))
el("gdev", "icon", 40, 415, 44, 44, "<b>grp-seatrush-developers</b><br>write dev, read prod", 2, img="identity/Groups.svg", also=(10, 18))
el("grd", "icon", 40, 470, 44, 44, "<b>grp-seatrush-readers</b><br>read only", 2, img="identity/Groups.svg", also=(10,))
el("tuser", "icon", 40, 525, 44, 44, "<b>seatrush.dev</b> test user<br>member of developers", 2, img="identity/Users.svg", also=(18,))
el("appreg", "icon", 40, 600, 44, 44, "<b>app-seatrush-github</b> app registration<br>+ service principal &#183; OIDC, no secret &#183; AcrPush", 12,
   img="identity/App_Registrations.svg", also=(16,))
el("gh", "box", 20, 710, 385, 345, "<b>GitHub</b> &#183; repository seatrush", 12, stroke="#24292F", fill="#FAFAFA")
el("repo", "tile", 70, 745, 64, 50, "Git", 12, color="#24292F", side="<b>Git</b>: code, Helm chart,<br>values-dev / values-prod (image tag)",
   also=(13, 16, 19))
el("ci", "tile", 70, 810, 64, 50, "ci", 12, color="#2088FF", side="<b>ci.yml</b> on pull requests:<br>tests, Gitleaks, Trivy, chart lint")
el("rel", "tile", 70, 875, 64, 50, "release", 12, color="#2088FF",
   side="<b>release.yml</b>: OIDC login, build once,<br>push to ACR, commit the tag to Git", also=(16,))
el("envs", "tile", 70, 940, 64, 50, "env", 12, color="#8250DF", side="<b>Environments</b>: dev (automatic),<br>production (your approval)", also=(16,))
el("gmail", "tile", 330, 1090, 64, 50, "Gmail", 15, color="#D93025", side="<b>Your inbox</b><br>email over SMTP 587:<br>[FIRING] / [RESOLVED]",
   left=True, also=(18,))

# inside AKS: platform namespaces
el("nginx", "k8s", 600, 240, 48, 48, "<b>NGINX ingress</b> (app routing)<br>public IP on a load balancer", 9, icon="ing", also=(16,))
el("keda", "k8s", 515, 380, 36, 36, "<b>KEDA</b> operator", 9, icon="deploy", side=True, also=(17,))
el("csi", "k8s", 515, 425, 36, 36, "<b>Key Vault CSI</b> driver", 9, icon="ds", side=True, also=(11,))
el("wiw", "k8s", 515, 470, 36, 36, "<b>Workload identity</b> webhook", 9, icon="deploy", side=True, also=(11,))
el("ama", "k8s", 515, 515, 36, 36, "<b>ama-logs</b> (Container insights)", 9, icon="ds", side=True)
el("argocd", "tile", 515, 605, 56, 56, "Argo<br>CD", 13, color="#EF7B4D", side="<b>Argo CD</b><br>Git &#8594; cluster", sw=170, also=(16, 18, 19))
el("prom", "tile", 515, 755, 50, 50, "Prom", 14, color="#E6522C", side="<b>Prometheus</b><br>scrapes /metrics", sw=170, also=(17,))
el("graf", "tile", 515, 815, 50, 50, "Graf", 14, color="#F46800", side="<b>Grafana</b><br>port-forward", sw=170, also=(17,))
el("am", "tile", 515, 875, 50, 50, "AM", 14, color="#C62828", side="<b>Alertmanager</b><br>sends email", sw=170, also=(15, 18))

# application namespaces
APP = [("web", "web<br>(nginx)"), ("eapi", "event-api"), ("bapi", "booking-api"), ("pw", "payment-<br>worker"), ("tw", "ticket-<br>worker")]
for i, (k, name) in enumerate(APP):
    el(k, "k8s", 830 + i * 145, 245, 50, 50, f"<b>{name}</b>", 16, icon="pod", also=(17, 18) if k == "pw" else (18,) if k == "web" else (17,) if k in ("eapi", "bapi") else ())
    el(k + "P", "k8s", 830 + i * 145, 600, 50, 50, f"<b>{name}</b><br>x2", 16, icon="pod", also=(17,) if k in ("pw", "eapi", "bapi") else ())
el("sa", "k8s", 830, 385, 44, 44, "<b>ServiceAccount</b> seatrush<br>&#8594; id-seatrush-dev", 11, icon="sa", side=True)
el("sec", "k8s", 1060, 385, 44, 44, "<b>db-password</b> file<br>mounted by the CSI driver", 11, icon="secret", side=True, also=(19,))
el("so", "k8s", 1268, 440, 44, 44, "<b>KEDA ScaledObject</b><br>payments queue &#8594; payment-worker 1-10", 17, icon="hpa", side=True, lw=230)
el("hpa", "k8s", 1060, 440, 44, 44, "<b>HPA</b> (CPU 70%)<br>booking-api,<br>event-api: 1-3", 17, icon="hpa", side=True, lw=125)
el("devnote", "text", 820, 495, 720, 40,
   "Deployed by Argo CD from charts/seatrush + values-dev.yaml &#183; 1 replica each &#183; every service exposes /healthz, /readyz, /metrics", 16)
el("saP", "k8s", 830, 740, 44, 44, "<b>ServiceAccount</b> seatrush<br>&#8594; id-seatrush-prod", 11, icon="sa", side=True)
el("secP", "k8s", 1060, 740, 44, 44, "<b>db-password</b> file<br>(CSI)", 11, icon="secret", side=True)
el("soP", "k8s", 1268, 740, 44, 44, "<b>KEDA ScaledObject</b><br>payment-worker 2-10", 17, icon="hpa", side=True, lw=230)
el("hpaP", "k8s", 1060, 790, 44, 44, "<b>HPA</b> (CPU 70%)<br>booking-api,<br>event-api: 2-5", 17, icon="hpa", side=True, lw=125)
el("prodnote", "text", 820, 850, 720, 70,
   "values-prod.yaml &#183; 2 replicas + PodDisruptionBudget &#183; seed data off &#183; same image as dev, promoted only after approval", 16)

# database
el("psql", "icon", 485, 1012, 56, 56,
   "<b>PostgreSQL psql-seatrush-&lt;sfx&gt;</b> (landing zone) &#183; B1ms &#183; v16<br>private IP 10.30.4.4, no public access<br>databases seatrush_dev, seatrush_prod",
   6, img="databases/Azure_Database_PostgreSQL_Server.svg", lw=420, also=(19,))
el("pdns", "icon", 493, 1088, 40, 40, "private DNS zone: server name &#8594; 10.30.4.4", 6, img="networking/DNS_Zones.svg", lw=420)

# right column: Azure services outside the VNet
R = 1640
RW = 590
el("acr", "icon", R, 120, 52, 52, "<b>Container registry acrseatrush&lt;sfx&gt;</b> (shared) &#183; Basic &#183; admin user off<br>images seatrush-web, -event-api, -booking-api, ...",
   5, img="containers/Container_Registries.svg", lw=RW, also=(16,))
el("sb", "icon", R, 240, 52, 52, "<b>Service Bus sb-seatrush-&lt;sfx&gt;</b> (Standard)<br>queues <b>payments-dev/-prod</b>, <b>tickets-dev/-prod</b> &#183; 5 tries, then dead-letter<br>key (SAS) auth disabled: Entra only",
   7, img="integration/Service_Bus.svg", lw=RW, also=(16, 17, 18))
el("kv", "icon", R, 370, 52, 52, "<b>Key Vault kv-seatrush-&lt;sfx&gt;</b> &#183; RBAC &#183; firewall: your IP + snet-aks<br>db-password, grafana-admin-password, smtp-password",
   8, img="security/Key_Vaults.svg", lw=RW, also=(11, 14, 15, 19))
el("mi", "icon", R, 500, 52, 52, "<b>Managed identities</b> id-seatrush-dev, id-seatrush-prod, id-seatrush-monitoring<br>federated with the AKS OIDC issuer",
   11, img="identity/Managed_Identities.svg", lw=RW, also=(14,))
el("kedaid", "icon", R, 610, 52, 52, "<b>id-seatrush-keda</b><br>Service Bus Data Owner (reads queue length)", 17, img="identity/Managed_Identities.svg", lw=RW)
el("aksid", "icon", R, 720, 52, 52, "<b>id-aks-seatrush</b> (cluster identity)<br>kubelet identity &#8594; AcrPull on the registry", 9,
   img="identity/Managed_Identities.svg", lw=RW)
el("log", "icon", R, 830, 52, 52, "<b>Log Analytics log-seatrush-&lt;sfx&gt;</b> (shared)<br>30 days &#183; 1 GB/day cap &#183; KQL", 4,
   img="analytics/Log_Analytics_Workspaces.svg", lw=RW, also=(19,))
el("mc", "icon", R, 940, 52, 52, "<b>MC_rg-seatrush-landingzone_aks-seatrush_southindia</b><br>created by AKS: node VMs, load balancer, public IP", 9,
   img="general/Resource_Groups.svg", lw=RW)
el("lzbox", "box", 1625, 226, 670, 572, "<b>rg-seatrush-landingzone</b> (with AKS and PostgreSQL)", 3, stroke="#E8590C", fill="none", dashed=True, valign="bottom")
el("cost", "text", R, 1050, 640, 90,
   "<b>Cost while running</b> (approx.): AKS nodes the most, PostgreSQL ~1,100 &#8377;/month, Service Bus Standard ~800 &#8377;/month, "
   "registry and logs small. Stop AKS and PostgreSQL when idle.", 6)

# links: source, target, label, phase, color.  sx/sy/tx/ty = exit/entry points, pts = waypoints
link("l1", "cust", "nginx", "HTTP", 16, BLUE, sx=1, sy=0.5, tx=0, ty=0.5, pts=[(428, 87), (428, 264)])
link("l2", "nginx", "web", "host dev.&lt;IP&gt;", 16, BLUE, sx=1, sy=0.5, tx=0, ty=0.5)
link("l3", "web", "eapi", "/api/events", 16, BLUE)
link("l5", "bapi", "sb", "send payment", 16, BLUE, also=(17,), sx=0.5, sy=0, tx=0, ty=0.31, pts=[(1145, 222), (1610, 222), (1610, 256)])
link("l6", "sb", "pw", "receive", 16, BLUE, also=(17, 18), sx=0, sy=0.55, tx=0.5, ty=0, pts=[(1590, 268.6), (1590, 232), (1290, 232)])
link("l7", "sb", "tw", "tickets", 16, BLUE, sx=0, sy=0.81, tx=1, ty=0.74)
link("l8", "nsprod", "snetpg", "SQL :5432 (TLS), dev + prod", 16, GREEN, sx=0.4, sy=1, tx=1, ty=0.5)
link("l9", "sec", "kv", "read db-password", 11, ORANGE, dashed=True, also=(19,), sx=1, sy=0.5, tx=0, ty=0.71)
link("l10", "sa", "mi", "token exchange", 11, ORANGE, dashed=True, sx=0.5, sy=1, tx=0, ty=0.865, pts=[(852, 545)])
link("l11", "aks", "acr", "pull images (AcrPull)", 9, GREY, sx=1, sy=0.03, tx=0, ty=0.5, also=(16,))
link("l12", "rel", "acr", "push images (AcrPush)", 16, PURPLE, also=(12,), sx=0, sy=0.5, tx=0.5, ty=0,
     pts=[(12, 900), (12, 46), (1666, 46)])
link("l13", "rel", "appreg", "", 12, PURPLE, dashed=True, sx=0, sy=0.7, tx=0, ty=0.5, pts=[(30, 910), (30, 622)])
link("l26", "rel", "repo", "", 16, PURPLE, sx=0, sy=0.3, tx=0, ty=0.5, pts=[(50, 890), (50, 770)])
link("l14", "nsargo", "gh", "watch Git", 13, PURPLE, also=(16, 19), sx=0, sy=0.5, tx=1, ty=0.116, pts=[(440, 640), (440, 750)])
link("l15", "nsargo", "nsdev", "", 13, PURPLE, also=(16, 18), sx=1, sy=0.2, tx=0, ty=0.855, pts=[(778, 598), (778, 500)])
link("l16", "nsargo", "nsprod", "", 13, PURPLE, also=(16,), sx=1, sy=0.6, tx=0, ty=0.25)
link("l17", "so", "sb", "queue length", 17, RED, dashed=True, sx=1, sy=0.5, tx=0, ty=0.95, pts=[(1600, 462), (1600, 289)])
link("l18", "so", "pw", "scale", 17, RED, sx=0, sy=0.5, tx=0, ty=0.5, pts=[(1240, 462), (1240, 270)])
link("l19", "nsmon", "nsprod", "", 14, ORANGE, also=(17,), sx=1, sy=0.3, tx=0, ty=0.599)
link("l20", "am", "gmail", "", 15, RED, also=(18,), sx=0, sy=0.5, tx=1, ty=0.5, pts=[(440, 900), (440, 1115)])
link("l21", "aks", "log", "logs", 9, GREY, sx=1, sy=0.88, tx=0, ty=0.5, also=(19,))
link("l22", "entra", "aks", "Azure RBAC", 10, ORANGE, dashed=True, also=(18,), sx=1, sy=0.165, tx=0, ty=0.2725)
link("l25", "pc", "aks", "kubectl", 9, GREY, sx=1, sy=0.5, tx=0, ty=0.07, also=(10,))

ALL_HIGHLIGHT = {20: RED, 21: PURPLE}  # phases that touch everything


# ---------------------------------------------------------------- XML
def cell_style(e, state):
    fade = "opacity=12;textOpacity=12;" if state == "future" else ""
    k = e["kind"]
    if k == "box":
        dash = "dashed=1;dashPattern=6 4;" if e.get("dashed") else ""
        return (f"rounded=1;arcSize=2;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacingLeft=8;spacingTop=2;"
                f"fontSize=12;strokeWidth=1.5;strokeColor={e['stroke']};fillColor={e['fill']};{dash}{fade}"
                + ("verticalAlign=bottom;align=right;spacingRight=8;spacingBottom=2;" if e.get("valign") == "bottom" else ""))
    if k == "text":
        return f"text;html=1;whiteSpace=wrap;align=left;verticalAlign=top;fontSize=11;{fade}"
    if k == "icon":
        return f"image;aspect=fixed;html=1;image={AZ}{e['img']};{fade}"
    if k == "k8s":
        pos = "" if e.get("side") else "labelPosition=center;verticalLabelPosition=bottom;align=center;verticalAlign=top;"
        return (f"aspect=fixed;html=1;sketch=0;points=[];shape=mxgraph.kubernetes.icon;prIcon={e['icon']};"
                f"fillColor={K8S};strokeColor=#ffffff;fontSize=11;{pos}{fade}")
    if k == "tile":
        return (f"rounded=1;arcSize=18;whiteSpace=wrap;html=1;fontSize=11;fontStyle=1;fontColor=#FFFFFF;"
                f"fillColor={e['color']};strokeColor=none;{fade}")
    raise ValueError(k)


def side_label(e):
    """Label text placed beside an icon or tile, as its own text box (so it never wraps to the icon's width)."""
    if e["kind"] == "icon":
        return e["label"], e.get("lw", 300)
    if e["kind"] == "k8s" and e.get("side"):
        return e["label"], e.get("lw", 175)
    if e["kind"] == "tile" and e.get("side"):
        return e["side"], e.get("sw", 250)
    return None, 0


def state_of(item, n):
    if n is None:
        return "normal"
    if n in ALL_HIGHLIGHT:
        return "now"
    if item["phase"] == n or n in item["also"]:
        return "now"
    return "past" if item["phase"] < n else "future"


def attr(s):
    return escape(s, {'"': "&quot;"})


def build(n):
    hl = ALL_HIGHLIGHT.get(n, HIGHLIGHT)
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']

    def vertex(id, value, style, x, y, w, h):
        cells.append(f'<mxCell id="{id}" value="{attr(value)}" style="{attr(style)}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    title = "SeatRush: master architecture" if n is None else f"SeatRush &#183; Phase {n}: {PHASES[n][0]}"
    vertex("title", f"<b>{title}</b>", "text;html=1;fontSize=24;align=left;verticalAlign=middle;fontColor=#14325C;", 20, 2, 1800, 36)

    for e in E:
        st = state_of(e, n)
        fade = "opacity=12;textOpacity=12;" if st == "future" else ""
        x, y, w, h = e["x"], e["y"], e["w"], e["h"]
        text, tw = side_label(e)
        vertex(e["id"], "" if text is not None and e["kind"] != "tile" else e["label"], cell_style(e, st), x, y, w, h)
        if text is not None:
            th = 70
            ty = y + h / 2 - th / 2
            if e.get("left"):
                vertex(e["id"] + "_t", text, f"text;html=1;whiteSpace=wrap;align=right;verticalAlign=middle;fontSize=11;{fade}",
                       x - tw - 8, ty, tw, th)
            else:
                vertex(e["id"] + "_t", text, f"text;html=1;whiteSpace=wrap;align=left;verticalAlign=middle;fontSize=11;{fade}",
                       x + w + 8, ty, tw, th)
        if st == "now" and n is not None:
            pad = 6
            vertex(e["id"] + "_hl", "", f"rounded=1;arcSize=6;fillColor=none;strokeColor={hl};strokeWidth=3;",
                   x - pad, y - pad, w + 2 * pad, h + 2 * pad)
        if n is None and e["kind"] != "text":
            bx, by = (x + w - 22, y + 2) if e["kind"] == "box" else (x - 12, y - 12)
            vertex(e["id"] + "_b", str(e["phase"]),
                   "ellipse;html=1;fontSize=9;fontStyle=1;fontColor=#FFFFFF;fillColor=#14325C;strokeColor=none;align=center;verticalAlign=middle;",
                   bx, by, 20, 20)

    for l in L:
        st = state_of(l, n)
        now = st == "now" and n is not None
        color = hl if now else l["color"]
        fade = "opacity=12;textOpacity=12;" if st == "future" else ""
        dash = "dashed=1;" if l["dashed"] else ""
        ports = "".join(f"{k}={v};" for k, v in (("exitX", l.get("sx")), ("exitY", l.get("sy")),
                                                  ("entryX", l.get("tx")), ("entryY", l.get("ty"))) if v is not None)
        style = (f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={color};"
                 f"strokeWidth={3 if now else 1.6};fontSize=10;fontColor={color};labelBackgroundColor=#FFFFFF;{dash}{ports}{fade}")
        pts = ""
        if l.get("pts"):
            pts = '<Array as="points">' + "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in l["pts"]) + "</Array>"
        cells.append(f'<mxCell id="{l["id"]}" value="{attr(l["label"])}" style="{attr(style)}" edge="1" parent="1" '
                     f'source="{l["s"]}" target="{l["t"]}"><mxGeometry relative="1" as="geometry">{pts}</mxGeometry></mxCell>')

    # right panel
    if n is None:
        body = ("<b style='font-size:16px'>How to read this</b><br><br>"
                "The numbered badge on each part is the <b>phase</b> that creates it.<br><br>"
                "<b>Request path</b>: customer &#8594; NGINX ingress &#8594; web &#8594; event-api / booking-api &#8594; "
                "Service Bus <i>payments</i> &#8594; payment-worker &#8594; <i>tickets</i> &#8594; ticket-worker. Every service stores state in PostgreSQL.<br><br>"
                "<b>Release path</b>: GitHub Actions builds and pushes images to ACR and writes the image tag into Git; "
                "Argo CD sees the change and deploys it. The pipeline never touches the cluster.<br><br>"
                "<b>Identity</b>: no passwords for Azure services. Pods use workload identity for Service Bus and Key Vault; "
                "GitHub uses OIDC; the cluster pulls with its kubelet identity. The only password (the database's) lives in Key Vault.<br><br>"
                "<b>Scaling</b>: HPA adds booking-api and event-api pods when CPU is high; KEDA adds payment-worker pods when the payments queue is long; the cluster autoscaler adds a node (2 to 3) when pods do not fit.<br><br>"
                "<b>Watching</b>: Prometheus scrapes every service, Grafana shows it, Alertmanager emails you. "
                "Container insights sends logs to Log Analytics.<br><br>"
                "<b>Access</b>: Entra groups get Azure RBAC roles per namespace; developers change dev and only read prod.")
    else:
        t, made, why, check = PHASES[n]
        body = (f"<b style='font-size:16px'>Phase {n}: {t}</b><br><br><b>You create</b><ul style='margin:4px 0 0 -18px'>"
                + "".join(f"<li>{escape(m)}</li>" for m in made)
                + f"</ul><br><b>Why</b><br>{escape(why)}<br><br><b>Done when</b><br>{escape(check)}<br><br>"
                f"<span style='color:{hl}'>&#9632;</span> outlined in colour = this phase<br>"
                "normal = built earlier &#183; faded = later phases")
    vertex("panel", body, "rounded=1;arcSize=2;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=14;fontSize=12;"
           "fillColor=#F4F6FA;strokeColor=#8A97AE;", 2330, 50, 470, 1125)

    # phase strip and legend
    w = 132
    for p in range(1, 22):
        cur = p == n
        vertex(f"strip{p}", f"<b>{p}</b> {PHASES[p][0]}",
               f"rounded=1;whiteSpace=wrap;html=1;fontSize=9;align=center;verticalAlign=middle;"
               f"fillColor={hl if cur else '#FFFFFF'};fontColor={'#FFFFFF' if cur else '#14325C'};strokeColor=#8A97AE;",
               20 + (p - 1) * w, 1190, w - 4, 44)
    legend = ("<b>Lines:</b> <span style='color:#1E6FD9'>&#9473; user traffic</span> &#160; <span style='color:#2E8B57'>&#9473; database</span> &#160; "
              "<span style='color:#E8590C'>&#9476; identity, secrets, access</span> &#160; <span style='color:#7B42BC'>&#9473; CI/CD, GitOps</span> &#160; "
              "<span style='color:#D62828'>&#9473; scaling, alerts</span> &#160; <span style='color:#6B7280'>&#9473; platform</span>"
              " &#160;&#160; Names with &lt;sfx&gt; get your unique suffix.")
    vertex("legend", legend, "text;html=1;fontSize=12;align=left;verticalAlign=middle;", 20, 1240, 2780, 30)

    return f'<mxGraphModel adaptiveColors="none"><root>{"".join(cells)}</root></mxGraphModel>'


def export(name, xml):
    src = OUT / f"{name}.drawio"
    src.write_text(xml, encoding="utf-8")
    png = OUT / f"{name}.drawio.png"
    r = subprocess.run([DRAWIO, "-x", "-f", "png", "-e", "-s", "1.4", "-b", "20", "-o", str(png), str(src)],
                       capture_output=True, text=True)
    src.unlink()
    if r.returncode or not png.exists():
        sys.exit(f"export failed for {name}: {r.stderr}")
    print("wrote", png.name)


if __name__ == "__main__":
    only = {int(a) for a in sys.argv[1:] if a.isdigit()}
    want_master = not only or "0" in sys.argv[1:]
    if want_master:
        export("00-master-architecture", build(None))
    for n in sorted(PHASES):
        if only and n not in only:
            continue
        slug = PHASES[n][0].lower().replace(":", "").replace(",", "").replace(" ", "-")
        export(f"{n:02d}-phase-{n}-{slug}", build(n))
