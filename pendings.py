"""Fix stuck (pending) customers by hand.

Use from the notebook:
    from pending import show_pending, resolve_pending_customer

    show_pending()                                   # oldest pending row
    resolve_pending_customer(update_values=[(6, "DOL-BRD")])
"""

import copy
import datetime as dt
import json

from db import db_engine, load_catalog_dfs, insert_sale_with_items
from helper_functions import pricing_and_discounts, format_customer_error


def get_pending_customer(pending_id=None):
    """Return one pending row, or the oldest pending row when no ID is given."""
    sql = """
        SELECT pending_id, status, problem, customer,
               file_id, resolved_sale_id
        FROM pending_customers
    """

    if pending_id is None:
        sql += " WHERE status = 'pending' ORDER BY pending_id ASC LIMIT 1"
        params = ()
    else:
        sql += " WHERE pending_id = %s"
        params = (pending_id,)

    conn = db_engine.raw_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if row is None:
        return None

    row_id, status, problem, payload, file_id, resolved_sale_id = row
    if isinstance(payload, str):
        payload = json.loads(payload)
    payload = payload or {}

    return {
        "pending_id": row_id,
        "status": status,
        "problem": problem,
        "customer": payload.get("customer") or {},
        "raw_transcript": payload.get("raw_transcript"),
        "file_id": file_id,
        "resolved_sale_id": resolved_sale_id,
        "payload": payload,
    }


# Address book: every key gets a number. Show and resolve MUST number the
# same object (the customer), otherwise the numbers will not match.

def build_address_index(data, counter=None, index=None, path=()):
    if counter is None:
        counter = [0]
    if index is None:
        index = {}

    if isinstance(data, dict):
        for key, value in data.items():
            counter[0] += 1
            num = counter[0]
            current_path = path + (key,)

            # Record every key (nested dict, list, or plain value)
            index[num] = {
                "path": current_path,
                "key": key,
                "value": value,
            }
            # Keep digging if value is a dict or list
            build_address_index(value, counter, index, current_path)

    elif isinstance(data, list):
        for i, item in enumerate(data):
            build_address_index(item, counter, index, path + (i,))

    return index


def get_by_address(address_book, num):
    return address_book.get(num)


def update_by_address(customer, address_book, num, new_value):
    """Change an existing value."""
    path = address_book[num]["path"]
    current = customer
    for step in path[:-1]:          # walk down to the parent container
        current = current[step]
    current[path[-1]] = new_value
    address_book[num]["value"] = new_value


def add_field_by_address(customer, address_book, num, new_key, new_value):
    """Add a new key under the dict found at address `num`."""
    path = address_book[num]["path"]
    target = customer
    for step in path:
        target = target[step]
    if isinstance(target, dict):
        target[new_key] = new_value
    else:
        raise ValueError(f"Address #{num} is not a dictionary, cannot add nested key.")


def show_pending(pending_id=None):
    pending = get_pending_customer(pending_id)
    if pending is None:
        print("No pending customer found.")
        return

    customer = pending["customer"]
    address_book = build_address_index(customer)

    print(f"Pending ID #{pending['pending_id']} | Status: {pending['status']}")
    print(f"Problem: {pending['problem']}")
    print(f"Transcript: {pending['raw_transcript']}")
    print()

    # label = indent + key; the longest one decides where every value starts
    def make_label(info):
        return "  " * (len(info["path"]) - 1) + str(info["key"])

    width = max((len(make_label(info)) for info in address_book.values()), default=0)

    item_lines = []

    for num, info in address_book.items():
        value = info["value"]
        if isinstance(value, (dict, list)):
            value = ""
        line = f"{f'[{num}]':<6}{make_label(info):<{width}} : {value}"

        if info["path"][0] == "items":
            item_lines.append(line)       # items are printed last
        else:
            print(line)

    if item_lines:
        print("-" * 60)
        for line in item_lines:
            print(line)


def resolve_pending_customer(pending_id=None, update_values=None, new_fields=None):
    """
    update_values: [(address_number, new_value), ...]
    new_fields:    [(address_number_of_a_dict, new_key, new_value), ...]
    """

    # 1. Retrieve the requested row (or the oldest pending row).
    pending = get_pending_customer(pending_id)
    if pending is None:
        print(f"No pending customer found for pending_id={pending_id}.")
        return None

    pending_id = pending["pending_id"]   # real ID, even if None was passed

    if pending["status"] == "resolved":
        print(
            f"pending_id={pending_id} is already resolved; "
            f"sale_id={pending['resolved_sale_id']}"
        )
        return None

    if pending["status"] != "pending":
        print(
            f"pending_id={pending_id} has status {pending['status']!r}; "
            "no changes made."
        )
        return None

    payload = copy.deepcopy(pending["payload"])
    customer = payload["customer"]
    file_id = pending["file_id"]

    conn = db_engine.raw_connection()
    try:
        with conn.cursor() as cursor:

            # 2. Make the changes. A wrong address or a wrong target raises an
            # error here and nothing is saved.
            address_book = build_address_index(customer)

            for num, value in update_values or []:
                update_by_address(customer, address_book, num, value)

            for num, key, value in new_fields or []:
                add_field_by_address(customer, address_book, num, key, value)

            # 3. Same steps as the final pipeline. A problem from here on does not
            # raise: the customer goes back to this same pending row.
            review_reason = None
            try:
                items = customer.get("items") or {}
                if not items:
                    raise ValueError("customer has no items")

                requires_review = any(
                    not item.get("product_id")
                    for item in items.values()
                )

                if requires_review:
                    review_reason = "product_could_not_match"

                else:
                    # Price and save the matched customer order.
                    _, catalog_pricing_df = load_catalog_dfs()
                    pricing_by_product_id = (
                        catalog_pricing_df
                        .set_index("product_id")
                        .to_dict(orient="index")
                    )
                    sale_item_rows = pricing_and_discounts(customer, pricing_by_product_id)

                    sale_row = {
                        "customer_label": customer["customer_label"],
                        "customer_type": customer["customer_type"],
                        "file_id": file_id,
                        "created_at": customer["created_at"],
                    }
                    customer["customer_processed"] = True

                    # Same connection: the sale and the "resolved" update
                    # are saved together or not at all.
                    sale_id = insert_sale_with_items(
                        sale_row=sale_row,
                        sale_item_rows=sale_item_rows,
                        file_id=file_id,
                        extracted_order=None,
                        conn=conn,
                    )

                    cursor.execute(
                        """
                        UPDATE pending_customers
                        SET customer = %s::jsonb,
                            status = 'resolved',
                            resolved_at = NOW(),
                            resolved_sale_id = %s
                        WHERE pending_id = %s AND status = 'pending'
                        """,
                        (json.dumps(payload, ensure_ascii=False, default=str), sale_id, pending_id),
                    )
                    if cursor.rowcount != 1:
                        raise RuntimeError(
                            f"sale {sale_id} was saved but the pending row was not marked resolved"
                        )
                    conn.commit()
                    print(f"[Resolved] pending_id={pending_id} sale_id={sale_id}")
                    return sale_id

            except Exception as exc:
                conn.rollback()
                review_reason = format_customer_error(exc)

            # 4. Back to the same pending row: edited customer, new problem, error log entry.
            cursor.execute(
                """
                UPDATE pending_customers
                SET customer = %s::jsonb,
                    problem = %s,
                    error_log = COALESCE(error_log, '[]'::jsonb) || %s::jsonb
                WHERE pending_id = %s AND status = 'pending'
                """,
                (
                    json.dumps(payload, ensure_ascii=False, default=str),
                    review_reason,
                    json.dumps(
                        [{"at": dt.datetime.now().astimezone().isoformat(), "message": review_reason}],
                        ensure_ascii=False,
                    ),
                    pending_id,
                ),
            )
        conn.commit()
        print(f"[Back to pending] pending_id={pending_id} | {review_reason}")

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # Edits may have shifted the numbers, so show the row again.
    show_pending(pending_id)