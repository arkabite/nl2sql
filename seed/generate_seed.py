"""Generate seed/shop_seed.sql: schema + realistic, reproducible sample data.

Run:  python seed/generate_seed.py

The random generator has a fixed seed, so the same script always writes the
same SQL file - which is what keeps eval/questions.yaml's expected answers valid.
If you change anything here, regenerate, reload the database and recompute the
expected answers in eval/questions.yaml.

Built-in facts (some are used by the eval set):
  * 3 products are never ordered: Smart Thermostat, Linen Tablecloth, Night Sky Atlas.
  * 3 customers never order: Laura Brennan, Owen Gallagher, Rosa Delgado.
  * Garden products are only sold to UK customers (see product_guide.txt).
  * Earbuds are only ever returned as faulty (see customer_policies.txt).
  * Orders run from July 2024 to June 2025, busiest in November and December.
"""

import random
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

RNG = random.Random(2025)
OUT = Path(__file__).with_name("shop_seed.sql")
START, END = date(2024, 7, 1), date(2025, 6, 30)

CATEGORIES = ["Electronics", "Home & Kitchen", "Apparel", "Books", "Sports", "Garden"]

# (name, category, price, popularity weight, typical review rating)
PRODUCTS = [
    ("Wireless Earbuds", "Electronics", "59.99", 8, 4.1),
    ("Bluetooth Speaker", "Electronics", "45.00", 6, 4.3),
    ("USB-C Charger", "Electronics", "19.99", 10, 4.4),
    ("Smart Thermostat", "Electronics", "199.00", 0, 4.0),
    ("Noise-Cancelling Headphones", "Electronics", "149.00", 4, 4.6),
    ("Portable Power Bank", "Electronics", "29.99", 7, 3.6),
    ("Coffee Grinder", "Home & Kitchen", "34.50", 5, 4.2),
    ("Chef's Knife", "Home & Kitchen", "79.00", 4, 4.8),
    ("Cast Iron Skillet", "Home & Kitchen", "42.00", 5, 4.7),
    ("Linen Tablecloth", "Home & Kitchen", "28.00", 0, 4.0),
    ("French Press", "Home & Kitchen", "24.00", 6, 4.0),
    ("Bamboo Cutting Board", "Home & Kitchen", "18.00", 6, 4.3),
    ("Merino Wool Jumper", "Apparel", "85.00", 5, 4.4),
    ("Rain Jacket", "Apparel", "120.00", 4, 4.1),
    ("Cotton T-Shirt", "Apparel", "15.00", 10, 3.9),
    ("Leather Belt", "Apparel", "35.00", 4, 4.2),
    ("Wool Socks (3-pack)", "Apparel", "14.00", 8, 4.5),
    ("Canvas Tote Bag", "Apparel", "12.00", 6, 4.0),
    ("The Pragmatic Gardener", "Books", "22.00", 4, 4.5),
    ("Cooking for Two", "Books", "18.50", 4, 4.1),
    ("Night Sky Atlas", "Books", "30.00", 0, 4.0),
    ("Running Your First Marathon", "Books", "16.99", 3, 4.3),
    ("The Home Barista", "Books", "19.50", 3, 3.8),
    ("Small Space Living", "Books", "21.00", 3, 3.7),
    ("Yoga Mat", "Sports", "25.00", 7, 4.2),
    ("Trail Running Shoes", "Sports", "110.00", 4, 3.9),
    ("Insulated Water Bottle", "Sports", "24.00", 8, 4.6),
    ("Resistance Bands Set", "Sports", "19.99", 5, 4.0),
    ("Foam Roller", "Sports", "22.50", 4, 4.3),
    ("Cycling Gloves", "Sports", "18.00", 3, 3.5),
    ("Raised Garden Bed", "Garden", "89.00", 3, 4.4),
    ("Solar Path Lights", "Garden", "34.99", 5, 3.4),
    ("Pruning Shears", "Garden", "21.50", 4, 4.6),
    ("Herb Seed Kit", "Garden", "12.99", 6, 4.2),
    ("Garden Kneeler", "Garden", "16.00", 3, 4.1),
    ("Watering Can", "Garden", "19.00", 4, 4.0),
]

US_CITIES = ["New York", "Boston", "Chicago", "San Francisco", "Austin"]
UK_CITIES = ["London", "Manchester", "Leeds", "Bristol", "Edinburgh"]

# The first 12 customers are the ones from the first, hand-written seed.
FIXED_CUSTOMERS = [
    ("Alice Vance", "New York"),
    ("Ben Okafor", "London"),
    ("Carla Mendes", "New York"),
    ("Dev Patel", "Chicago"),
    ("Emma Schultz", "Boston"),
    ("Farah Haddad", "Chicago"),
    ("George Lin", "San Francisco"),
    ("Hannah Kim", "New York"),
    ("Ivan Petrov", "Boston"),
    ("Julia Rossi", "San Francisco"),
    ("Kofi Mensah", "Austin"),
    ("Laura Brennan", "Austin"),
]
FIRST = [
    "Amara",
    "Ben",
    "Chloe",
    "Daniel",
    "Elif",
    "Finn",
    "Grace",
    "Hamza",
    "Isla",
    "Jack",
    "Kiran",
    "Lucy",
    "Mateo",
    "Nadia",
    "Owen",
    "Priya",
    "Quinn",
    "Rosa",
    "Sam",
    "Tara",
    "Umar",
    "Violet",
    "Will",
    "Yara",
    "Zoe",
    "Aidan",
    "Bea",
    "Callum",
    "Daisy",
    "Ethan",
    "Freya",
    "Gabriel",
    "Holly",
    "Imran",
    "Jade",
    "Kai",
    "Leah",
    "Marcus",
]
LAST = [
    "Adeyemi",
    "Barnes",
    "Clarke",
    "Dawson",
    "Evans",
    "Fischer",
    "Gallagher",
    "Hughes",
    "Iqbal",
    "Jensen",
    "Kowalski",
    "Lambert",
    "Murphy",
    "Nakamura",
    "O'Neill",
    "Parker",
    "Quinlan",
    "Delgado",
    "Sharma",
    "Turner",
    "Usman",
    "Vaughan",
    "Walsh",
    "Young",
    "Zielinski",
    "Abbott",
    "Byrne",
    "Carter",
    "Doyle",
    "Ellis",
    "Foster",
    "Grant",
    "Hart",
    "Irving",
    "Jones",
    "Kerr",
    "Lowe",
    "Moss",
]
NEVER_ORDERING = {"Laura Brennan", "Owen Gallagher", "Rosa Delgado"}

RETURN_REASONS = [
    "Changed mind",
    "Wrong size",
    "Faulty",
    "Damaged in transit",
    "Not as described",
]
MONTH_WEIGHTS = {
    7: 7,
    8: 7,
    9: 8,
    10: 9,
    11: 14,
    12: 16,
    1: 7,
    2: 7,
    3: 10,
    4: 8,
    5: 8,
    6: 8,
}


def sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def random_day(after: date) -> date:
    """A date between `after` and END, busier in some months."""
    for _ in range(50):
        month = RNG.choices(list(MONTH_WEIGHTS), weights=list(MONTH_WEIGHTS.values()))[
            0
        ]
        year = 2024 if month >= 7 else 2025
        first = date(year, month, 1)
        next_month = date(year + (month == 12), month % 12 + 1, 1)
        day = first + timedelta(days=RNG.randrange((next_month - first).days))
        if after <= day <= END:
            return day
    return after + timedelta(days=RNG.randrange((END - after).days + 1))


def build() -> dict:
    categories = [(i + 1, name) for i, name in enumerate(CATEGORIES)]
    cat_id = {name: i for i, name in categories}
    products = [
        {
            "id": i + 1,
            "name": n,
            "category": c,
            "price": Decimal(p),
            "weight": w,
            "quality": q,
        }
        for i, (n, c, p, w, q) in enumerate(PRODUCTS)
    ]

    # Customers: 12 fixed + 38 generated, about half in the UK.
    names = list(FIXED_CUSTOMERS)
    lasts = LAST[:]
    RNG.shuffle(lasts)
    for first, last in zip(FIRST, lasts, strict=True):
        if first == "Owen":
            last = "Gallagher"
        elif first == "Rosa":
            last = "Delgado"
        names.append((f"{first} {last}", None))
    assert len(names) == 50 and len({n for n, _ in names}) == 50, "duplicate names"

    customers = []
    for i, (name, city) in enumerate(names, start=1):
        if city is None:
            city = RNG.choice(UK_CITIES if RNG.random() < 0.55 else US_CITIES)
        country = "US" if city in US_CITIES else "UK"
        joined = date(2024, 1, 1) + timedelta(days=RNG.randrange(500))
        email = name.lower().replace("'", "").replace(" ", ".") + "@example.com"
        customers.append(
            {
                "id": i,
                "name": name,
                "email": email,
                "city": city,
                "country": country,
                "joined": joined,
            }
        )

    # Orders and their items.
    raw_orders = []
    for cust in customers:
        if cust["name"] in NEVER_ORDERING:
            continue
        n_orders = RNG.choices(
            range(1, 13), weights=[10, 12, 12, 10, 9, 8, 6, 5, 4, 3, 2, 1]
        )[0]
        allowed = [
            p
            for p in products
            if p["weight"] > 0
            and not (cust["country"] == "US" and p["category"] == "Garden")
        ]
        for _ in range(n_orders):
            day = random_day(max(cust["joined"], START))
            when = datetime(
                day.year, day.month, day.day, RNG.randint(7, 22), RNG.randrange(60)
            )
            n_items = RNG.choices([1, 2, 3, 4], weights=[50, 30, 15, 5])[0]
            picked = []
            while len(picked) < n_items:
                p = RNG.choices(allowed, weights=[p["weight"] for p in allowed])[0]
                if p not in picked:
                    picked.append(p)
            items = []
            for p in picked:
                max_qty = 4 if p["price"] < 20 else 2
                qty = RNG.choices(
                    range(1, max_qty + 1), weights=[70, 20, 7, 3][:max_qty]
                )[0]
                items.append((p, qty))
            raw_orders.append((when, cust, items))

    raw_orders.sort(key=lambda o: (o[0], o[1]["id"]))
    orders, order_items, returns, reviews = [], [], [], []
    reviewed = set()
    item_id = 0
    for order_id, (when, cust, items) in enumerate(raw_orders, start=1):
        orders.append({"id": order_id, "customer_id": cust["id"], "ordered_at": when})
        for p, qty in items:
            item_id += 1
            order_items.append(
                {
                    "id": item_id,
                    "order_id": order_id,
                    "product_id": p["id"],
                    "quantity": qty,
                    "unit_price": p["price"],
                }
            )

            returned_faulty = False
            if RNG.random() < 0.07:
                if p["name"] == "Wireless Earbuds":
                    reason = "Faulty"  # earbuds can't be returned otherwise
                elif p["category"] in ("Apparel", "Sports") and RNG.random() < 0.5:
                    reason = "Wrong size"
                else:
                    reason = RNG.choice(RETURN_REASONS)
                returned_faulty = reason in ("Faulty", "Damaged in transit")
                returns.append(
                    {
                        "order_item_id": item_id,
                        "returned_at": when.date() + timedelta(days=RNG.randint(5, 28)),
                        "reason": reason,
                        "refund_amount": p["price"] * qty,
                    }
                )

            key = (cust["id"], p["id"])
            if key not in reviewed and RNG.random() < 0.35:
                reviewed.add(key)
                rating = (
                    1
                    if returned_faulty
                    else max(1, min(5, round(RNG.gauss(p["quality"], 0.8))))
                )
                reviews.append(
                    {
                        "product_id": p["id"],
                        "customer_id": cust["id"],
                        "rating": rating,
                        "reviewed_at": when.date() + timedelta(days=RNG.randint(7, 40)),
                    }
                )

    for i, r in enumerate(returns, start=1):
        r["id"] = i
    for i, r in enumerate(reviews, start=1):
        r["id"] = i
    return {
        "categories": categories,
        "cat_id": cat_id,
        "products": products,
        "customers": customers,
        "orders": orders,
        "order_items": order_items,
        "returns": returns,
        "reviews": reviews,
    }


SCHEMA = """\
-- --- Schema -------------------------------------------------------------------
CREATE TABLE categories (
    id   INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE customers (
    id      INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    name    TEXT NOT NULL,
    email   TEXT NOT NULL UNIQUE,
    city    TEXT NOT NULL,
    country TEXT NOT NULL CHECK (country IN ('UK', 'US')),
    joined  DATE NOT NULL
);

CREATE TABLE products (
    id          INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    price       NUMERIC(10, 2) NOT NULL CHECK (price >= 0)  -- GBP
);

CREATE TABLE orders (
    id          INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    ordered_at  TIMESTAMP NOT NULL
);

CREATE TABLE order_items (
    id         INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0)  -- price paid, GBP
);

-- One row per returned order line (the whole line is returned and refunded).
CREATE TABLE returns (
    id            INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    order_item_id INTEGER NOT NULL UNIQUE REFERENCES order_items(id),
    returned_at   DATE NOT NULL,
    reason        TEXT NOT NULL,
    refund_amount NUMERIC(10, 2) NOT NULL CHECK (refund_amount >= 0)  -- GBP
);

-- At most one review per customer per product.
CREATE TABLE reviews (
    id          INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    reviewed_at DATE NOT NULL,
    UNIQUE (customer_id, product_id)
);

CREATE INDEX ON products (category_id);
CREATE INDEX ON orders (customer_id);
CREATE INDEX ON orders (ordered_at);
CREATE INDEX ON order_items (order_id);
CREATE INDEX ON order_items (product_id);
CREATE INDEX ON reviews (product_id);
"""

READER = """\
-- --- Read-only role for NL2SQL ------------------------------------------------
-- Roles belong to the whole Postgres server, so only create it if missing.
-- 'reader' is a learning-project password: change it for anything real.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'reader') THEN
        CREATE ROLE reader LOGIN PASSWORD 'reader';
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader;
-- Tables created later by the owner are readable too.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO reader;
"""


def insert(table: str, columns: list[str], rows: list[tuple]) -> str:
    lines = ",\n".join("    (" + ", ".join(row) + ")" for row in rows)
    return f"INSERT INTO {table} ({', '.join(columns)}) VALUES\n{lines};\n"


def render(d: dict) -> str:
    q = sql_str
    header = (
        "-- Shop database: schema + sample data + read-only `reader` role.\n"
        "-- GENERATED by seed/generate_seed.py - edit that script, not this file.\n"
        "--\n"
        "-- Plain SQL, safe for /docker-entrypoint-initdb.d/ (runs once, against\n"
        "-- POSTGRES_DB, on a fresh data volume). To load by hand:\n"
        "--   psql -U postgres -d shop -f seed/shop_seed.sql\n"
        "--\n"
        f"-- {len(d['customers'])} customers, {len(d['products'])} products, "
        f"{len(d['orders'])} orders, {len(d['order_items'])} order items,\n"
        f"-- {len(d['returns'])} returns, {len(d['reviews'])} reviews. "
        "Orders: July 2024 to June 2025. Prices in GBP.\n"
    )
    parts = [
        header,
        "BEGIN;\n",
        SCHEMA,
        "-- --- Data ---------------------------------------------------------------------",
        insert(
            "categories", ["id", "name"], [(str(i), q(n)) for i, n in d["categories"]]
        ),
        insert(
            "customers",
            ["id", "name", "email", "city", "country", "joined"],
            [
                (
                    str(c["id"]),
                    q(c["name"]),
                    q(c["email"]),
                    q(c["city"]),
                    q(c["country"]),
                    q(c["joined"].isoformat()),
                )
                for c in d["customers"]
            ],
        ),
        insert(
            "products",
            ["id", "name", "category_id", "price"],
            [
                (
                    str(p["id"]),
                    q(p["name"]),
                    str(d["cat_id"][p["category"]]),
                    str(p["price"]),
                )
                for p in d["products"]
            ],
        ),
        insert(
            "orders",
            ["id", "customer_id", "ordered_at"],
            [
                (
                    str(o["id"]),
                    str(o["customer_id"]),
                    q(o["ordered_at"].isoformat(" ", "minutes")),
                )
                for o in d["orders"]
            ],
        ),
        insert(
            "order_items",
            ["id", "order_id", "product_id", "quantity", "unit_price"],
            [
                (
                    str(i["id"]),
                    str(i["order_id"]),
                    str(i["product_id"]),
                    str(i["quantity"]),
                    str(i["unit_price"]),
                )
                for i in d["order_items"]
            ],
        ),
        insert(
            "returns",
            ["id", "order_item_id", "returned_at", "reason", "refund_amount"],
            [
                (
                    str(r["id"]),
                    str(r["order_item_id"]),
                    q(r["returned_at"].isoformat()),
                    q(r["reason"]),
                    str(r["refund_amount"]),
                )
                for r in d["returns"]
            ],
        ),
        insert(
            "reviews",
            ["id", "product_id", "customer_id", "rating", "reviewed_at"],
            [
                (
                    str(r["id"]),
                    str(r["product_id"]),
                    str(r["customer_id"]),
                    str(r["rating"]),
                    q(r["reviewed_at"].isoformat()),
                )
                for r in d["reviews"]
            ],
        ),
        "-- Explicit ids were used above, so move each identity sequence past them.",
        *(
            f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), (SELECT max(id) FROM {t}));"
            for t in [
                "categories",
                "customers",
                "products",
                "orders",
                "order_items",
                "returns",
                "reviews",
            ]
        ),
        "",
        READER,
        "COMMIT;\n",
    ]
    return "\n".join(parts)


if __name__ == "__main__":
    data = build()
    OUT.write_text(render(data), encoding="utf-8", newline="\n")
    print(
        f"Wrote {OUT.name}: {len(data['customers'])} customers, {len(data['products'])} products, "
        f"{len(data['orders'])} orders, {len(data['order_items'])} items, "
        f"{len(data['returns'])} returns, {len(data['reviews'])} reviews"
    )
