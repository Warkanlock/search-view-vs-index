"""The 20 record types, and the SQL that is derived from them.

Every type has its own table and its own text columns. The view, the indexes
and the OpenSearch documents all come from this one list, so the engines
always search exactly the same text.
"""

# type: (share of all rows, [(column, kind of generated value), ...])
# The first column is the title of the record.
TYPES = {
    "customer": (2, [("name", "company"), ("email", "email"), ("city", "city"), ("about", "text6")]),
    "contact": (4, [("full_name", "person"), ("company", "company"), ("email", "email")]),
    "supplier": (1, [("name", "company"), ("city", "city"), ("about", "text6")]),
    "product": (3, [("title", "text3"), ("sku", "code:SKU"), ("description", "text12")]),
    "category": (0.1, [("title", "text3"), ("description", "text6")]),
    "warehouse": (0.1, [("name", "city"), ("manager", "person"), ("notes", "text6")]),
    "cart": (5, [("number", "code:CRT"), ("customer", "company"), ("coupon", "text1")]),
    "quote": (4, [("number", "code:QUO"), ("customer", "company"), ("summary", "text6")]),
    "order": (14, [("number", "code:ORD"), ("customer", "company"), ("city", "city"), ("note", "text6")]),
    "order_line": (24, [("number", "code:LIN"), ("product", "text3"), ("note", "text3")]),
    "shipment": (10, [("number", "code:SHP"), ("customer", "company"), ("city", "city"), ("carrier", "text1")]),
    "return": (2, [("number", "code:RET"), ("customer", "company"), ("reason", "text6")]),
    "coupon": (0.8, [("code", "code:CPN"), ("title", "text3")]),
    "review": (5, [("title", "text3"), ("author", "person"), ("body", "text20")]),
    "ticket": (6, [("subject", "text6"), ("number", "code:TKT"), ("customer", "company"), ("body", "text20")]),
    "message": (10, [("subject", "text3"), ("sender", "person"), ("body", "text20")]),
    "task": (4, [("title", "text6"), ("assignee", "person"), ("notes", "text6")]),
    "project": (1, [("title", "text3"), ("customer", "company"), ("description", "text12")]),
    "file": (3, [("title", "text3"), ("uploader", "person"), ("path", "text3")]),
    "campaign": (1, [("title", "text3"), ("description", "text12")]),
}

TENANTS = 200


def table(record_type):
    return f"{record_type}s_t"


def counts(total):
    weight = sum(share for share, _ in TYPES.values())
    return {t: max(1, round(total * share / weight)) for t, (share, _) in TYPES.items()}


def search_text(record_type):
    """The text column that each arm of the view assembles by hand."""
    columns = [name for name, _ in TYPES[record_type][1]]
    return "(" + " || ' ' || ".join(f"coalesce({c}, '')" for c in columns) + ")"


def title(record_type):
    return TYPES[record_type][1][0][0]


def create_table(record_type):
    columns = ", ".join(f"{name} text" for name, _ in TYPES[record_type][1])
    return (
        f"CREATE TABLE {table(record_type)} (id bigint NOT NULL, tenant_id int NOT NULL, "
        f"created_at timestamptz NOT NULL, {columns})"
    )


def create_view(with_tsv=False):
    arms = [
        f"SELECT md5('{t}:' || id)::uuid AS search_id, '{t}'::text AS record_type, "
        f"id AS record_id, tenant_id, created_at, {title(t)} AS title, "
        f"{search_text(t)} AS search_text{', tsv' if with_tsv else ''} FROM {table(t)}"
        for t in TYPES
    ]
    return "CREATE VIEW search_view AS\n" + "\nUNION ALL\n".join(arms)
