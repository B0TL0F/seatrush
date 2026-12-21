"""Builds docs/SeatRush Azure Setup Guide.pdf.   python docs/guide/build.py   (pip install reportlab)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *  # noqa: E402,F401,F403
import lib  # noqa: E402
import phases  # noqa: E402

OUT = os.path.join(DOCS, "SeatRush Azure Setup Guide.pdf")

CURRENT_PHASE = 11  # the guide holds phases 1..this one; raise it when a phase is done

PHASES = [
    (1, "Prepare your PC and subscription", "Free"),
    (2, "Entra ID: groups and a test user", "Free"),
    (3, "Resource groups, policy and network", "Free"),
    (4, "Log Analytics workspace", "Pennies"),
    (5, "Container registry", "Small"),
    (6, "PostgreSQL, private access only", "Starts real cost"),
    (7, "Service Bus: the queues", "Small"),
    (8, "Key Vault and the secrets", "Pennies"),
    (9, "AKS cluster", "Biggest cost"),
    (10, "Access for people", "Free"),
    (11, "Workload identity for the services", "Free"),
    (12, "GitHub repo and pipeline identity", "Free"),
    (13, "Argo CD (GitOps)", "Free"),
    (14, "Prometheus and Grafana", "Free"),
    (15, "Email alerts", "Free"),
    (16, "First release: dev, then prod", "Free"),
    (17, "Autoscaling: HPA and KEDA", "May add a node"),
    (18, "Prove access and survive failures", "Free"),
    (19, "Day-2 work and troubleshooting", "Free"),
    (20, "Clean up", "Stops all cost"),
    (21, "Rebuild everything with Terraform", "Same as above"),
]


def cover():
    story.append(Spacer(1, 120))
    story.append(Paragraph("SeatRush Azure Setup Guide",
                           ParagraphStyle("t", parent=H1, fontSize=30, leading=36)))
    story.append(Paragraph("A microservices ticket booking platform on AKS, built by hand in 21 phases",
                           ParagraphStyle("st", parent=H2, fontSize=14, leading=18, textColor=colors.HexColor("#5A6372"))))
    story.append(Spacer(1, 20))
    table([["Area", "What you use"],
           ["Application", "Web (nginx), event-api, booking-api, payment-worker, ticket-worker (Python FastAPI)"],
           ["Data", "Azure Database for PostgreSQL (private), Azure Service Bus (queues)"],
           ["Platform", "AKS with Entra ID + Azure RBAC, Azure CNI Overlay, workload identity, Key Vault CSI driver"],
           ["Delivery", "GitHub Actions (OIDC, no secrets), Azure Container Registry, Helm, Argo CD (GitOps)"],
           ["Scaling", "HPA (CPU), KEDA (queue length), cluster autoscaler (nodes)"],
           ["Watching", "Prometheus, Grafana, Alertmanager email, Container insights, Azure Monitor alerts"],
           ["Later", "The same platform rebuilt with Terraform"]], [.2, .8])
    story.append(Spacer(1, 30))
    box("<b>How to use this guide:</b> do one phase at a time. Each phase says what you build, why, the steps, and how to "
        "check it worked. When the checks pass, tell Claude <b>\"Phase N done\"</b> and mention anything that went "
        "differently (names, errors, sizes). If something in your Azure account behaves differently, Claude updates the "
        "later phases to match what really happened.", "#FFF6DB", "#D9A520")
    box("<b>Why the portal first?</b> Every setting is on screen, so you see what exists, what the choices are and what "
        "each resource is connected to. Terraform (Phase 21) then repeats settings you already understand. The terminal is "
        "used only where the portal cannot do the job (inside the cluster: Argo CD, Prometheus, Grafana, autoscaling; "
        "namespace-level roles) and to check your work.", "#EAF2FC", "#5B87C5")


def what_it_is():
    br()
    story.append(Paragraph("1. What SeatRush is", H1))
    p("SeatRush sells seats for events. A buyer opens an event, picks a seat on the seat map, holds it for 5 minutes, "
      "pays (a pretend payment, no real money) and gets a ticket code. The hard part is the <b>rush</b>: when a popular "
      "sale opens, thousands of people click at the same moment, and the system must never sell one seat twice.")
    h2("How one booking travels")
    table([["Step", "Who", "What happens"],
           ["1", "web", "The browser loads the event list and the seat map (event-api)."],
           ["2", "booking-api", "Holds the seat with one atomic database update. Exactly one buyer can win a seat."],
           ["3", "booking-api", "On Pay, marks the booking as paying and puts a message on the <b>payments</b> queue."],
           ["4", "payment-worker", "Takes the message, runs the pretend payment. Success: seat sold. Failure: seat free again."],
           ["5", "payment-worker", "Puts a message on the <b>tickets</b> queue."],
           ["6", "ticket-worker", "Issues the ticket code. It also frees seats whose 5-minute hold ran out."]],
          [.08, .2, .72])
    why("the queue sits between taking an order and doing the slow work. During a rush the web side stays fast because "
        "it only writes a message; the workers catch up at their own speed, and KEDA adds more workers when the line grows. "
        "If a worker crashes, its message goes back on the queue and another worker picks it up. After 5 failed tries "
        "Service Bus moves the message to a <b>dead-letter queue</b> so one broken message cannot block the rest.")
    h2("The three tiers")
    table([["Tier", "Parts", "Runs on"],
           ["Presentation", "web (static page + nginx)", "AKS"],
           ["Application", "event-api, booking-api, payment-worker, ticket-worker", "AKS"],
           ["Data", "PostgreSQL (seats, bookings, tickets), Service Bus (payments and tickets queues)", "Azure PaaS"]],
          [.18, .6, .22])
    p("You already ran it on your PC with Docker (<b>docker compose up</b> in the seatrush folder). There a database table "
      "stands in for Service Bus. In Azure the same code switches to Service Bus with QUEUE_BACKEND=servicebus.")


def architecture():
    lib.landscape_diagram(os.path.join(DIAGRAMS, "00-master-architecture.drawio.png"), "2. Master architecture")
    br()
    story.append(Paragraph("2. Master architecture: how to read it", H1))
    p("The small number on each part is the phase that creates it. The lines show five paths:")
    table([["Colour", "Path", "In words"],
           ["Blue", "Request", "Customer, NGINX ingress, web, APIs, payments queue, payment-worker, tickets queue, ticket-worker."],
           ["Green", "Data", "Every service reads and writes PostgreSQL over a private address, with TLS."],
           ["Orange", "Identity", "Pods prove who they are with a cluster-signed token and get Azure access without passwords. "
                                  "Entra groups get Kubernetes roles."],
           ["Purple", "Release", "GitHub Actions builds and pushes images, then writes the image tag into Git. Argo CD sees the "
                                 "change and deploys it. The pipeline never logs in to the cluster."],
           ["Red", "Scaling, alerts", "KEDA reads the queue length and adds workers; Alertmanager emails you."]],
          [.12, .16, .72])
    h2("What lives where")
    table([["Place", "What is in it"],
           ["Entra ID (your tenant)", "Groups, test user, the GitHub app registration. People and apps, not resources."],
           ["rg-seatrush-shared", "Shared platform: VNet and subnets, container registry, Log Analytics."],
           ["rg-seatrush-landingzone", "The workload: AKS, PostgreSQL, Service Bus, Key Vault, identities."],
           ["rg-seatrush-sandbox", "Experiments you can delete at any time."],
           ["vnet-seatrush", "Two subnets: snet-aks for the cluster, snet-pg for the database."],
           ["MC_ resource group", "Made by AKS itself: node VMs, disks, load balancer, public IP. Never change it by hand."],
           ["GitHub", "Code, Helm chart, workflows, environments with approval."],
           ["Inside AKS", "Namespaces: seatrush-dev, seatrush-prod, argocd, monitoring, app-routing-system, kube-system."]],
          [.28, .72])


def decisions():
    br()
    story.append(Paragraph("3. Design decisions", H1))
    p("Every real project writes down why it chose what it chose. These are the questions an interviewer will ask.")
    rows = [["Decision", "Why", "What we gave up"],
            ["Microservices joined by a queue", "Slow work (payment) never blocks the buyer; failures retry by themselves; "
             "each part scales on its own.", "More moving parts and harder debugging than one app."],
            ["One atomic UPDATE to hold a seat", "The database decides the winner, so two buyers can never get the same seat, "
             "even with many API pods. Proven by a 200-buyer test.", "Nothing; it is simpler than locks in code."],
            ["Azure Service Bus Standard", "Managed queue with retries and dead-lettering; Entra sign-in only.",
             "Standard cannot be locked to a VNet (Premium can, at a much higher price)."],
            ["PostgreSQL private access", "No public address at all; reachable only from the VNet.",
             "You cannot connect from your PC; you use a pod in the cluster instead."],
            ["Workload identity everywhere", "No passwords for Service Bus, Key Vault or the registry. Nothing to leak or rotate.",
             "The database still uses one password, kept in Key Vault."],
            ["Entra ID + Azure RBAC on AKS, local accounts off", "Access is managed with groups in one place and can be "
             "removed instantly.", "Everyone needs kubelogin."],
            ["GitOps with Argo CD", "Git is the record of what runs. Rollback is a git revert. The pipeline has no cluster "
             "access, so a leaked pipeline cannot touch the cluster.", "One more tool to install and learn."],
            ["Build once, promote the same image", "Prod runs exactly what was tested in dev.", "None."],
            ["HPA + KEDA + cluster autoscaler", "CPU for request traffic, queue length for workers, nodes when pods do not fit.",
             "Must not put two scalers on one deployment."],
            ["One cluster, two namespaces", "Cheap and enough to show environment separation and access rules.",
             "A real company would usually give prod its own cluster."],
            ["Shared, landing zone and sandbox resource groups", "Landing-zone principles inside one subscription: the shared platform outlives the workload, and each group has its own permissions and costs.", "Real landing zones use separate subscriptions and management groups; with one subscription, resource groups are the boundary."],
            ["Azure Policy: South India only", "Mistakes in region are refused, not just noticed.", "None."],
            ["Portal first, Terraform last", "You learn what each setting does before writing it as code.", "Slower first build."]]
    table(rows, [.27, .45, .28])


def costs_and_roadmap():
    br()
    story.append(Paragraph("4. Roadmap and costs", H1))
    table([["Phase", "What you build", "Cost"]] + [[n, t, c] for n, t, c in PHASES], [.09, .66, .25])
    cost("approximate, South India, check the Azure pricing calculator for today's prices. AKS nodes (2 x D2als_v6) "
         "are the biggest part: roughly 15-20 rupees an hour while running. PostgreSQL B1ms about 1,100-1,400 rupees a month, "
         "Service Bus Standard about 850 rupees a month, registry about 15 rupees a month, logs a few rupees. "
         "<b>Stop AKS and PostgreSQL whenever you take a break</b>; each phase that adds cost shows the stop command. "
         "Phase 1 sets a budget so you get an email before costs surprise you.")


def names():
    br()
    story.append(Paragraph("5. Names used in this guide", H1))
    p("Names that must be unique worldwide get your <b>suffix</b> (&lt;sfx&gt;, chosen in Phase 1.6, for example sm26). "
      "Region for everything: <b>South India</b> (southindia).")
    table([["What", "Name", "Phase"],
           ["Entra groups", "grp-seatrush-admins, grp-seatrush-developers, grp-seatrush-readers", "2"],
           ["Test user", "seatrush.dev@&lt;your tenant domain&gt;", "2"],
           ["Resource groups", "rg-seatrush-shared, rg-seatrush-landingzone, rg-seatrush-sandbox", "3"],
           ["Policy assignments", "allowed-locations-southindia (+ the resource-group version)", "3"],
           ["Virtual network", "vnet-seatrush 10.30.0.0/16", "3"],
           ["Subnets", "snet-aks 10.30.0.0/22, snet-pg 10.30.4.0/28", "3"],
           ["Log Analytics", "log-seatrush-&lt;sfx&gt;", "4"],
           ["Container registry", "acrseatrush&lt;sfx&gt; (letters and digits only)", "5"],
           ["PostgreSQL", "psql-seatrush-&lt;sfx&gt;, admin seatrushadmin, databases seatrush_dev, seatrush_prod", "6"],
           ["Service Bus", "sb-seatrush-&lt;sfx&gt;, queues payments-dev, tickets-dev, payments-prod, tickets-prod", "7"],
           ["Key Vault", "kv-seatrush-&lt;sfx&gt;", "8"],
           ["AKS", "aks-seatrush, cluster identity id-aks-seatrush", "9"],
           ["Namespaces", "seatrush-dev, seatrush-prod, argocd, monitoring", "10, 13, 14"],
           ["Pod identities", "id-seatrush-dev, id-seatrush-prod, id-seatrush-monitoring, id-seatrush-keda", "11, 14, 17"],
           ["Pipeline identity", "app registration app-seatrush-github", "12"],
           ["GitHub repository", "seatrush (public, so Argo CD can read it without a password)", "12"]],
          [.2, .68, .12])
    h2("Your notes sheet")
    p("Copy this into a text file. <b>Never write passwords here</b>; they live only in Key Vault.")
    table([["Value", "From", "Your value"],
           ["Subscription ID, tenant ID", "1.2", ""], ["Tenant domain", "1.3", ""], ["Suffix &lt;sfx&gt;", "1.6", ""],
           ["Your public IP", "1.6", ""], ["Group object IDs (3)", "2.4", ""], ["Ingress public IP", "9.5", ""],
           ["Client IDs: id-seatrush-dev, -prod, -monitoring, -keda", "11, 14, 17", ""],
           ["app-seatrush-github client ID", "12.3", ""]], [.45, .15, .4])


def main():
    cover()
    what_it_is()
    architecture()
    decisions()
    costs_and_roadmap()
    names()
    for n in range(1, CURRENT_PHASE + 1):
        getattr(phases, f"phase{n}")()
    lib.build(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
