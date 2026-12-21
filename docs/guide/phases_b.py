"""Phases 10-21: access, identities, delivery, monitoring, scaling, operations."""
from lib import box, checks, code, cost, done, h2, p, phase, say, steps, table, warn, why


def phase10():
    phase(10, "Access for people",
          "the two application namespaces, and the right Kubernetes roles for each group.",
          "20 minutes. Free.",
          "how Azure RBAC for Kubernetes works: <b>who</b> (a group) + <b>what</b> (a role) + <b>where</b> (the cluster, "
          "or one namespace).")
    steps("10.1 Create the namespaces", [
        ("Cluster &gt; <b>Kubernetes resources</b> &gt; <b>Namespaces</b> &gt; <b>Create</b> &gt; <b>Apply a YAML</b>. "
         "Paste the YAML below and click <b>Add</b>.",
         "A namespace is a room inside the cluster. 'restricted' means pods must run as non-root with no extra privileges."),
    ])
    code("""
apiVersion: v1
kind: Namespace
metadata:
  name: seatrush-dev
  labels:
    pod-security.kubernetes.io/enforce: restricted
---
apiVersion: v1
kind: Namespace
metadata:
  name: seatrush-prod
  labels:
    pod-security.kubernetes.io/enforce: restricted
""")
    h2("10.2 Who gets what")
    table([["Group", "Role", "Scope"],
           ["grp-seatrush-admins", "RBAC Cluster Admin", "whole cluster (done in Phase 9)"],
           ["grp-seatrush-developers", "RBAC Writer", "namespace seatrush-dev"],
           ["grp-seatrush-developers", "RBAC Reader", "namespace seatrush-prod"],
           ["grp-seatrush-readers", "RBAC Reader", "both namespaces"],
           ["developers and readers", "Cluster User Role", "cluster (lets them download the kubeconfig)"]], [.3, .3, .4])
    steps("10.3 Cluster-wide role (portal)", [
        ("Cluster &gt; <b>Access control (IAM)</b> &gt; add <b>Azure Kubernetes Service Cluster User Role</b> to "
         "grp-seatrush-developers and grp-seatrush-readers.", "Lets them download the kubeconfig."),
    ])
    h2("10.4 Namespace roles (the one exception: terminal)")
    why("the portal can give a role on the whole cluster, but not on a single namespace. That scope exists only in the "
        "command line (and Terraform), so these six assignments are run as commands.")
    code("""
AKS_RES=$(az aks show -g $RG -n $AKS --query id -o tsv)
grant() { az role assignment create --assignee-object-id $1 --assignee-principal-type Group --role "$2" --scope "$3" -o none; }
grant $GRP_DEVS    "Azure Kubernetes Service RBAC Writer" $AKS_RES/namespaces/seatrush-dev
grant $GRP_DEVS    "Azure Kubernetes Service RBAC Reader" $AKS_RES/namespaces/seatrush-prod
grant $GRP_READERS "Azure Kubernetes Service RBAC Reader" $AKS_RES/namespaces/seatrush-dev
grant $GRP_READERS "Azure Kubernetes Service RBAC Reader" $AKS_RES/namespaces/seatrush-prod
""")
    checks([("az role assignment list --scope $AKS_RES/namespaces/seatrush-prod --query \"[].roleDefinitionName\" -o tsv",
             "Azure Kubernetes Service RBAC Reader (twice)"),
            ("az role assignment list --scope $AKS_RES/namespaces/seatrush-dev --query \"[].roleDefinitionName\" -o tsv",
             "RBAC Writer and RBAC Reader (the real test with the test user is in Phase 18)")])
    say("Developers can change dev but only read prod, enforced with Azure RBAC role assignments scoped to namespaces.")
    done("both namespaces exist and the role assignments are listed.")


def phase11():
    phase(11, "Workload identity for the services",
          "an Azure identity for the dev pods and one for the prod pods, trusted through the cluster's OIDC issuer, "
          "with exactly the roles they need.",
          "30 minutes. Free.",
          "the most important security idea in the project: how a pod gets Azure access with <b>no password at all</b>.")
    why("the cluster signs a short-lived token for the pod's <b>service account</b> (seatrush in seatrush-dev). A "
        "<b>federated credential</b> on the managed identity says \"trust tokens from this cluster's issuer for exactly this "
        "service account\". The Azure SDK in the pod swaps the token for an Azure token. Nothing is stored, nothing expires "
        "in a way you must rotate.")
    steps("11.1 Create the identities", [
        ("Portal: <b>Managed Identities</b> &gt; <b>Create</b>: <b>id-seatrush-dev</b> in rg-seatrush-landingzone, South India. "
         "Then <b>id-seatrush-prod</b>.", "One identity per environment, so dev can never act as prod."),
    ])
    steps("11.2 Add the federated credentials", [
        ("Get the issuer: cluster &gt; <b>Settings</b> &gt; <b>Security configuration</b> &gt; copy the <b>OIDC issuer URL</b>.",
         "The cluster's public address where Azure checks token signatures."),
        ("id-seatrush-dev &gt; <b>Federated credentials</b> &gt; <b>Add</b>. Scenario <b>Kubernetes accessing Azure "
         "resources</b>. Issuer URL from above, namespace <b>seatrush-dev</b>, service account <b>seatrush</b>, name "
         "<b>aks-seatrush-dev</b>.", "Subject becomes system:serviceaccount:seatrush-dev:seatrush."),
        ("id-seatrush-prod: the same with namespace <b>seatrush-prod</b>, name <b>aks-seatrush-prod</b>.", ""),
    ])
    steps("11.3 Give the roles (repeat for dev and prod)", [
        ("Service Bus namespace &gt; <b>Access control (IAM)</b> &gt; <b>Add role assignment</b> &gt; <b>Azure Service Bus "
         "Data Sender</b> &gt; Managed identity &gt; id-seatrush-dev and id-seatrush-prod.", "The pods may send messages."),
        ("The same with <b>Azure Service Bus Data Receiver</b>.", "The pods may read messages."),
        ("Key vault &gt; <b>Secrets</b> &gt; <b>db-password</b> &gt; <b>Access control (IAM)</b> &gt; <b>Key Vault Secrets "
         "User</b> &gt; both identities.", "Least privilege: this one secret only."),
        ("Each identity &gt; <b>Overview</b>: copy the <b>Client ID</b> to your notes.",
         "Goes into the Helm values. It is not a secret."),
    ])
    why("Key Vault Secrets User is given on <b>one secret</b> (db-password), not the whole vault, so the app cannot read the "
        "Grafana or email passwords.")
    checks([("az identity federated-credential list -g $RG --identity-name id-seatrush-dev --query \"[].subject\" -o tsv",
             "system:serviceaccount:seatrush-dev:seatrush"),
            ("az role assignment list --assignee $(az identity show -g $RG -n id-seatrush-dev --query principalId -o tsv) "
             "--all --query \"[].roleDefinitionName\" -o tsv", "Data Sender, Data Receiver, Key Vault Secrets User")])
    say("Pods authenticate to Service Bus and Key Vault with workload identity federation, so there are no connection "
        "strings or client secrets anywhere.")
    done("both identities have a federated credential and three roles each.")


def phase12():
    phase(12, "GitHub repo and pipeline identity",
          "the SeatRush code in your GitHub repository, and an identity the pipeline uses to push images, with no secret.",
          "40 minutes. Free.",
          "the difference between an <b>app registration</b> (the definition of an application) and its <b>service "
          "principal</b> (the thing in your tenant that gets roles), and how GitHub's OIDC token replaces a client secret.")
    box("<b>Already in the repository</b> The delivery files: the Helm chart (charts/seatrush with values-dev.yaml and "
        "values-prod.yaml), the workflows (.github/workflows/ci.yml and release.yml), the Argo CD applications "
        "(deploy/argocd) and the monitoring settings (deploy/monitoring). Your names, client IDs and ingress IP are "
        "already in the values files.", "#FFF6DB", "#D9A520")
    steps("12.1 Make the repository ready", [
        ("The repository <b>seatrush</b> already exists. Pull the latest: <font face='Courier'>git pull</font>.", ""),
        ("GitHub &gt; repository &gt; <b>Settings</b> &gt; <b>General</b> &gt; Danger Zone &gt; <b>Change visibility</b> &gt; "
         "<b>Public</b>.", "Argo CD can then read it without a key, and the production approval step is available."),
    ])
    steps("12.2 Create the app registration", [
        ("Portal: <b>Entra ID</b> &gt; <b>App registrations</b> &gt; <b>New registration</b>: <b>app-seatrush-github</b>, "
         "single tenant, no redirect URI.", "Creates the app and, in your tenant, its service principal."),
        ("<b>Certificates &amp; secrets</b> &gt; <b>Federated credentials</b> &gt; <b>Add</b>. Scenario <b>GitHub "
         "Actions deploying Azure resources</b>. Organization &lt;you&gt;, repository seatrush, entity <b>Branch</b>, "
         "branch <b>main</b>, name <b>github-main</b>.", "Only workflows running on main can log in. No client secret exists."),
    ])
    steps("12.3 Give it one role", [
        ("Container registry &gt; <b>Access control (IAM)</b> &gt; <b>Add role assignment</b> &gt; <b>AcrPush</b> &gt; "
         "Members: <b>User, group, or service principal</b> &gt; app-seatrush-github.",
         "Push to this registry only. The pipeline has <b>no</b> access to the cluster: Argo CD deploys."),
        ("App registration &gt; <b>Overview</b>: copy <b>Application (client) ID</b>.", "Used in 12.4."),
    ])
    steps("12.4 GitHub settings", [
        ("Repository &gt; <b>Settings</b> &gt; <b>Secrets and variables</b> &gt; <b>Actions</b> &gt; <b>Variables</b>: "
         "AZURE_CLIENT_ID (the app's client ID), AZURE_TENANT_ID, AZURE_SUBSCRIPTION_ID, ACR_NAME.",
         "Variables, not secrets: none of these values lets anyone in by itself."),
        ("<b>Settings</b> &gt; <b>Environments</b>: create <b>dev</b>. Create <b>prod</b> with <b>Required "
         "reviewers</b> = you.", "The prod promotion job waits for your approval."),
        ("<b>Settings</b> &gt; <b>Actions</b> &gt; <b>General</b> &gt; Workflow permissions: <b>Read and write</b>.",
         "The release workflow commits the new image tag to the values files."),
    ])
    checks([("Open a pull request with any small change", "the ci workflow runs tests, Gitleaks, chart lint and the Trivy image scans, and passes"),
            ("App registration &gt; Certificates &amp; secrets &gt; Federated credentials",
             "repo:&lt;you&gt;/seatrush:ref:refs/heads/main")])
    say("GitHub Actions authenticates to Azure with OIDC federation, holds only AcrPush, and never has cluster credentials.")
    done("the code is on GitHub, the pull-request checks pass and the app registration has AcrPush.")


def phase13():
    phase(13, "Argo CD (GitOps)",
          "Argo CD running in the cluster, watching your repository for dev and prod.",
          "30 minutes. Free.",
          "<b>GitOps</b>: Git holds the desired state, and a controller inside the cluster keeps the cluster equal to it.")
    why("the pipeline only changes a file in Git (the image tag). Argo CD notices, renders the Helm chart with "
        "values-dev.yaml or values-prod.yaml, and applies it. If someone edits the cluster by hand, Argo CD puts it back "
        "(self-heal). Rolling back is a git revert.")
    code("""
helm repo add argo https://argoproj.github.io/argo-helm && helm repo update
helm install argocd argo/argo-cd -n argocd --create-namespace --version 7.7.0 \\
  --set configs.params."server\\.insecure"=true --wait
kubectl get pods -n argocd
# sign in: user admin, this password
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
kubectl -n argocd port-forward svc/argocd-server 8081:80     # then open http://localhost:8081
""")
    steps("13.1 Add the two applications", [
        ("<font face='Courier'>kubectl apply -f deploy/argocd/</font>",
         "Creates seatrush-dev and seatrush-prod. Each points at charts/seatrush with its own values file and namespace."),
        ("Open the Argo CD page.", "Both apps appear. They stay <b>Degraded</b> until Phase 16 pushes the first images."),
    ])
    warn("the Argo CD version above is an example. If helm says it is not found, run "
         "<font face='Courier'>helm search repo argo/argo-cd</font> and use the latest.")
    checks([("kubectl get applications -n argocd", "seatrush-dev and seatrush-prod listed"),
            ("Argo CD page", "both apps show your repository and Synced or OutOfSync")])
    say("Deployments are pull-based with Argo CD: Git is the source of truth, drift is corrected automatically, and the "
        "CI system never needs cluster credentials.")
    done("both applications are listed in Argo CD.")


def phase14():
    phase(14, "Prometheus and Grafana",
          "metrics for the cluster and for every SeatRush service, with dashboards.",
          "40 minutes. Free.",
          "how Prometheus finds what to scrape (<b>ServiceMonitor</b>), and how Grafana gets its admin password from Key "
          "Vault through its own identity.")
    steps("14.1 Identity for monitoring", [
        ("Create managed identity <b>id-seatrush-monitoring</b>. Federated credential: namespace <b>monitoring</b>, "
         "service account <b>kube-prometheus-stack-grafana</b>.", "Same pattern as Phase 11."),
        ("Give it <b>Key Vault Secrets User</b> on the secrets <b>grafana-admin-password</b> (and later "
         "<b>smtp-password</b>, also federated for <b>kube-prometheus-stack-alertmanager</b>).",
         "Grafana and Alertmanager read only their own secrets."),
        ("Replace <b>CLIENT_ID</b> with its client ID in <font face='Courier'>deploy/monitoring/values.yaml</font> and "
         "<font face='Courier'>secretproviderclass.yaml</font>, commit and push.", ""),
    ])
    code("""
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts && helm repo update
kubectl create namespace monitoring
kubectl apply -f deploy/monitoring/secretproviderclass.yaml      # tells the CSI driver which secrets to fetch
helm install kube-prometheus-stack prometheus-community/kube-prometheus-stack -n monitoring \\
  -f deploy/monitoring/values.yaml --wait --timeout 10m
kubectl get pods -n monitoring
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80   # http://localhost:3000, user admin
""")
    why("the Helm chart installs Prometheus, Grafana, Alertmanager, node-exporter and kube-state-metrics. The SeatRush "
        "chart contains a <b>ServiceMonitor</b> for each service, so Prometheus scrapes /metrics without any change to "
        "Prometheus itself. Grafana's password file is mounted from Key Vault by the CSI driver.")
    warn("Grafana needs at least 768Mi memory (set in values.yaml). With less it restarts in a loop.")
    checks([("kubectl get pods -n monitoring", "all Running"),
            ("Grafana &gt; Dashboards &gt; Kubernetes / Compute Resources / Cluster", "CPU and memory graphs"),
            ("Prometheus (port-forward 9090) &gt; Status &gt; Targets", "kube-state-metrics, node-exporter up")])
    done("Grafana opens with the password from Key Vault and the cluster dashboards show data.")


def phase15():
    phase(15, "Email alerts",
          "alerts that email you when something is wrong, from Prometheus and from Azure itself.",
          "30 minutes. Free.",
          "the difference between a dashboard (someone has to look) and an alert (it finds you), and how to send email "
          "without putting a password in Git.")
    steps("15.1 The Gmail app password", [
        ("Google account &gt; Security &gt; 2-Step Verification on &gt; <b>App passwords</b> &gt; create one named seatrush.",
         "A 16-letter password that works only for sending mail. Revocable at any time."),
        ("Key vault &gt; <b>Secrets</b> &gt; <b>Generate/Import</b>: name <b>smtp-password</b>, value = the app password.",
         "Typed in the portal, never in Git or chat."),
    ])
    h2("15.2 Prometheus alert rules (in the SeatRush chart)")
    table([["Alert", "Fires when"],
           ["SeatRushPodNotReady", "a SeatRush pod is not ready for 5 minutes"],
           ["SeatRushHighErrorRate", "more than 5% of API requests return 5xx for 5 minutes"],
           ["SeatRushPaymentFailures", "more than 20% of payments fail for 10 minutes"],
           ["SeatRushPaymentsStuck", "bookings_stuck_paying &gt; 0 for 5 minutes (workers not taking payments)"]], [.35, .65])
    steps("15.3 Alertmanager email", [
        ("Copy <font face='Courier'>deploy/monitoring/values-alerts.yaml.example</font> to <b>values-alerts.yaml</b> and replace "
         "YOU@gmail.com (3 places) and CLIENT_ID. Replace CLIENT_ID in alertmanager-secretproviderclass.yaml too.",
         "values-alerts.yaml is ignored by Git, so your address never reaches GitHub."),
        ("<font face='Courier'>kubectl apply -f deploy/monitoring/alertmanager-secretproviderclass.yaml</font>, then "
         "<font face='Courier'>helm upgrade kube-prometheus-stack prometheus-community/kube-prometheus-stack "
         "-n monitoring -f deploy/monitoring/values.yaml -f deploy/monitoring/values-alerts.yaml</font>.",
         "Alertmanager sends through smtp.gmail.com:587. Its password file comes from Key Vault."),
    ])
    steps("15.4 Azure Monitor alert for dead letters", [
        ("Portal: the Service Bus namespace &gt; <b>Alerts</b> &gt; <b>Create alert rule</b>. Signal <b>Count of "
         "dead-lettered messages</b>, split by entity, greater than 0. Action group <b>ag-seatrush</b> with your email.",
         "A dead-lettered message is a payment or ticket that failed 5 times. Someone must look at it."),
    ])
    checks([("kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 9093 and open it",
             "the Watchdog alert is listed (it always fires, which proves the pipeline works)"),
            ("Phase 18 drill", "[FIRING] and later [RESOLVED] emails arrive")])
    say("I alert on symptoms customers feel (errors, stuck payments) through Alertmanager, and on platform signals "
        "(dead letters) with Azure Monitor.")
    done("the app password is in Key Vault, Alertmanager is configured and the dead-letter alert exists.")


def phase16():
    phase(16, "First release: dev, then prod",
          "SeatRush running in dev and prod, delivered by the pipeline and Argo CD.",
          "40 minutes. Free.",
          "the whole delivery path: <b>build once, promote the same image</b>.")
    table([["Step", "What happens"],
           ["1. You run the workflow", "release.yml starts."],
           ["2. test and scan", "Unit tests, Gitleaks, Trivy image scan. A failure stops the release."],
           ["3. build", "Logs in to Azure with OIDC, builds the 5 images once, tags them with the commit SHA, pushes to ACR."],
           ["4. dev", "Writes the tag into values-dev.yaml and commits. Argo CD deploys seatrush-dev."],
           ["5. production", "Waits for your approval in GitHub, then writes the same tag into values-prod.yaml. "
                             "Argo CD deploys seatrush-prod."]], [.22, .78])
    steps("16.1 Release", [
        ("GitHub &gt; <b>Actions</b> &gt; <b>release</b> &gt; <b>Run workflow</b> (branch main).", "The release is started by you, on purpose."),
        ("Watch Actions. When it reaches <b>production</b>, click <b>Review deployments</b> &gt; <b>Approve</b>.",
         "This is the change-approval gate."),
        ("Watch Argo CD until both apps are <b>Synced</b> and <b>Healthy</b>.", ""),
    ])
    steps("16.2 Use it", [
        ("Open http://dev.&lt;IP&gt;.nip.io, pick a seat, pay, get a ticket code. Repeat on http://prod.&lt;IP&gt;.nip.io.",
         "The full path works: ingress, APIs, Service Bus, workers, PostgreSQL, Key Vault, workload identity."),
    ])
    checks([("kubectl get pods -n seatrush-dev; kubectl get pods -n seatrush-prod", "1 pod per service in dev, 2 in prod, all Running"),
            ("kubectl get deploy -n seatrush-prod -o jsonpath='{..image}'", "the same tag as dev"),
            ("Grafana &gt; Explore: sum(rate(http_requests_total[5m])) by (namespace)", "traffic in both namespaces")])
    warn("if a pod is stuck in CrashLoopBackOff, run <font face='Courier'>kubectl logs -n seatrush-dev deploy/booking-api"
         "</font> and send Claude the last lines. Common causes: wrong client ID in values, a missing role (Phase 11), "
         "or the Key Vault firewall.")
    say("The pipeline builds each image once and promotes the identical artifact to prod after approval; Argo CD performs "
        "the deployment from Git.")
    done("both sites issue a ticket code.")


def phase17():
    phase(17, "Autoscaling: HPA and KEDA",
          "SeatRush grows during a ticket rush and shrinks after: more pods, and a third node if needed.",
          "40 minutes. A third node may run for a few minutes.",
          "the three autoscalers and when to use each.")
    table([["Scaler", "Adds", "When", "SeatRush uses it for"],
           ["HPA", "pods", "CPU is high (above 70% of the request)", "booking-api, event-api"],
           ["KEDA", "pods", "the queue is long", "payment-worker"],
           ["Cluster autoscaler", "nodes", "new pods do not fit on the nodes", "the node pool, 2 to 3"]],
          [.2, .1, .35, .35])
    warn("KEDA works by creating its own HPA. Never add a second HPA to payment-worker: two scalers would fight.")
    steps("17.1 Identity for KEDA", [
        ("Create <b>id-seatrush-keda</b>. Federated credential: namespace <b>kube-system</b>, service account "
         "<b>keda-operator</b>.", "The KEDA operator itself reads the queue length."),
        ("Give it <b>Azure Service Bus Data Owner</b> on the namespace.", "Reading the message count needs the Manage "
         "right, which only Data Owner has."),
        ("<font face='Courier'>kubectl rollout restart deploy keda-operator -n kube-system</font>",
         "The operator picks up the new identity."),
        ("In values-dev.yaml and values-prod.yaml set <b>keda.enabled: true</b> and <b>keda.identityClientId</b> to its client "
         "ID, commit and push.", "Argo CD adds the TriggerAuthentication and the ScaledObject."),
    ])
    steps("17.2 Run the rush", [
        ("In one terminal: <font face='Courier'>kubectl get hpa,scaledobject,pods -n seatrush-dev -w</font>", ""),
        ("In another: <font face='Courier'>kubectl get nodes -w</font>", ""),
        ("In a third, from the seatrush folder: <font face='Courier'>python loadtest/rush.py --url "
         "http://dev.&lt;IP&gt;.nip.io --buyers 3000 --threads 60</font>", "Thousands of buyers at once."),
        ("Watch Grafana: requests, payments, pod count.", "Pods rise within a minute, the queue drains, and about 5 minutes "
         "after the rush everything scales back down."),
    ])
    checks([("kubectl get hpa -n seatrush-dev", "booking-api and event-api targets show CPU %, replicas above 1 during the rush"),
            ("kubectl get scaledobject -n seatrush-dev", "READY True, ACTIVE True during the rush"),
            ("kubectl get nodes", "possibly 3 during the rush, back to 2 later (scale-down can take 10+ minutes)")])
    say("HPA scales the APIs on CPU, KEDA scales payment workers on Service Bus queue length, and the cluster autoscaler "
        "adds nodes when pods are unschedulable. I proved it with a 3,000-buyer load test.")
    done("you saw pods go up and come back down during and after the rush.")


def phase18():
    phase(18, "Prove access and survive failures",
          "evidence that the rules and the design really work.", "45 minutes. Free.",
          "<b>show, do not claim</b>. Each drill is a short story for an interview.")
    table([["Drill", "Do", "Expect"],
           ["Developer in dev", "Sign in as seatrush.dev (az login in a private session), get credentials, "
            "kubectl delete pod -n seatrush-dev &lt;pod&gt;", "allowed; Kubernetes starts a new pod"],
           ["Developer in prod", "kubectl delete pod -n seatrush-prod &lt;pod&gt; as seatrush.dev", "Forbidden"],
           ["Worker down", "kubectl scale deploy payment-worker -n seatrush-dev --replicas=0 (Argo CD will undo this; "
            "pause auto-sync first), book and pay 5 seats", "bookings wait as paying; queue length grows; after 5 minutes "
            "SeatRushPaymentsStuck emails you"],
           ["Worker back", "resume auto-sync", "the queue drains, tickets are issued, a [RESOLVED] email arrives"],
           ["Broken message", "Portal: Service Bus &gt; payments-dev &gt; Service Bus Explorer &gt; Send messages, body: hello "
            "(not valid JSON)",
            "after 5 tries it lands in the dead-letter queue; the Azure Monitor alert emails you"],
           ["Drift", "kubectl delete deploy event-api -n seatrush-prod", "Argo CD recreates it within a minute"],
           ["Double booking", "python loadtest/rush.py --url http://dev.&lt;IP&gt;.nip.io --one-seat", "exactly 1 winner"]],
          [.18, .5, .32])
    p("For the broken-message drill, first give yourself <b>Azure Service Bus Data Owner</b> on the namespace (IAM).")
    p("Sign back in as yourself afterwards: <font face='Courier'>az login</font>.")
    say("I tested the controls: developers were refused in prod, a worker outage only delayed payments, a poison message "
        "was dead-lettered and alerted, and Argo CD reverted manual drift.")
    done("every drill behaved as expected. Note anything that did not.")


def phase19():
    phase(19, "Day-2 work and troubleshooting",
          "practice the work you do every week after go-live.", "1 hour. Free.",
          "rollback, secret rotation, finding problems, and saving money.")
    h2("19.1 Roll back a bad release")
    p("In GitHub, revert the commit that changed values-prod.yaml. Argo CD deploys the previous image. No pipeline run, "
      "no kubectl.")
    h2("19.2 Rotate the database password")
    steps("In the portal, then restart the pods", [
        ("PostgreSQL server &gt; <b>Overview</b> &gt; <b>Reset password</b>.", "The database accepts the new password."),
        ("Key vault &gt; Secrets &gt; db-password &gt; <b>New version</b>.", "The vault holds it."),
        ("<font face='Courier'>kubectl rollout restart deploy -n seatrush-dev</font> and the same for seatrush-prod.",
         "Pods read the new version when they start."),
    ])
    p("The CSI driver mounts the newest version on pod start. In a real system you would use two users to rotate with no "
      "downtime.")
    h2("19.3 Find problems")
    table([["Question", "Where"],
           ["Why is a pod failing?", "kubectl describe pod / kubectl logs --previous / kubectl get events -n &lt;ns&gt;"],
           ["What did a pod log yesterday?", "Log Analytics: ContainerLogV2 | where PodNamespace == 'seatrush-prod' "
                                             "| where LogMessage has 'error'"],
           ["Is it slow?", "Grafana: histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le, path))"],
           ["Is the queue backed up?", "Portal: Service Bus &gt; Queues &gt; active and dead-letter counts"],
           ["Who changed what?", "Git history (desired state) and the Activity log (Azure changes)"]], [.3, .7])
    h2("19.4 Save money")
    p("AKS &gt; Overview &gt; <b>Stop</b> and PostgreSQL &gt; Overview &gt; <b>Stop</b>. <b>Start</b> both when you return.")
    done("rollback and rotation both end with the site working.")


def phase20():
    phase(20, "Clean up",
          "remove everything and stop every cost.", "20 minutes. Stops all cost.",
          "to know exactly what you created, so you can remove it completely.")
    steps("Delete in the portal", [
        ("Resource groups &gt; <b>rg-seatrush-landingzone</b> &gt; <b>Delete resource group</b>. Then "
         "<b>rg-seatrush-shared</b> and <b>rg-seatrush-sandbox</b>.", "Landing zone first: it uses the shared network. "
         "AKS removes its MC_ group itself."),
        ("Policy &gt; Assignments: delete the two Allowed locations assignments.", ""),
        ("Key vaults &gt; <b>Manage deleted vaults</b> &gt; purge kv-seatrush.", "Frees the name."),
        ("Entra ID &gt; App registrations &gt; delete app-seatrush-github.", ""),
        ("Entra ID &gt; Groups and Users &gt; delete the three groups and seatrush.dev.", ""),
    ])
    p("Also: revoke the Gmail app password, delete the budget if you no longer want it, and keep the GitHub repository "
      "(it is your portfolio).")
    checks([("Portal &gt; Resource groups", "no rg-seatrush-... groups and no MC_ group"),
            ("Cost Management, next day", "no new SeatRush costs")])
    done("nothing SeatRush is left in Azure.")


def phase21():
    phase(21, "Rebuild everything with Terraform",
          "the same platform created from code, so it is repeatable and reviewable.",
          "Several sessions. The same cost as the portal build while it runs.",
          "how every portal click from Phases 3-17 maps to a Terraform resource, and how teams review infrastructure "
          "changes with a plan.")
    table([["Stage", "Creates", "Portal phases it replaces"],
           ["bootstrap", "a storage account for remote state", "new"],
           ["identity", "groups, test user, app registration, federated credential", "2, 12"],
           ["infra", "network, logs, registry, PostgreSQL, Service Bus, Key Vault, identities, roles, AKS", "3-11, 17"],
           ["platform", "Argo CD, kube-prometheus-stack, the Argo CD applications (helm provider)", "13-15"]],
          [.18, .5, .32])
    p("A pull-request workflow runs <b>terraform plan</b> with a read-only identity and posts the result; applying is done "
      "after review. Claude writes this phase in detail when you reach it, using what you learned in Phases 1-20.")
    say("I built the platform by hand first to understand it, then codified it in Terraform with remote state and "
        "plan-on-pull-request.")
    done("terraform plan shows no changes after apply, and the site works.")
