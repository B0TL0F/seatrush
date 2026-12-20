"""Phases 1-9: the Azure foundation and the cluster."""
from lib import box, checks, code, cost, done, h2, p, phase, say, steps, table, warn, why


def phase1():
    phase(1, "Prepare your PC and subscription",
          "your tools work, you have the rights you need, and South India can give you the sizes this project uses.",
          "45 minutes. Free.",
          "the difference between your <b>tenant</b> (Entra ID: people, groups, apps) and your <b>subscription</b> "
          "(the bill and the resources). They have separate permissions: Owner on the subscription does not let you "
          "create groups, and Global Administrator does not let you create resources.")
    steps("1.1 Install the tools", [
        ("Open PowerShell and run one line per tool:<br/><font face='Courier'>winget install -e --id Microsoft.AzureCLI<br/>"
         "winget install -e --id Git.Git<br/>winget install -e --id Helm.Helm<br/>winget install -e --id Docker.DockerDesktop<br/>"
         "winget install -e --id Python.Python.3.12</font>", "Azure CLI, Git (with Git Bash), Helm, Docker, Python. "
         "Skip any you already have."),
        ("Close and reopen the terminal. In <b>Git Bash</b>: <font face='Courier'>az aks install-cli</font>",
         "Installs kubectl and kubelogin. kubelogin turns your Entra sign-in into a Kubernetes token."),
        ("If az aks install-cli says the folder is not on PATH, add the folder it prints to your user PATH and reopen Git Bash.",
         "Windows only finds programs in PATH folders."),
    ])
    code("""
az version --query '"azure-cli"' -o tsv
kubectl version --client
kubelogin --version
helm version --short
git --version
docker version --format '{{.Server.Version}}'     # Docker Desktop must be running
""")
    steps("1.2 Sign in and pick the subscription", [
        ("<font face='Courier'>az login</font>, choose your account in the browser.", "The CLI now acts as you."),
        ("<font face='Courier'>az account show --query \"{sub:id, tenant:tenantId, name:name}\" -o table</font>",
         "Write the subscription ID and tenant ID on your notes sheet."),
        ("If you have more than one: <font face='Courier'>az account set --subscription &lt;id&gt;</font>",
         "Every later command uses this subscription."),
    ])
    steps("1.3 Check your two kinds of rights", [
        ("Portal: <b>Subscriptions</b> &gt; your subscription &gt; <b>Access control (IAM)</b> &gt; <b>View my access</b>. "
         "You need <b>Owner</b>.", "Owner can create resources and give roles to identities (needed in Phases 9-17)."),
        ("Portal: <b>Microsoft Entra ID</b> &gt; <b>Overview</b>: note the <b>Primary domain</b> (ends in onmicrosoft.com).",
         "Your test user's name ends with this domain."),
        ("Entra ID &gt; <b>Roles and administrators</b> &gt; check you hold <b>Global Administrator</b> "
         "(or User Administrator + Application Administrator).", "Needed to create groups, a user and an app registration."),
    ])
    steps("1.4 Register the resource providers", [
        ("Portal: <b>Subscriptions</b> &gt; your subscription &gt; <b>Settings</b> &gt; <b>Resource providers</b>.",
         "A provider is the Azure service that handles one kind of resource. New subscriptions do not have all of them on."),
        ("Search each one, select it, click <b>Register</b>: Microsoft.ContainerService, .ContainerRegistry, "
         ".DBforPostgreSQL, .ServiceBus, .KeyVault, .OperationalInsights, .OperationsManagement, .Insights, .Network, "
         ".ManagedIdentity.", "After a few minutes each shows <b>Registered</b>."),
    ])
    steps("1.5 Check South India has room", [
        ("Portal: search <b>Quotas</b> &gt; <b>Compute</b>. Filter region South India and search DALv6 (the family that D2als_v6 belongs to).",
         "You need a limit of at least 6 vCPUs (3 nodes x 2). If it is lower, request an increase on this page."),
        ("The database size (B1ms) and node size (D2als_v6) are confirmed in the create screens of Phases 6 and 9.",
         "If a size is greyed out there, tell Claude."),
    ])
    steps("1.6 Choose your suffix and save your settings", [
        ("Pick a short suffix: lower-case letters and digits, for example your initials and two digits (sm26).",
         "Registry, Key Vault, database and Service Bus names must be unique in all of Azure."),
        ("<font face='Courier'>curl -s https://api.ipify.org</font> and note your public IP.", "Key Vault will only accept "
         "your IP and the cluster. If your IP changes later, you update the vault firewall."),
        ("Create the settings file below, then add <font face='Courier'>source ~/seatrush.env</font> to the end of "
         "<font face='Courier'>~/.bashrc</font>.", "Every phase uses these variables, so you never retype names. "
         "No passwords go in this file."),
    ])
    code("""
cat > ~/seatrush.env <<'EOF'
export SFX=sm26                      # <- your suffix
export LOC=southindia
export RG_SHARED=rg-seatrush-shared         # VNet, registry, logs
export RG=rg-seatrush-landingzone           # the workload
export RG_SANDBOX=rg-seatrush-sandbox
export VNET=vnet-seatrush
export LOG=log-seatrush-$SFX
export ACR=acrseatrush$SFX
export PG=psql-seatrush-$SFX
export SB=sb-seatrush-$SFX
export KV=kv-seatrush-$SFX
export AKS=aks-seatrush
export MSYS_NO_PATHCONV=1            # stops Git Bash rewriting /subscriptions/... paths
EOF
source ~/seatrush.env && echo $ACR
""")
    steps("1.7 Set a budget alert", [
        ("Portal: <b>Cost Management</b> &gt; <b>Budgets</b> &gt; <b>Add</b>. Scope: your subscription. Name "
         "<b>budget-seatrush</b>, monthly, amount you are happy with (for example 3,000 rupees).",
         "A budget does not stop spending; it emails you."),
        ("Alert conditions: Actual 50%, Actual 90%, Forecasted 100%. Recipient: your email.",
         "You hear about costs before the bill, not after."),
    ])
    checks([("All six version commands in 1.1", "a version number each, no errors"),
            ("az provider list (1.4)", "Registered for each provider"),
            ("Quota and size checks (1.5)", "limit at least 6, no restrictions, B1ms listed"),
            ("echo $ACR", "acrseatrush followed by your suffix")])
    say("I separate tenant rights from subscription rights: groups and app registrations are Entra ID objects, "
        "resources and role assignments are Azure RBAC.")
    done("all checks pass and your notes sheet has the subscription ID, tenant ID, domain, suffix and IP.")


def phase2():
    phase(2, "Entra ID: groups and a test user",
          "three groups that will receive Kubernetes permissions, and a test user to prove the rules later.",
          "20 minutes. Free.",
          "why permissions go to <b>groups</b>, not people. When someone joins or leaves a team you change one membership, "
          "and every role follows automatically.")
    steps("2.1 Create the groups", [
        ("Portal: <b>Microsoft Entra ID</b> &gt; <b>Groups</b> &gt; <b>New group</b>. Type <b>Security</b>, name "
         "<b>grp-seatrush-admins</b>, description \"Full control of the SeatRush cluster\". "
         "\"Microsoft Entra roles can be assigned\": <b>No</b>.",
         "Security groups can receive Azure roles. Role-assignable groups are only for Entra admin roles, which we do not need."),
        ("Repeat for <b>grp-seatrush-developers</b> (\"Change dev, read prod\") and "
         "<b>grp-seatrush-readers</b> (\"Read only\").", "Three levels of access."),
    ])
    steps("2.2 Create the test user", [
        ("Entra ID &gt; <b>Users</b> &gt; <b>New user</b> &gt; <b>Create new user</b>. User principal name "
         "<b>seatrush.dev</b>, display name <b>SeatRush Dev</b>. Keep \"Auto-generate password\".",
         "A pretend developer. You sign in as this user in Phase 18 to prove prod is read-only."),
        ("Copy the password into a local text file, <b>not</b> into chat or Git.", "You change it on first sign-in."),
    ])
    steps("2.3 Add members", [
        ("Open grp-seatrush-admins &gt; <b>Members</b> &gt; <b>Add members</b> &gt; add <b>yourself</b>.",
         "You will be cluster admin through this group."),
        ("Open grp-seatrush-developers &gt; add <b>seatrush.dev</b>.", "The test user is a developer."),
    ])
    steps("2.4 Save the object IDs", [
        ("Entra ID &gt; <b>Groups</b> &gt; open each group &gt; <b>Overview</b> &gt; copy <b>Object Id</b>.",
         "Azure roles point at an object ID, not a name."),
        ("Add the three IDs to <font face='Courier'>~/seatrush.env</font> as GRP_ADMINS, GRP_DEVS and GRP_READERS.",
         "Used once in Phase 10, where the portal cannot do the job."),
    ])
    steps("2.5 First sign-in for the test user (optional now)", [
        ("Open a private browser window, go to portal.azure.com and sign in as seatrush.dev@&lt;domain&gt;. "
         "Set a new password.", "Saves a step in Phase 18. The user sees nothing yet: it has no roles."),
    ])
    checks([("az ad group member list -g grp-seatrush-admins --query \"[].displayName\" -o tsv", "your name"),
            ("az ad group member list -g grp-seatrush-developers --query \"[].displayName\" -o tsv", "SeatRush Dev"),
            ("echo $GRP_ADMINS $GRP_DEVS $GRP_READERS", "three different IDs")])
    say("Access is group-based: I grant roles to Entra groups, so onboarding and offboarding is a membership change.")
    done("three groups exist with the right members and their IDs are saved.")


def phase3():
    phase(3, "Resource groups, policy and network",
          "a small landing-zone layout inside your one subscription, a policy that keeps everything in South India, and "
          "a private network with one subnet for the cluster and one for the database.",
          "35 minutes. Free.",
          "how to separate shared platform resources from the workload with resource groups, what Azure Policy does, "
          "how to plan address ranges (CIDR), what a <b>delegated</b> subnet is, and what a <b>service endpoint</b> does.")
    h2("3.1 The layout")
    table([["Resource group", "Role", "What goes in it"],
           ["rg-seatrush-shared", "Shared platform (connectivity + shared services)",
            "VNet and subnets, container registry, Log Analytics"],
           ["rg-seatrush-landingzone", "Landing zone: where the workload lands",
            "AKS, PostgreSQL, Service Bus, Key Vault, managed identities"],
           ["rg-seatrush-sandbox", "Sandbox: try things, delete freely", "nothing permanent"],
           ["MC_rg-seatrush-landingzone_...", "Made by AKS in Phase 9", "node VMs, disks, load balancer"]],
          [.3, .32, .38])
    why("with one subscription, resource groups are the boundary you have. Each group can get its own permissions, its "
        "own cost view, and its own lifetime: you can delete the landing zone and rebuild it without losing the registry, "
        "logs or network. In a company, the shared part is usually a separate platform subscription and each workload gets "
        "its own landing-zone subscription; the idea is the same.")
    steps("3.2 Create the three resource groups", [
        ("Portal: <b>Resource groups</b> &gt; <b>Create</b>. Name <b>rg-seatrush-shared</b>, region <b>South India</b>. "
         "<b>Tags</b> tab: <b>app=seatrush</b>, <b>layer=shared</b>.",
         "A resource group is a folder. Tags let you filter costs and resources."),
        ("Again: <b>rg-seatrush-landingzone</b>, tags app=seatrush, layer=landingzone.", ""),
        ("Again: <b>rg-seatrush-sandbox</b>, tags app=seatrush, layer=sandbox.", ""),
    ])
    steps("3.3 Allow only South India (Azure Policy, optional)", [
        ("Portal: <b>Policy</b> &gt; <b>Assignments</b> &gt; <b>Assign policy</b>. Scope: your subscription. "
         "Policy definition: search <b>Allowed locations</b> (built-in).",
         "A policy is a rule Azure checks on every create and change."),
        ("<b>Parameters</b> tab: untick \"Only show parameters that need input\", Allowed locations: <b>South India</b>. "
         "Assignment name <b>allowed-locations-southindia</b>. <b>Review + create</b>.",
         "Anything created in another region is refused. Global things (such as private DNS zones) are not affected."),
        ("Repeat with the built-in <b>Allowed locations for resource groups</b>, also South India.",
         "Resource groups are covered by their own rule."),
    ])
    warn("a new policy can take up to 30 minutes to start working. It does not slow you down: just carry on.")
    h2("3.4 Plan the addresses first")
    table([["Range", "Used for", "Size"],
           ["10.30.0.0/16", "vnet-seatrush (the whole network)", "65,536 addresses"],
           ["10.30.0.0/22", "snet-aks: the nodes", "1,024 (nodes only, thanks to CNI Overlay)"],
           ["10.30.4.0/28", "snet-pg: the database", "16 (Azure keeps 5)"],
           ["10.244.0.0/16", "Pod addresses (overlay, not in the VNet)", "Set in Phase 9"],
           ["10.0.0.0/16", "Kubernetes service addresses (not in the VNet)", "Set in Phase 9"]],
          [.22, .5, .28])
    why("/16, /22 and /28 say how many leading bits are fixed. Fewer fixed bits = a bigger range. The pod and service "
        "ranges live only inside the cluster, but they still must not overlap the VNet, or traffic gets confused.")
    steps("3.5 Virtual network and subnets", [
        ("Portal: <b>Virtual networks</b> &gt; <b>Create</b>. Resource group <b>rg-seatrush-shared</b>, name <b>vnet-seatrush</b>, "
         "South India.", ""),
        ("<b>Security</b> tab: leave Bastion, Firewall and DDoS <b>off</b>.", "Each costs money and is not needed here."),
        ("<b>IP addresses</b> tab: address space <b>10.30.0.0/16</b>. Delete the default subnet. Add subnet "
         "<b>snet-aks</b>, 10.30.0.0/22. Under <b>Service endpoints</b> choose <b>Microsoft.KeyVault</b>.",
         "The service endpoint lets the Key Vault firewall (Phase 8) recognise traffic from this subnet."),
        ("Add subnet <b>snet-pg</b>, 10.30.4.0/28. <b>Subnet delegation</b>: "
         "<b>Microsoft.DBforPostgreSQL/flexibleServers</b>.",
         "Delegation hands the subnet to PostgreSQL. Nothing else can be placed in it."),
        ("<b>Review + create</b> &gt; <b>Create</b>.", ""),
    ])
    checks([("az group list --query \"[?tags.app=='seatrush'].{name:name, layer:tags.layer}\" -o table",
             "the three groups with their layer tag"),
            ("az policy assignment list --query \"[].displayName\" -o tsv", "both Allowed locations assignments"),
            ("az network vnet subnet list -g $RG_SHARED --vnet-name $VNET --query \"[].{name:name, range:addressPrefixes[0], "
             "delegation:delegations[0].serviceName, endpoint:serviceEndpoints[0].service}\" -o table",
             "snet-aks 10.30.0.0/22 with Microsoft.KeyVault; snet-pg 10.30.4.0/28 delegated to PostgreSQL")])
    say("With one subscription I followed landing-zone principles: shared network, registry and logging in one resource "
        "group, the workload in a landing-zone group, a sandbox for experiments, and Azure Policy to restrict regions.")
    say("I plan VNet, pod and service CIDRs up front so they never overlap, and use CNI Overlay so pods do not use VNet addresses.")
    done("the three groups and the two policies exist, and both subnets show the right range, delegation and endpoint.")


def phase4():
    phase(4, "Log Analytics workspace",
          "a place where container logs are kept and searched.", "15 minutes. A few rupees a month.",
          "why logs must leave the pod (a deleted pod takes its logs with it) and how to ask questions with KQL.")
    steps("4.1 Create the workspace", [
        ("Portal: <b>Log Analytics workspaces</b> &gt; <b>Create</b>. <b>rg-seatrush-shared</b>, name <b>log-seatrush-&lt;sfx&gt;</b>, "
         "South India.", "Container insights (Phase 9) sends pod logs here."),
        ("After it is created: <b>Usage and estimated costs</b> &gt; <b>Daily cap</b> &gt; On, <b>1 GB</b>. "
         "<b>Data retention</b>: 30 days.", "A noisy pod cannot run up your bill."),
    ])
    warn("\"A workspace with this name was deleted in the last 14 days\" means the name is held in soft-delete. "
         "Pick another suffix, or release the name: "
         "<font face='Courier'>az monitor log-analytics workspace delete -g $RG_SHARED -n $LOG --force true --yes</font> "
         "(only for your own old workspace).")
    checks([("az monitor log-analytics workspace show -g $RG_SHARED -n $LOG --query \"{name:name, days:retentionInDays, "
             "cap:workspaceCapping.dailyQuotaGb}\" -o table", "30 days, cap 1"),
            ("Portal: the workspace &gt; <b>Logs</b> &gt; run <font face='Courier'>print now()</font>",
             "one row with the current time")])
    done("the workspace exists with a 1 GB cap and the query runs.")


def phase5():
    phase(5, "Container registry",
          "a private place for SeatRush's container images.", "15 minutes. About 15 rupees a month.",
          "why the registry has no password: the cluster pulls with its own identity (AcrPull) and the pipeline "
          "pushes with its own (AcrPush).")
    steps("5.1 Create the registry", [
        ("Portal: <b>Container registries</b> &gt; <b>Create</b>. <b>rg-seatrush-shared</b>, name <b>acrseatrush&lt;sfx&gt;</b>, "
         "South India, pricing plan <b>Basic</b>.", "Basic is enough for a lab."),
        ("After creation: <b>Settings</b> &gt; <b>Access keys</b>: <b>Admin user</b> must be <b>off</b>.",
         "The admin user is one shared password for the whole registry. We use roles instead."),
    ])
    steps("5.2 Look around", [
        ("The registry &gt; <b>Overview</b>: copy the <b>Login server</b>. Open <b>Services</b> &gt; <b>Repositories</b>.",
         "It is empty. The pipeline fills it in Phase 16."),
    ])
    checks([("az acr show -n $ACR --query \"{server:loginServer, sku:sku.name, admin:adminUserEnabled}\" -o table",
             "acrseatrush&lt;sfx&gt;.azurecr.io, Basic, False")])
    done("the registry exists and the admin user is off.")


def phase6():
    phase(6, "PostgreSQL, private access only",
          "the database server with two databases, reachable only from inside the network.",
          "30 minutes (mostly waiting). About 1,100-1,400 rupees a month while running.",
          "how <b>private access</b> works: the server gets an address inside snet-pg and a <b>private DNS zone</b> "
          "makes its name resolve to that address inside the VNet only.")
    steps("6.1 Create the server", [
        ("Portal: <b>Azure Database for PostgreSQL flexible servers</b> &gt; <b>Create</b>. <b>rg-seatrush-landingzone</b>, name "
         "<b>psql-seatrush-&lt;sfx&gt;</b>, South India, version <b>16</b>, workload type <b>Development</b>.", ""),
        ("<b>Configure server</b>: Burstable, <b>Standard_B1ms</b>, 32 GiB storage, storage autogrow off, "
         "High availability <b>off</b>, backup 7 days.", "The smallest useful size. HA would double the cost."),
        ("Authentication: <b>PostgreSQL authentication only</b>. Admin <b>seatrushadmin</b>, a long password you "
         "generate. Keep it in a local file for now; Phase 8 moves it to Key Vault.",
         "The only password in the whole system."),
        ("<b>Networking</b>: <b>Private access (VNet Integration)</b>. VNet vnet-seatrush (it is in rg-seatrush-shared), subnet <b>snet-pg</b>. "
         "Private DNS zone: create new (the default name).",
         "No public address exists at all. Nothing on the internet can even try to connect."),
        ("<b>Review + create</b>. It takes 5-15 minutes.", ""),
    ])
    warn("if it says the size is not available in South India, try Standard_B2s, then Standard_D2ds_v4, and tell Claude "
         "which one worked.")
    steps("6.2 Create the two databases", [
        ("The server &gt; <b>Settings</b> &gt; <b>Databases</b> &gt; <b>Add</b>: <b>seatrush_dev</b>, then "
         "<b>seatrush_prod</b>.", "One database per environment. The app creates its own tables on first start."),
    ])
    checks([("az postgres flexible-server show -g $RG -n $PG --query \"{state:state, public:network.publicNetworkAccess, "
             "sku:sku.name}\" -o table", "Ready, Disabled, Standard_B1ms"),
            ("az postgres flexible-server db list -g $RG -s $PG --query \"[].name\" -o tsv", "seatrush_dev, seatrush_prod"),
            ("az postgres flexible-server show -g $RG -n $PG --query network.delegatedSubnetResourceId -o tsv",
             "ends in /subnets/snet-pg. Connecting from your PC fails, which proves it is private")])
    cost("when you take a break, open the server &gt; <b>Overview</b> &gt; <b>Stop</b> (and <b>Start</b> later). "
         "Azure restarts a stopped server by itself after 7 days.")
    done("the server is Ready with public access Disabled and both databases exist.")


def phase7():
    phase(7, "Service Bus: the queues",
          "the queues that carry payments and tickets between the services, for dev and prod separately.",
          "20 minutes. About 850 rupees a month.",
          "what a queue gives you (buffering, retries, dead-lettering) and how to switch off key-based access so only "
          "Entra identities can use it.")
    steps("7.1 Create the namespace", [
        ("Portal: <b>Service Bus</b> &gt; <b>Create</b>. <b>rg-seatrush-landingzone</b>, namespace <b>sb-seatrush-&lt;sfx&gt;</b>, "
         "South India, pricing tier <b>Standard</b>.", "Basic has no topics and fewer features; Standard is the usual "
         "choice. Premium (VNet isolation) costs far more."),
        ("After creation: the namespace <b>Overview</b> page &gt; <b>Local Authentication: Enabled</b> &gt; choose <b>Disabled</b> &gt; Save. If you cannot find it: <font face='Courier'>az servicebus namespace update -g $RG -n $SB --disable-local-auth true</font>.",
         "Turns off shared access keys (SAS). Now nobody can use a connection string; every caller needs an Entra "
         "identity and a role."),
    ])
    steps("7.2 Create four queues", [
        ("<b>Entities</b> &gt; <b>Queues</b> &gt; <b>+ Queue</b>: name <b>payments-dev</b>, Max delivery count "
         "<b>5</b>, Lock duration <b>30 seconds</b>, leave the rest.", "After 5 failed tries the message moves to the "
         "queue's dead-letter sub-queue instead of blocking the others."),
        ("Repeat for <b>tickets-dev</b>, <b>payments-prod</b>, <b>tickets-prod</b>.",
         "Dev and prod share the namespace but never a queue. The app adds -dev or -prod to the name (QUEUE_SUFFIX)."),
    ])
    checks([("az servicebus queue list -g $RG --namespace-name $SB --query \"[].{name:name, tries:maxDeliveryCount}\" -o table",
             "four queues, 5 tries each"),
            ("az servicebus namespace show -g $RG -n $SB --query disableLocalAuth", "true")])
    say("Bookings are decoupled from payment processing with Service Bus; failed messages retry and dead-letter, and "
        "SAS keys are disabled so access is Entra-only.")
    done("four queues exist and local authentication is disabled.")


def phase8():
    phase(8, "Key Vault and the secrets",
          "a vault that holds the database password and the other secrets, reachable only from your IP and the cluster subnet.",
          "20 minutes. A few rupees.",
          "the RBAC permission model (who may read secrets is an Azure role) and the vault firewall.")
    steps("8.1 Create the vault", [
        ("Portal: <b>Key vaults</b> &gt; <b>Create</b>. <b>rg-seatrush-landingzone</b>, name <b>kv-seatrush-&lt;sfx&gt;</b>, South India, "
         "Standard. Soft-delete <b>7 days</b>. Purge protection: <b>Disable</b>.",
         "With purge protection on, a deleted vault's name stays blocked for the whole retention period (you met this with "
         "ShopNotes). For a lab, off is fine; in production you would turn it on."),
        ("<b>Access configuration</b>: <b>Azure role-based access control</b>.", "Who can read which secret is an Azure role."),
        ("<b>Networking</b>: <b>Selected networks</b>. Add existing virtual network vnet-seatrush / <b>snet-aks</b>. "
         "Firewall: add your public IP. Tick \"Allow trusted Microsoft services\".",
         "The cluster reaches the vault through the service endpoint from Phase 3. Everything else is refused."),
    ])
    steps("8.2 Give yourself permission to write secrets", [
        ("The vault &gt; <b>Access control (IAM)</b> &gt; <b>Add role assignment</b> &gt; "
         "<b>Key Vault Secrets Officer</b> &gt; your user.", "Owner manages the vault but cannot read or write secrets "
         "inside it. Data access is a separate role. Wait a minute for it to apply."),
    ])
    steps("8.3 Add the secrets", [
        ("The vault &gt; <b>Objects</b> &gt; <b>Secrets</b> &gt; <b>Generate/Import</b>. Name <b>db-password</b>, value = the "
         "database admin password &gt; <b>Create</b>.", "The value is hidden as you type. It goes straight into the vault."),
        ("Again: name <b>grafana-admin-password</b>, value = a new long password.", "Grafana reads it in Phase 14."),
    ])
    p("The Gmail app password (<b>smtp-password</b>) is added in Phase 15. You can now delete the local file that held the "
      "database password.")
    checks([("az keyvault secret list --vault-name $KV --query \"[].name\" -o tsv", "db-password, grafana-admin-password"),
            ("az keyvault show -n $KV --query \"{rbac:properties.enableRbacAuthorization, "
             "default:properties.networkAcls.defaultAction}\" -o table", "True, Deny")])
    say("The only password lives in Key Vault, behind a firewall that allows only the AKS subnet, and pods read it "
        "through the CSI driver with workload identity.")
    done("both secrets exist and the vault denies other networks.")


def phase9():
    phase(9, "AKS cluster",
          "the Kubernetes cluster, with Entra sign-in, Azure RBAC, workload identity, the Key Vault driver, KEDA, the "
          "NGINX ingress and the cluster autoscaler.",
          "45 minutes. The biggest cost: roughly 15-20 rupees an hour while running.",
          "what each cluster setting does, by choosing it yourself in the create wizard. The cluster goes in rg-seatrush-landingzone; its nodes join snet-aks in rg-seatrush-shared. Phase 21 writes the same settings "
          "in Terraform.")
    steps("9.1 The cluster identity", [
        ("<b>Managed Identities</b> &gt; <b>Create</b>: <b>rg-seatrush-landingzone</b>, South India, name <b>id-aks-seatrush</b>.",
         "The identity AKS uses to manage Azure resources for you."),
        ("<b>Virtual networks</b> &gt; vnet-seatrush (in rg-seatrush-shared) &gt; <b>Access control (IAM)</b> &gt; <b>Add role "
         "assignment</b> &gt; <b>Network Contributor</b> &gt; Managed identity &gt; id-aks-seatrush.",
         "AKS needs it to place nodes and load balancers in your subnet."),
    ])
    warn("Azure changes the create wizard often, so a setting may sit on a different tab, or not be offered at all. "
         "Create the cluster anyway; step 9.4 switches on what is missing.")
    p("Portal: <b>Kubernetes services</b> &gt; <b>Create</b> &gt; <b>Kubernetes cluster</b> (choose AKS Standard, not Automatic).")
    table([["Tab", "Set", "What it does"],
           ["Basics", "<b>rg-seatrush-landingzone</b>, name aks-seatrush, South India, preset Dev/Test, pricing tier Free",
            "Free tier has no uptime SLA; fine for a lab."],
           ["Basics / Security", "Authentication: <b>Microsoft Entra ID authentication with Azure RBAC</b>",
            "Sign in with Entra ID; Kubernetes permissions are Azure roles."],
           ["Basics / Security", "<b>Untick</b> Kubernetes local accounts", "Removes the shared admin certificate."],
           ["Node pools", "Size D2als_v6, scale method <b>Autoscale</b>, min 2, max 3",
            "This is the <b>cluster autoscaler</b>."],
           ["Networking", "Azure CNI Overlay; bring your own VNet: vnet-seatrush / snet-aks",
            "Nodes use the subnet; pods get their own range."],
           ["Networking", "Service CIDR 10.0.0.0/16, DNS IP 10.0.0.10, network policy Calico. Pod CIDR 10.244.0.0/16 is the "
            "default and may have no box.", "Ranges must not overlap the VNet."],
           ["Networking (if shown)", "Enable <b>application routing</b>", "Managed NGINX ingress with a public IP. Else step 9.4."],
           ["Integrations", "Container registry: acrseatrush&lt;sfx&gt;", "Lets the nodes pull your images (AcrPull)."],
           ["Monitoring (if shown)", "Container logs on, workspace log-seatrush-&lt;sfx&gt;", "Pod logs are kept. Else step 9.4."],
           ["Security", "Enable <b>OIDC</b> and <b>Workload Identity</b>", "Pods can get Azure access without passwords."],
           ["Security / Advanced", "Enable <b>Secret Store CSI driver</b>", "Mounts Key Vault secrets as files."],
           ["Advanced (if shown)", "Enable <b>KEDA</b>", "Queue-based scaling (Phase 17). Else step 9.4."],
           ["Identity (if shown)", "User-assigned: id-aks-seatrush", "If it is not offered, keep the default."]],
          [.17, .45, .38])
    steps("9.2 Create", [("<b>Review + create</b> &gt; <b>Create</b>. It takes 5-10 minutes.", "")])
    steps("9.3 Give the admins group cluster admin", [
        ("The cluster &gt; <b>Access control (IAM)</b> &gt; <b>Add role assignment</b> &gt; <b>Azure Kubernetes Service RBAC "
         "Cluster Admin</b> &gt; Members: grp-seatrush-admins.",
         "Even a subscription Owner cannot use kubectl until this data-plane role is given."),
    ])
    steps("9.4 Turn on what the wizard did not offer", [
        ("Container logs: cluster &gt; <b>Monitoring</b> &gt; <b>Insights</b> &gt; <b>Configure monitoring</b> &gt; Container logs, "
         "workspace log-seatrush-&lt;sfx&gt;.", "Pod logs go to your workspace."),
        ("KEDA: cluster &gt; <b>Application scaling</b> &gt; <b>Enable KEDA</b>. No scaling rule yet.", "The rule comes in Phase 17."),
        ("Application routing: cluster &gt; <b>Settings</b> &gt; <b>Networking</b> &gt; Application routing &gt; enable.",
         "Managed NGINX ingress."),
        ("Change one at a time. If you cannot find a menu, use the command for it below (in Git Bash).", ""),
    ])
    code("""
WS=$(az monitor log-analytics workspace show -g $RG_SHARED -n $LOG --query id -o tsv)
az aks enable-addons -g $RG -n $AKS -a monitoring --workspace-resource-id "$WS" -o none
az aks update -g $RG -n $AKS --enable-keda -o none
az aks approuting enable -g $RG -n $AKS -o none
""")
    steps("9.5 Connect from the terminal", [
        ("Cluster &gt; <b>Overview</b> &gt; <b>Connect</b> shows the command. Run the commands below in Git Bash.",
         "kubectl is the only way to work inside the cluster from your PC."),
    ])
    code("""
az aks get-credentials -g $RG -n $AKS --overwrite-existing
kubelogin convert-kubeconfig -l azurecli
kubectl get nodes -o wide
""")
    steps("9.6 Look at what AKS made", [
        ("Open <b>MC_rg-seatrush-landingzone_aks-seatrush_southindia</b>.",
         "Node VM scale set, disks, load balancer, public IP. Look, but never change it by hand."),
        ("Cluster &gt; <b>Services and ingresses</b> &gt; service <b>nginx</b> (namespace app-routing-system): note the "
         "<b>External IP</b>.", "The sites will be http://dev.&lt;IP&gt;.nip.io and http://prod.&lt;IP&gt;.nip.io."),
    ])
    checks([("kubectl get nodes", "2 nodes, Ready"),
            ("kubectl get pods -n kube-system | grep -E \"keda|secrets-store|ama-logs\"", "all Running"),
            ("az aks show -g $RG -n $AKS --query \"{oidc:oidcIssuerProfile.enabled, wi:securityProfile.workloadIdentity.enabled, "
             "local:disableLocalAccounts}\" -o table", "True, True, True")])
    cost("when you take a break: cluster &gt; <b>Overview</b> &gt; <b>Stop</b> (and <b>Start</b> later).")
    say("The cluster uses Entra ID with Azure RBAC and no local accounts, CNI Overlay, workload identity, and add-ons for "
        "Key Vault, KEDA and ingress; nodes autoscale from 2 to 3.")
    done("kubectl get nodes works through your Entra sign-in and the add-on pods are running.")
