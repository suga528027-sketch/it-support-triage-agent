import uuid
from embeddings import get_collection, get_embedding

# We'll create 10 distinct issues per category
SEED_DATA = {
    "Infrastructure": [
        ("VPN timeout after Windows update", "Users report their VPN clients drop connection exactly 2 mins after connecting since OS update."),
        ("Server BSOD in rack 4", "The hypervisor node in rack 4 keeps blue screening under heavy load."),
        ("Storage array disk failure alert", "Received an alert from the SAN that disk 5 in RAID array 2 is pre-failing."),
        ("High CPU usage on frontend load balancer", "Node 1 of the load balancer is pegged at 100% CPU, causing slow routing."),
        ("Cannot RDP into dev jump server", "Connection to the dev environment jumpbox times out consistently."),
        ("UPS battery test failed", "The UPS in the secondary data center failed its monthly self-test."),
        ("Virtual machine snapshot consolidation failed", "VMware reports snapshot consolidation failed due to locked files."),
        ("Azure ExpressRoute BGP session flap", "The BGP session with Azure dropped and reconnected 5 times in the last hour."),
        ("Printer queue stuck on print server", "Print spooler service is hanging, users cannot print to floor 3 printers."),
        ("DHCP scope exhaustion for guest Wi-Fi", "No more IPs available in the vlan 40 guest wifi scope.")
    ],
    "Application": [
        ("CRM app throws 500 error on lead export", "Clicking the 'export to CSV' button on the leads page returns a white screen with 500 status."),
        ("Payroll portal session timeout too short", "Users complain they are logged out of the payroll portal after 2 minutes of inactivity."),
        ("Mobile app crashes on iOS 17", "The latest version of our consumer app crashes on startup on iOS 17 devices."),
        ("Missing dropdown values in expense tool", "The 'cost center' dropdown is empty for all users in EMEA."),
        ("Inventory sync job stuck", "The nightly job that syncs inventory to the web frontend has been running for 14 hours."),
        ("Slow page load on dashboard", "The main analytics dashboard takes 45 seconds to load data widgets."),
        ("API rate limit exceeded for partner portal", "Our top partner is getting 429 errors when pushing orders via the B2B API."),
        ("Email notification loop", "The ticketing app is sending duplicate email notifications for every comment added."),
        ("PDF generation failing in invoice app", "When generating invoices, the PDF library throws an out of memory exception."),
        ("Translation missing in French locale", "Several buttons show raw string keys instead of French text in the user portal.")
    ],
    "Security": [
        ("Suspicious login from unknown IP", "Detected a successful login for the CFO account from an IP in North Korea."),
        ("Multiple failed SSH attempts", "IDS alerts show brute force SSH attempts against the DMZ bastion host."),
        ("Malware detected on HR laptop", "Antivirus quarantined a file identified as TrickBot on Alice's machine."),
        ("Phishing email reported by 50 users", "Users are reporting an email asking them to reset their O365 passwords immediately."),
        ("Unusual outbound data transfer", "Data loss prevention triggered an alert for 50GB transferred to an unknown cloud drive."),
        ("Expired SSL certificate on payment gateway", "The cert for pay.ourcompany.com expired 2 hours ago causing browser warnings."),
        ("Ransomware extension detected in shared drive", "Files in the finance SMB share are being renamed with a .locked extension."),
        ("User privilege escalation detected", "A standard user account was suddenly added to the Domain Admins group."),
        ("Cleartext passwords found in git repo", "A developer accidentally committed AWS keys and DB passwords to a public repo."),
        ("Unauthorized port scan from internal IP", "An IP in the marketing subnet is aggressively scanning the server vlan.")
    ],
    "Database": [
        ("MySQL connection pool exhausted", "The main RDS instance hit its max_connections limit and is rejecting new connections."),
        ("Slow query on orders table", "A query joining the users and orders tables is doing a full table scan and taking 12 minutes."),
        ("Replication lag on read replica", "The PostgreSQL read replica is 5 hours behind the master node."),
        ("Table lock blocking transactions", "A massive DELETE operation has locked the transactions table, causing an outage."),
        ("Database backup failed", "The nightly pg_dump failed due to insufficient disk space on the backup mount."),
        ("High disk IOPS utilization on DB server", "Disk queue length is constantly above 20 on the SQL server data drive."),
        ("Data corruption in index", "Oracle DB is reporting an ORA-01578 ORACLE data block corrupted error."),
        ("Unoptimized schema upgrade caused downtime", "The migration to add a column ran without ALGORITHM=INPLACE, locking the table."),
        ("MongoDB replica set election loop", "The mongo nodes keep initiating elections but cannot achieve majority."),
        ("Redis cache eviction rate too high", "The Redis cluster is evicting keys constantly because memory is 100% full.")
    ],
    "Network": [
        ("Core switch fan failure", "The primary edge switch is reporting that fan tray 2 has failed."),
        ("High latency to AWS us-east-1", "Ping times to our VPC instances jumped from 20ms to 250ms since 9 AM."),
        ("Packet loss on primary WAN link", "Monitoring shows 15% packet loss on the ISP line to the London office."),
        ("Firewall dropping legitimate traffic", "A new rule pushed yesterday is blocking API requests from our payment provider."),
        ("BGP route memory full", "The edge router is dropping routes because its FIB table size limit was reached."),
        ("DNS resolution failing for internal domain", "Queries for *.corp.local are returning NXDOMAIN for all clients on VPN."),
        ("Spanning tree loop detected", "A broadcast storm was detected on vlan 200, taking down the entire floor's connectivity."),
        ("Wi-Fi dead zone in conference room B", "Signal strength drops to 0 inside the main glass conference room."),
        ("Intrusion Prevention System false positive", "IPS is blocking traffic from our remote monitoring tool, tagging it as malicious."),
        ("Microsegmentation blocking DB port", "The new NSX rules are dropping port 5432 traffic from the app tier to the db tier.")
    ],
    "Access Management": [
        ("User locked out of AD account", "I typed my password wrong three times and now my AD account is disabled."),
        ("Need access to GitHub repo", "New hire needs write access to the main monorepo on GitHub."),
        ("MFA token stopped syncing", "My authenticator app isn't producing the right codes, can't log into Okta."),
        ("SSO failure for Workday", "Clicking the Workday tile in the portal gives a SAML assertion error."),
        ("Remove access for terminated employee", "Employee John Doe resigned, need to revoke all his access immediately."),
        ("Forgot password for legacy system", "Need a password reset for the old AS400 terminal emulator."),
        ("Guest Wi-Fi password rotation", "Need to generate the new monthly guest Wi-Fi password and distribute it."),
        ("Group policy not applying", "The GPO that maps network drives isn't applying to my new laptop."),
        ("Cannot access shared mailbox", "I was granted rights to the Info@ mailbox but it's not showing up in Outlook."),
        ("Vendors cannot access VPN", "The external vendor group's VPN profile seems to be invalid or expired.")
    ]
}

def seed():
    print("Seed process: checking current documents...")
    collection = get_collection()
    
    # Check if we already have seeds to prevent duplicates
    docs = collection.get(include=["metadatas"])
    if docs and len(docs["metadatas"]) > 0:
        print(f"Collection already has {len(docs['metadatas'])} items. Skipping seed.")
        return
        
    documents = []
    metadatas = []
    ids = []
    
    print("Embedding seed data...")
    for category, items in SEED_DATA.items():
        for i, (title, description) in enumerate(items):
            text = f"{title}. {description}"
            emb = get_embedding(text)
            
            # Create dummy resolutions for retrieval purposes
            resolution = f"Standard operating procedure applied for {category} issue: Investigated {title.lower()} and implemented fix. Verified functionality."
            if "ransomware" in description.lower():
                resolution = "Escalated to SecOps. Disconnected host from network. Restored from clean backup."
            elif "mysql" in title.lower():
                resolution = "Increased max_connections in parametized group and restarted application pool. Tuned slow queries."
            
            collection.add(
                embeddings=[emb],
                documents=[text],
                metadatas=[{
                    "category": category,
                    "resolution": resolution,
                    "title": title
                }],
                ids=[str(uuid.uuid4())]
            )
    print("Seed data successfully embedded and stored.")

if __name__ == "__main__":
    seed()
