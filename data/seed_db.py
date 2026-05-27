"""
UtilAssist — Seed Database
Creates a realistic municipal utility billing database for demo purposes.
Modeled loosely on a Gainesville-style multi-service utility (Electric, Water, Wastewater, Gas).
"""
import sqlite3, random, os
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "utilassist.db"
random.seed(42)

STREETS = [
    "NW 5th Ave","SW Archer Rd","NW 13th St","SE 2nd Ave","W University Ave",
    "NW 23rd Blvd","SW 34th St","NE 16th Ave","SE Hawthorne Rd","NW 43rd St",
    "SW 20th Ave","NE Waldo Rd","NW 8th Ave","SW 2nd Ave","SE 4th Ave",
    "NW 39th Ave","SW 62nd Blvd","NE 15th St","NW 55th St","SE 1st St",
]
FIRST_NAMES = [
    "Maria","James","Linda","Robert","Patricia","Michael","Jennifer","David",
    "Jessica","Daniel","Ashley","Christopher","Amanda","Matthew","Sarah",
    "Andrew","Stephanie","Joshua","Nicole","Brandon","Elizabeth","Carlos",
    "Priya","Wei","Fatima","Dmitri","Keiko","Omar","Elena","Raj",
]
LAST_NAMES = [
    "Santos","Johnson","Williams","Chen","Garcia","Patel","Martinez","Anderson",
    "Thompson","White","Harris","Robinson","Clark","Lewis","Walker",
    "Young","Allen","King","Wright","Hill","Scott","Nguyen",
    "Kim","Singh","Morales","Rivera","Mitchell","Campbell","Diaz","Murphy",
]
RATE_CLASSES = {"RS":"Residential Standard","RM":"Residential Multi-Family","GS":"General Service","GSD":"General Service Demand","LS":"Lighting Service"}
SERVICE_TYPES = ["Electric","Water","Wastewater","Gas"]

def create_tables(cur):
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS accounts (
        account_id TEXT PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
        email TEXT, phone TEXT, address TEXT NOT NULL, city TEXT DEFAULT 'Gainesville',
        state TEXT DEFAULT 'FL', zip TEXT DEFAULT '32601', rate_class TEXT DEFAULT 'RS',
        status TEXT DEFAULT 'Active', deposit_amount REAL DEFAULT 0,
        autopay INTEGER DEFAULT 0, ebill INTEGER DEFAULT 0,
        created_date TEXT NOT NULL, meter_number TEXT
    );
    CREATE TABLE IF NOT EXISTS services (
        service_id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT NOT NULL,
        service_type TEXT NOT NULL, status TEXT DEFAULT 'Active',
        start_date TEXT NOT NULL, end_date TEXT, meter_id TEXT,
        FOREIGN KEY (account_id) REFERENCES accounts(account_id)
    );
    CREATE TABLE IF NOT EXISTS meter_reads (
        read_id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT NOT NULL,
        service_type TEXT NOT NULL, read_date TEXT NOT NULL,
        read_value REAL NOT NULL, consumption REAL NOT NULL,
        read_type TEXT DEFAULT 'Actual',
        FOREIGN KEY (account_id) REFERENCES accounts(account_id)
    );
    CREATE TABLE IF NOT EXISTS charges (
        charge_id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT NOT NULL,
        billing_period TEXT NOT NULL, bill_date TEXT NOT NULL, due_date TEXT NOT NULL,
        service_type TEXT NOT NULL, charge_type TEXT NOT NULL,
        description TEXT, amount REAL NOT NULL,
        FOREIGN KEY (account_id) REFERENCES accounts(account_id)
    );
    CREATE TABLE IF NOT EXISTS payments (
        payment_id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT NOT NULL,
        payment_date TEXT NOT NULL, amount REAL NOT NULL,
        method TEXT DEFAULT 'Online', reference TEXT,
        FOREIGN KEY (account_id) REFERENCES accounts(account_id)
    );
    CREATE TABLE IF NOT EXISTS outages (
        outage_id TEXT PRIMARY KEY, area TEXT NOT NULL,
        affected_customers INTEGER NOT NULL, cause TEXT NOT NULL,
        status TEXT NOT NULL, reported_at TEXT NOT NULL,
        crew_dispatched_at TEXT, estimated_restore TEXT, restored_at TEXT
    );
    CREATE TABLE IF NOT EXISTS rates (
        rate_id INTEGER PRIMARY KEY AUTOINCREMENT, service_type TEXT NOT NULL,
        rate_class TEXT NOT NULL, component TEXT NOT NULL,
        description TEXT, rate REAL NOT NULL, unit TEXT NOT NULL,
        effective_date TEXT NOT NULL, end_date TEXT
    );
    CREATE TABLE IF NOT EXISTS payment_plans (
        plan_id INTEGER PRIMARY KEY AUTOINCREMENT, plan_type TEXT NOT NULL,
        description TEXT, max_extension_days INTEGER,
        min_payment_history_months INTEGER, eligible_rate_classes TEXT
    );
    CREATE TABLE IF NOT EXISTS service_orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT NOT NULL,
        order_type TEXT NOT NULL, status TEXT DEFAULT 'Pending',
        requested_date TEXT NOT NULL, scheduled_date TEXT,
        completed_date TEXT, notes TEXT,
        FOREIGN KEY (account_id) REFERENCES accounts(account_id)
    );
    """)

def seed_rates(cur):
    rates = [
        ("Electric","RS","Customer Charge","Monthly base charge",11.50,"$/month","2025-10-01"),
        ("Electric","RS","Energy Charge T1","First 750 kWh",0.0648,"$/kWh","2025-10-01"),
        ("Electric","RS","Energy Charge T2","Over 750 kWh",0.0812,"$/kWh","2025-10-01"),
        ("Electric","RS","Fuel Adjustment","Fuel cost pass-through",0.02847,"$/kWh","2026-01-01"),
        ("Electric","RS","Utility Tax","City utility tax",0.10,"fraction","2025-10-01"),
        ("Electric","GS","Customer Charge","Monthly base charge",19.00,"$/month","2025-10-01"),
        ("Electric","GS","Energy Charge","All kWh",0.0725,"$/kWh","2025-10-01"),
        ("Water","RS","Base Charge","5/8 inch meter",8.92,"$/month","2025-10-01"),
        ("Water","RS","Usage T1","First 5,000 gal",3.15,"$/1000gal","2025-10-01"),
        ("Water","RS","Usage T2","5,001-15,000 gal",5.28,"$/1000gal","2025-10-01"),
        ("Water","RS","Usage T3","Over 15,000 gal",7.92,"$/1000gal","2025-10-01"),
        ("Wastewater","RS","Base Charge","Monthly base",14.50,"$/month","2025-10-01"),
        ("Wastewater","RS","Usage Charge","Per 1,000 gal (capped at 8k)",6.78,"$/1000gal","2025-10-01"),
        ("Gas","RS","Customer Charge","Monthly base charge",12.00,"$/month","2025-10-01"),
        ("Gas","RS","Usage Charge","Per therm",0.89,"$/therm","2025-10-01"),
        ("Electric","RS","Stormwater Fee","Monthly stormwater",8.50,"$/month","2025-10-01"),
        ("Electric","RS","Solid Waste","Residential solid waste",6.00,"$/month","2025-10-01"),
    ]
    for r in rates:
        cur.execute("INSERT INTO rates (service_type,rate_class,component,description,rate,unit,effective_date) VALUES (?,?,?,?,?,?,?)", r)

def seed_payment_plans(cur):
    plans = [
        ("Extension","Extend due date by 14 days, no fee",14,6,"RS,RM,GS"),
        ("Split Payment","Split balance into 2 equal payments over 30 days",30,3,"RS,RM"),
        ("Budget Billing","Level monthly payments based on 12-month average",None,12,"RS,RM"),
        ("Hardship","Reduced payment schedule for qualifying low-income",90,0,"RS,RM"),
    ]
    for p in plans:
        cur.execute("INSERT INTO payment_plans (plan_type,description,max_extension_days,min_payment_history_months,eligible_rate_classes) VALUES (?,?,?,?,?)", p)

def seed_accounts(cur, n=200):
    accounts = []
    for i in range(1, n+1):
        acct_id = f"ACC-{i:05d}"
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        address = f"{random.randint(100,9999)} {random.choice(STREETS)}"
        rate = random.choices(list(RATE_CLASSES.keys()), weights=[60,15,15,8,2])[0]
        zip_code = random.choice(["32601","32603","32605","32606","32607","32608","32609","32611"])
        created = datetime(2020,1,1) + timedelta(days=random.randint(0,1500))
        meter = f"MTR-{random.randint(100000,999999)}"
        autopay = random.choices([0,1], weights=[60,40])[0]
        ebill = random.choices([0,1], weights=[50,50])[0]
        deposit = random.choice([0,0,0,56.40,112.80,169.20])
        cur.execute(
            "INSERT INTO accounts (account_id,first_name,last_name,email,phone,address,zip,rate_class,deposit_amount,autopay,ebill,created_date,meter_number) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (acct_id, first, last, f"{first.lower()}.{last.lower()}@email.com",
             f"352-{random.randint(200,999)}-{random.randint(1000,9999)}",
             address, zip_code, rate, deposit, autopay, ebill,
             created.strftime("%Y-%m-%d"), meter))
        accounts.append((acct_id, rate, created))
    return accounts

def seed_services(cur, accounts):
    for acct_id, rate_class, created in accounts:
        sd = created.strftime("%Y-%m-%d")
        cur.execute("INSERT INTO services (account_id,service_type,status,start_date,meter_id) VALUES (?,?,?,?,?)",
            (acct_id,"Electric","Active",sd,f"EM-{random.randint(100000,999999)}"))
        if random.random() < 0.85:
            cur.execute("INSERT INTO services (account_id,service_type,status,start_date,meter_id) VALUES (?,?,?,?,?)",
                (acct_id,"Water","Active",sd,f"WM-{random.randint(100000,999999)}"))
            cur.execute("INSERT INTO services (account_id,service_type,status,start_date) VALUES (?,?,?,?)",
                (acct_id,"Wastewater","Active",sd))
        if random.random() < 0.30:
            cur.execute("INSERT INTO services (account_id,service_type,status,start_date,meter_id) VALUES (?,?,?,?,?)",
                (acct_id,"Gas","Active",sd,f"GM-{random.randint(100000,999999)}"))

def seed_meter_reads_and_charges(cur, accounts):
    base_electric = {"RS":1050,"RM":800,"GS":3500,"GSD":8000,"LS":200}
    base_water = {"RS":5500,"RM":4000,"GS":12000,"GSD":20000,"LS":0}
    seasonal = {1:0.85,2:0.82,3:0.88,4:0.95,5:1.15,6:1.35,7:1.42,8:1.40,9:1.28,10:1.05,11:0.90,12:0.85}

    for acct_id, rate_class, created in accounts:
        hf = random.uniform(0.6, 1.5)
        for mo in range(12):
            bill_date = datetime(2025,7,1) + timedelta(days=mo*30)
            if bill_date > datetime(2026,6,30): break
            month = bill_date.month
            period = bill_date.strftime("%Y-%m")
            due = (bill_date + timedelta(days=21)).strftime("%Y-%m-%d")
            rd = (bill_date - timedelta(days=2)).strftime("%Y-%m-%d")
            bd = bill_date.strftime("%Y-%m-%d")

            # Electric
            bkwh = base_electric.get(rate_class, 1050)
            kwh = round(bkwh * seasonal[month] * hf * random.uniform(0.9,1.1))
            cur.execute("INSERT INTO meter_reads (account_id,service_type,read_date,read_value,consumption,read_type) VALUES (?,?,?,?,?,?)",
                (acct_id,"Electric",rd,10000+mo*bkwh+kwh,kwh,"Actual"))
            cc = 11.50 if rate_class in ("RS","RM") else 19.00
            ec = round(kwh*0.0648,2) if kwh<=750 else round(750*0.0648+(kwh-750)*0.0812,2)
            fa = round(kwh*0.02847,2)
            tax = round((cc+ec+fa)*0.10,2)
            for desc,amt,ct in [("Customer Charge",cc,"Base"),("Energy Charge",ec,"Usage"),
                ("Fuel Adjustment",fa,"Adjustment"),("Utility Tax",tax,"Tax"),
                ("Stormwater Fee",8.50,"Fee"),("Solid Waste",6.00,"Fee")]:
                cur.execute("INSERT INTO charges (account_id,billing_period,bill_date,due_date,service_type,charge_type,description,amount) VALUES (?,?,?,?,?,?,?,?)",
                    (acct_id,period,bd,due,"Electric",ct,desc,amt))

            # Water + Wastewater
            hw = cur.execute("SELECT 1 FROM services WHERE account_id=? AND service_type='Water'",(acct_id,)).fetchone()
            if hw:
                bgal = base_water.get(rate_class, 5500)
                gal = round(bgal * seasonal[month] * hf * random.uniform(0.85,1.15))
                cur.execute("INSERT INTO meter_reads (account_id,service_type,read_date,read_value,consumption) VALUES (?,?,?,?,?)",
                    (acct_id,"Water",rd,50000+mo*bgal+gal,gal))
                gk = gal/1000
                wu = round(gk*3.15,2) if gk<=5 else round(5*3.15+(gk-5)*5.28,2) if gk<=15 else round(5*3.15+10*5.28+(gk-15)*7.92,2)
                for desc,amt in [("Water Base Charge",8.92),("Water Usage",wu)]:
                    cur.execute("INSERT INTO charges (account_id,billing_period,bill_date,due_date,service_type,charge_type,description,amount) VALUES (?,?,?,?,?,?,?,?)",
                        (acct_id,period,bd,due,"Water","Base" if "Base" in desc else "Usage",desc,amt))
                wwg = min(gal,8000)/1000
                cur.execute("INSERT INTO charges (account_id,billing_period,bill_date,due_date,service_type,charge_type,description,amount) VALUES (?,?,?,?,?,?,?,?)",
                    (acct_id,period,bd,due,"Wastewater","Usage","Wastewater Service",round(14.50+wwg*6.78,2)))

def seed_payments(cur, accounts):
    for acct_id, _, _ in accounts:
        periods = cur.execute("SELECT billing_period,due_date FROM charges WHERE account_id=? GROUP BY billing_period ORDER BY billing_period",(acct_id,)).fetchall()
        otp = random.uniform(0.7,1.0)
        for period,due in periods:
            total = cur.execute("SELECT SUM(amount) FROM charges WHERE account_id=? AND billing_period=?",(acct_id,period)).fetchone()[0] or 0
            if random.random() < otp:
                pd = datetime.strptime(due,"%Y-%m-%d") - timedelta(days=random.randint(1,10))
            else:
                pd = datetime.strptime(due,"%Y-%m-%d") + timedelta(days=random.randint(1,30))
            method = random.choices(["Online","AutoPay","Phone","In-Person","Mail"],weights=[35,30,15,10,10])[0]
            cur.execute("INSERT INTO payments (account_id,payment_date,amount,method,reference) VALUES (?,?,?,?,?)",
                (acct_id,pd.strftime("%Y-%m-%d"),round(total,2),method,f"PAY-{random.randint(100000,999999)}"))

def seed_outages(cur):
    outages = [
        ("OTG-2026-0523-001","NW Gainesville (University Ave to NW 8th Ave)",340,
         "Vegetation contact with feeder line","Active","2026-05-23 18:15:00","2026-05-23 18:42:00","2026-05-23 21:30:00",None),
        ("OTG-2026-0523-002","SW Archer Rd corridor (SW 13th to SW 34th)",128,
         "Transformer failure","Active","2026-05-23 19:30:00","2026-05-23 19:55:00","2026-05-23 23:00:00",None),
        ("OTG-2026-0522-001","NE Waldo Rd (NE 8th Ave to NE 23rd Ave)",85,
         "Vehicle struck utility pole","Restored","2026-05-22 14:20:00","2026-05-22 14:35:00","2026-05-22 17:00:00","2026-05-22 16:45:00"),
        ("OTG-2026-0520-001","Downtown (SE 1st St to SE 4th Ave)",510,
         "Planned maintenance — substation upgrade","Restored","2026-05-20 08:00:00",None,"2026-05-20 14:00:00","2026-05-20 13:22:00"),
    ]
    for o in outages:
        cur.execute("INSERT INTO outages VALUES (?,?,?,?,?,?,?,?,?)", o)

def seed_service_orders(cur, accounts):
    order_types = ["Connect","Disconnect","Reconnect","Meter Test","Meter Exchange","Billing Inquiry","Leak Investigation"]
    for _ in range(50):
        acct = random.choice(accounts)
        otype = random.choice(order_types)
        status = random.choice(["Completed","Completed","Completed","Pending","Scheduled"])
        req = datetime(2026,1,1) + timedelta(days=random.randint(0,142))
        sched = (req+timedelta(days=random.randint(1,5))).strftime("%Y-%m-%d") if status!="Pending" else None
        comp = (req+timedelta(days=random.randint(2,7))).strftime("%Y-%m-%d") if status=="Completed" else None
        cur.execute("INSERT INTO service_orders (account_id,order_type,status,requested_date,scheduled_date,completed_date,notes) VALUES (?,?,?,?,?,?,?)",
            (acct[0],otype,status,req.strftime("%Y-%m-%d"),sched,comp,f"Auto-generated {otype} order"))

def print_summary(cur):
    tables = ["accounts","services","meter_reads","charges","payments","outages","rates","payment_plans","service_orders"]
    print("\n" + "="*50)
    print("  UtilAssist Database — Seed Complete")
    print("="*50)
    for t in tables:
        count = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:20s} {count:>8,} rows")
    tb = cur.execute("SELECT SUM(amount) FROM charges").fetchone()[0]
    tp = cur.execute("SELECT SUM(amount) FROM payments").fetchone()[0]
    print(f"\n  Total billed:       ${tb:>12,.2f}")
    print(f"  Total paid:         ${tp:>12,.2f}")
    print(f"  Outstanding:        ${tb-tp:>12,.2f}")
    print("="*50)
    s = cur.execute("SELECT account_id,first_name,last_name,address FROM accounts LIMIT 1").fetchone()
    ch = cur.execute("SELECT billing_period,SUM(amount) FROM charges WHERE account_id=? GROUP BY billing_period ORDER BY billing_period DESC LIMIT 3",(s[0],)).fetchall()
    print(f"\n  Sample: {s[0]} — {s[1]} {s[2]}")
    print(f"  Address: {s[3]}")
    for p,a in ch: print(f"    {p}: ${a:,.2f}")
    print()

def main():
    if DB_PATH.exists(): os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    print("Creating tables..."); create_tables(cur)
    print("Seeding rates..."); seed_rates(cur)
    print("Seeding payment plans..."); seed_payment_plans(cur)
    print("Seeding 200 accounts..."); accounts = seed_accounts(cur, 200)
    print("Seeding services..."); seed_services(cur, accounts)
    print("Seeding 12 months of meter reads & charges..."); seed_meter_reads_and_charges(cur, accounts)
    print("Seeding payments..."); seed_payments(cur, accounts)
    print("Seeding outages..."); seed_outages(cur)
    print("Seeding service orders..."); seed_service_orders(cur, accounts)
    conn.commit(); print_summary(cur); conn.close()
    print(f"Database: {DB_PATH}")
    print(f"Size: {DB_PATH.stat().st_size / 1024:.0f} KB\n")

if __name__ == "__main__":
    main()
