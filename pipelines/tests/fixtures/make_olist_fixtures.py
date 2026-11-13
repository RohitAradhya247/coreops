"""Write the SYNTHETIC Olist-shaped fixture CSVs used by tests and CI.

Usage (from the repo root):
    uv run python pipelines/tests/fixtures/make_olist_fixtures.py

Nothing here comes from the real dataset. Every row is invented to have the
same columns as the real files and to exercise one edge case on purpose; the
`EDGE CASES` comments say which. The CSVs are committed, and this script is
the readable source for them. Rerunning it must produce identical files.
"""

import csv
import hashlib
from pathlib import Path

OUT = Path(__file__).with_name("olist")


def oid(label: str) -> str:
    """A 32-hex id like Olist's, derived from a readable label."""
    return hashlib.md5(label.encode(), usedforsecurity=False).hexdigest()


def write(name: str, header: list[str], rows: list[list[str]], bom: bool = False) -> None:
    path = OUT / name
    with path.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def raw_append(name: str, line: str) -> None:
    """Append a line exactly as given (for deliberately broken rows)."""
    with (OUT / name).open("a", encoding="utf-8", newline="") as handle:
        handle.write(line + "\n")


# fmt: off
# 24 orders: (label, customer, status, purchase, approved, carrier, delivered, estimated)
ORDERS = [
    ("o01", "c01", "delivered", "2016-10-04 10:00:00", "2016-10-04 11:00:00", "2016-10-07 09:00:00", "2016-10-15 12:00:00", "2016-11-01 00:00:00"),
    ("o02", "c02", "delivered", "2017-01-10 09:30:00", "2017-01-10 10:00:00", "2017-01-12 08:00:00", "2017-01-20 15:00:00", "2017-02-01 00:00:00"),
    ("o03", "c03", "delivered", "2017-03-05 14:00:00", "2017-03-05 14:20:00", "2017-03-07 10:00:00", "2017-03-30 10:00:00", "2017-03-25 00:00:00"),  # late
    ("o04", "c04", "delivered", "2017-05-21 08:15:00", "2017-05-21 09:00:00", "2017-05-23 11:00:00", "2017-05-29 17:00:00", "2017-06-10 00:00:00"),
    ("o05", "c05", "canceled", "2017-07-02 19:45:00", "", "", "", "2017-07-25 00:00:00"),
    ("o06", "c06", "delivered", "2017-08-14 12:00:00", "2017-08-14 12:30:00", "2017-08-16 09:00:00", "2017-08-15 09:00:00", "2017-09-05 00:00:00"),  # EDGE CASE: delivered before carrier pickup
    ("o07", "c07", "delivered", "2017-10-30 21:00:00", "2017-10-31 08:00:00", "2017-11-01 10:00:00", "2017-11-09 10:00:00", "2017-11-20 00:00:00"),
    ("o08", "c08", "delivered", "2017-11-24 10:00:00", "2017-11-24 10:10:00", "2017-11-27 10:00:00", "2017-12-12 10:00:00", "2017-12-15 00:00:00"),
    ("o09", "c09", "delivered", "2018-01-15 11:00:00", "2018-01-15 11:30:00", "2018-01-17 10:00:00", "2018-01-25 10:00:00", "2018-02-05 00:00:00"),
    ("o10", "c10", "unavailable", "2018-02-02 16:00:00", "2018-02-02 16:30:00", "", "", "2018-02-28 00:00:00"),  # no items, like the real unavailable orders
    ("o11", "c11", "delivered", "2018-03-08 09:00:00", "2018-03-08 09:30:00", "2018-03-09 10:00:00", "2018-03-16 10:00:00", "2018-03-30 00:00:00"),
    ("o12", "c12", "delivered", "2018-04-19 13:00:00", "2018-04-19 13:10:00", "2018-04-20 10:00:00", "2018-05-02 10:00:00", "2018-05-10 00:00:00"),
    ("o13", "c13", "delivered", "2018-05-25 10:00:00", "", "2018-05-28 10:00:00", "2018-06-04 10:00:00", "2018-06-15 00:00:00"),  # EDGE CASE: delivered with no approval time
    ("o14", "c14", "delivered", "2018-06-11 08:00:00", "2018-06-11 08:20:00", "2018-06-12 10:00:00", "", "2018-07-01 00:00:00"),  # EDGE CASE: delivered with no delivery date
    ("o15", "c15", "shipped", "2018-07-20 15:00:00", "2018-07-20 15:20:00", "2018-07-23 10:00:00", "", "2018-08-10 00:00:00"),
    ("o16", "c16", "delivered", "2018-08-06 10:00:00", "2018-08-06 10:15:00", "2018-08-07 10:00:00", "2018-08-14 10:00:00", "2018-08-28 00:00:00"),
    ("o17", "c17", "invoiced", "2018-08-27 18:00:00", "2018-08-27 18:30:00", "", "", "2018-09-20 00:00:00"),
    ("o18", "c18", "canceled", "2018-09-03 09:41:00", "", "", "", "2018-10-01 00:00:00"),  # EDGE CASE: tail
    ("o19", "c19", "canceled", "2018-10-01 15:30:00", "", "", "", "2018-10-25 00:00:00"),  # EDGE CASE: tail
    ("o20", "c01", "delivered", "2018-02-20 10:00:00", "2018-02-20 10:30:00", "2018-02-21 10:00:00", "2018-02-28 10:00:00", "2018-03-10 00:00:00"),  # repeat buyer
    # EDGE CASES: the window and maturity boundaries for as-of 2018-08-19 and N = 49 days
    ("o21", "c21", "delivered", "2018-07-01 23:00:00", "2018-07-01 23:10:00", "2018-07-03 10:00:00", "2018-07-10 10:00:00", "2018-07-20 00:00:00"),  # last mature purchase day
    ("o22", "c22", "delivered", "2018-07-02 00:30:00", "2018-07-02 00:40:00", "2018-07-03 10:00:00", "2018-07-25 10:00:00", "2018-07-20 00:00:00"),  # first non-mature day; late
    ("o23", "c23", "delivered", "2018-08-19 23:59:59", "2018-08-20 00:10:00", "2018-08-21 10:00:00", "2018-08-24 10:00:00", "2018-09-05 00:00:00"),  # last core second
    ("o24", "c24", "delivered", "2018-08-20 00:00:00", "2018-08-20 00:10:00", "2018-08-21 10:00:00", "2018-08-23 10:00:00", "2018-09-05 00:00:00"),  # first tail second
]

# customer label -> (unique-customer label, zip prefix, city, state)
CUSTOMERS = {
    "c01": ("u01", "01310", "sao paulo", "SP"),  # EDGE CASE: leading-zero zip
    "c02": ("u02", "22041", "rio de janeiro", "RJ"),
    "c03": ("u03", "30130", "belo horizonte", "MG"),
    "c04": ("u04", "80010", "curitiba", "PR"),
    "c05": ("u05", "90010", "porto alegre", "RS"),
    "c06": ("u06", "40020", "salvador", "BA"),
    "c07": ("u07", "04538", "sao paulo", "SP"),
    "c08": ("u08", "13010", "campinas", "SP"),
    "c09": ("u09", "70040", "brasilia", "DF"),
    "c10": ("u10", "60060", "fortaleza", "CE"),
    "c11": ("u11", "50030", "recife", "PE"),
    "c12": ("u12", "88010", "florianopolis", "SC"),
    "c13": ("u13", "69005", "manaus", "AM"),
    "c14": ("u14", "66010", "belem", "PA"),
    "c15": ("u15", "74003", "goiania", "GO"),
    "c16": ("u16", "29010", "vitoria", "ES"),
    "c17": ("u17", "57020", "maceio", "AL"),
    "c18": ("u18", "64000", "teresina", "PI"),
    "c19": ("u19", "78005", "cuiaba", "MT"),
    "c20": ("u02", "22041", "rio de janeiro", "RJ"),  # EDGE CASE: customer with no order, same person as c02
    "c21": ("u21", "01310", "sao paulo", "SP"),
    "c22": ("u22", "22041", "rio de janeiro", "RJ"),
    "c23": ("u23", "30130", "belo horizonte", "MG"),
    "c24": ("u24", "80010", "curitiba", "PR"),
}

SELLERS = {
    "s1": ("01001", "sao paulo", "SP"),
    "s2": ("20010", "rio de janeiro", "RJ"),
    "s3": ("80020", "curitiba", "PR"),
    "s4": ("30110", "belo horizonte", "MG"),
}

# product label -> (category or "", name len, desc len, photos, weight g, l, h, w)
PRODUCTS = {
    "p1": ("beleza_saude", "40", "287", "1", "225", "16", "10", "14"),
    "p2": ("informatica_acessorios", "52", "1024", "3", "1200", "30", "10", "20"),
    "p3": ("cama_mesa_banho", "35", "500", "2", "3000", "40", "15", "30"),
    "p4": ("pc_gamer", "60", "900", "4", "8000", "50", "40", "30"),  # EDGE CASE: no translation
    "p5": ("", "", "", "", "500", "20", "10", "15"),  # EDGE CASE: no category, no text stats
    "p6": ("utilidades_domesticas", "44", "320", "1", "800", "25", "12", "18"),
}

TRANSLATIONS = [
    ("beleza_saude", "health_beauty"),
    ("informatica_acessorios", "computers_accessories"),
    ("cama_mesa_banho", "bed_bath_table"),
    ("utilidades_domesticas", "housewares"),
]

# (order, item no, product, seller, shipping limit, price, freight)
ITEMS = [
    ("o01", "1", "p1", "s1", "2016-10-10 10:00:00", "49.90", "15.10"),
    ("o02", "1", "p2", "s2", "2017-01-16 09:30:00", "189.00", "22.50"),
    ("o03", "1", "p3", "s3", "2017-03-11 14:00:00", "79.99", "18.00"),
    ("o04", "1", "p1", "s1", "2017-05-27 08:15:00", "49.90", "12.00"),
    ("o04", "2", "p6", "s4", "2017-05-27 08:15:00", "35.00", "9.50"),  # multi-seller order
    ("o05", "1", "p2", "s2", "2017-07-08 19:45:00", "199.00", "25.00"),
    ("o06", "1", "p3", "s3", "2017-08-20 12:00:00", "89.90", "17.40"),
    ("o07", "1", "p4", "s1", "2017-11-05 21:00:00", "4999.00", "120.00"),
    ("o08", "1", "p6", "s4", "2017-11-30 10:00:00", "35.00", "11.00"),
    ("o08", "2", "p6", "s4", "2017-11-30 10:00:00", "35.00", "11.00"),  # same product twice
    ("o09", "1", "p5", "s2", "2018-01-21 11:00:00", "15.50", "8.00"),
    ("o11", "1", "p1", "s1", "2018-03-14 09:00:00", "54.90", "13.20"),
    ("o12", "1", "p2", "s2", "2018-04-25 13:00:00", "210.00", "19.90"),
    ("o13", "1", "p3", "s3", "2018-05-31 10:00:00", "99.00", "21.00"),
    ("o14", "1", "p6", "s4", "2018-06-17 08:00:00", "39.90", "10.00"),
    ("o15", "1", "p1", "s1", "2018-07-26 15:00:00", "52.00", "14.00"),
    ("o16", "1", "p2", "s2", "2018-08-12 10:00:00", "180.00", "20.00"),
    ("o17", "1", "p3", "s3", "2018-09-02 18:00:00", "85.00", "16.00"),
    ("o18", "1", "p6", "s4", "2018-09-09 09:41:00", "40.00", "12.00"),
    ("o19", "1", "p1", "s1", "2018-10-07 15:30:00", "50.00", "15.00"),
    ("o20", "1", "p4", "s1", "2018-02-26 10:00:00", "4899.00", "110.00"),
    ("o21", "1", "p1", "s1", "2018-07-07 23:00:00", "60.00", "10.00"),
    ("o22", "1", "p2", "s2", "2018-07-08 00:30:00", "150.00", "18.00"),
    ("o23", "1", "p3", "s3", "2018-08-25 23:59:59", "70.00", "12.00"),
    ("o24", "1", "p6", "s4", "2018-08-26 00:00:00", "30.00", "9.00"),
]

# (order, sequential, type, installments, value)
PAYMENTS = [
    ("o01", "1", "credit_card", "2", "65.00"),
    ("o02", "1", "boleto", "1", "211.50"),
    ("o03", "1", "credit_card", "3", "97.99"),
    ("o04", "1", "credit_card", "1", "106.40"),
    ("o05", "1", "not_defined", "1", "0.00"),  # EDGE CASE: not_defined payment
    ("o06", "1", "debit_card", "1", "107.30"),
    ("o07", "1", "credit_card", "10", "5119.00"),
    ("o08", "1", "voucher", "1", "50.00"),  # EDGE CASE: two payments on one order
    ("o08", "2", "credit_card", "1", "42.00"),
    ("o09", "1", "boleto", "1", "23.50"),
    ("o10", "1", "credit_card", "1", "60.00"),
    ("o11", "1", "credit_card", "1", "68.10"),
    ("o12", "1", "credit_card", "4", "229.90"),
    ("o13", "1", "boleto", "1", "120.00"),
    ("o14", "1", "credit_card", "1", "49.90"),
    ("o15", "1", "credit_card", "2", "66.00"),
    ("o16", "1", "credit_card", "1", "200.00"),
    ("o17", "1", "boleto", "1", "101.00"),
    ("o18", "1", "credit_card", "1", "52.00"),
    ("o19", "1", "credit_card", "1", "65.00"),
    ("o20", "1", "credit_card", "8", "5009.00"),
    ("o21", "1", "credit_card", "1", "70.00"),
    ("o22", "1", "boleto", "1", "168.00"),
    ("o23", "1", "credit_card", "1", "82.00"),
    ("o24", "1", "debit_card", "1", "39.00"),
]

# (review label, order, score, title, message, created, answered)
REVIEWS = [
    ("r01", "o01", "5", "", "", "2016-10-16 00:00:00", "2016-10-17 10:00:00"),
    ("r02", "o02", "4", "Bom", "Chegou no prazo.", "2017-01-21 00:00:00", "2017-01-22 08:00:00"),
    ("r03", "o03", "1", "Atrasou", 'Produto chegou "atrasado".\nNão recomendo.', "2017-03-31 00:00:00", "2017-04-01 09:00:00"),  # EDGE CASE: quotes + newline
    ("r04", "o04", "5", "", "Tudo certo", "2017-05-30 00:00:00", "2017-05-31 10:00:00"),
    ("r05", "o05", "1", "", "Cancelaram meu pedido", "2017-07-26 00:00:00", "2017-07-27 10:00:00"),
    ("r06", "o06", "3", "", "", "2017-08-16 00:00:00", "2017-08-18 10:00:00"),
    ("r07", "o07", "5", "", "", "2017-11-10 00:00:00", "2017-11-10 22:00:00"),
    ("r08", "o08", "2", "", "Veio só um", "2017-12-13 00:00:00", "2017-12-14 10:00:00"),
    ("r08", "o09", "4", "", "", "2018-01-26 00:00:00", "2018-01-27 10:00:00"),  # EDGE CASE: review id reused on another order
    ("r10", "o11", "5", "", "", "2018-03-17 00:00:00", "2018-03-18 10:00:00"),
    ("r11", "o12", "3", "", "", "2018-05-03 00:00:00", "2018-05-04 10:00:00"),
    ("r12", "o12", "4", "", "Revisando: ok", "2018-05-10 00:00:00", "2018-05-11 10:00:00"),  # EDGE CASE: second review of the same order
    ("r13", "o13", "4", "", "", "2018-06-05 00:00:00", "2018-06-06 10:00:00"),
    ("r14", "o16", "5", "", "", "2018-08-15 00:00:00", "2018-08-16 10:00:00"),
    ("r15", "o20", "5", "", "", "2018-03-01 00:00:00", "2018-03-02 10:00:00"),
    ("r21", "o21", "5", "", "", "2018-07-11 00:00:00", "2018-07-12 10:00:00"),
    ("r22", "o22", "2", "", "Atrasou", "2018-07-26 00:00:00", "2018-07-27 10:00:00"),
]

GEO = [
    ("01310", "-23.5614", "-46.6559", "sao paulo", "SP"),
    ("01310", "-23.5620", "-46.6550", "são paulo", "SP"),  # accent variant, same zip
    ("22041", "-22.9711", "-43.1863", "rio de janeiro", "RJ"),
    ("30130", "-19.9245", "-43.9352", "belo horizonte", "MG"),
    ("80010", "-25.4296", "-49.2713", "curitiba", "PR"),
    ("80010", "42.1840", "-8.7234", "curitiba", "PR"),  # EDGE CASE: point outside Brazil
]

# fmt: on


def main() -> None:
    OUT.mkdir(exist_ok=True)
    write(
        "olist_orders_dataset.csv",
        ["order_id", "customer_id", "order_status", "order_purchase_timestamp",
         "order_approved_at", "order_delivered_carrier_date", "order_delivered_customer_date",
         "order_estimated_delivery_date"],
        [[oid(o), oid(c), *rest] for o, c, *rest in ORDERS],
    )  # fmt: skip
    write(
        "olist_customers_dataset.csv",
        ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city",
         "customer_state"],
        [[oid(c), oid(u), z, city, st] for c, (u, z, city, st) in CUSTOMERS.items()],
    )  # fmt: skip
    write(
        "olist_sellers_dataset.csv",
        ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
        [[oid(s), *rest] for s, rest in SELLERS.items()],
    )
    raw_append("olist_sellers_dataset.csv", f"{oid('s9')},99999,cidade")  # EDGE CASE: 3 fields
    write(
        "olist_products_dataset.csv",
        ["product_id", "product_category_name", "product_name_lenght",
         "product_description_lenght", "product_photos_qty", "product_weight_g",
         "product_length_cm", "product_height_cm", "product_width_cm"],
        [[oid(p), *rest] for p, rest in PRODUCTS.items()],
    )  # fmt: skip
    write(
        "product_category_name_translation.csv",
        ["product_category_name", "product_category_name_english"],
        [list(t) for t in TRANSLATIONS],
        bom=True,  # EDGE CASE: byte-order mark
    )
    write(
        "olist_order_items_dataset.csv",
        ["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price",
         "freight_value"],
        [[oid(o), n, oid(p), oid(s), lim, price, fr] for o, n, p, s, lim, price, fr in ITEMS],
    )  # fmt: skip
    # EDGE CASE: unparseable price -> rejected row
    raw_append(
        "olist_order_items_dataset.csv",
        f"{oid('o16')},2,{oid('p1')},{oid('s1')},2018-08-12 10:00:00,abc,5.00",
    )
    write(
        "olist_order_payments_dataset.csv",
        ["order_id", "payment_sequential", "payment_type", "payment_installments",
         "payment_value"],
        [[oid(o), *rest] for o, *rest in PAYMENTS],
    )  # fmt: skip
    write(
        "olist_order_reviews_dataset.csv",
        ["review_id", "order_id", "review_score", "review_comment_title",
         "review_comment_message", "review_creation_date", "review_answer_timestamp"],
        [[oid(r), oid(o), *rest] for r, o, *rest in REVIEWS],
    )  # fmt: skip
    write(
        "olist_geolocation_dataset.csv",
        ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng", "geolocation_city",
         "geolocation_state"],
        [list(g) for g in GEO],
    )  # fmt: skip


if __name__ == "__main__":
    main()
